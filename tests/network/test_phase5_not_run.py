"""A Phase-5 reading left without a contrast is recorded not run (§6.7, amendment 2026-12-07, 2nd).

The amendment: "A reading left by these rules with fewer than two event windows or fewer than two
baseline windows, or a period reading left with no block, is recorded as not run, with its reason,
and decides nothing, as D² is. With one of the two readings not run, Phase 5 is read by the other
alone, its p not doubled [...]. With neither run, Phase 5 is reported as not run".

Everything here runs through Phase 5's archive entry point, :func:`run_phase5_on_archive`, and the
Phase-5 job's ``main``, on ``test_phase5_zero_variance.py``'s pseudo-archive (four eggs, fourteen
events, B = 99 with an exploratory reason). A reading is left without a contrast the way the rules
leave one: its windows or tiles each left with one Phase-5 egg (three eggs reporting no second),
which the primary leaves out (amendment 2026-12-06, eighth entry). The seam alters the primary's
windows only while the named reading reads them: :func:`gcpsig.network.phase5_run.read_arm` builds
the central reading's windows first, then the period reading's tiles inside
:func:`gcpsig.network.inputs.period_tiles`, so a flag set around that call says which reading is
reading. An event window and an event tile share their start and length, so a start alone could
not.

Oracles: the reading read alone is the unaltered run's own reading of that rule (the seam leaves
it untouched, and each reading's seeds are its own), its p that reading's own permutation p, not
doubled; the zone is :func:`gcpsig.supervised.outcome.read_phase5` of it against the carrier's own
floor; the windows left out are those the seam altered, named by hand.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.network import phase5_run as run
from gcpsig.network.inputs import PERIOD_LEFT_NO_BLOCK, central_windows, period_tiles
from gcpsig.network.phase5 import CENTRAL_GIVEN_TOO_FEW, CENTRAL_LEFT_TOO_FEW
from gcpsig.supervised.outcome import Phase5Resolution, read_phase5
from tests.network.test_phase5_run import EVENTS, FIRST, LAST, _event, _job
from tests.network.test_phase5_zero_variance import _archive, _setup, _unmeasure

OOB = "out_of_bound_excluded"
#: Which windows of the primary's a seam alters: a start, read while the named reading reads.
Pick = Callable[[datetime], bool]


class _Seam:
    """Alter the primary's windows, each left with one Phase-5 egg, while one reading reads them.

    ``central`` picks the central reading's windows to alter, ``period`` the period reading's
    tiles; ``None`` alters none of that reading's. §8's arms read their own sources, unaltered.
    """

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, *, central: Pick | None, period: Pick | None
    ) -> None:
        self.reading = "central"
        self.altered: dict[str, set[datetime]] = {"central": set(), "period": set()}
        real_tiles, real_source = period_tiles, run.window_source

        def tiles(*args: Any, **kwargs: Any) -> Any:
            self.reading = "period"
            try:
                return real_tiles(*args, **kwargs)
            finally:
                self.reading = "central"

        def source(processed_dir: Path | str, arm: str = "primary", **kw: Any) -> run.WindowSource:
            built = real_source(processed_dir, arm, **kw)
            if arm != "primary":
                return built

            def window(t: datetime, seconds: int) -> Any:
                w = built(t, seconds)
                pick = central if self.reading == "central" else period
                if pick is None or not pick(t):
                    return w
                self.altered[self.reading].add(t)
                return _unmeasure(1, 2, 3)(w)

            return window

        monkeypatch.setattr(run, "period_tiles", tiles)
        monkeypatch.setattr(run, "window_source", source)


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The pseudo-archive with no egg driven out of bound, its run unaltered, and its windows."""
    setup = _setup(_archive(tmp_path_factory.mktemp("not_run"), ()))
    prepared, config, archive = setup["prepared"], setup["config"], setup["archive"]
    setup["base"] = run.run_phase5_on_archive(prepared, config, archive, error_list_dir=archive)
    central = central_windows(None, prepared.matched, window_of=run.window_source(archive))
    setup["events"] = [w.t_start for w in central.events]
    setup["baselines"] = [w.t_start for w in central.baselines]
    setup["baseline_events"] = list(central.baseline_events)
    setup["ids"] = list(central.event_ids)
    return setup


