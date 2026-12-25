"""Tests for §7.8's supplementaries' post-lock run: the driver, its library, and its record.

The archive is Phase 5's pseudo-archive (``tests/network/test_phase5_run.py``): four eggs over six
weeks of 2010, fourteen events in the hours three eggs report, each with room for its baselines
and five shadow weeks. The driver runs once, end to end, on it (:func:`e2e`); production's
``prepare_phase3`` is the slow step (about two minutes), so the guards after it read what that run
prepared.

Oracles, by part:

- **what each analysis read**: the analysis's own function called directly on the same prepared
  inputs, so the driver adds nothing (A1, A2, C1); and, independently of the driver's code, A2's
  windows are Test A's (their mean sub-path signature is Test A's feature row, §5.1), A1's events
  are Phase 5's own matches on blocks built apart from Phase 3's prepare, and C1 on the central
  rule sums to Test A's headline MMD² (§6.1);
- **A1's period half** (the owner's decision of 2026-12-05): its tiles are the period rule's
  schedule written out by hand on blocks built apart from Phase 3's prepare, each tile's triple
  :func:`gcpsig.network.lagged.lag_augmented_triple` on the window Phase 5 reads there, and the
  means ``Σ_b √n_b m_b / Σ_b √n_b`` written out; the tiles are the very seconds Phase 5's own
  ``period_triples`` reads; and the record is byte-identical over one worker and two;
- **the guards**: each through the script's entry point, one change at a time, against the
  unchanged inputs (the end-to-end run, or the same call reaching the first archive read).

The dry Phase-5 record every run reads is the real Phase-5 script's (``scripts/study1_phase5_run.py``)
on the same archive, at this suite's configuration: its period reading carries there, so the
end-to-end run exercises the period half.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest

import gcpsig.controls.runners._verdict as verdict_module
import gcpsig.supervised.main_set_outcome as mso
from gcpsig import many_core
from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.controls.era_freeze import EraDecision
from gcpsig.controls.synthetic import PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network import phase5_run as p5
from gcpsig.network.inputs import central_windows, period_triples
from gcpsig.network.lagged import (
    LAGGED_NULL_STREAM,
    lag_augmented_triple,
    run_lagged_correlation,
)
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.period import prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_T, Phase3Config
from gcpsig.supervised.supplementary import (
    PeriodContrast,
    per_event_contributions,
    run_sub_window_scan,
    subpath_signatures,
)
from gcpsig.supervised.test_a import run_test_a_on_features
from tests.network.test_phase5_run import EVENTS, FIRST, LAST, _event, _WithExtremes
from tests.supervised import main_set_records as recs
from tests.test_registered import _document, _written

REASON = "unit test of the supplementaries' driver"
_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "study1_supplementaries_run.py"
_PHASE5_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "study1_phase5_run.py"
HOLD = {
    "verdict": "/runs/p1/phase1_reproduction.json",
    "sha256": "d" * 64,
    "git_commit": "c" * 40,
    "first_day": "2000-01-01",
    "last_day": "2015-12-31",
}


#: What :func:`gcpsig.acquisition.phase1_run.read_released_cleaning` returns a released run of
#: :data:`HOLD`, stood in where the archive is the suite's pseudo-archive, not a Phase-1 cleaning:
#: the reading itself is driven through ``main`` on Phase 1's cleaning in
#: :class:`TestTheArchiveIsTheCleaningTheVerdictNames`.
CLEANING = {
    "record_sha256": "e" * 64,
    "span": "archive",
    "arm": "primary",
    "git_head": "c" * 40,
    "first_day": "1998-08-01",
    "last_day": "2026-04-03",
}


def _job(script: Path = _SCRIPT) -> Any:
    spec = importlib.util.spec_from_file_location(script.stem, script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.5e-6,
    period_floor_flip=7.4e-6,
    period_auc_floor=0.52,
    B=20,
    exploratory_reason=REASON,
)
CONFIG5 = p5.Phase5Config(
    effect_floor=1e-3,
    period_floor=1.437e-3,
    B=99,
    bootstrap_resamples=99,
    null_draws=30,
    exploratory_reason=REASON,
)


class _ReachedError(Exception):
    """The run passed every guard before its first archive read."""


#: What the era check's hold hands a released run, stood in here: the hold, which a real run meets
#: after the Phase-1 hold and the cleaning's check, has its own tests through this driver
#: (``tests/supervised/test_rebuild_era_match.py``).
ERA_RELEASED = EraDecision(adopted=False, epochs=None, record={"stood_in": True})


def _era_released(module: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "committed_freeze", lambda _repo: b"")
    monkeypatch.setattr(module, "admit_era_verdict", lambda *_a, **_k: ERA_RELEASED)


# ------------------------------------------------------------------------------------ fixtures


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The archive, its registry and index, the period blocks, and the dry Phase-3 record.

    The record is the composer fixtures' body (:func:`recs.phase3_body`) at this suite's
    configuration, written by the Phase-3 driver's writer as a dry run writes it: its span this
    archive's, its registry the planted file's, its carrying rule the period rule's flip half and
    its period events the blocks' (built by the rule's own helper, apart from Phase 3's prepare).
    """
    tmp = tmp_path_factory.mktemp("supp")
    archive = tmp / "processed"
    archive.mkdir()
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:18_000] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        FIRST, LAST, _WithExtremes(), seed=11
    )
    registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
    index = build_archive_index(archive, FIRST, LAST)
    blocks = prepare_period_blocks(
        archive,
        registry,
        [i + 1 for i, _, _ in EVENTS],
        index=index,
        first_day=FIRST,
        last_day=LAST,
        tau=3,
    )
    registry_file = tmp / "registry.html"
    registry_file.write_bytes(b"a planted registry")
    body = recs.phase3_body(
        config=CONFIG,
        carrier="period",
        period_half="flip",
        period_events=tuple(blocks.event_ids),
        decision={"statistic": 2.5e-6},
    )
    body.update(
        span={"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()},
        synthetic_stand_in=True,
        phase1_verdict=None,
        registry={
            "path": str(registry_file.resolve()),
            "sha256": hashlib.sha256(b"a planted registry").hexdigest(),
        },
    )
    phase3 = tmp / "p3" / "phase3_record.json"
    phase3.parent.mkdir()
    rec.write_phase3_record(body, phase3, config=CONFIG)
    registered = _written(_document(), tmp)
    phase5 = _phase5_dry_record(tmp / "p5", archive, registry, registry_file, registered)
    doc5 = json.loads(phase5.read_text(encoding="utf-8"))
    assert doc5["primary"]["reading"]["carrier"] == "period", "the period half would not run"
    return {
        "tmp": tmp,
        "archive": archive,
        "registry": registry,
        "registry_file": registry_file,
        "index": index,
        "blocks": blocks,
        "phase3": phase3,
        "phase5": phase5,
        "registered": registered,
    }


def _phase5_dry_record(
    out: Path, archive: Path, registry: EventRegistry, registry_file: Path, registered: Path
) -> Path:
    """The real Phase-5 script's dry record on the archive, at this suite's configuration."""
    module = _job(_PHASE5_SCRIPT)
    argv = [
        str(_PHASE5_SCRIPT),
        "--processed", str(archive),
        "--registry", str(registry_file),
        "--registered", str(registered),
        "--first", FIRST.isoformat(),
        "--last", LAST.isoformat(),
        "--out", str(out),
        "--synthetic-stand-in",
    ]  # fmt: skip
    with pytest.MonkeyPatch.context() as mp:
        _configs(mp)
        mp.setattr(module, "load_event_registry", lambda _: registry)
        mp.setattr(sys, "argv", argv)
        assert module.main() == 0
    return out / "phase5_record.json"


def _argv(
    world: dict[str, Any],
    out: Path,
    *kind: str,
    phase3: Path | None = None,
    phase5: Path | None = None,
    given5: bool = True,
    workers: int | None = None,
) -> list[str]:
    """The script's arguments: the dry Phase-5 record unless another is named, or none where
    ``given5`` is false; ``--workers`` only where named."""
    return [
        "--processed", str(world["archive"]),
        "--registry", str(world["registry_file"]),
        "--registered", str(world["registered"]),
        "--phase3-record", str(phase3 or world["phase3"]),
        *(["--phase5-record", str(phase5 or world["phase5"])] if given5 else []),
        *([] if workers is None else ["--workers", str(workers)]),
        "--first", FIRST.isoformat(),
        "--last", LAST.isoformat(),
        "--out", str(out),
        *(kind or ("--synthetic-stand-in",)),
    ]  # fmt: skip


def _configs(mp: pytest.MonkeyPatch) -> None:
    """K's registered file is read through the loader; its constructors give this suite's values,
    since K's B = 10,000 and 1,000 draws a window are too slow for a unit test."""
    mp.setattr(Phase3Config, "from_registered", staticmethod(lambda values: CONFIG))
    mp.setattr(p5.Phase5Config, "from_registered", staticmethod(lambda values: CONFIG5))


@pytest.fixture(scope="module")
def e2e(world: dict[str, Any]) -> dict[str, Any]:
    """The driver end to end on the pseudo-archive, a dry run; what it prepared, ran and wrote."""
    module = _job()
    seen: dict[str, Any] = {}
    real3, real5, real_run = module.prepare_phase3, p5.prepare_phase5, sr.run_supplementaries

    def prepare3(*a: Any, **kw: Any) -> PreparedPhase3:
        seen["prepared"] = real3(*a, **kw)
        return seen["prepared"]  # type: ignore[no-any-return]

    def prepare5(*a: Any, **kw: Any) -> p5.PreparedPhase5:
        seen["prepared5"] = real5(*a, **kw)
        return seen["prepared5"]  # type: ignore[no-any-return]

    def running(*a: Any, **kw: Any) -> sr.SupplementariesRun:
        seen["run"] = real_run(*a, **kw)
        return seen["run"]  # type: ignore[no-any-return]

    out = world["tmp"] / "e2e"
    with pytest.MonkeyPatch.context() as mp:
        _configs(mp)
        mp.setattr(module, "load_event_registry", lambda _: world["registry"])
        mp.setattr(module, "prepare_phase3", prepare3)
        mp.setattr(sr, "prepare_phase5", prepare5)
        mp.setattr(sr, "run_supplementaries", running)
        assert module.main(_argv(world, out)) == 0
    path = out / sr.RECORD_FILE
    return {**seen, "out": out, "path": path, "doc": json.loads(path.read_text(encoding="utf-8"))}


# ------------------------------------------------------------------------- what each one read


class TestWhatEachAnalysisRead:
    def test_c1_is_its_function_on_the_carrying_reading_the_phase3_record_names(
        self, e2e: dict[str, Any]
    ) -> None:
        prepared: PreparedPhase3 = e2e["prepared"]
        direct = per_event_contributions(
            PeriodContrast(prepared.period.event_ids, prepared.period.sums, "flip"), c_phi=0.5
        )
        assert e2e["doc"]["per_event_distribution"] == {
            "result": json.loads(json.dumps(asdict(direct)))
        }
        assert direct.reading == "period rule, flip half"
        assert sorted(direct.event_ids) == sorted(prepared.period.event_ids)
        # The contributions are signed and cancel (terms near 1e-3 summing near 4e-5), so the sum's
        # rounding scales with the terms, not the total: a tolerance relative to the total failed
        # on an AVX-512 runner at 1.7e-12 (PR #2's CI). Bounded by the terms' absolute sum, it holds
        # in any summation order and still sees one event's contribution missing.
        terms = np.asarray(direct.contributions, dtype=np.float64)
        assert abs(terms.sum() - direct.statistic) <= 1e-12 * float(np.abs(terms).sum())

    def test_c1_on_the_central_rule_decomposes_test_a_s_headline_mmd2(
        self, e2e: dict[str, Any]
    ) -> None:
        """§6.1's headline cell (T = 900, L = 5, linear) at c: C1's contributions sum to it."""
        prepared: PreparedPhase3 = e2e["prepared"]
        carrying = sr.CarryingReading("central", "keep", prepared.period.event_ids, 0.0, "", "")
        c1 = sr.per_event_reading(prepared, carrying, c_phi=0.5)
        events, baselines = prepared.contrasts[HEADLINE_T].at_depth(5)
        test_a = run_test_a_on_features(
            events,
            baselines,
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=20,
            exploratory_reason=REASON,
        )
        assert c1.reading == "central rule"
        assert sorted(c1.event_ids) == sorted(prepared.contrasts[HEADLINE_T].event_ids)
        assert np.isclose(c1.statistic, test_a.mmd_squared, rtol=1e-9, atol=1e-18)
        assert np.isclose(sum(c1.contributions), test_a.mmd_squared, rtol=1e-9, atol=1e-18)

    def test_a2_scans_test_a_s_central_windows_and_is_its_function_on_them(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        prepared: PreparedPhase3 = e2e["prepared"]
        windows = sr.scan_windows(world["archive"], prepared)
        # The windows are Test A's: each one's mean sub-path signature is its feature row (§5.1).
        contrast = prepared.contrasts[HEADLINE_T]
        events, baselines = contrast.at_depth(5)
        assert windows.event_ids == contrast.event_ids
        assert windows.baseline_event_ids == contrast.baseline_event_ids
        for window, row in [
            *zip(windows.events, events, strict=True),
            *zip(windows.baselines, baselines, strict=True),
        ]:
            rows = subpath_signatures(window)
            assert rows is not None
            assert np.allclose(rows.mean(axis=0), row, rtol=1e-9, atol=1e-12)
        # Built as the primary arm builds them, independently of the driver's helper.
        planned, _match = prepared.headline_matched[0]
        again = build_window(world["archive"], planned.t_start, planned.duration_seconds)
        assert np.array_equal(again.trial_sums, windows.events[0].trial_sums)
        direct = run_sub_window_scan(
            windows.events,
            windows.baselines,
            event_ids=windows.event_ids,
            baseline_event_ids=windows.baseline_event_ids,
            c_phi=0.5,
        )
        assert e2e["doc"]["sub_window_scan"] == {
            "result": json.loads(json.dumps(asdict(direct))),
            "event_ids": list(windows.event_ids),
        }
        assert direct.events, "the fixture scans no window: the comparison is vacuous"

    def test_a1_reads_phase_5_s_own_central_windows_and_is_its_function_on_them(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        # Phase 5's matches on blocks built apart from Phase 3's prepare, as Phase 5's tests do.
        own = p5.prepare_phase5(
            world["registry"],
            world["blocks"],
            index=world["index"],
            first_day=FIRST,
            last_day=LAST,
            config=CONFIG5,
        )
        assert [w.event_id for w, _ in own.matched] == e2e["doc"]["lagged_correlation"]["event_ids"]
        central = central_windows(
            None, e2e["prepared5"].matched, window_of=p5.window_source(world["archive"])
        )
        direct = run_lagged_correlation(
            central.events, central.baselines, null_draws=30, exploratory_reason=REASON
        )
        assert e2e["doc"]["lagged_correlation"] == {
            "result": json.loads(json.dumps(asdict(direct))),
            "event_ids": list(central.event_ids),
            "n_baselines": len(central.baselines),
        }
        assert direct.n_event_windows == 14 and direct.null_draws == 30


class TestTheRecord:
    def test_it_carries_phase_3_s_provenance_and_what_the_run_read(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        doc = e2e["doc"]
        assert doc["schema_version"] == sr.SCHEMA_VERSION
        assert doc["synthetic_stand_in"] is True and doc["phase1_verdict"] is None
        assert doc["span"] == {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()}
        assert doc["registry"] == {
            "path": str(world["registry_file"].resolve()),
            "sha256": hashlib.sha256(b"a planted registry").hexdigest(),
        }
        assert doc["config"] == json.loads(json.dumps(asdict(CONFIG)))
        assert doc["phase5_config"] == json.loads(json.dumps(asdict(CONFIG5)))
        provenance = doc["provenance"]
        assert provenance["streams"] == {"lagged_null": LAGGED_NULL_STREAM} == {"lagged_null": 7801}
        assert provenance["root_seed"] == CONFIG.root_seed
        assert provenance["exploratory_reason"] == REASON
        assert set(provenance["import_manifest"]) >= {"files", "clean"}
        phase3 = world["phase3"]
        assert doc["phase3_record"] == {
            "carrier": "period",
            "carrying_half": "flip",
            "period_event_ids": list(world["blocks"].event_ids),
            "statistic": 2.5e-6,
            "path": str(phase3.resolve()),
            "sha256": hashlib.sha256(phase3.read_bytes()).hexdigest(),
        }
        assert doc["windows"] == {"lagged_correlation": "both", "sub_window_scan": "central"}
        phase5 = world["phase5"]
        doc5 = json.loads(phase5.read_text(encoding="utf-8"))
        assert doc["phase5_record"] == {
            "carrier": "period",
            "event_ids": doc5["events"],
            "period_event_ids": doc5["period_events"],
            "path": str(phase5.resolve()),
            "sha256": hashlib.sha256(phase5.read_bytes()).hexdigest(),
        }
        assert doc["lagged_correlation_period"]["not_run"] is None
        assert doc["lagged_correlation_period"]["result"]["n_blocks"] == 14
        assert doc["not_run"] == sr.NOT_RUN
        assert set(sr.RUN) <= set(doc) and not set(sr.RUN) & set(doc["not_run"])

    def test_the_composer_reads_the_record_the_driver_writes(
        self, e2e: dict[str, Any], tmp_path: Path
    ) -> None:
        """The seam: the driver's record, with the fields a real run writes differently set as it
        writes them (the era decision as ``admit_era_verdict`` records it), passes the composer's
        audit and parses to the results the driver computed."""
        doc = json.loads(json.dumps(e2e["doc"]))
        doc.update(
            synthetic_stand_in=False,
            phase1_verdict={"sha256": "d" * 64, "git_commit": "c" * 40},
            phase1_cleaning={"primary": {"record_sha256": "e" * 64, "arm": "primary"}},
            span={"first_day": "2000-01-01", "last_day": "2015-12-31"},
            registry={"path": "/data/raw/pred_formal.html", "sha256": REGISTRY_SNAPSHOT_SHA256},
            era_check=recs.era_decision(tmp_path),
        )
        doc["provenance"]["exploratory_reason"] = None
        assert mso.supplementaries_record_failures(doc, config=CONFIG, phase5_config=CONFIG5) == []
        parsed = mso.read_supplementaries_record(doc, config=CONFIG, phase5_config=CONFIG5)
        run: sr.SupplementariesRun = e2e["run"]
        assert parsed.lagged_correlation == run.lagged.result
        assert run.lagged.period.result is not None
        assert parsed.lagged_correlation_period == run.lagged.period.result
        assert parsed.phase5_carrier == "period" and parsed.lagged_period_not_run is None
        assert parsed.sub_window_scan == run.scan
        assert parsed.per_event_distribution == run.per_event
        assert parsed.not_run == sr.NOT_RUN
        assert (parsed.carrier, parsed.carrying_half) == ("period", "flip")

    def test_a_second_run_refuses_before_anything_is_read(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        module = _job()

        def nothing(*a: Any, **kw: Any) -> Any:
            raise AssertionError("read after the record was found")

        monkeypatch.setattr(module, "admit_archive_run", nothing)
        before = e2e["path"].read_bytes()
        with pytest.raises(SystemExit) as refused:
            module.main(_argv(world, e2e["out"]))
        assert refused.value.code not in (0, None, 3)
        assert e2e["path"].read_bytes() == before


# ---------------------------------------------------------------------- guards before reading


def _record(
    world: dict[str, Any],
    change: Callable[[dict[str, Any]], Any],
    name: str,
    source: str = "phase3",
) -> Path:
    """The dry Phase-3 record (or, with ``source="phase5"``, the dry Phase-5 record) with one
    change, as a new file."""
    doc = json.loads(world[source].read_text(encoding="utf-8"))
    change(doc)
    path = Path(world["tmp"]) / "variants" / f"{source}-{name}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def _real(doc: dict[str, Any]) -> None:
    """A record as the real run at :data:`HOLD` writes it: released on it, from a clean tree."""
    doc.update(synthetic_stand_in=False, phase1_verdict=dict(HOLD))
    doc["provenance"]["import_manifest"]["clean"] = True


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The script, its configurations this suite's, its first archive read raising
    :class:`_ReachedError`, and a real run's commit and Phase-1 hold set at the call site, with
    the reading of its archive's cleaning (:data:`CLEANING`)."""
    module = _job()
    _configs(monkeypatch)

    def reached(*a: Any, **kw: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(module, "load_event_registry", reached)
    monkeypatch.setattr(module, "build_archive_index", reached)
    monkeypatch.setattr(module, "prepare_phase3", reached)
    monkeypatch.setattr(module, "start_state", lambda _driver: "c" * 40)
    monkeypatch.setattr(module, "read_released_cleaning", lambda *a, **kw: dict(CLEANING))
    _era_released(module, monkeypatch)

    def hold(verdict: Path | None, *, synthetic_stand_in: bool, git_head: str | None) -> Any:
        assert git_head == "c" * 40 and not synthetic_stand_in
        return dict(HOLD)

    module.hold = hold
    yield module


class TestThePhase3RecordIsThisRuns:
    """The record is read for C1's carrying rule only if it is the Phase-3 run this run rebuilds."""

    def test_the_unchanged_dry_record_reaches_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        with pytest.raises(_ReachedError):
            held.main(_argv(world, tmp_path / "out"))

    def test_the_real_record_released_on_this_run_s_verdict_reaches_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(held, "admit_archive_run", held.hold)
        real = _record(world, _real, "real")
        real5 = _record(world, _real, "real", source="phase5")
        argv = _argv(
            world, tmp_path / "out", "--real", "--phase1-verdict", "v", phase3=real, phase5=real5
        )
        with pytest.raises(_ReachedError):
            held.main(argv)

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(synthetic_stand_in=False), id="a-real-run-s"),
            pytest.param(lambda d: d.update(phase1_verdict=dict(HOLD)), id="released-on-a-verdict"),
            pytest.param(lambda d: d["span"].update(first_day="2010-01-05"), id="another-span"),
            pytest.param(lambda d: d["registry"].update(sha256="1" * 64), id="another-registry"),
            pytest.param(lambda d: d["config"].update(c_phi=1.0), id="another-config"),
            pytest.param(lambda d: d["config"].update(B=21), id="another-config-int"),
            pytest.param(
                lambda d: d["provenance"].update(exploratory_reason="another"),
                id="another-exploratory-reason",
            ),
            pytest.param(lambda d: d.pop("provenance"), id="no-provenance"),
            pytest.param(
                lambda d: d["test_a_decision"].update(carrier="both"), id="no-such-carrier"
            ),
            pytest.param(
                lambda d: d["period_rule"].update(carrying_half="both"), id="no-such-half"
            ),
            pytest.param(
                lambda d: d["test_a_decision"].update(statistic="x"), id="a-statistic-not-a-number"
            ),
            pytest.param(
                lambda d: d["test_a_decision"].update(statistic=True), id="a-statistic-a-bool"
            ),
            pytest.param(lambda d: d.pop("period_rule"), id="no-period-rule"),
        ],
    )
    def test_a_dry_run_refuses_a_record_that_is_not_its_own_before_reading(
        self,
        change: Callable[[dict[str, Any]], Any],
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        request: pytest.FixtureRequest,
    ) -> None:
        variant = _record(world, change, request.node.callspec.id)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase3=variant))
        assert refused.value.code not in (0, None, 3)

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(synthetic_stand_in=True), id="a-dry-run-s"),
            pytest.param(
                lambda d: d["phase1_verdict"].update(sha256="e" * 64),
                id="released-on-another-verdict",
            ),
            pytest.param(
                lambda d: d["phase1_verdict"].update(git_commit="f" * 40), id="at-another-commit"
            ),
            pytest.param(
                lambda d: d["provenance"]["import_manifest"].update(clean=False),
                id="from-an-unclean-tree",
            ),
        ],
    )
    def test_a_real_run_refuses_a_record_that_is_not_its_own_before_reading(
        self,
        change: Callable[[dict[str, Any]], Any],
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        request: pytest.FixtureRequest,
    ) -> None:
        """Each change is made to the real record the mirror above reaches the archive with."""
        monkeypatch.setattr(held, "admit_archive_run", held.hold)

        def real_then(doc: dict[str, Any]) -> None:
            _real(doc)
            change(doc)

        variant = _record(world, real_then, "real-" + request.node.callspec.id)
        real5 = _record(world, _real, "real", source="phase5")
        argv = _argv(
            world, tmp_path / "out", "--real", "--phase1-verdict", "v", phase3=variant, phase5=real5
        )
        with pytest.raises(SystemExit) as refused:
            held.main(argv)
        assert refused.value.code not in (0, None, 3)

    def test_a_record_that_is_not_json_is_refused(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        bad = tmp_path / "phase3_record.json"
        bad.write_text("not a record", encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase3=bad))
        assert refused.value.code not in (0, None, 3)


