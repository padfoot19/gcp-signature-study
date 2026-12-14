"""§6.8.1 on its real substrate (``gcpsig.controls.runners.pseudorandom_substrate``).

The raw days are written in GCP's daily-file format by the clone tests' own writer's rules, four
eggs over the first four hours of each event's weekday for the weeks around it, in 1999, the tuning
set. Oracles: the exact binomial for the split-level conjunct; the period rule's own combination
for the pair and the decision p, Test A's and Phase 5's; a replicate drawn twice, and two
replicates drawn once; and, at the call site, what the replicate hands Phase 5.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.runners import pseudorandom_substrate as ps
from gcpsig.supervised.period_rule import combined_p

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

EGGS = (1, 28, 37, 100)
HOURS = 4
REASON = "unit test of §6.8.1's real-substrate replicate"
DRAWS = 20
EVENT_DAYS = (date(1999, 6, 2), date(1999, 6, 9), date(1999, 6, 16))


def _write_day(directory: Path, day: date, rng: np.random.Generator) -> None:
    start = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())
    n = HOURS * 3_600
    values = rng.binomial(200, 0.5, size=(n, len(EGGS)))
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(EGGS)},"Eggs reporting"',
        f'11,2,{start},"Start time"',
        f'11,3,{start + n - 1},"End time"',
        f'11,4,{n},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(egg) for egg in EGGS),
        *[f"13,{start + k},," + ",".join(str(v) for v in row) for k, row in enumerate(values)],
    ]
    (directory / f"basketdata-{day.isoformat()}.csv").write_text("\n".join(lines) + "\n")


def _event(i: int, day: date, hour: int | None = None) -> EventRecord:
    """Event ``i`` on ``day`` for half an hour, at hour ``i − 1`` unless given: the fixture's events
    are a week apart, and at one clock time their shadow tiles would be one another's, which the
    period rule reads once (amendment 2026-12-09, seventh entry)."""
    start = datetime(day.year, day.month, day.day, i - 1 if hour is None else hour, tzinfo=UTC)
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(seconds=1_799)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("raw")
    rng = np.random.default_rng(7)
    days = sorted({e + timedelta(weeks=k) for e in EVENT_DAYS for k in range(-7, 8)})
    for day in days:
        _write_day(d, day, rng)
    registry = EventRegistry(events=tuple(_event(i + 1, day) for i, day in enumerate(EVENT_DAYS)))
    return {"dir": d, "registry": registry}


def _replicate(raw: dict[str, Any], work: Path, replicate: int, **kw: Any) -> ps.SubstrateReplicate:
    return ps.pseudorandom_replicate(
        raw["dir"],
        work,
        raw["registry"],
        replicate=replicate,
        c_phi=0.5,
        n_permutations=99,
        rotten_egg_spec=None,
        exploratory_reason=REASON,
        phase5_null_draws=DRAWS,
        **kw,
    )


class TestAReplicate:
    def test_its_combinations_are_the_period_rules(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        r = _replicate(raw, tmp_path, 0)
        assert r.pair_p == min(1.0, 2.0 * min(r.keep_p, r.flip_p))
        assert r.combined_p == combined_p(r.central_p, r.pair_p)[0]
        assert all(0.0 < p <= 1.0 for p in (r.central_p, r.keep_p, r.flip_p))
        assert r.n_events == 3 and r.n_baselines > 0 and r.n_blocks == 3
        assert r.clone["files"] == len(list(raw["dir"].iterdir()))

    def test_a_window_two_events_register_is_read_once(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        """§4.2 as the owner decided on 2026-12-08 (item 25 (a), amendment 2026-12-08, sixteenth
        entry): "A window two events register identically is read once ... in the null controls of
        §6.8.1 and §6.8.2". Event 4 registers event 1's window, so each of the replicate's readings,
        Test A's central contrast, its period rule's blocks and Phase 5's contrast, reads three
        events, as on the fixture's own three (the mirror,
        :meth:`test_its_combinations_are_the_period_rules`). Until then each read four, one window
        twice."""
        from dataclasses import replace

        events = raw["registry"].events
        copy = EventRegistry(events=(*events, replace(events[0], id=4, description="e4")))
        r = _replicate({**raw, "registry": copy}, tmp_path, 0)
        assert (r.n_events, r.n_blocks, r.p5_n_events) == (3, 3, 3)
        assert r.period_tiles == {"read_once": [], "partial_overlaps": []}

    def test_a_tile_two_events_share_is_read_once_and_disclosed(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        """Amendment 2026-12-09, seventh entry in §6.8.1's replicate. Event 4 is event 1's half hour
        a week later, so by hand its weeks are (1, −2, 2, −3, 3) (week −1 is event 1's registered
        time) and event 1's (−1, −2, 2, −3, 3) (week 1 is event 4's): at each of its two positions
        its +1, −2, +2 and −3 shadow tiles are event 1's +2, −1, +3 and −2. Event 1, first in
        registry order, reads them; event 4's two positions are taken out, it leaves the rule, and
        the replicate names each position. Its central window is its own, so Test A reads four
        events."""
        events = raw["registry"].events
        later = _event(4, EVENT_DAYS[1], hour=0)
        r = _replicate({**raw, "registry": EventRegistry(events=(*events, later))}, tmp_path, 0)
        assert (r.n_events, r.n_blocks) == (4, 3)
        assert r.period_tiles == {
            "read_once": [
                {
                    "event": 4,
                    "position": i,
                    "start": f"1999-06-09T00:{15 * i:02d}:00+00:00",
                    "read_by": [1],
                    "event_tile": False,
                    "shadow_tiles": 4,
                }
                for i in range(2)
            ],
            "partial_overlaps": [],
        }

    def test_phase_5s_decision_p_is_the_period_rules_combination(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        r = _replicate(raw, tmp_path, 6)
        assert r.p5_combined_p == combined_p(r.p5_central_p, r.p5_period_p)[0]
        assert all(0.0 < p <= 1.0 for p in (r.p5_central_p, r.p5_period_p, r.p5_d2_p))
        # Every day holds the same eggs, so every event's baselines are its exact set.
        assert r.p5_n_events == 3 and r.p5_n_baselines > 0 and r.p5_fell_back == 0

    def test_both_decision_ps_combine_the_rules_own_ps(
        self, raw: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Each period reading's p is set small at the call site, so the decision p can only be
        twice it: on the fixture both rules' p sit high enough that twice either is 1."""
        from dataclasses import replace

        from gcpsig.network.period import period_phase5_test as real_p5
        from gcpsig.supervised.phase3.period import period_reading as real_a

        monkeypatch.setattr(
            ps, "period_reading", lambda *a, **kw: replace(real_a(*a, **kw), p_pair=0.004)
        )
        monkeypatch.setattr(
            ps, "period_phase5_test", lambda *a, **kw: replace(real_p5(*a, **kw), p=0.006)
        )
        r = _replicate(raw, tmp_path, 8)
        assert r.pair_p == 0.004 and r.p5_period_p == 0.006
        assert r.central_p > 0.004 and r.p5_central_p > 0.006
        assert r.combined_p == pytest.approx(0.008) and r.p5_combined_p == pytest.approx(0.012)

    def test_phase_5_is_handed_its_own_exact_set_baselines_and_the_period_rules_tiles(
        self, raw: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A spy at the call site: Phase 5's central test reads each baseline's event and the
        construction's draws, and its period reading the period rule's own blocks."""
        seen: dict[str, Any] = {}
        from gcpsig.eventset.matching import match_contrast as real_match
        from gcpsig.network.inputs import period_triples as real_triples
        from gcpsig.network.phase5 import run_phase5 as real_run

        def run_spy(*a: Any, **kw: Any) -> Any:
            seen["run"] = kw
            return real_run(*a, **kw)

        def triples_spy(processed: Any, blocks: Any, **kw: Any) -> Any:
            seen["blocks"], seen["triples"] = blocks, kw
            return real_triples(processed, blocks, **kw)

        def match_spy(*a: Any, **kw: Any) -> Any:
            seen.setdefault("prefer", []).append(kw.get("prefer_exact_active_set", False))
            return real_match(*a, **kw)

        monkeypatch.setattr(ps, "run_phase5", run_spy)
        monkeypatch.setattr(ps, "period_triples", triples_spy)
        monkeypatch.setattr(ps, "match_contrast", match_spy)
        r = _replicate(raw, tmp_path, 7)
        assert seen["prefer"] == [False, True], "Test A's draw is §4.5's, Phase 5's its own"
        assert seen["run"]["null_draws"] == DRAWS
        assert seen["run"]["active_set_shortfall_reason"] is None
        assert len(seen["run"]["baseline_events"]) == r.p5_n_baselines
        assert seen["triples"]["null_draws"] == DRAWS
        assert seen["blocks"].event_ids and len(seen["blocks"].event_ids) == r.n_blocks

    def test_a_replicate_is_reproducible_and_another_is_its_own_clone(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        a = _replicate(raw, tmp_path / "a", 1)
        again = _replicate(raw, tmp_path / "b", 1)
        other = _replicate(raw, tmp_path / "c", 2)
        assert a == again
        assert (a.central_p, a.keep_p, a.flip_p) != (other.central_p, other.keep_p, other.flip_p)
        assert a.clone["chi2"] != other.clone["chi2"]

    def test_the_clone_replaces_every_trial_and_its_files_are_removed(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        _replicate(raw, tmp_path, 3, keep_files=True)
        clone = pq.read_table(tmp_path / "processed_0003" / "1999.parquet").to_pandas()
        assert set(clone["egg_id"]) == set(EGGS)
        source = Path(raw["dir"]) / "basketdata-1999-06-02.csv"
        first = next(ln for ln in source.read_text().splitlines() if ln.startswith("13,"))
        start = datetime(1999, 6, 2, tzinfo=UTC)
        cloned = clone[clone["timestamp"] == start].sort_values("egg_id")["trial_sum"].tolist()
        assert cloned != [float(v) for v in first.split(",")[3:]]
        _replicate(raw, tmp_path / "gone", 4)
        assert not any((tmp_path / "gone").iterdir())

    def test_too_few_permutations_need_a_reason(self, raw: dict[str, Any], tmp_path: Path) -> None:
        from gcpsig.mmd.permutation import ProtocolViolationError

        with pytest.raises(ProtocolViolationError):
            ps.pseudorandom_replicate(
                raw["dir"], tmp_path, raw["registry"], replicate=0, c_phi=0.5, n_permutations=99
            )
        assert not any(tmp_path.iterdir())

    def test_a_replicates_directories_are_never_written_over(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        (tmp_path / "clone_0005").mkdir()
        with pytest.raises(ValueError):
            _replicate(raw, tmp_path, 5)

    def test_a_clone_refused_before_it_writes_raises_the_clone_s_error(
        self, tmp_path: Path
    ) -> None:
        """Oracle: the Raises clause, ``ValueError`` "as the clone ... raise", and ``CLAUDE.md``: an
        exception's type is behaviour. A raw directory with no daily file in the span is refused
        by the clone before it makes its directory, and the clean-up of the directories the
        replicate never made must not put ``FileNotFoundError`` in its place (end mutation
        campaign, batch C, ``pseudorandom_substrate.py`` 250 and 251)."""
        empty = tmp_path / "raw"
        empty.mkdir()
        with pytest.raises(ValueError):
            ps.pseudorandom_replicate(
                empty,
                tmp_path / "work",
                EventRegistry(events=()),
                replicate=0,
                c_phi=1.0,
                n_permutations=10_000,
            )


def _stream(n_below: int, n: int = 200, seed: int = 0) -> np.ndarray:
    """A stream with exactly ``n_below`` values under 0.05, the rest uniform above it."""
    rng = np.random.default_rng(seed)
    low = rng.uniform(0.0, 0.05, n_below)
    high = rng.uniform(0.05, 1.0, n - n_below)
    return np.concatenate([low, high])


class TestTheArm:
    def test_the_level_is_split_over_the_streams(self) -> None:
        arm = ps.split_level_arm(
            {"a": _stream(10), "b": _stream(10, seed=1), "c": _stream(10, seed=2)}
        )
        assert arm.level == pytest.approx(0.05 / 3)
        assert all(v.ks.alpha == pytest.approx(0.05 / 3) for v in arm.streams.values())
        assert arm.passed

    def test_eighteen_of_200_fail_a_third_of_the_level_and_seventeen_do_not(self) -> None:
        streams = {"a": _stream(10), "b": _stream(10, seed=1)}
        at_third = ps.split_level_arm({**streams, "c": _stream(17, seed=2)})
        assert at_third.streams["c"].rate.passed
        failed = ps.split_level_arm({**streams, "c": _stream(18, seed=2)})
        assert not failed.streams["c"].rate.passed and not failed.passed
        # At the full level, 16 already fails: the split is what admits 16 and 17.
        assert not ps.split_level_arm({"c": _stream(16, seed=2)}).streams["c"].rate.passed

    def test_seventeen_of_200_fail_half_the_level_and_sixteen_do_not(self) -> None:
        two = {"a": _stream(10)}
        assert ps.split_level_arm({**two, "b": _stream(16, seed=3)}).passed
        assert not ps.split_level_arm({**two, "b": _stream(17, seed=3)}).passed

    def test_the_combined_rate_is_reported_and_bad_streams_refused(self) -> None:
        arm = ps.split_level_arm({"a": _stream(10)}, combined=[0.01, 0.5, 0.04, 0.9])
        assert arm.combined_rejection_rate == 0.5
        with pytest.raises(ValueError):
            ps.split_level_arm({})
        with pytest.raises(ValueError):
            ps.split_level_arm({"a": _stream(10), "b": _stream(10, n=100)})

    def _rows(self) -> list[ps.SubstrateReplicate]:
        streams = zip(
            _stream(5),
            _stream(6, seed=1),
            _stream(7, seed=2),
            _stream(8, seed=3),
            _stream(17, seed=4),
            strict=True,
        )
        return [
            ps.SubstrateReplicate(
                replicate=r,
                central_p=c,
                keep_p=k,
                flip_p=f,
                pair_p=min(1.0, 2 * min(k, f)),
                combined_p=1.0,
                n_events=3,
                n_baselines=30,
                n_blocks=3,
                clone={},
                p5_central_p=q,
                p5_period_p=t,
                p5_combined_p=min(1.0, 2 * min(q, t)),
                p5_d2_p=0.5,
                p5_n_events=3,
                p5_n_baselines=30,
                p5_fell_back=0,
            )
            for r, (c, k, f, q, t) in enumerate(streams)
        ]

    def test_the_test_a_arm_reads_its_three_streams(self) -> None:
        arm = ps.read_test_a_arm(self._rows())
        assert set(arm.streams) == {"central", "keep", "flip"}
        assert arm.streams["flip"].rate.count == 7
        assert arm.combined_rejection_rate == 0.0 and arm.passed

    def test_the_phase_5_arm_reads_its_two_streams_at_half_the_level(self) -> None:
        """17 of 200 below 0.05 fails at α/2 (the exact binomial): the period stream fails it."""
        arm = ps.read_phase5_arm(self._rows())
        assert set(arm.streams) == {"central", "period"} and arm.level == pytest.approx(0.025)
        assert arm.streams["central"].rate.count == 8 and arm.streams["central"].passed
        assert arm.streams["period"].rate.count == 17 and not arm.streams["period"].passed
        assert not arm.passed