def _run(setup: dict[str, Any], prepared: run.PreparedPhase5 | None = None) -> run.Phase5Run:
    archive = setup["archive"]
    return run.run_phase5_on_archive(
        prepared or setup["prepared"], setup["config"], archive, error_list_dir=archive
    )


def _but_the_first(starts: list[datetime]) -> Pick:
    keep, rest = starts[0], set(starts[1:])
    assert keep not in rest
    return lambda t: t in rest


def _zone_of(reading: Any) -> Any:
    """The oracle: §7.4's reading of the carrying reading, its interval read at p ≥ 0.20."""
    excludes = reading.interval_excludes_null if reading.p >= run.INTERVAL_P else False
    return read_phase5(
        reading.p, reading.statistic, effect_floor=reading.floor, effect_ci_excludes_null=excludes
    )


def _assert_period_alone(arm: run.Phase5Arm, base: run.Phase5Arm, config: run.Phase5Config) -> None:
    """``arm`` read by its period reading alone, which is ``base``'s, its p not doubled."""
    assert arm.central_result is None and arm.period_result == base.period_result
    own = base.period.p
    assert 0.0 < own < 1.0  # so doubling it would move it
    assert arm.reading.p == own != min(1.0, 2.0 * own)
    assert arm.reading.carrier == "period"
    assert arm.reading.statistic == base.period.statistic
    assert arm.reading.floor == config.period_floor != config.effect_floor
    assert arm.reading.interval == base.period.interval
    assert arm.zone == _zone_of(arm.reading)


def _assert_central_alone(
    arm: run.Phase5Arm, base: run.Phase5Arm, config: run.Phase5Config
) -> None:
    """``arm`` read by its central reading alone, which is ``base``'s, its p not doubled."""
    assert arm.period_result is None and arm.central_result is not None
    # The same run, field by field (a Phase5Result holds arrays, so == does not compare it).
    assert arm.central.joint_headline.p_value == base.central.joint_headline.p_value
    assert arm.central.joint_headline.observed == base.central.joint_headline.observed
    assert arm.central.n_event_windows == base.central.n_event_windows
    own = float(base.central.joint_headline.p_value)
    assert 0.0 < own < 1.0
    assert arm.reading.p == own != min(1.0, 2.0 * own)
    assert arm.reading.carrier == "central"
    assert arm.reading.statistic == float(base.central.joint_headline.observed)
    assert arm.reading.floor == config.effect_floor != config.period_floor
    assert arm.reading.interval == base.central.joint_interval
    assert arm.zone == _zone_of(arm.reading)


class TestBothReadingsRun:
    def test_the_unaltered_run_reads_both_and_doubles_the_smaller(
        self, plain: dict[str, Any]
    ) -> None:
        """The positive control: on the unaltered archive every arm runs both readings, records
        neither not run, and its p is twice the smaller of the two, at most 1 (§6.7), carried by
        the smaller's reading; the record states ``not_run`` ``None`` for each."""
        base = plain["base"]
        record = run.phase5_record(base, plain["prepared"])
        for name, arm in {"primary": base.primary, **base.arms}.items():
            assert arm.central_not_run is None and arm.period_not_run is None
            c, q = float(arm.central.joint_headline.p_value), arm.period.p
            assert arm.reading.p == min(1.0, 2.0 * min(c, q))
            assert arm.reading.carrier == ("central" if c <= q else "period")
            block = record["primary"] if name == "primary" else record["arms"][name]
            assert block["central"]["not_run"] is None and block["period"]["not_run"] is None
        assert set(base.arms) == {OOB, "error_list"}