class TestThePhase5RecordIsThisRuns:
    """The Phase-5 record is read for A1's carrier only if it is the Phase-5 run this run rebuilds,
    checked as the Phase-3 record is, before the archive is read."""

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(synthetic_stand_in=False), id="a-real-run-s"),
            pytest.param(lambda d: d.update(phase1_verdict=dict(HOLD)), id="released-on-a-verdict"),
            pytest.param(lambda d: d["span"].update(first_day="2010-01-05"), id="another-span"),
            pytest.param(lambda d: d["registry"].update(sha256="1" * 64), id="another-registry"),
            pytest.param(
                lambda d: d["provenance"]["config"].update(null_draws=31), id="another-draw-count"
            ),
            pytest.param(
                lambda d: d["provenance"]["config"].update(period_floor=1e-3), id="another-floor"
            ),
            pytest.param(
                lambda d: d["provenance"]["config"].update(exploratory_reason="another"),
                id="another-exploratory-reason",
            ),
            pytest.param(lambda d: d["provenance"].pop("config"), id="no-config"),
            pytest.param(lambda d: d.pop("provenance"), id="no-provenance"),
            pytest.param(
                lambda d: d["primary"]["reading"].update(carrier="both"), id="no-such-carrier"
            ),
            pytest.param(lambda d: d["primary"].update(reading=[]), id="a-reading-not-an-object"),
            pytest.param(lambda d: d["events"].__setitem__(0, "x"), id="an-event-not-an-id"),
            pytest.param(lambda d: d.pop("period_events"), id="no-period-events"),
        ],
    )
    def test_a_dry_run_refuses_a_record_that_is_not_its_own_before_reading(
        self,
        change: Callable[[dict[str, Any]], Any],
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        request: pytest.FixtureRequest,
    ) -> None:
        """Mirror: the unchanged dry record reaches the archive
        (``TestThePhase3RecordIsThisRuns``, whose arguments name it)."""
        variant = _record(world, change, request.node.callspec.id, source="phase5")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase5=variant))
        assert refused.value.code not in (0, None, 3)

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(lambda d: d.update(synthetic_stand_in=True), id="a-dry-run-s"),
            pytest.param(
                lambda d: d["phase1_verdict"].update(sha256="e" * 64),
                id="released-on-another-verdict",
            ),
            pytest.param(
                lambda d: d["phase1_verdict"].update(git_commit="f" * 40), id="at-another-commit"
            ),
            pytest.param(
                lambda d: d["provenance"]["import_manifest"].update(clean=False),
                id="from-an-unclean-tree",
            ),
        ],
    )
    def test_a_real_run_refuses_a_record_that_is_not_its_own_before_reading(
        self,
        change: Callable[[dict[str, Any]], Any],
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        request: pytest.FixtureRequest,
    ) -> None:
        """Each change is made to the real record the real run's mirror reaches the archive with."""
        monkeypatch.setattr(held, "admit_archive_run", held.hold)

        def real_then(doc: dict[str, Any]) -> None:
            _real(doc)
            change(doc)

        real = _record(world, _real, "real")
        variant = _record(world, real_then, "real-" + request.node.callspec.id, source="phase5")
        argv = _argv(
            world, tmp_path / "out", "--real", "--phase1-verdict", "v", phase3=real, phase5=variant
        )
        with pytest.raises(SystemExit) as refused:
            held.main(argv)
        assert refused.value.code not in (0, None, 3)

    def test_a_record_that_is_not_json_is_refused(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        bad = tmp_path / "phase5_record.json"
        bad.write_text("not a record", encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase5=bad))
        assert refused.value.code not in (0, None, 3)

    def test_fewer_than_one_worker_is_refused_before_reading(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a record was read")

        monkeypatch.setattr(sr, "read_carrying_reading", unread)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", workers=0))
        assert refused.value.code not in (0, None, 3)


def _first_of(key: str, spell: Callable[[Any], Any]) -> Callable[[dict[str, Any]], Any]:
    """Re-spell the first event id of the list at ``key`` (dotted) as ``spell`` writes it."""

    def change(doc: dict[str, Any]) -> None:
        *path, last = key.split(".")
        events = doc
        for part in path:
            events = events[part]
        events[last][0] = spell(events[last][0])

    return change


#: One change each to a record the run reads, every one an event id spelled as ``int()`` reads it
#: back, the very id: text, a float or ``True``. Each is a count to the composer
#: (:func:`gcpsig.supervised.main_set_outcome._count`), and to this run since 2026-12-06 (agent
#: 11's finding: ``_carrying`` and ``_phase5_carrier`` read them by ``int()``).
_EVENT_ID_ONE_CHANGE: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    "a_phase3_period_event_as_text": ("phase3", _first_of("period_rule.event_ids", repr)),
    "a_phase3_period_event_as_a_float": ("phase3", _first_of("period_rule.event_ids", float)),
    "a_phase3_period_event_as_a_bool": ("phase3", _first_of("period_rule.event_ids", bool)),
    "a_phase5_event_as_text": ("phase5", _first_of("events", repr)),
    "a_phase5_event_as_a_float": ("phase5", _first_of("events", float)),
    "a_phase5_period_event_as_text": ("phase5", _first_of("period_events", repr)),
    "a_phase5_period_event_as_a_bool": ("phase5", _first_of("period_events", bool)),
}