class TestTheCentralReadingNotRun:
    def test_left_with_one_event_window_it_is_not_run_and_the_period_reads_alone(
        self, plain: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every event window but the first left with one egg: the primary leaves each out with its
        baselines, keeps one event, and records the central reading not run with its reason; Phase
        5 is read by the period reading alone, the unaltered run's own, its p not doubled."""
        seam = _Seam(monkeypatch, central=_but_the_first(plain["events"]), period=None)
        r = _run(plain)
        arm, base, config = r.primary, plain["base"].primary, plain["config"]
        assert seam.altered["central"] == set(plain["events"][1:]) and not seam.altered["period"]
        assert arm.central_not_run is not None
        assert arm.central_not_run.reason.startswith(CENTRAL_LEFT_TOO_FEW)
        assert arm.central_not_run.n_events == 1
        assert arm.events_left_out == tuple(plain["ids"][1:])
        _assert_period_alone(arm, base, config)
        with pytest.raises(ValueError):
            arm.central  # noqa: B018 -- the property refuses a reading not run
        block = run.phase5_record(r, plain["prepared"])["primary"]["central"]
        assert block == {
            "not_run": arm.central_not_run.reason,
            "n_events": 1,
            "n_baselines": arm.central_not_run.n_baselines,
            "windows_left_out": {
                "event": plain["ids"][1:],
                "baseline": 0,
                "events_without_baseline": [],
            },
        }

    def test_left_with_one_baseline_window_it_is_not_run(
        self, plain: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every baseline window but the first left with one egg: each is left out, the events
        that lose every baseline leave under §4.5's rule, and the one baseline left makes the
        central reading not run; the period reading reads alone. Oracle for the counts: the
        baselines altered and the events whose every baseline was, named by hand."""
        baselines, owners = plain["baselines"], plain["baseline_events"]
        _Seam(monkeypatch, central=_but_the_first(baselines), period=None)
        r = _run(plain)
        arm = r.primary
        assert arm.central_not_run is not None
        assert arm.central_not_run.reason.startswith(CENTRAL_LEFT_TOO_FEW)
        assert arm.central_not_run.n_baselines == 1
        assert arm.baseline_windows_left_out == len(baselines) - 1
        kept_owner = owners[0]
        without = [plain["ids"][k] for k in range(len(plain["ids"])) if k != kept_owner]
        assert arm.events_without_baseline == tuple(without)
        assert arm.central_not_run.n_events == 1
        _assert_period_alone(arm, plain["base"].primary, plain["config"])
        record = run.phase5_record(r, plain["prepared"])["primary"]["central"]
        assert record["windows_left_out"]["baseline"] == len(baselines) - 1
        assert record["n_baselines"] == 1

    def test_on_the_primary_alone_the_arms_read_both(
        self, plain: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An arm is read on its own: the primary's central reading not run leaves §8's arms, on
        their own windows, reading both, each its unaltered reading (the arm distinct from the
        primary)."""
        _Seam(monkeypatch, central=_but_the_first(plain["events"]), period=None)
        r = _run(plain)
        assert r.primary.central_result is None
        for name, arm in r.arms.items():
            assert arm.central_not_run is None and arm.period_not_run is None
            assert arm.reading == plain["base"].arms[name].reading

    def test_an_arm_given_one_event_is_not_run_and_read_by_its_period_reading(
        self, plain: dict[str, Any]
    ) -> None:
        """One matched event: every arm, the primary and each of §8's, is given fewer than two
        event windows before any is left out, so its central reading is recorded not run on its
        own reason, not refused, and each is read by its own period reading alone, the unaltered
        run's, its p not doubled. Nothing was left out."""
        prepared = replace(plain["prepared"], matched=plain["prepared"].matched[:1])
        r = _run(plain, prepared)
        assert set(r.arms) == {OOB, "error_list"} and not r.refusals
        for name, arm in {"primary": r.primary, **r.arms}.items():
            base = plain["base"].primary if name == "primary" else plain["base"].arms[name]
            assert arm.central_not_run is not None
            assert arm.central_not_run.reason.startswith(CENTRAL_GIVEN_TOO_FEW)
            assert not arm.central_not_run.reason.startswith(CENTRAL_LEFT_TOO_FEW)
            assert (arm.central_not_run.n_events, arm.events_left_out) == (1, ())
            _assert_period_alone(arm, base, plain["config"])


class TestThePeriodReadingNotRun:
    def test_left_with_no_block_it_is_not_run_and_the_central_reads_alone(
        self, plain: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every tile left with one egg: every block loses its every position, the period reading
        is recorded not run with its reason, and Phase 5 is read by the central reading alone, the
        unaltered run's own, its p not doubled, against the central floor with its interval."""
        seam = _Seam(monkeypatch, central=None, period=lambda _t: True)
        r = _run(plain)
        arm, base, config = r.primary, plain["base"].primary, plain["config"]
        assert seam.altered["period"] and not seam.altered["central"]
        assert arm.period_not_run is not None
        assert arm.period_not_run.startswith(PERIOD_LEFT_NO_BLOCK)
        blocks = plain["prepared"].period.event_ids
        assert arm.period_blocks_left_out == tuple(blocks)
        _assert_central_alone(arm, base, config)
        with pytest.raises(ValueError):
            arm.period  # noqa: B018 -- the property refuses a reading not run
        record = run.phase5_record(r, plain["prepared"])["primary"]
        assert record["period"] == {"not_run": arm.period_not_run, "n_blocks": 0}
        assert record["period_tiles_left_out"]["blocks"] == list(blocks)
        assert record["reading"]["p"] == float(base.central.joint_headline.p_value)


class TestNeitherReadingRun:
    def test_phase5_is_not_run_nothing_carries_and_the_zone_is_7_4_s_not_run(
        self, plain: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Both readings left without a contrast: nothing carries, the zone is §7.4's reading of a
        Phase 5 not run (no zone, no p, no verdict), and the record's reading is five ``None``s.
        The arms, unaltered, read both."""
        _Seam(monkeypatch, central=_but_the_first(plain["events"]), period=lambda _t: True)
        r = _run(plain)
        arm = r.primary
        assert arm.carrying is None and arm.central_not_run and arm.period_not_run
        assert arm.zone == run.NOT_RUN_ZONE
        assert (arm.zone.zone, arm.zone.p_value, arm.zone.resolution) == (
            None,
            None,
            Phase5Resolution.NO_VERDICT,
        )
        with pytest.raises(ValueError):
            arm.reading  # noqa: B018 -- nothing carries
        record = run.phase5_record(r, plain["prepared"])["primary"]
        assert record["reading"] == dict.fromkeys(
            ("p", "carrier", "statistic", "floor", "interval")
        )
        assert record["zone"]["resolution"] == Phase5Resolution.NO_VERDICT
        assert record["zone"]["zone"] is None and record["zone"]["p_value"] is None
        assert all(a.carrying is not None for a in r.arms.values())

    def test_through_the_job_the_record_is_written_and_says_not_run(
        self,
        plain: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The Phase-5 job end to end (``scripts/study1_phase5_run.py``), its registry given at the
        loader and its config swapped for the fixture's at the constructor, as
        ``test_phase5_run.py``'s end-to-end test does: it exits 0, writes the record with nothing
        carrying, and says Phase 5 is not run."""
        from tests.test_registered import _document, _written

        module = _job()
        registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
        monkeypatch.setattr(module, "load_event_registry", lambda _: registry)
        monkeypatch.setattr(
            run.Phase5Config, "from_registered", staticmethod(lambda _v: plain["config"])
        )
        _Seam(monkeypatch, central=lambda _t: True, period=lambda _t: True)
        out, registry_file = tmp_path / "out", tmp_path / "registry.html"
        registry_file.write_bytes(b"a planted registry")
        argv = ["x", "--processed", str(plain["archive"]), "--registry", str(registry_file)]
        argv += ["--registered", str(_written(_document(), tmp_path))]
        argv += ["--out", str(out), "--first", FIRST.isoformat(), "--last", LAST.isoformat()]
        monkeypatch.setattr(sys, "argv", [*argv, "--synthetic-stand-in"])
        assert module.main() == 0
        assert "Phase 5 not run" in capsys.readouterr().out
        doc = json.loads((out / "phase5_record.json").read_text(encoding="utf-8"))
        assert doc["schema_version"] == run.RECORD_SCHEMA_VERSION == 6
        assert doc["primary"]["reading"]["carrier"] is None
        assert doc["primary"]["central"]["not_run"] and doc["primary"]["period"]["not_run"]