def _dry_identity(world: dict[str, Any]) -> dict[str, Any]:
    """What a dry run on this suite's archive admits a record on (the driver's own reading)."""
    return {
        "synthetic_stand_in": True,
        "phase1_verdict": None,
        "span": {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()},
        "registry_sha256": hashlib.sha256(world["registry_file"].read_bytes()).hexdigest(),
    }


def _record_failures(world: dict[str, Any], source: str, doc: dict[str, Any]) -> list[str]:
    if source == "phase3":
        return sr.phase3_record_failures(doc, **_dry_identity(world), config=CONFIG)
    return sr.phase5_record_failures(doc, **_dry_identity(world), config=CONFIG5)


class TestEventIdsAreCounts:
    """An event id the run reads from either record is a count, as the composer reads it.

    Oracle: the composer's reading of the same ids (``_count``), and the records the drivers wrote,
    which carry ints. Each change is one only the parse can see: the text, the float and ``True``
    read back by ``int()`` as an id, which no audit before the archive compares with anything."""

    @pytest.mark.parametrize("source", ["phase3", "phase5"])
    def test_the_unchanged_dry_records_have_no_failure(
        self, world: dict[str, Any], source: str
    ) -> None:
        doc = json.loads(world[source].read_text(encoding="utf-8"))
        assert _record_failures(world, source, doc) == []

    @pytest.mark.parametrize("name", sorted(_EVENT_ID_ONE_CHANGE))
    def test_one_change_is_one_failure_and_its_reader_refuses_it(
        self, world: dict[str, Any], name: str
    ) -> None:
        source, change = _EVENT_ID_ONE_CHANGE[name]
        doc = json.loads(world[source].read_text(encoding="utf-8"))
        change(doc)
        failures = _record_failures(world, source, doc)
        assert len(failures) == 1, failures
        path = _record(world, change, "ids-" + name, source)
        if source == "phase3":
            with pytest.raises(sr.Phase3RecordRefused):
                sr.read_carrying_reading(path, **_dry_identity(world), config=CONFIG)
        else:
            with pytest.raises(sr.Phase5RecordRefused):
                sr.read_phase5_carrier(path, **_dry_identity(world), config=CONFIG5)

    @pytest.mark.parametrize(
        "name", ["a_phase3_period_event_as_text", "a_phase5_period_event_as_a_bool"]
    )
    def test_the_driver_refuses_it_before_reading_writing_nothing(
        self, held: Any, world: dict[str, Any], tmp_path: Path, name: str
    ) -> None:
        """Through ``scripts/study1_supplementaries_run.py``: refused before the first archive read
        (whose stub would raise), not as the hold, and no record written. Mirror: the unchanged
        dry records reach the archive (``TestThePhase3RecordIsThisRuns``)."""
        source, change = _EVENT_ID_ONE_CHANGE[name]
        variant = _record(world, change, "driver-" + name, source)
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            if source == "phase3":
                held.main(_argv(world, out, phase3=variant))
            else:
                held.main(_argv(world, out, phase5=variant))
        assert refused.value.code not in (0, None, 3)
        assert not out.exists()


class TestTheHoldAndTheTree:
    """§11's hold (amendment 2026-11-29, eighth entry) and the run's own commit, at the entry."""

    def test_a_real_run_without_a_releasing_verdict_exits_3_before_any_read(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("the Phase-3 record was read before the hold")

        monkeypatch.setattr(sr, "read_carrying_reading", unread)
        monkeypatch.setattr(sr, "read_phase5_carrier", unread)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", "--real"))
        assert refused.value.code == held.ORDER_REFUSED == 3

    def test_a_real_run_names_its_commit_to_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        seen: list[Any] = []

        def hold(verdict: Path | None, *, synthetic_stand_in: bool, git_head: str | None) -> Any:
            seen.append((verdict, synthetic_stand_in, git_head))
            return dict(HOLD)

        monkeypatch.setattr(held, "admit_archive_run", hold)
        real = _record(world, _real, "real-named")
        real5 = _record(world, _real, "real", source="phase5")
        argv = _argv(
            world, tmp_path / "out", "--real", "--phase1-verdict", "v1", phase3=real, phase5=real5
        )
        with pytest.raises(_ReachedError):
            held.main(argv)
        assert seen == [(Path("v1"), False, "c" * 40)]

    def test_a_dry_run_given_a_verdict_is_refused_but_not_as_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        argv = _argv(world, tmp_path / "out", "--synthetic-stand-in", "--phase1-verdict", "v")
        with pytest.raises(SystemExit) as refused:
            held.main(argv)
        assert refused.value.code not in (0, None, 3)

    def test_a_real_run_from_a_dirty_tree_is_refused_before_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("src/ is dirty")

        def unheld(*a: Any, **kw: Any) -> Any:
            raise AssertionError("the hold was asked")

        monkeypatch.setattr(held, "start_state", dirty)
        monkeypatch.setattr(held, "admit_archive_run", unheld)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", "--real", "--phase1-verdict", "v"))
        assert refused.value.code not in (0, None, 3)

    def test_registered_values_that_cannot_be_read_are_refused_before_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unheld(*a: Any, **kw: Any) -> Any:
            raise AssertionError("the hold was asked")

        monkeypatch.setattr(held, "admit_archive_run", unheld)
        argv = _argv(world, tmp_path / "out")
        argv[argv.index("--registered") + 1] = str(tmp_path / "absent.yaml")
        with pytest.raises(SystemExit) as refused:
            held.main(argv)
        assert refused.value.code not in (0, None, 3)


class TestTheArchiveIsTheCleaningTheVerdictNames:
    """A released real run reads the cleaning its Phase-1 verdict reproduced on (2026-12-06).

    Through the script's ``main``, the hold and the reading real
    (:func:`gcpsig.acquisition.phase1_run.require_reproduced` on a verdict written at the run's
    commit, :func:`~gcpsig.acquisition.phase1_run.read_released_cleaning` on the archive), the
    archive Phase 1's primary cleaning at that commit as Phase 1 leaves it
    (:func:`tests.acquisition.phase1_days.write_primary_cleaning`), and the verdict naming its
    record by sha256, the field ``reproduce`` names it by. The records the run reads are the real
    ones released on that hold. Each case breaks one thing, and the run stops before the
    archive's first read with the driver's refusal (a message, status 1), not the hold's 3,
    writing nothing; its mirror reaches the read. Oracle: the record's sha256 hashed here.
    """

    COMMIT = "c" * 40

    def _setup(
        self,
        world: dict[str, Any],
        tmp_path: Path,
        *,
        archive_commit: str | None = None,
        named: str = "its own",
    ) -> tuple[Path, Path, list[str]]:
        """The archive, the verdict, and the real run's arguments on both, its records released
        on that verdict. The verdict names the archive's record (``named`` "its own"), another
        record ("another"), or none (a verdict written before 2026-12-06), so a break changes the
        name alone and the run is released as its mirror is."""
        from gcpsig.supervised.phase3.driver import admit_archive_run
        from tests.acquisition.phase1_days import write_phase1_verdict, write_primary_cleaning

        archive = tmp_path / "processed"
        own = write_primary_cleaning(archive, archive_commit or self.COMMIT)
        other = hashlib.sha256(b"another cleaning's record").hexdigest()
        names = {"its own": {"clean_record_sha256": own}, "another": {"clean_record_sha256": other}}
        verdict = write_phase1_verdict(
            tmp_path / "p1" / "phase1_reproduction.json", self.COMMIT, **names.get(named, {})
        )
        hold = admit_archive_run(verdict, synthetic_stand_in=False, git_head=self.COMMIT)
        assert hold is not None

        def released(doc: dict[str, Any]) -> None:
            _real(doc)
            doc["phase1_verdict"] = hold

        argv = _argv(
            world,
            tmp_path / "out",
            "--real",
            "--phase1-verdict",
            str(verdict),
            phase3=_record(world, released, f"released-{tmp_path.name}"),
            phase5=_record(world, released, f"released-{tmp_path.name}", source="phase5"),
        )
        argv[argv.index("--processed") + 1] = str(archive)
        return archive, verdict, argv

    @pytest.fixture
    def real(self, world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Any:
        module = _job()
        _configs(monkeypatch)

        def reached(*a: Any, **kw: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(module, "load_event_registry", reached)
        monkeypatch.setattr(module, "build_archive_index", reached)
        monkeypatch.setattr(module, "prepare_phase3", reached)
        monkeypatch.setattr(module, "start_state", lambda _driver: self.COMMIT)
        _era_released(module, monkeypatch)
        return module

    def test_the_cleaning_the_verdict_names_reaches_the_archive(
        self, real: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        _, _, argv = self._setup(world, tmp_path)
        with pytest.raises(_ReachedError):
            real.main(argv)

    @pytest.mark.parametrize(
        "broken",
        [
            "another_cleaning",
            "names_none",
            "no_record",
            "another_commit",
            "parquet_rewritten",
            "record_rewritten",
        ],
    )
    def test_an_archive_the_verdict_does_not_name_is_refused_before_it_is_read(
        self, real: Any, world: dict[str, Any], tmp_path: Path, broken: str
    ) -> None:
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD

        archive, _, argv = self._setup(
            world,
            tmp_path,
            archive_commit="b" * 40 if broken == "another_commit" else None,
            named={"another_cleaning": "another", "names_none": "none"}.get(broken, "its own"),
        )
        # another_cleaning and names_none change the verdict's name alone (``named``).
        if broken == "no_record":
            (archive / CLEAN_RECORD).unlink()
        elif broken == "parquet_rewritten":
            (archive / "2000.parquet").write_bytes(b"a year cleaned again")
        elif broken == "record_rewritten":
            (archive / CLEAN_RECORD).write_text((archive / CLEAN_RECORD).read_text() + "\n")
        with pytest.raises(SystemExit) as refused:
            real.main(argv)
        assert isinstance(refused.value.code, str)
        assert not (tmp_path / "out").exists()

    def test_a_dry_run_reads_no_record(
        self, real: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        """The suite's pseudo-archive has no clean record: a dry run reaches it."""
        with pytest.raises(_ReachedError):
            real.main(_argv(world, tmp_path / "out"))


# ----------------------------------------------------------------------- guards after reading


@pytest.fixture
def prepared_once(
    e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> Any:
    """The script with the end-to-end run's prepare and supplementaries standing in for its own,
    a real run at :data:`HOLD`'s commit, and the real record released on it."""
    module = _job()
    _configs(monkeypatch)
    monkeypatch.setattr(module, "load_event_registry", lambda _: world["registry"])
    monkeypatch.setattr(module, "prepare_phase3", lambda *a, **kw: e2e["prepared"])
    monkeypatch.setattr(module, "start_state", lambda _driver: "c" * 40)
    monkeypatch.setattr(module, "admit_archive_run", lambda *a, **kw: dict(HOLD))
    monkeypatch.setattr(module, "read_released_cleaning", lambda *a, **kw: dict(CLEANING))
    _era_released(module, monkeypatch)
    module.real_record = _record(world, _real, "real-after")
    module.real_record5 = _record(world, _real, "real-after", source="phase5")
    return module


def _no_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    """A2's scan, which runs before A1 and is not what a test of A1's guards reads, left out."""
    monkeypatch.setattr(sr, "sub_window_scan", lambda *a, **kw: (None, ()))


class TestAfterTheArchiveIsRead:
    def _argv(
        self, world: dict[str, Any], out: Path, phase3: Path, phase5: Path | None = None
    ) -> list[str]:
        return _argv(
            world,
            out,
            "--real",
            "--phase1-verdict",
            "v",
            phase3=phase3,
            phase5=phase5 or _record(world, _real, "real-after", source="phase5"),
        )

    def test_a_real_run_whose_code_did_not_move_writes_its_record(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sr, "run_supplementaries", lambda *a, **kw: e2e["run"])
        moved: list[str] = []
        monkeypatch.setattr(prepared_once, "unmoved", lambda commit, _d: moved.append(commit))
        out = tmp_path / "out"
        assert prepared_once.main(self._argv(world, out, prepared_once.real_record)) == 0
        doc = json.loads((out / sr.RECORD_FILE).read_text(encoding="utf-8"))
        assert moved == ["c" * 40]
        assert doc["synthetic_stand_in"] is False and doc["phase1_verdict"] == HOLD
        # The cleaning read, as the reading returned it, by arm (2026-12-06).
        assert doc["phase1_cleaning"] == {"primary": CLEANING}
        # The era decision its era hold released it on (amendment 2026-12-06, fourth entry).
        assert doc["era_check"] == ERA_RELEASED.record

    def test_code_that_moved_while_running_writes_no_record(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sr, "run_supplementaries", lambda *a, **kw: e2e["run"])

        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(prepared_once, "unmoved", moved)
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(self._argv(world, out, prepared_once.real_record))
        assert refused.value.code not in (0, None, 3)
        assert not (out / sr.RECORD_FILE).exists()

    def test_period_events_rebuilt_otherwise_than_the_record_s_write_no_record(
        self, prepared_once: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        """Mirror: the end-to-end run, whose record names the rebuilt blocks' events."""

        def other(d: dict[str, Any]) -> None:
            _real(d)
            d["period_rule"]["event_ids"].reverse()

        variant = _record(world, other, "reversed")
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(self._argv(world, out, variant))
        assert refused.value.code not in (0, None, 3)
        assert not (out / sr.RECORD_FILE).exists()

    def test_phase5_period_events_otherwise_than_the_blocks_write_no_record(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Refused before Phase 5's matches are drawn. Mirror: the end-to-end run, whose Phase-5
        record names the rebuilt blocks' events."""

        def other(d: dict[str, Any]) -> None:
            _real(d)
            d["period_events"].reverse()

        def undrawn(*a: Any, **kw: Any) -> Any:
            raise AssertionError("Phase 5's matches were drawn")

        monkeypatch.setattr(sr, "prepare_phase5", undrawn)
        _no_scan(monkeypatch)
        variant = _record(world, other, "period-reversed", source="phase5")
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(self._argv(world, out, prepared_once.real_record, variant))
        assert refused.value.code not in (0, None, 3)
        assert not (out / sr.RECORD_FILE).exists()

    def test_phase5_events_otherwise_than_its_matches_write_no_record(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Refused once Phase 5's matches are drawn, before a window is read. Mirror: the
        end-to-end run, whose Phase-5 record names the matches' events."""

        def other(d: dict[str, Any]) -> None:
            _real(d)
            d["events"].reverse()

        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a window was read")

        monkeypatch.setattr(sr, "_lagged_central", unread)
        _no_scan(monkeypatch)
        variant = _record(world, other, "events-reversed", source="phase5")
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(self._argv(world, out, prepared_once.real_record, variant))
        assert refused.value.code not in (0, None, 3)
        assert not (out / sr.RECORD_FILE).exists()


# ------------------------------------------------------------------- A1's period half, gated


@pytest.fixture
def dry_once(e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    """The script, a dry run, with the end-to-end run's Phase-3 prepare and A2 scan standing in for
    its own: neither is what these tests read, and the two are the run's slow steps."""
    module = _job()
    _configs(monkeypatch)
    monkeypatch.setattr(module, "load_event_registry", lambda _: world["registry"])
    monkeypatch.setattr(module, "prepare_phase3", lambda *a, **kw: e2e["prepared"])
    monkeypatch.setattr(
        sr, "sub_window_scan", lambda *a, **kw: (e2e["run"].scan, e2e["run"].scan_event_ids)
    )
    return module


class TestThePeriodHalfRunsOnlyWherePhase5sPeriodReadingCarried:
    """Through the script: the period half reads no tile unless the Phase-5 record's carrier is
    the period reading, and records why. Mirror: the end-to-end run, on the dry record whose
    period reading carried, whose period half ran."""

    @pytest.mark.parametrize(
        ("carrier", "why"),
        [
            pytest.param("central", sr.NOT_RUN_A1_PERIOD_CENTRAL_CARRIED, id="central-carried"),
            pytest.param(None, sr.NOT_RUN_A1_PERIOD_NO_CARRIER, id="no-carrier"),
        ],
    )
    def test_another_carrier_records_it_not_run_and_reads_no_tile(
        self,
        carrier: str | None,
        why: str,
        dry_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a period tile was read")

        monkeypatch.setattr(sr, "lagged_period_triples", unread)
        variant = _record(
            world,
            lambda d: d["primary"]["reading"].update(carrier=carrier),
            f"carrier-{carrier}",
            source="phase5",
        )
        out = tmp_path / "out"
        assert dry_once.main(_argv(world, out, phase5=variant)) == 0
        doc = json.loads((out / sr.RECORD_FILE).read_text(encoding="utf-8"))
        assert doc["lagged_correlation_period"] == {"result": None, "not_run": why}
        assert doc["phase5_record"]["carrier"] == carrier
        assert doc["phase5_record"]["sha256"] == hashlib.sha256(variant.read_bytes()).hexdigest()
        assert "lagged_correlation" in doc, "the central half is unchanged"

    def test_no_phase5_record_records_it_not_run_and_reads_no_tile(
        self, dry_once: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a period tile was read")

        monkeypatch.setattr(sr, "lagged_period_triples", unread)
        out = tmp_path / "out"
        assert dry_once.main(_argv(world, out, given5=False)) == 0
        doc = json.loads((out / sr.RECORD_FILE).read_text(encoding="utf-8"))
        assert doc["lagged_correlation_period"] == {
            "result": None,
            "not_run": sr.NOT_RUN_A1_PERIOD_NO_PHASE5,
        }
        assert doc["phase5_record"] is None
        assert "lagged_correlation" in doc, "the central half is unchanged"


class _SpyPool(ProcessPoolExecutor):
    """The pool, recording how it was made."""

    made: ClassVar[list[dict[str, Any]]] = []

    def __init__(self, *a: Any, **kw: Any) -> None:
        _SpyPool.made.append({"max_workers": a[0] if a else None, **kw})
        super().__init__(*a, **kw)


def _reached_pool(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("the period half opened a pool of its own")


class TestTheWorkers:
    def test_one_worker_and_two_write_byte_identical_records(
        self, dry_once: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: the record's bytes, the import manifest fixed (it lists the modules this test
        process happens to have imported, not what the run computed). Two workers spawn one pool,
        once, with no task limit (a recycling pool hangs on Python 3.11): the many-core pool, in
        place of the period half's own (``tests/supervised/test_supplementaries_many_core.py``)."""
        monkeypatch.setattr(
            verdict_module, "import_manifest", lambda: {"files": {}, "clean": False}
        )
        monkeypatch.setattr(many_core, "ProcessPoolExecutor", _SpyPool)
        monkeypatch.setattr(sr, "ProcessPoolExecutor", _reached_pool)
        monkeypatch.setenv("OMP_NUM_THREADS", "1")
        monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
        _SpyPool.made.clear()
        written = []
        for workers in (1, 2):
            out = tmp_path / f"w{workers}"
            assert dry_once.main(_argv(world, out, workers=workers)) == 0
            written.append((out / sr.RECORD_FILE).read_bytes())
        assert len(_SpyPool.made) == 1 and _SpyPool.made[0]["max_workers"] == 2
        assert "max_tasks_per_child" not in _SpyPool.made[0]
        assert json.loads(written[0])["lagged_correlation_period"]["result"] is not None
        assert written[0] == written[1]


class TestThePeriodHalfRead:
    def _tiles(self, blocks: Any) -> list[list[list[datetime]]]:
        """§5.3's schedules written out: each block's kept tile starts, then the same moved by
        each of its five shadow weeks, seven days a week."""
        out = []
        for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
            kept = [t for t, k in zip(starts, keep, strict=True) if k]
            out.append([kept, *([t + timedelta(days=7 * k) for t in kept] for k in weeks)])
        return out

    def _by_hand(self, archive: Path, blocks: Any) -> tuple[Any, Any, list[int]]:
        """Each tile's triple :func:`lag_augmented_triple` at Phase 5's draws on the window Phase 5
        reads there, at the tiles written out, and the means ``Σ_b √n_b m_b / Σ_b √n_b``."""
        source = p5.window_source(archive)
        triples = [
            np.stack(
                [
                    np.stack([lag_augmented_triple(source(t, 900), null_draws=30) for t in tiles])
                    for tiles in schedules
                ]
            )
            for schedules in self._tiles(blocks)
        ]
        n = [t.shape[1] for t in triples]
        root = np.sqrt(np.asarray(n, dtype=np.float64))
        event = sum(r * t[0].mean(axis=0) for r, t in zip(root, triples, strict=True)) / root.sum()
        shadow = (
            sum(r * t[1:].mean(axis=(0, 1)) for r, t in zip(root, triples, strict=True))
            / root.sum()
        )
        return event, shadow, n

    def _agree(self, got: dict[str, Any], event: Any, shadow: Any) -> None:
        for k, summary in enumerate(got["summaries"]):
            assert summary["event_mean"] == pytest.approx(float(event[k]), rel=1e-12)
            assert summary["shadow_mean"] == pytest.approx(float(shadow[k]), rel=1e-12)
            assert summary["difference"] == pytest.approx(float(event[k] - shadow[k]), rel=1e-9)

    def test_the_end_to_end_run_s_is_the_lag_augmented_triple_on_each_tile(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        """Oracle: the blocks built apart from Phase 3's prepare, read by hand (:meth:`_by_hand`).
        Every block here holds one tile, so the weights are equal; the next test's are not."""
        blocks = world["blocks"]
        assert tuple(blocks.event_ids) == e2e["prepared"].period.event_ids
        event, shadow, n = self._by_hand(world["archive"], blocks)
        got = e2e["doc"]["lagged_correlation_period"]["result"]
        assert got["event_ids"] == list(blocks.event_ids)
        assert got["n_tiles"] == n and got["n_blocks"] == len(n) == 14
        assert got["null_draws"] == 30
        self._agree(got, event, shadow)

    def test_blocks_of_unequal_tile_counts_weigh_each_tile_by_its_block_s_count(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        """Oracle: :meth:`_by_hand`, on the archive's blocks lengthened to one, two and three tiles
        (a middle tile dropped from each three), read over two workers."""
        base = world["blocks"]
        starts, kept = [], []
        for b, (first,) in enumerate(base.tile_starts):
            length = 1 + b % 3
            starts.append(tuple(first + timedelta(seconds=900 * i) for i in range(length)))
            kept.append(np.asarray([True, False, True] if length == 3 else [True] * length))
        blocks = replace(base, tile_starts=tuple(starts), kept=tuple(kept))
        reading = sr.lagged_period(
            world["archive"], blocks, phase5=e2e["run"].phase5, config=CONFIG5, workers=2
        )
        assert reading.result is not None, reading.not_run
        event, shadow, n = self._by_hand(world["archive"], blocks)
        assert set(n) == {1, 2} and list(reading.result.n_tiles) == n
        self._agree(json.loads(json.dumps(asdict(reading.result))), event, shadow)

    def test_its_tiles_are_the_seconds_phase_5s_period_triples_reads(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Oracle: Phase 5's own ``period_triples`` on the same blocks, its window source spied."""
        blocks = e2e["prepared"].period
        source = p5.window_source(world["archive"])
        read5: list[tuple[datetime, int]] = []
        read_a1: list[tuple[datetime, int]] = []

        def spying(into: list[tuple[datetime, int]]) -> Callable[[datetime, int], Window]:
            def window_of(start: datetime, seconds: int) -> Window:
                into.append((start, seconds))
                return source(start, seconds)

            return window_of

        period_triples(
            None, blocks, null_draws=None, exploratory_reason=REASON, window_of=spying(read5)
        )
        monkeypatch.setattr(sr, "window_source", lambda _dir: spying(read_a1))
        sr.lagged_period_triples(world["archive"], blocks, null_draws=None, workers=1)
        assert read_a1 == read5 and read5
        expected = [
            (t, 900) for block in self._tiles(world["blocks"]) for tiles in block for t in tiles
        ]
        assert read5 == expected


class TestA1sRefusal:
    def _lagged(
        self, e2e: dict[str, Any], world: dict[str, Any], config: p5.Phase5Config = CONFIG5
    ) -> sr.LaggedReading:
        return sr.lagged_correlation(
            world["archive"],
            world["registry"],
            e2e["prepared"],
            index=world["index"],
            first_day=FIRST,
            last_day=LAST,
            config=config,
            phase5=e2e["run"].phase5,
        )

    def test_a_window_the_construction_refuses_is_recorded_not_run_with_the_refusal(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Mirror: the end-to-end run, whose A1 ran (``not_run`` is ``None`` there)."""
        assert e2e["run"].lagged.not_run is None

        def refused(*a: Any, **kw: Any) -> Any:
            raise ValueError("egg 3 has no valid second on a lag-shifted span")

        monkeypatch.setattr(sr, "run_lagged_correlation", refused)
        reading = self._lagged(e2e, world)
        assert reading.result is None and "egg 3 has no valid second" in str(reading.not_run)
        assert reading.event_ids == tuple(e2e["doc"]["lagged_correlation"]["event_ids"])
        body = sr.supplementaries_body(
            replace(e2e["run"], lagged=reading), config=CONFIG, phase5_config=CONFIG5
        )
        assert "lagged_correlation" not in body
        assert body["not_run"]["lagged_correlation"] == reading.not_run

    def test_a_protocol_violation_is_raised_not_recorded(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def violation(*a: Any, **kw: Any) -> Any:
            raise ProtocolViolationError("below §6.7's draws without a reason")

        monkeypatch.setattr(sr, "run_lagged_correlation", violation)
        with pytest.raises(ProtocolViolationError):
            self._lagged(e2e, world)

    def test_a_period_tile_the_construction_refuses_is_recorded_not_run_with_the_refusal(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Mirror: the end-to-end run, whose period half ran."""
        assert e2e["run"].lagged.period.not_run is None
        monkeypatch.setattr(sr, "run_lagged_correlation", lambda *a, **kw: e2e["run"].lagged.result)

        def refused(*a: Any, **kw: Any) -> Any:
            raise ValueError("egg 2 has no valid second on a lag-shifted span")

        monkeypatch.setattr(sr, "lagged_triple", refused)
        reading = self._lagged(e2e, world)
        assert reading.result == e2e["run"].lagged.result
        assert reading.period.result is None
        assert "egg 2 has no valid second" in str(reading.period.not_run)
        body = sr.supplementaries_body(
            replace(e2e["run"], lagged=reading), config=CONFIG, phase5_config=CONFIG5
        )
        assert body["lagged_correlation_period"] == {
            "result": None,
            "not_run": reading.period.not_run,
        }

    def test_too_few_draws_for_the_period_half_is_a_protocol_violation_raised(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Phase 5's 30 draws a tile with no exploratory reason: the period half's own check
        raises before any tile, the central half standing in, so no other check reaches it."""
        monkeypatch.setattr(sr, "run_lagged_correlation", lambda *a, **kw: e2e["run"].lagged.result)
        monkeypatch.setattr(sr, "prepare_phase5", lambda *a, **kw: e2e["prepared5"])
        with pytest.raises(ProtocolViolationError):
            self._lagged(e2e, world, replace(CONFIG5, exploratory_reason=None))


def _flat_after(seconds: int, *columns: int) -> Callable[[Window], Window]:
    """Each column reports only its first ``seconds`` seconds of the window."""

    def change(window: Window) -> Window:
        sums = np.array(window.trial_sums, dtype=np.float32, copy=True)
        for column in columns:
            sums[seconds:, column] = np.nan
        return replace(window, trial_sums=sums, valid_mask=~np.isnan(sums), out_of_bound=None)

    return change


class TestA1LeavesOutWhatHasNoCorrelation:
    """§7.8-A1 through its driver (amendment 2026-12-06, eighth entry): an egg with zero variance
    over a lag-shifted span is left out of the window's lag-augmented matrix and counted; a window
    or tile left with fewer than two eggs is left out of its half and counted. Each alters one
    window of the archive by hand, through the window source the driver builds."""

    def _lagged(
        self,
        e2e: dict[str, Any],
        world: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
        start: datetime,
        change: Callable[[Window], Window],
    ) -> sr.LaggedReading:
        real = p5.window_source

        def source(processed: Any) -> Callable[[datetime, int], Window]:
            inner = real(processed)

            def window(t: datetime, seconds: int) -> Window:
                built = inner(t, seconds)
                return change(built) if t == start else built

            return window

        monkeypatch.setattr(sr, "window_source", source)
        monkeypatch.setattr(sr, "prepare_phase5", lambda *a, **kw: e2e["prepared5"])
        return sr.lagged_correlation(
            world["archive"],
            world["registry"],
            e2e["prepared"],
            index=world["index"],
            first_day=FIRST,
            last_day=LAST,
            config=CONFIG5,
            phase5=e2e["run"].phase5,
        )

    def test_an_egg_flat_over_a_lag_shifted_span_is_left_out_of_its_window_only(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Egg 2 reports the first 200 seconds of the first event's window: it varies over the
        window, so Phase 5 keeps it, and is flat over the 300-s lag's span, so A1 leaves it out of
        that window alone (oracle: the window's index in the match). Mirror: reporting 700
        seconds, nothing is left out."""
        first = e2e["prepared5"].matched[0][0]
        reading = self._lagged(e2e, world, monkeypatch, first.t_start, _flat_after(200, 1))
        assert reading.result is not None, reading.not_run
        expected = [0] * len(e2e["prepared5"].matched)
        expected[0] = 1
        assert list(reading.result.event_eggs_left_out) == expected
        assert set(reading.result.baseline_eggs_left_out) == {0}
        assert reading.result.event_windows_left_out == ()
        body = sr.supplementaries_body(
            replace(e2e["run"], lagged=reading), config=CONFIG, phase5_config=CONFIG5
        )
        assert list(body["lagged_correlation"]["result"]["event_eggs_left_out"]) == expected
        mirror = self._lagged(e2e, world, monkeypatch, first.t_start, _flat_after(700, 1))
        assert mirror.result is not None and set(mirror.result.event_eggs_left_out) == {0}

    def test_a_window_left_with_one_egg_is_left_out_with_its_event(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Eggs 1 to 3 report the first 200 seconds of the first event's window: egg 4 is left
        alone, so the window has no matrix and leaves with its event and that event's baselines,
        each counted, the half still run. Oracle: the match's baseline owners. Mirror: two eggs
        flat leaves two, and every window is read."""
        prepared5 = e2e["prepared5"]
        first = prepared5.matched[0][0]
        reading = self._lagged(e2e, world, monkeypatch, first.t_start, _flat_after(200, 0, 1, 2))
        assert reading.result is not None, reading.not_run
        mine = len(prepared5.matched[0][1].baselines)
        total = sum(len(m.baselines) for _, m in prepared5.matched)
        assert reading.result.event_windows_left_out == (0,)
        assert reading.result.n_event_windows == len(prepared5.matched) - 1
        assert reading.result.n_baseline_windows == total - mine
        assert reading.event_ids == tuple(w.event_id for w, _ in prepared5.matched)
        mirror = self._lagged(e2e, world, monkeypatch, first.t_start, _flat_after(200, 0, 1))
        assert mirror.result is not None and mirror.result.event_windows_left_out == ()
        assert mirror.result.event_eggs_left_out[0] == 2

    def test_a_period_tile_left_with_one_egg_takes_its_position_out(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A shadow tile of the first block left one egg: its position leaves the block, and the
        block, holding one position, leaves the period half, counted and not named among the
        blocks read. Oracle: the blocks' events less that one. Mirror: two eggs flat, and every
        block is read."""
        blocks = e2e["prepared5"].period
        starts, weeks, keep = blocks.tile_starts[0], blocks.weeks[0], blocks.kept[0]
        assert int(keep.sum()) == 1, "the block holds more than one position: the case moves"
        tile = pr.moved(tuple(t for t, k in zip(starts, keep, strict=True) if k), weeks[0])[0]
        reading = self._lagged(e2e, world, monkeypatch, tile, _flat_after(0, 0, 1, 2))
        period = reading.period.result
        assert period is not None, reading.period.not_run
        assert (period.tiles_left_out, period.positions_left_out) == (1, 1)
        assert period.blocks_left_out == (blocks.event_ids[0],)
        assert period.event_ids == tuple(blocks.event_ids[1:])
        mirror = self._lagged(e2e, world, monkeypatch, tile, _flat_after(0, 0, 1))
        assert mirror.period.result is not None
        assert (
            mirror.period.result.blocks_left_out == () and mirror.period.result.tiles_left_out == 0
        )
        assert mirror.period.result.tiles_with_eggs_left_out == 1
        assert mirror.period.result.eggs_left_out == 2


class TestTheWindowRulesBuilt:
    """A1 reads both window sets (the owner's decision of 2026-12-05) and A2 the central windows:
    another value is refused before a window is read, not silently read as the built one."""

    def test_a1_reads_both_window_sets(self) -> None:
        assert sr.A1_WINDOWS == "both"

    @pytest.mark.parametrize("rule", ["central", "carrying"])
    def test_a1_under_another_rule_is_refused(
        self,
        rule: str,
        e2e: dict[str, Any],
        world: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(sr, "A1_WINDOWS", rule)

        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("Phase 5's matches were drawn")

        monkeypatch.setattr(sr, "prepare_phase5", unread)
        with pytest.raises(ValueError):
            TestA1sRefusal()._lagged(e2e, world)

    def test_a2_under_another_rule_is_refused(
        self, e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(sr, "A2_WINDOWS", "carrying")

        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a window was read")

        monkeypatch.setattr(sr, "build_window", unread)
        with pytest.raises(ValueError):
            sr.scan_windows(world["archive"], e2e["prepared"])


class TestTheWriter:
    def test_a_run_that_is_not_exploratory_refuses_an_unclean_tree_and_writes_once(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        config = replace(CONFIG, B=10_000, exploratory_reason=None)
        config5 = p5.Phase5Config(effect_floor=1e-3, period_floor=1.437e-3)
        path = tmp_path / sr.RECORD_FILE
        monkeypatch.setattr(verdict_module, "import_manifest", lambda: {"clean": False})
        with pytest.raises(RuntimeError):
            sr.write_supplementaries_record({}, path, config=config, phase5_config=config5)
        assert not path.exists()
        monkeypatch.setattr(verdict_module, "import_manifest", lambda: {"clean": True})
        written = sr.write_supplementaries_record({}, path, config=config, phase5_config=config5)
        assert json.loads(path.read_text(encoding="utf-8")) == written
        assert written["provenance"]["exploratory_reason"] is None
        with pytest.raises(FileExistsError):
            sr.write_supplementaries_record({}, path, config=config, phase5_config=config5)

    def test_an_exploratory_run_writes_from_an_unclean_tree_naming_why(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(verdict_module, "import_manifest", lambda: {"clean": False})
        path = tmp_path / sr.RECORD_FILE
        config5 = p5.Phase5Config(effect_floor=1e-3, period_floor=1.437e-3)
        written = sr.write_supplementaries_record({}, path, config=CONFIG, phase5_config=config5)
        assert written["provenance"]["exploratory_reason"] == REASON


def test_the_run_names_each_of_the_ledger_s_supplementaries_once() -> None:
    """Every §7.8 supplementary the ledger lists is run or recorded not run, never both."""
    from gcpsig.supervised.ledger import LEDGER_ITEMS, Category

    ledger = {item.key for item in LEDGER_ITEMS if item.category is Category.SUPPLEMENTARY}
    assert len(ledger) == 5
    assert set(sr.RUN) | set(sr.NOT_RUN) == ledger and not set(sr.RUN) & set(sr.NOT_RUN)


def test_the_job_carries_the_post_lock_guards() -> None:
    """The post-lock jobs' pattern (``scripts/hpc/phase5/study1_phase5_run.pbs``)."""
    job = (
        Path(__file__).parents[2]
        / "scripts"
        / "hpc"
        / "supplementaries"
        / "study1_supplementaries_run.pbs"
    )
    code = "\n".join(
        ln for ln in job.read_text(encoding="utf-8").splitlines() if not ln.lstrip().startswith("#")
    )
    assert "set -euo pipefail" in code and "DRIVER=scripts/study1_supplementaries_run.py" in code
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        assert f"export {var}=1" in code
    assert 'export PYTHONPATH="$REPO/src"' in code
    assert 'PRECOMMIT_SHA="set-at-R"' in code
    assert 'git merge-base --is-ancestor "$PRECOMMIT_SHA" HEAD' in code
    assert 'git diff --quiet "$PRECOMMIT_SHA" HEAD -- src "$DRIVER"' in code
    assert 'git diff --quiet HEAD -- src "$DRIVER"' in code
    assert 'REGISTERED="${REGISTERED:-configs/registered.yaml}"' in code
    assert "git ls-files --error-unmatch configs/registered.yaml" in code
    assert "git diff --quiet HEAD -- configs/registered.yaml" in code
    assert '--registered "$REGISTERED"' in code and "CONFIG" not in code
    assert ': "${PHASE1_VERDICT:?set PHASE1_VERDICT' in code
    assert ': "${PHASE3_RECORD:?set PHASE3_RECORD' in code
    assert '--phase3-record "$PHASE3_RECORD"' in code
    assert ': "${PHASE5_RECORD:?set PHASE5_RECORD' in code
    assert '--phase5-record "$PHASE5_RECORD"' in code
    # Every core the job is given is a worker; the walltime is inside Vanda's 240 h cap.
    text = job.read_text(encoding="utf-8")
    assert "#PBS -l select=1:ncpus=72:" in text and "#PBS -l walltime=48:00:00" in text
    assert 'WORKERS="${WORKERS:-${NCPUS:-1}}"' in code and '--workers "$WORKERS"' in code
    assert ': "${ERA_VERDICT:?set ERA_VERDICT' in code
    assert (
        'KIND_ARGS=(--real --phase1-verdict "$PHASE1_VERDICT" --era-verdict "$ERA_VERDICT")' in code
    )
    assert "KIND_ARGS=(--synthetic-stand-in)" in code and '"${KIND_ARGS[@]}"' in code
