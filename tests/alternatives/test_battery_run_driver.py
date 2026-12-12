"""The battery's archive run through its driver (``scripts/study1_battery_run.py``).

The archive is the supplementaries' pseudo-archive (Phase 5's, ``tests/network/test_phase5_run.py``):
four eggs over six weeks of 2010, fourteen events in the hours three eggs report. The driver runs
end to end on it once for each rule Test A may be carried by, a dry run, with production's
``prepare_phase3`` run once (the slow step, about two minutes) and handed to the second run. Each
run's Phase-5 record names the other rule as Phase 5's carrier, so §6.9.9 is read on both.

Oracles, by part:

- **What the run read**: the shared battery (:mod:`gcpsig.alternatives.battery_eval`) called here
  directly, on windows built here from the same prepared matches and period blocks
  (:func:`gcpsig.paths.window.build_window`, §4.2's unsynchronised eggs absent), at K's file's c and
  minimums, the carrying half the Phase-3 record names, a log population computed here cell by
  cell through ``population_within``, the raters' coding reconciled here, and seeds drawn here from
  the root seed on the streams the record names. Equal as JSON: the driver adds nothing and drops
  nothing. §6.9.4 on the central rule is production's ``run_timing_archive_test``. §6.9.9 is
  production's ``run_mask_family_test`` on the excesses ``mask_family.carrying_excesses`` gives on
  Phase 5's own prepare, rebuilt here, at B = 10,000 on the record's stream.
- **The record**: K's battery keys read from the file with plain ``yaml``; every input by the
  sha256 of its bytes; the agreed entries against K's surviving tests (§6.9.2 demoted here).
- **The guards**: each through the entry point, one change at a time, the rest unchanged, and
  each refusal before what it must precede (the hold, or the record's writing).
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest
import rasterio
import yaml
from rasterio.transform import from_origin

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.battery_eval as be
import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.day_of_week as dow
import gcpsig.alternatives.device_family as df
import gcpsig.alternatives.egghosts as eh
import gcpsig.alternatives.event_category as ec
import gcpsig.alternatives.mask_family as mf
import gcpsig.alternatives.population_density as pd_
import gcpsig.alternatives.spectral_band as sb
import gcpsig.alternatives.timing_archive as ta
import gcpsig.supervised.main_set_outcome as mso
from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives import period_battery as pb
from gcpsig.alternatives import stratified
from gcpsig.alternatives.attribution import Coordinate
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES, UNCLASSIFIABLE, cohens_kappa
from gcpsig.config import RNG_SEED
from gcpsig.controls.era_freeze import EraDecision
from gcpsig.controls.synthetic import PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.mmd.statistic import linear_mmd_squared
from gcpsig.network import phase5_run as p5
from gcpsig.network.inputs import central_windows
from gcpsig.paths.features import phi_weight, stack_window_features
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window, build_window
from gcpsig.registered import load_registered
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised import supplementaries_run as sr
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.period import period_reading, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_T, Phase3Config, run_test_a_grid
from tests.network.test_phase5_run import EVENTS, FIRST, LAST, _event, _WithExtremes
from tests.supervised import main_set_records as recs
from tests.test_registered import _document, _written

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

REASON = "unit test of the battery's archive driver"
#: What the record states beside κ: the model §6.9.3 names, and the limit in §6.9.3's own words
#: (held to the text in ``tests/alternatives/test_event_category.py``).
SECOND_RATER = {"model": "claude-opus-5-5", "limit": ec.SECOND_RATER_LIMIT}
_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "study1_battery_run.py"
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
#: Test A's carrier in each run, and Phase 5's: each the other, so §6.9.9 reads both rules.
PHASE5_CARRIER = {"period": "central", "central": "period"}
#: Each egg's family and site, the whole span.
HOSTS = {
    1: ("Orion", 10.5, 20.5),
    2: ("Orion", 40.5, -70.5),
    3: ("PEAR_portable", -30.5, 150.5),
    4: ("Mindsong", 55.5, 12.5),
}


def _job() -> Any:
    spec = importlib.util.spec_from_file_location("study1_battery_run", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _ReachedError(Exception):
    """The run passed every guard before its first archive read."""


#: What the era check's hold hands a released run, stood in here: the hold, which a real run meets
#: after the Phase-1 hold and the cleaning's check, has its own tests through this driver
#: (``tests/supervised/test_rebuild_era_match.py``).
ERA_RELEASED = EraDecision(adopted=False, epochs=None, record={"stood_in": True})


def _era_released(module: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(module, "committed_freeze", lambda _repo: b"")
    monkeypatch.setattr(module, "admit_era_verdict", lambda *_a, **_k: ERA_RELEASED)


def _sheet(path: Path, coding: dict[int, str]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("event_id", "category"))
        writer.writerows(sorted(coding.items()))
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _manifest(path: Path, files: dict[str, Path], **frozen: str | None) -> Path:
    """A manifest freezing each file's bytes as they are, ``frozen`` overriding any dataset's."""
    values = {name: _sha(f) for name, f in files.items()} | frozen
    path.write_text(yaml.safe_dump(values), encoding="utf-8")
    return path


def _phase3_record(
    directory: Path,
    carrier: str,
    events: tuple[int, ...],
    registry: Path,
    *,
    statistic: float = 2.5e-6,
) -> Path:
    body = recs.phase3_body(
        config=CONFIG,
        carrier=carrier,
        period_half="flip",
        period_events=events,
        decision={"statistic": statistic},
    )
    body.update(
        span={"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()},
        synthetic_stand_in=True,
        phase1_verdict=None,
        registry={
            "path": str(registry.resolve()),
            "sha256": hashlib.sha256(registry.read_bytes()).hexdigest(),
        },
    )
    path = directory / carrier / "phase3_record.json"
    path.parent.mkdir(parents=True)
    rec.write_phase3_record(body, path, config=CONFIG)
    return path


def _phase5_record(
    directory: Path, carrier: str, registry: Path, prepared5: p5.PreparedPhase5
) -> Path:
    """A dry Phase-5 record carrying ``carrier``, written by Phase 5's writer; only what §6.9.9's
    reader checks is filled in, its events and period-rule events Phase 5's on the world's blocks
    as its driver writes them."""
    body = {
        "primary": {"reading": {"carrier": carrier}},
        "events": [w.event_id for w, _ in prepared5.matched],
        "period_events": list(prepared5.period.event_ids),
        "synthetic_stand_in": True,
        "phase1_verdict": None,
        "span": {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()},
        "registry": {
            "path": str(registry.resolve()),
            "sha256": hashlib.sha256(registry.read_bytes()).hexdigest(),
        },
    }
    path = directory / f"p5-{carrier}" / "phase5_record.json"
    path.parent.mkdir(parents=True)
    p5.write_phase5_record(body, path, config=CONFIG5)
    return path


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The archive and its registry, a dry Phase-3 record for each rule, and the frozen inputs."""
    tmp = tmp_path_factory.mktemp("battery")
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
    events = tuple(blocks.event_ids)
    prepared5 = p5.prepare_phase5(
        registry, blocks, index=index, first_day=FIRST, last_day=LAST, config=CONFIG5
    )
    periods = [
        eh.Period(egg, family, None, None, lat, lon, row=egg, basis="planted")
        for egg, (family, lat, lon) in HOSTS.items()
    ]
    egghosts = tmp / "egghosts_locked.csv"
    eh.write_locked(periods, egghosts)
    raster = tmp / "population.tif"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        height=180,
        width=360,
        count=1,
        dtype="float32",
        crs="EPSG:4326",
        transform=from_origin(-180.0, 90.0, 1.0, 1.0),
        nodata=-9999.0,
    ) as out:
        out.write(np.arange(180 * 360, dtype=np.float32).reshape(180, 360) % 97 + 1.0, 1)
    first = {e: CATEGORIES[e % 3] for e in range(1, 15)}
    second = {**first, 2: CATEGORIES[0] if first[2] != CATEGORIES[0] else CATEGORIES[1]}
    # K raises two minimums above the provisional ones, so a run reading any other is seen.
    document = _document()
    document["battery"]["minimums"]["eggs_per_family_per_event"] += 1
    document["battery"]["minimums"]["events_per_category"] += 1
    # §6.9.9 survives here, so its verdict is read; §6.9.2 is demoted.
    document["battery"]["surviving_tests"] = ["§6.9.1", "§6.9.3", "§6.9.4", "§6.9.9"]
    demoted = _document()
    demoted["battery"]["surviving_tests"] = ["§6.9.1", "§6.9.4"]
    sheets = {
        "event_category": _sheet(tmp / "locked.csv", {**first, 2: UNCLASSIFIABLE}),
        "event_category_first": _sheet(tmp / "first.csv", first),
        "event_category_second": _sheet(tmp / "second.csv", second),
    }
    files = {"egghosts": egghosts, "raster": raster, **sheets}
    return {
        "tmp": tmp,
        "archive": archive,
        "registry": registry,
        "registry_file": registry_file,
        "blocks": blocks,
        "periods": periods,
        "egghosts": egghosts,
        "raster": raster,
        "locked": sheets["event_category"],
        "first": sheets["event_category_first"],
        "second": sheets["event_category_second"],
        "first_coding": first,
        "second_coding": second,
        "coding": {**first, 2: UNCLASSIFIABLE},
        "files": files,
        "manifest": _manifest(tmp / "manifest.yaml", files),
        # The central record is the end-to-end run's, written once Phase 3's statistic is known
        # (``e2e``); until then a central run finds none. The period record states Test A's
        # period statistic on its carrying half, Phase 3's on the world's blocks (round 9). The
        # planted ones state a statistic no contrast here gives (round 8, R4; round 9).
        "phase3": {
            "period": _phase3_record(
                tmp, "period", events, registry_file, statistic=_test_a_period(blocks)
            ),
            "untied": _phase3_record(tmp, "central", events, registry_file),
            "untied_period": _phase3_record(tmp / "untied", "period", events, registry_file),
        },
        "phase5": {
            carrier: _phase5_record(tmp, carrier, registry_file, prepared5)
            for carrier in ("central", "period")
        },
        "index": index,
        "registered": _written(document, tmp),
        "registered_demoted": _written(demoted, tmp),
    }


def _argv(
    world: dict[str, Any], out: Path, *kind: str, carrier: str = "period", **change: Any
) -> list[str]:
    values = {
        "--processed": world["archive"],
        "--registry": world["registry_file"],
        "--registered": world["registered"],
        "--phase3-record": world["phase3"][carrier],
        "--phase5-record": world["phase5"][PHASE5_CARRIER[carrier]],
        "--egghosts": world["egghosts"],
        "--raster": world["raster"],
        "--auxiliary-manifest": world["manifest"],
        "--coding-locked": world["locked"],
        "--coding-first": world["first"],
        "--coding-second": world["second"],
        "--first": FIRST.isoformat(),
        "--last": LAST.isoformat(),
        "--out": out,
        **{f"--{k.replace('_', '-')}": v for k, v in change.items()},
    }
    argv = [x for k, v in values.items() if v is not None for x in (k, str(v))]
    return [*argv, *(kind or ("--synthetic-stand-in",))]


def _setup(mp: pytest.MonkeyPatch, module: Any, world: dict[str, Any]) -> None:
    """This suite's Phase-3 configuration (K's B = 10,000 is too slow here) and the planted
    registry. The planted datasets are frozen in the world's own manifest (``--auxiliary-manifest``),
    so every input is checked and read as in a run."""
    mp.setattr(Phase3Config, "from_registered", staticmethod(lambda values: CONFIG))
    mp.setattr(p5.Phase5Config, "from_registered", staticmethod(lambda values: CONFIG5))
    mp.setattr(module, "load_event_registry", lambda _: world["registry"])


@pytest.fixture(scope="module")
def e2e(world: dict[str, Any]) -> dict[str, Any]:
    """The driver end to end on each rule, a dry run: what it prepared, and the records it wrote."""
    module = _job()
    seen: dict[str, Any] = {}
    real = module.prepare_phase3

    def prepare(*a: Any, **kw: Any) -> PreparedPhase3:
        if "prepared" not in seen:
            seen["prepared"] = real(*a, **kw)
        return seen["prepared"]  # type: ignore[no-any-return]

    eggs: list[int] = []
    central, period = br.central_battery_data, br.period_accumulator
    facets = br.central_facet_data

    def central_seen(*a: Any, min_family_eggs: int) -> Any:
        eggs.append(min_family_eggs)
        return central(*a, min_family_eggs=min_family_eggs)

    def facets_seen(*a: Any, min_family_eggs: int) -> Any:
        eggs.append(min_family_eggs)
        return facets(*a, min_family_eggs=min_family_eggs)

    def period_seen(*a: Any, min_family_eggs: int) -> Any:
        eggs.append(min_family_eggs)
        return period(*a, min_family_eggs=min_family_eggs)

    # Each bootstrap's draw count, by the run that asked for it: a spy on the functions the
    # evaluation and the exploratory entries call, passing every call through.
    boots: dict[str, dict[str, list[int]]] = {}

    def spy(name: str, real: Any) -> Any:
        def counted(*a: Any, n_boot: int, **kw: Any) -> Any:
            boots[current[0]].setdefault(name, []).append(n_boot)
            return real(*a, n_boot=n_boot, **kw)

        return counted

    current = [""]
    docs = {}
    with pytest.MonkeyPatch.context() as mp:
        _setup(mp, module, world)
        mp.setattr(module, "prepare_phase3", prepare)
        mp.setattr(br, "central_battery_data", central_seen)
        mp.setattr(br, "central_facet_data", facets_seen)
        mp.setattr(br, "period_accumulator", period_seen)
        mp.setattr(be, "run_stratified_test", spy("stratified", stratified.run_stratified_test))
        mp.setattr(
            pb, "run_period_stratified_test", spy("stratified", pb.run_period_stratified_test)
        )
        mp.setattr(
            dow, "run_day_of_week_analysis", spy("day_of_week", dow.run_day_of_week_analysis)
        )
        mp.setattr(sb, "run_spectral_band_analysis", spy("spectral", sb.run_spectral_band_analysis))
        statistic = None
        for carrier in ("period", "central"):
            current[0], boots[carrier] = carrier, {}
            if carrier == "central":
                statistic = _test_a_central(seen["prepared"])
                # A central Phase-3 record states Test A's central statistic, which the battery's
                # network stratum must reproduce (round 8, R4): Phase 3's own grid on the matches
                # the period run prepared, at this suite's configuration.
                world["phase3"]["central"] = _phase3_record(
                    world["tmp"] / "tied",
                    "central",
                    tuple(world["blocks"].event_ids),
                    world["registry_file"],
                    statistic=statistic,
                )
            out = world["tmp"] / f"e2e-{carrier}"
            assert module.main(_argv(world, out, carrier=carrier)) == 0
            docs[carrier] = json.loads((out / br.RECORD_FILE).read_text(encoding="utf-8"))
    return {**seen, "docs": docs, "eggs": eggs, "boots": boots, "test_a_central": statistic}


def _test_a_period(blocks: Any) -> float:
    """Test A's period statistic as Phase 3 computes it: the rule at K's c on the blocks Phase 3
    prepared, its sign-flipping half, which the planted records name as carrying."""
    return period_reading(
        blocks, c_phi=CONFIG.c_phi, n_permutations=CONFIG.B, exploratory_reason=REASON
    ).statistic_flip


def _test_a_central(prepared: PreparedPhase3) -> float:
    """Test A's central statistic as Phase 3 computes it: its grid's cell at the headline T, the
    headline depth and the linear kernel, on this suite's configuration (K's c)."""
    cells = run_test_a_grid(prepared.contrasts, CONFIG)
    return float(cells[(HEADLINE_T, HEADLINE_DEPTH, "linear")].mmd_squared)


# ----------------------------------------------------------------------------- what it read


def _k(world: dict[str, Any]) -> dict[str, Any]:
    return yaml.safe_load(Path(world["registered"]).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _seed(stream: int) -> int:
    return int(np.random.SeedSequence(RNG_SEED, spawn_key=(stream,)).generate_state(1)[0])


def _seeds() -> tuple[int, int]:
    return _seed(6_951), _seed(6_952)


def _log_population(world: dict[str, Any]) -> dict[float, dict[Any, float]]:
    """Each unit's log₁₀ population at each radius, the units :func:`eh.site_units` gives (the
    rule §6.9.2's windows are credited by), the population by hand from the raster."""
    out: dict[float, dict[Any, float]] = {}
    with rasterio.open(world["raster"]) as dataset:
        for radius in (50.0, 100.0, 200.0):
            out[radius] = {
                unit: math.log10(pd_.population_within(dataset, unit[1], unit[2], radius))
                for unit in eh.site_units(world["periods"])
            }
    return out


def _window(world: dict[str, Any], start: Any, seconds: int) -> Any:
    return build_window(world["archive"], start, seconds, excluded_eggs=UNSYNCHRONISED_EGGS)


def _as_json(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True))


def _unattributed(evaluation: dict[str, Any]) -> dict[str, Any]:
    """The evaluation as the record holds it: §7.7's rules read at the base outcome by the
    composer, so not the calibration's strong-confirmation attribution, nor the residual's
    reading under it (amendment 2026-12-06, fifth entry). The residual's numbers stay."""
    dropped = ("attribution", "attributable_fraction")
    assert all(key in evaluation for key in dropped)
    assert "population_residual" in evaluation
    return {k: v for k, v in evaluation.items() if k not in dropped}


@pytest.fixture(scope="module")
def period_apart(e2e: dict[str, Any], world: dict[str, Any]) -> pb.PeriodAccumulator:
    """The period rule's battery accumulated apart from the run: each kept tile of the blocks
    Phase 3 prepared and its five shadows, read from the archive with the shared reader."""
    mins = _k(world)["battery"]["minimums"]
    family_of = eh.family_of(world["periods"])
    acc = pb.PeriodAccumulator(site_of=eh.site_of(world["periods"]))
    blocks = e2e["prepared"].period
    for event_id, starts, weeks, kept in zip(
        blocks.event_ids, blocks.tile_starts, blocks.weeks, blocks.kept, strict=True
    ):
        positions = []
        for i, start in enumerate(starts):
            if not kept[i]:
                continue
            at = [start, *(pr.moved(starts, w)[i] for w in weeks)]
            positions.append(
                [
                    pb.read_tile(
                        _window(world, t, pr.TILE_SECONDS),
                        family_of,
                        tau=3,
                        depth=5,
                        families=FAMILIES,
                        min_eggs=mins["eggs_per_family_per_event"],
                    )
                    for t in at
                ]
            )
        acc.add_block(event_id, positions)
    return acc


class TestWhatTheRunRead:
    def test_the_period_rule_s_battery_is_the_shared_one_on_its_blocks(
        self, e2e: dict[str, Any], world: dict[str, Any], period_apart: pb.PeriodAccumulator
    ) -> None:
        k = _k(world)
        mins = k["battery"]["minimums"]
        acc = period_apart
        assert tuple(e2e["prepared"].period.event_ids) == tuple(world["blocks"].event_ids)
        boot, timing = _seeds()
        want = be.evaluate_period(
            acc,
            coding=world["coding"],
            log_population=_log_population(world),
            c_phi=k["c_phi"],
            boot_seed=boot,
            timing_seed=timing,
            half="flip",
            depth=5,
            # B_bs = 5,000: §6.9.1, §6.9.3 and Appendix A (round 8, K1; 10,000 until 2026-12-08).
            n_boot=5_000,
            b_timing=10_000,
            minimums=mins,
        )
        doc = e2e["docs"]["period"]
        assert doc["reading"] == {"carrier": "period", "carrying_half": "flip"}
        # §6.9.4's report completed with the out-of-bound ratio on the kept tiles and why no RBF
        # result is owed (item 18 (a)), checked below; nothing of the evaluation's changed.
        added = {"rbf", "out_of_bound_units", "out_of_bound_diagnostic"}
        assert set(doc["evaluation"]["timing_report"]) - set(want["timing_report"]) == added
        evaluation = json.loads(json.dumps(doc["evaluation"]))
        for key in added:
            del evaluation["timing_report"][key]
        assert evaluation == _as_json(_unattributed(want))

    def test_the_period_rule_s_section_6_9_4_report_is_the_ratio_on_its_kept_tiles(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        """The owner's decision of 2026-12-09, item 18 (a): on the period route §6.9.4's RBF
        companion is not owed and its out-of-bound rate ratio is reported. Oracle: §6.9.4's
        Reporting, read off the kept tiles built apart from the archive (egg 1 is out of bound
        every 97 seconds, so both arms hold flags): each arm's count and non-null trials summed
        by hand, the Haldane–Anscombe ratio ((k_e + ½)/n_e) / ((k_b + ½)/n_b) and its Poisson
        interval exp(log RR ± 1.96 √(1/(k_e + ½) + 1/(k_b + ½))) computed here, and the bootstrap
        the shared one over blocks, each block's event schedule against its five shadows together,
        drawn together (amendment 2026-12-09, third entry)."""
        blocks = e2e["prepared"].period
        events: list[tuple[int, int]] = []
        shadows: list[tuple[int, int]] = []
        for starts, weeks, kept in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
            block: list[tuple[int, int]] = []
            for at in [starts, *(pr.moved(starts, w) for w in weeks)]:
                tiles = [_window(world, at[i], pr.TILE_SECONDS) for i in range(len(at)) if kept[i]]
                block.append(
                    (
                        sum(int((t.out_of_bound & t.valid_mask).sum()) for t in tiles),
                        sum(int(t.valid_mask.sum()) for t in tiles),
                    )
                )
            events.append(block[0])
            shadows.append((sum(k for k, _ in block[1:]), sum(n for _, n in block[1:])))
        k_e, n_e = (sum(u[i] for u in events) for i in (0, 1))
        k_b, n_b = (sum(u[i] for u in shadows) for i in (0, 1))
        assert min(k_e, k_b) > 0 and len(shadows) == len(events)
        report = e2e["docs"]["period"]["evaluation"]["timing_report"]
        assert report["rbf"] == br.PERIOD_RBF_NOT_OWED
        assert report["out_of_bound_units"] == br.PERIOD_OUT_OF_BOUND_UNITS
        diagnostic = report["out_of_bound_diagnostic"]
        assert (diagnostic["event_out_of_bound_count"], diagnostic["event_exposure"]) == (k_e, n_e)
        assert (diagnostic["baseline_out_of_bound_count"], diagnostic["baseline_exposure"]) == (
            k_b,
            n_b,
        )
        ratio = ((k_e + 0.5) / n_e) / ((k_b + 0.5) / n_b)
        assert diagnostic["rate_ratio"] == pytest.approx(ratio, rel=1e-12)
        half_width = 1.96 * math.sqrt(1 / (k_e + 0.5) + 1 / (k_b + 0.5))
        assert diagnostic["rate_ratio_ci95"] == pytest.approx(
            [ratio * math.exp(-half_width), ratio * math.exp(half_width)], rel=1e-12
        )
        shared = ta.out_of_bound_rate_ratio(events, shadows, paired=True)
        assert diagnostic["rate_ratio_ci95_window_bootstrap"] == pytest.approx(
            shared["rate_ratio_ci95_window_bootstrap"], rel=0, abs=0
        )

    def test_the_central_rule_s_battery_is_the_shared_one_on_its_matches(
        self, e2e: dict[str, Any], central: dict[str, Any]
    ) -> None:
        doc = e2e["docs"]["central"]
        # Some window misses a trial, so §6.9.4's p is computed and the comparison binds on it.
        assert central["asked"] == [1]
        assert doc["reading"]["carrier"] == "central"
        # The run's own report of §6.9.4 beside it (round 8, K2), checked on its own below, and
        # §6.9.1's and §6.9.3's depth facets (amendment 2026-12-08, twenty-eighth entry).
        assert set(doc["evaluation"]) - set(central["want"]) == {"timing_report", "depth_facets"}
        evaluation = {
            k: v for k, v in doc["evaluation"].items() if k not in ("timing_report", "depth_facets")
        }
        assert evaluation == _as_json(_unattributed(central["want"]))

    def test_the_central_rule_s_depth_facets_read_its_matches_at_l4_and_l6(
        self, e2e: dict[str, Any], central: dict[str, Any], world: dict[str, Any]
    ) -> None:
        """The driver's facets are the stratified test on the central rule's own windows at L = 4
        and L = 6, at K's seed, c, B_bs and minimums (amendment 2026-12-08, twenty-eighth entry).
        Oracles: the facets built apart from the run on its matches (:func:`be.add_event` at
        L = 6, :func:`be.depth_facets`), for the wiring; and each family's MMD² from contrasts
        built at that depth by :func:`df.family_contrasts`, not truncated, with production's
        estimator, for the values. Their own values against the stratified test at each depth
        are :class:`tests.alternatives.test_battery_run.TestTheDepthFacets`'s."""
        facets = e2e["docs"]["central"]["evaluation"]["depth_facets"]
        mins = central["minimums"]
        data = be.new_battery_data()
        for event_id, window in central["events"]:
            own = [b for e, b in central["baselines"] if e == event_id]
            be.add_event(
                data,
                event_id,
                window,
                own,
                eh.family_of(world["periods"]),
                tau=3,
                depth=be.FACET_COMPUTED_DEPTH,
                min_family_eggs=mins["eggs_per_family_per_event"],
                views=be.FACET_VIEWS,
            )
        boot, _ = _seeds()
        want = be.depth_facets(
            data,
            coding=world["coding"],
            c_phi=central["c_phi"],
            boot_seed=boot,
            n_boot=5_000,
            minimums=mins,
        )
        assert facets == _as_json(want)
        assert facets["reads"] == be.CENTRAL_DEPTH_FACETS
        for depth in be.FACET_DEPTHS:
            contrasts, _ = df.family_contrasts(
                central["events"],
                central["baselines"],
                eh.family_of(world["periods"]),
                tau=3,
                depth=depth,
                min_eggs=mins["eggs_per_family_per_event"],
            )
            got = facets["depths"][str(depth)]["device_family_mmd2"]
            for c in contrasts:
                if min(c.events.shape[0], c.baselines.shape[0]) < 2:
                    assert got[c.name] is None
                    continue
                apart = linear_mmd_squared(
                    phi_weight(c.events, c=central["c_phi"], depth=depth),
                    phi_weight(c.baselines, c=central["c_phi"], depth=depth),
                )
                assert got[c.name] == pytest.approx(apart, rel=1e-9)


@pytest.fixture(scope="module")
def central(e2e: dict[str, Any], world: dict[str, Any]) -> dict[str, Any]:
    """The central rule's battery built apart from the run on its matches' windows: the shared
    evaluation, the data it read and §6.9.4's whole result on that data."""
    k = _k(world)
    mins = k["battery"]["minimums"]
    data = be.new_battery_data()
    events: list[tuple[int, Window]] = []
    baselines: list[tuple[int, Window]] = []
    for planned, match in e2e["prepared"].headline_matched:
        event = _window(world, planned.t_start, planned.duration_seconds)
        own = [_window(world, s, match.duration_seconds) for s in match.baselines]
        events.append((planned.event_id, event))
        baselines.extend((planned.event_id, b) for b in own)
        be.add_event(
            data,
            planned.event_id,
            event,
            own,
            eh.family_of(world["periods"]),
            tau=3,
            depth=5,
            min_family_eggs=mins["eggs_per_family_per_event"],
        )
    boot, timing = _seeds()
    asked: list[int] = []
    timed: list[ta.TimingArchiveResult] = []

    def timing_p(d: be.BatteryData) -> float:
        asked.append(1)
        timed.append(
            ta.run_timing_archive_test(
                d.artefact_events, d.artefact_baselines, B=10_000, seed=timing
            )
        )
        return float(timed[-1].joint_linear_p)

    want = be.evaluate_central(
        data,
        coding=world["coding"],
        site_of=eh.site_of(world["periods"]),
        log_population=_log_population(world),
        c_phi=k["c_phi"],
        boot_seed=boot,
        timing_p=timing_p,
        depth=5,
        n_boot=5_000,
        minimums=mins,
    )
    return {
        "want": want,
        "asked": asked,
        "timed": timed,
        "events": events,
        "baselines": baselines,
        "minimums": mins,
        "c_phi": k["c_phi"],
    }


def test_section_6_9_4_s_record_keeps_what_its_reporting_names(
    e2e: dict[str, Any], central: dict[str, Any]
) -> None:
    """Round 8, K2: until 2026-12-08 the run kept §6.9.4's deciding p alone. Oracle: §6.9.4's
    Reporting clause, item by item, read off production's test run apart on the same windows at
    the run's stream and B = 10,000: the joint MMD's p and effect size under the linear kernel and
    the RBF, each metric's p and event and baseline means, and the out-of-bound rate ratio with
    its Poisson and window-bootstrap intervals."""
    (result,) = central["timed"]
    report = e2e["docs"]["central"]["evaluation"]["timing_report"]
    assert (report["run"], report["reason"], report["B"]) == (True, None, 10_000)
    assert report["joint"] == {
        "linear_p": result.joint_linear_p,
        "linear_statistic": result.joint_linear_statistic,
        "rbf_p": result.joint_rbf_p,
        "rbf_statistic": result.joint_rbf_statistic,
    }
    assert sorted(report["per_metric"]) == sorted(ta.METRIC_NAMES)
    for i, name in enumerate(ta.METRIC_NAMES):
        assert report["per_metric"][name] == {
            "p": result.per_metric_p[i],
            "statistic": result.per_metric_statistic[i],
            "event_mean": result.event_metric_means[i],
            "baseline_mean": result.baseline_metric_means[i],
        }
    diagnostic = report["out_of_bound_diagnostic"]
    assert diagnostic == _as_json(result.out_of_bound_diagnostic)
    assert None not in (diagnostic["rate_ratio"], *diagnostic["rate_ratio_ci95"])
    assert None not in diagnostic["rate_ratio_ci95_window_bootstrap"]


def test_a_period_carried_record_keeps_what_the_reporting_clauses_name(
    e2e: dict[str, Any], world: dict[str, Any], period_apart: pb.PeriodAccumulator
) -> None:
    """Round 9, K2, through the driver: where the period rule carries, §6.9.1–§6.9.4's Reporting
    is kept on its windows. Oracles: §6.9.1's exclusions by hand (K raises the four-egg minimum to
    five and no family holds more than two of the world's eggs, :data:`HOSTS`, so every kept
    position of every family is under it, none is left for want of a sub-path, and every event
    leaves each family); §6.9.4's joint and per-metric results from production's period test run
    apart on the kept tiles' 3-vectors, read from the archive (:func:`period_apart`) at the run's
    stream and B = 10,000; and the depth facets' absence stated. The strata are under K's
    minimums, so their MMD² and intervals are the absent ones here; where they are read, the
    values are held through run_primary (``test_battery_run.py``,
    ``TestAPeriodCarriedRecordKeepsTheReporting``)."""
    evaluation = e2e["docs"]["period"]["evaluation"]
    blocks = e2e["prepared"].period
    positions = sum(int(np.count_nonzero(kept)) for kept in blocks.kept)
    assert positions > 0
    assert evaluation["device_family_exclusions"] == {
        family: {
            "positions_under_minimum": positions,
            "positions_without_subpath": 0,
            "events_left": len(blocks.event_ids),
        }
        for family in FAMILIES
    }
    for name in ("device_family", "event_category"):
        assert set(evaluation[f"{name}_mmd2"]) == set(evaluation[f"{name}_mmd2_interval"])
        assert isinstance(evaluation[f"{name}_pairs"], list)
        assert set(evaluation[f"{name}_events"]) == set(evaluation[f"{name}_mmd2"])
    assert evaluation["depth_facets"] == be.PERIOD_DEPTH_FACETS
    assert set(evaluation["population_interval"]) == {"0.05", "0.0125"}
    assert set(evaluation["population_robustness"]) == {"50", "100", "200"}
    assert "population_excluded" in evaluation
    _, timing_seed = _seeds()
    want = pb.run_period_timing_test(
        period_apart.timing_vectors(), n_permutations=10_000, seed=timing_seed
    )
    report = evaluation["timing_report"]
    assert (report["run"], report["reason"], report["B"]) == (True, None, 10_000)
    assert report["joint"] == {
        "linear_p": want.joint_p,
        "linear_statistic": want.joint_statistic,
        "rbf_p": None,
        "rbf_statistic": None,
    }
    assert report["rbf"] == br.PERIOD_RBF_NOT_OWED
    for i, name in enumerate(ta.METRIC_NAMES):
        assert report["per_metric"][name] == {
            "p": want.per_metric_p[i],
            "statistic": want.per_metric_statistic[i],
            "event_mean": want.event_metric_means[i],
            "baseline_mean": want.shadow_metric_means[i],
        }


def test_section_6_9_2_s_record_keeps_its_interval_radii_and_units_left_out(
    e2e: dict[str, Any], world: dict[str, Any], central: dict[str, Any]
) -> None:
    """Round 8, K3. Oracle: §6.9.2's Reporting ("Slope β with 95% CI ... robustness across radii")
    and its Decision rule's HC3 interval, read off production's test run apart on Δ taken from the
    windows themselves (:func:`gcpsig.alternatives.population_density.egg_site_effects`, not the
    run's streamed squares): β's interval at α and at the fallback's α/4, the slope and interval
    at 50, 100 and 200 km, and the units left out by reason. The world's four eggs are under K's
    contributing-egg minimum, so the record's slope fields are the absent ones here, its fields
    present and the units left out stated; their values where a slope is fitted are held through
    evaluate_central (``test_battery_eval.py``)."""
    effects, _ = pd_.egg_site_effects(
        [w for _, w in central["events"]],
        [w for _, w in central["baselines"]],
        eh.site_of(world["periods"]),
    )
    mins = central["minimums"]

    def run(alpha: float) -> pd_.PopulationDensityResult:
        return pd_.run_population_density_test(
            effects,
            _log_population(world),
            min_events=mins["events_per_egg"],
            min_eggs=mins["contributing_eggs"],
            alpha=alpha,
        )

    at_alpha, at_fallback = run(0.05), run(0.0125)
    evaluation = e2e["docs"]["central"]["evaluation"]
    assert evaluation["population_interval"] == {
        level: None if fit.slope is None else pytest.approx(list(fit.slope.interval), rel=1e-12)
        for level, fit in (("0.05", at_alpha), ("0.0125", at_fallback))
    }
    assert set(evaluation["population_robustness"]) == {"50", "100", "200"}
    for radius, fit in at_alpha.robustness.items():
        assert evaluation["population_robustness"][radius] == (
            None
            if fit is None
            else {
                "beta": pytest.approx(fit.beta, rel=1e-12),
                "interval": pytest.approx(list(fit.interval), rel=1e-12),
            }
        )
    assert evaluation["population_excluded"] == _as_json(
        {why: [list(u) for u in units] for why, units in at_alpha.excluded_eggs.items()}
    )


def test_section_6_9_1_s_record_keeps_each_stratum_s_interval_and_its_exclusions(
    e2e: dict[str, Any], world: dict[str, Any], central: dict[str, Any]
) -> None:
    """Round 8, K4. Oracle: §6.9.1's four-egg rule's counts ("the per-family excluded-event count
    is reported ... both counts are reported"), from production's family contrasts built apart in
    one call over every window, not event by event as the run gathers them; and each stratum's
    bootstrap interval, the figure §6.9.1's and §6.9.3's Reporting name, from production's tests
    run apart on those contrasts at B_bs and the run's stream. The world's strata are under K's
    minimums, so their intervals are the absent ones here; where a stratum reads one, the values are
    held through evaluate_central (``test_battery_eval.py``)."""
    mins = central["minimums"]
    contrasts, exclusions = df.family_contrasts(
        central["events"],
        central["baselines"],
        eh.family_of(world["periods"]),
        tau=3,
        depth=5,
        min_eggs=mins["eggs_per_family_per_event"],
    )
    evaluation = e2e["docs"]["central"]["evaluation"]
    assert evaluation["device_family_exclusions"] == {
        f: {
            "events_under_minimum": len(left.events_under_minimum),
            "events_without_subpath": len(left.events_without_subpath),
            "baselines_left_out": left.baselines_left_out,
        }
        for f, left in exclusions.items()
    }
    # The pseudo-archive leaves something out, so the counts bind.
    assert sum(sum(c.values()) for c in evaluation["device_family_exclusions"].values()) > 0
    boot, _ = _seeds()
    result = df.run_device_family_test(
        contrasts,
        [e for e, _ in central["events"]],
        depth=5,
        c_phi=central["c_phi"],
        seed=boot,
        n_boot=5_000,
        min_events=mins["events_per_family"],
    )
    assert evaluation["device_family_mmd2_interval"] == _as_json(
        {f: None if ci is None else list(ci) for f, ci in result.mmd2_interval.items()}
    )
    ids = [e for e, _ in central["events"]]
    features = stack_window_features(
        [w for _, w in central["events"]] + [w for _, w in central["baselines"]], tau=3, depth=5
    )
    categories, _ = ec.category_contrasts(
        ids,
        [e for e, _ in central["baselines"]],
        features[: len(ids)],
        features[len(ids) :],
        world["coding"],
    )
    by_category = ec.run_event_category_test(
        categories,
        ids,
        depth=5,
        c_phi=central["c_phi"],
        seed=boot,
        n_boot=5_000,
        min_events=mins["events_per_category"],
    )
    assert evaluation["event_category_mmd2_interval"] == _as_json(
        {c: None if ci is None else list(ci) for c, ci in by_category.mmd2_interval.items()}
    )


@pytest.mark.parametrize("carrier", ["period", "central"])
def test_sections_6_9_5_and_6_9_6_read_the_headline_windows_whichever_rule_carried(
    e2e: dict[str, Any], world: dict[str, Any], carrier: str
) -> None:
    """Oracle: production's two functions called here on the headline matches' windows, at K's c,
    10,000 resamples and each section's stream; the composition counted from the events' UTC
    weekdays and the reconciled coding."""
    k = _k(world)
    matched = e2e["prepared"].headline_matched
    windows = [_window(world, p.t_start, p.duration_seconds) for p, _ in matched]
    groups = [[_window(world, s, m.duration_seconds) for s in m.baselines] for _, m in matched]
    entries = e2e["docs"][carrier]["exploratory"]
    dow_entry, spectral_entry = entries["§6.9.5"], entries["§6.9.6"]
    assert dow_entry["refused"] is None and spectral_entry["refused"] is None
    for scheme in ("weekday_weekend", "seven_way"):
        want = dow.run_day_of_week_analysis(
            windows,
            groups,
            depth=5,
            c_phi=k["c_phi"],
            scheme=scheme,
            n_boot=10_000,
            seed=_seed(6_955),
        )
        assert dow_entry["schemes"][scheme] == _as_json(asdict(want))
    spectral = sb.run_spectral_band_analysis(
        windows, [w for g in groups for w in g], n_boot=10_000, seed=_seed(6_956)
    )
    assert spectral_entry["result"] == _as_json(asdict(spectral))
    weekend = Counter(
        world["coding"][p.event_id] for p, _ in matched if p.t_start.astimezone(UTC).weekday() >= 5
    )
    weekday = Counter(
        world["coding"][p.event_id] for p, _ in matched if p.t_start.astimezone(UTC).weekday() < 5
    )
    assert dow_entry["composition"]["weekend"] == dict(weekend)
    assert dow_entry["composition"]["weekday"] == dict(weekday)
    assert sum(sum(c.values()) for c in (weekday, weekend)) == len(matched) > 0


# ---------------------------------------------------------------------------------- the record


@pytest.mark.parametrize("carrier", ["period", "central"])
def test_section_6_9_9_is_the_mask_family_test_on_phase5_s_carrying_reading(
    e2e: dict[str, Any], world: dict[str, Any], carrier: str
) -> None:
    phase5_carrier = PHASE5_CARRIER[carrier]
    prepared5 = p5.prepare_phase5(
        world["registry"],
        e2e["prepared"].period,
        index=world["index"],
        first_day=FIRST,
        last_day=LAST,
        config=CONFIG5,
    )
    window_of = p5.window_source(world["archive"])
    excesses = mf.carrying_excesses(
        phase5_carrier,
        central=central_windows(world["archive"], prepared5.matched),
        period=prepared5.period,
        window_of=window_of,
        family_of=eh.family_of(world["periods"]),
    )
    result = mf.run_mask_family_test(excesses.blocks, seed=_seed(6_959), exploratory_reason=REASON)
    doc = e2e["docs"][carrier]
    entry = doc["mask_family"]
    assert entry["undefined"] is None and entry["demoted"] is None
    # Every egg of the pseudo-archive varies in every window: no pair is left out (amendment
    # 2026-12-06, eighth entry), and the entry says so.
    assert entry["pairs_left_out"] == excesses.pairs_left_out == 0
    assert entry["verdict"] == result.verdict.value
    assert (entry["sign_tier"], entry["p"]) == (result.sign_tier, result.p_value)
    assert entry["result"] == _as_json({**asdict(result), "verdict": result.verdict.value})
    assert doc["phase5_record"] == {
        "path": str(world["phase5"][phase5_carrier].resolve()),
        "sha256": hashlib.sha256(world["phase5"][phase5_carrier].read_bytes()).hexdigest(),
        "carrier": phase5_carrier,
    }


def _appendix_a(parameter: str) -> int:
    """Appendix A's value for ``parameter``, a count, read from the pre-registration's table."""
    text = (Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md").read_text(
        encoding="utf-8"
    )
    appendix = text[text.index("## Appendix A") :]
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in appendix.splitlines()
        if line.startswith(f"| {parameter} |")
    ]
    assert len(rows) == 1, rows
    return int(rows[0][2].replace(",", ""))


def test_each_bootstrap_draws_its_section_s_count_on_either_rule(e2e: dict[str, Any]) -> None:
    """Spied through the driver (round 8, K1). Oracle: Appendix A's "Paired bootstrap resamples",
    B_bs = 5,000, for §6.9.1's and §6.9.3's paired bootstrap at both levels, on either rule
    (§6.9.1, §6.9.3; the run drew 10,000 until 2026-12-08), and for the central rule's depth
    facets at L = 4 and L = 6, which read the verdict's resamples (amendment 2026-12-08,
    twenty-eighth entry); 10,000 for §6.9.5's and §6.9.6's, the run's own, since neither section
    nor Appendix A locks a count."""
    b_bs = _appendix_a("Paired bootstrap resamples")
    assert b_bs == 5_000 == br.B_BS
    assert _appendix_a("Battery MMD permutations") == 10_000 == br.B_TIMING
    for carrier in ("period", "central"):
        boots = e2e["boots"][carrier]
        # §6.9.1 and §6.9.3, each at α and α/4 (and the central rule's three reported readings,
        # and its two facet depths).
        assert len(boots["stratified"]) == (4 if carrier == "period" else 14)
        assert set(boots["stratified"]) == {b_bs}
        assert boots["day_of_week"] == [10_000, 10_000] and boots["spectral"] == [10_000]


def test_each_rule_reads_families_at_k_s_eggs_a_family_an_event(
    e2e: dict[str, Any], world: dict[str, Any]
) -> None:
    raised = _k(world)["battery"]["minimums"]["eggs_per_family_per_event"]
    # The period run's accumulator; the central run's data and its depth facets' data.
    assert e2e["eggs"] == [raised, raised, raised]


class TestTheRecord:
    def test_k_s_battery_values_are_echoed_as_the_file_holds_them(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        k = _k(world)
        for doc in e2e["docs"].values():
            assert doc["registered"] == {
                "c_phi": k["c_phi"],
                "minimums": k["battery"]["minimums"],
                "surviving_tests": k["battery"]["surviving_tests"],
                "fallback_adopted": k["battery"]["fallback_adopted"],
                "joint_false_positive_rate": k["battery"]["joint_false_positive_rate"],
            }

    def test_every_input_is_named_by_the_sha256_of_its_bytes(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        def sha(path: Path) -> str:
            return hashlib.sha256(Path(path).read_bytes()).hexdigest()

        for carrier, doc in e2e["docs"].items():
            assert doc["phase3_record"] == {
                "path": str(world["phase3"][carrier].resolve()),
                "sha256": sha(world["phase3"][carrier]),
                "carrier": carrier,
                "carrying_half": "flip",
            }
            inputs = doc["inputs"]
            assert inputs["auxiliary"] == {
                name: {
                    "path": str(Path(f).resolve()),
                    "sha256": sha(f),
                    "frozen": sha(f),
                    "failure": None,
                }
                for name, f in world["files"].items()
            }
            assert inputs["auxiliary_failures"] == {} and inputs["coding_note"] is None
            assert doc["registry"]["sha256"] == sha(world["registry_file"])
            # §4.2 (the owner's decision of 2026-12-08, item 25 (a)): the world's 900 s events, an
            # hour or a day apart, register no window twice and overlap none.
            assert doc["window_sharing"] == {
                "read_once": [],
                "partial_overlaps": [],
                "period_tiles": {"read_once": [], "partial_overlaps": []},
            }

    def test_kappa_is_reported_from_the_two_raters_sheets(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        # By hand: the sheets differ on event 2 alone of 14, so p_o = 13/14; and κ is the raters',
        # not the locked coding's against either (which would read another value).
        # κ is exact (round 10, I4); the record reports it as a float.
        want = float(cohens_kappa(world["first_coding"], world["second_coding"]))
        assert want != cohens_kappa(world["coding"], world["second_coding"])
        # The world's events are all the main set's, so §9.4's κ, on the tuning set, reads none.
        assert br.tuning_event_ids(world["registry"]) == []
        for doc in e2e["docs"].values():
            kappa = doc["inputs"]["kappa"]
            assert kappa["all_coded"] == {"events": 14, "kappa": want, "undefined": None}
            assert kappa["tuning_set"]["events"] == 0 and kappa["tuning_set"]["kappa"] is None
            # §6.9.3: the second rater's model, and its limit beside κ.
            assert kappa["second_rater"] == SECOND_RATER

    def test_the_entries_read_k_s_surviving_tests_and_level(
        self, e2e: dict[str, Any], world: dict[str, Any]
    ) -> None:
        # K here: §6.9.1, §6.9.3 and §6.9.4 survive, no fallback.
        for doc in e2e["docs"].values():
            primary = doc["primary"]
            assert primary["population_density"]["verdicts"] is None
            assert "§9.4" in primary["population_density"]["demoted"]
            for test in ("device_family", "event_category", "timing_archive"):
                assert set(primary[test]["verdicts"]) == {"0.05"}
                assert (
                    primary[test]["verdicts"]["0.05"] == doc["evaluation"]["levels"]["0.05"][test]
                )
            assert primary["timing_archive"]["p"] == doc["evaluation"]["timing_p"]
            # §6.9.4's statistic is the joint statistic, not its p (round 9, K2).
            joint = doc["evaluation"]["timing_report"]["joint"]
            assert primary["timing_archive"]["statistic"] == joint["linear_statistic"]
            assert joint["linear_statistic"] != joint["linear_p"]
            for test in ("device_family", "event_category"):
                assert primary[test]["statistic"] == doc["evaluation"][f"{test}_mmd2"]

    def test_the_composer_reads_the_record_the_driver_writes(
        self, e2e: dict[str, Any], world: dict[str, Any], tmp_path: Path
    ) -> None:
        """The seam: each rule's record, with the fields a real run writes differently set as it
        writes them, passes the main-set composer's audit against the K it ran on, and parses to
        the verdicts the driver recorded: each of the four at α as its evaluation reads it, §6.9.2
        demoted (K here leaves it out), and §6.9.9's as its entry states it."""
        registered = load_registered(world["registered"])
        for carrier, recorded in e2e["docs"].items():
            doc = json.loads(json.dumps(recorded))
            doc.update(
                synthetic_stand_in=False,
                phase1_verdict={"sha256": "d" * 64, "git_commit": "c" * 40},
                phase1_cleaning={"primary": {"record_sha256": "e" * 64, "arm": "primary"}},
                span={"first_day": "2000-01-01", "last_day": "2015-12-31"},
                registry={
                    "path": "/data/raw/pred_formal.html",
                    "sha256": REGISTRY_SNAPSHOT_SHA256,
                },
                era_check=recs.era_decision(tmp_path / carrier),
            )
            doc["provenance"]["exploratory_reason"] = None
            assert mso.battery_record_failures(doc, registered=registered) == []
            # Its §10 checks are held to R's manifest (round 8, S4): this run's, the world's, ties;
            # the repository's freezes none of the world's planted files, and refuses it.
            surviving = registered.battery.surviving_tests
            ran_on = aux.read_manifest(world["manifest"])
            assert mso.battery_manifest_failures(doc, ran_on, surviving_tests=surviving) == []
            repository = aux.read_manifest(aux.DEFAULT_MANIFEST_PATH)
            assert mso.battery_manifest_failures(doc, repository, surviving_tests=surviving)
            reading = mso.read_battery_record(doc, registered=registered)
            assert (reading.carrier, reading.carrying_half) == (carrier, "flip")
            assert reading.phase3_record_sha256 == recorded["phase3_record"]["sha256"]
            assert reading.phase5_carrier == recorded["phase5_record"]["carrier"]
            verdicts = mso.battery_verdicts(reading, 0.05)
            at_alpha = recorded["evaluation"]["levels"]["0.05"]
            for test in ("device_family", "event_category", "timing_archive"):
                assert getattr(verdicts, test) is Coordinate(at_alpha[test])
            assert verdicts.population_density is Coordinate.DEMOTED
            assert verdicts.mask_family.value == recorded["mask_family"]["verdict"]
            # §12.1's ledger reads §6.9.5 under both schemes and §6.9.6 as the run wrote them, and
            # each test it left out with the reason it wrote (the owner's decision of 2026-12-06).
            exploratory = recorded["exploratory"]
            assert reading.day_of_week is not None and reading.spectral_band is not None
            assert {s: _as_json(asdict(r)) for s, r in reading.day_of_week.items()} == (
                _as_json(exploratory["§6.9.5"]["schemes"])
            )
            assert _as_json(asdict(reading.spectral_band)) == _as_json(
                exploratory["§6.9.6"]["result"]
            )
            assert (reading.day_of_week_refused, reading.spectral_band_refused) == (None, None)
            mask_demoted = recorded["mask_family"]["demoted"]
            assert reading.left_out == {
                "§6.9.2": recorded["primary"]["population_density"]["demoted"],
                **({} if mask_demoted is None else {"§6.9.9": mask_demoted}),
            }

    def test_the_run_states_its_kind_its_seeds_and_what_it_did_not_read(
        self, e2e: dict[str, Any]
    ) -> None:
        for doc in e2e["docs"].values():
            assert (doc["synthetic_stand_in"], doc["phase1_verdict"]) == (True, None)
            assert doc["span"] == {"first_day": FIRST.isoformat(), "last_day": LAST.isoformat()}
            provenance = doc["provenance"]
            assert provenance["streams"] == {
                "boot": 6_951,
                "timing": 6_952,
                "mask": 6_959,
                "day_of_week": 6_955,
                "spectral": 6_956,
            }
            assert (provenance["root_seed"], provenance["exploratory_reason"]) == (RNG_SEED, REASON)
            assert set(doc["not_run"]) == {"§6.9.7", "§6.9.8"}
            assert (doc["schema_version"], doc["control_id"]) == (11, br.CONTROL_ID)


# --------------------------------------------------------------------- guards before reading


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch, world: dict[str, Any]) -> Iterator[Any]:
    """The script with its first archive read raising :class:`_ReachedError`."""
    module = _job()
    _setup(monkeypatch, module, world)

    def reached(*a: Any, **kw: Any) -> Any:
        raise _ReachedError

    monkeypatch.setattr(module, "load_event_registry", reached)
    monkeypatch.setattr(module, "build_archive_index", reached)
    monkeypatch.setattr(module, "prepare_phase3", reached)
    _era_released(module, monkeypatch)
    yield module


def _unheld(module: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    def unheld(*a: Any, **kw: Any) -> Any:
        raise AssertionError("the hold was asked")

    monkeypatch.setattr(module, "admit_archive_run", unheld)


class TestTheGuardsBeforeTheArchive:
    def test_the_unchanged_inputs_reach_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        with pytest.raises(_ReachedError):
            held.main(_argv(world, tmp_path / "out"))

    def test_an_existing_record_is_refused_before_anything_is_read(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        out = tmp_path / "out"
        out.mkdir()
        (out / br.RECORD_FILE).write_text("{}", encoding="utf-8")

        def unread(path: Path) -> Any:
            raise AssertionError("the egg-host file was read")

        monkeypatch.setattr(eh, "read_locked", unread)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, out))
        assert refused.value.code not in (0, None, 3)

    def test_a_manifest_that_is_not_the_datasets_is_refused_before_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        foreign = tmp_path / "manifest.yaml"
        foreign.write_text(yaml.safe_dump({"raster": None}), encoding="utf-8")
        _unheld(held, monkeypatch)
        for manifest in (foreign, tmp_path / "absent.yaml"):
            with pytest.raises(SystemExit) as refused:
                held.main(_argv(world, tmp_path / "out", auxiliary_manifest=manifest))
            assert refused.value.code not in (0, None, 3)

    def test_the_repository_s_manifest_is_read_by_default(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        read: list[Path] = []
        real = aux.read_manifest

        def seen(path: Path) -> dict[str, str | None]:
            read.append(path)
            return real(path)

        monkeypatch.setattr(aux, "read_manifest", seen)
        # The repository's freezes none of the planted files: each fails, none is refused.
        with pytest.raises(_ReachedError):
            held.main(_argv(world, tmp_path / "out", auxiliary_manifest=None))
        assert read == [aux.DEFAULT_MANIFEST_PATH]

    def test_a_frozen_egg_host_file_the_reader_cannot_read_is_refused_before_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A file that passed its hash and is not in the locked columns is a defect to see, not
        §10's contingency: the frozen bytes are the ones the reader fails on."""
        bad = tmp_path / "egghosts.csv"
        text = Path(world["egghosts"]).read_text(encoding="utf-8")
        bad.write_text(text.replace("device_family", "family", 1), encoding="utf-8")
        manifest = _manifest(tmp_path / "m.yaml", {**world["files"], "egghosts": bad})
        _unheld(held, monkeypatch)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", egghosts=bad, auxiliary_manifest=manifest))
        assert refused.value.code not in (0, None, 3)

    @pytest.mark.parametrize("left", ["coding_locked", "coding_first", "coding_second"])
    def test_a_coding_file_left_out_of_the_three_is_refused_before_the_hold(
        self,
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        left: str,
    ) -> None:
        _unheld(held, monkeypatch)
        without: dict[str, Any] = {left: None}
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", **without))
        assert refused.value.code not in (0, None, 3)

    NONE: ClassVar[dict[str, Any]] = dict.fromkeys(
        ("coding_locked", "coding_first", "coding_second")
    )

    def test_no_coding_is_refused_where_one_is_frozen_and_k_keeps_section_6_9_3(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _unheld(held, monkeypatch)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", **self.NONE))
        assert refused.value.code not in (0, None, 3)

    def test_no_coding_reaches_the_archive_where_k_demoted_section_6_9_3(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        argv = _argv(world, tmp_path / "out", registered=world["registered_demoted"], **self.NONE)
        with pytest.raises(_ReachedError):
            held.main(argv)

    def test_no_coding_reaches_the_archive_where_none_is_frozen(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        """§10, not a refusal: a coding never frozen cannot be obtained, and §6.9.3 is demoted."""
        manifest = _manifest(tmp_path / "m.yaml", world["files"], event_category=None)
        argv = _argv(world, tmp_path / "out", auxiliary_manifest=manifest, **self.NONE)
        with pytest.raises(_ReachedError):
            held.main(argv)

    def test_a_phase5_record_of_another_kind_is_refused_before_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        doc["synthetic_stand_in"] = False
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase5_record=other))
        assert refused.value.code not in (0, None, 3)

    def test_a_phase5_record_at_other_registered_values_is_refused_before_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        other = replace(CONFIG5, B=100)
        monkeypatch.setattr(p5.Phase5Config, "from_registered", staticmethod(lambda values: other))
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out"))
        assert refused.value.code not in (0, None, 3)

    def test_a_phase5_record_whose_carrier_is_neither_rule_is_refused_before_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        doc["primary"]["reading"]["carrier"] = "combined"
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase5_record=other))
        assert refused.value.code not in (0, None, 3)

    def test_a_phase5_record_naming_no_carrier_reaches_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        """Amendment 2026-12-10, second entry (round 3, I1): a Phase 5 with neither reading run
        names no carrier, and the battery runs beside it. The mirror of the refusal above."""
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        doc["primary"]["reading"]["carrier"] = None
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(_ReachedError):
            held.main(_argv(world, tmp_path / "out", phase5_record=other))

    @pytest.mark.parametrize(
        ("where", "spelled"),
        [(("synthetic_stand_in",), 1), (("provenance", "config", "B"), 99.0)],
        ids=["kind-as-int", "count-as-float"],
    )
    def test_a_phase5_record_whose_values_are_spelled_as_another_type_is_refused_before_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path, where: tuple[str, ...], spelled: Any
    ) -> None:
        """The record's values are read by type as well as by value (2026-12-06, the battery run's
        own parsing): this dry run's kind spelled ``1`` for ``True``, and Phase 5's B, a count,
        spelled ``99.0`` for ``99``. Python's ``==`` reads each as the value it spells, and the
        record as this run's. The mirror is :meth:`test_the_unchanged_inputs_reach_the_archive`."""
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        node = doc
        for key in where[:-1]:
            node = node[key]
        assert node[where[-1]] == spelled and type(node[where[-1]]) is not type(spelled)
        node[where[-1]] = spelled
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", phase5_record=other))
        assert refused.value.code not in (0, None, 3)

    def test_a_real_run_without_a_releasing_verdict_exits_3_before_the_phase3_record(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("the Phase-3 record was read before the hold")

        monkeypatch.setattr(sr, "read_carrying_reading", unread)
        monkeypatch.setattr(held, "start_state", lambda _driver: "c" * 40)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", "--real"))
        assert refused.value.code == held.ORDER_REFUSED == 3

    def test_a_real_run_from_a_dirty_tree_is_refused_before_the_hold(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("src/ is dirty")

        monkeypatch.setattr(held, "start_state", dirty)
        _unheld(held, monkeypatch)
        with pytest.raises(SystemExit) as refused:
            held.main(_argv(world, tmp_path / "out", "--real", phase1_verdict="v"))
        assert refused.value.code not in (0, None, 3)


class TestTheArchiveIsTheCleaningTheVerdictNames:
    """A released real run reads the cleaning its Phase-1 verdict reproduced on (2026-12-06).

    Through the script's ``main``, the hold and the reading real
    (:func:`gcpsig.acquisition.phase1_run.require_reproduced` on a verdict written at the run's
    commit, :func:`~gcpsig.acquisition.phase1_run.read_released_cleaning` on the archive), the
    archive Phase 1's primary cleaning at that commit as Phase 1 leaves it
    (:func:`tests.acquisition.phase1_days.write_primary_cleaning`), and the verdict naming its
    record by sha256, the field ``reproduce`` names it by. The records the run reads are the dry
    ones made real and released on that hold. Each case breaks one thing, and the run stops before
    the archive's first read with the driver's refusal (a message, status 1), not the hold's 3,
    writing nothing; its mirror reaches the read. Oracle: the record's sha256 hashed here.
    """

    COMMIT = "c" * 40

    def _argv(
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
        records = {}
        for name, path in (
            ("phase3", world["phase3"]["period"]),
            ("phase5", world["phase5"][PHASE5_CARRIER["period"]]),
        ):
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc.update(synthetic_stand_in=False, phase1_verdict=hold)
            doc["provenance"]["import_manifest"]["clean"] = True
            records[name] = tmp_path / f"{name}_record.json"
            records[name].write_text(json.dumps(doc), encoding="utf-8")
        argv = _argv(
            world,
            tmp_path / "out",
            "--real",
            processed=archive,
            phase1_verdict=verdict,
            phase3_record=records["phase3"],
            phase5_record=records["phase5"],
        )
        return archive, verdict, argv

    def test_the_cleaning_the_verdict_names_reaches_the_archive(
        self, held: Any, world: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(held, "start_state", lambda _driver: self.COMMIT)
        _, _, argv = self._argv(world, tmp_path)
        with pytest.raises(_ReachedError):
            held.main(argv)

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
        self,
        held: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        broken: str,
    ) -> None:
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD

        monkeypatch.setattr(held, "start_state", lambda _driver: self.COMMIT)
        archive, _, argv = self._argv(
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
            held.main(argv)
        assert isinstance(refused.value.code, str)
        assert not (tmp_path / "out").exists()

    def test_a_dry_run_reads_no_record(
        self, held: Any, world: dict[str, Any], tmp_path: Path
    ) -> None:
        """The suite's pseudo-archive has no clean record: a dry run reaches it
        (:meth:`TestTheGuardsBeforeTheArchive.test_the_unchanged_inputs_reach_the_archive` too)."""
        from gcpsig.acquisition.phase1_run import CLEAN_RECORD

        assert not (Path(world["archive"]) / CLEAN_RECORD).exists()
        with pytest.raises(_ReachedError):
            held.main(_argv(world, tmp_path / "out"))


# ----------------------------------------------------------------------- guards after reading


@pytest.fixture
def prepared_once(
    e2e: dict[str, Any], world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> Any:
    """The script with the end-to-end run's prepare standing in for its own, and a real run's era
    hold released (:data:`ERA_RELEASED`)."""
    module = _job()
    _setup(monkeypatch, module, world)
    monkeypatch.setattr(module, "prepare_phase3", lambda *a, **kw: e2e["prepared"])
    _era_released(module, monkeypatch)
    return module


class TestTheGuardsAfterTheArchive:
    def test_section_6_9_2_s_regressor_is_read_for_the_units_its_windows_are_credited_to(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Round 8, R3. Oracle: §6.9.2 regresses each unit's Δ, its windows credited by
        :func:`eh.site_of`, on that unit's population; a unit with no regressor is left out. The
        unit is changed here at its one definition (each egg sited a degree north, the raster's
        cell, so each site stays at a cell's centre and has population within every radius), as a
        refinement of the unit would change it: the regressor the run hands §6.9.2 is keyed by the
        units the windows are credited to, every one of them. Until 2026-12-08 the driver re-typed
        the key from the periods' fields, so such a change left every unit without a regressor."""

        def north(egg: int, period: eh.Period | None) -> eh.EggSite | None:
            if period is None or period.latitude is None or period.longitude is None:
                return None
            return (egg, period.latitude + 1.0, period.longitude)

        monkeypatch.setattr(eh, "_unit", north)
        handed: dict[str, Any] = {}
        real = br.run_primary

        def spy(*a: Any, **kw: Any) -> Any:
            handed.update(kw)
            return real(*a, **kw)

        monkeypatch.setattr(br, "run_primary", spy)
        assert prepared_once.main(_argv(world, tmp_path / "out")) == 0
        when = datetime(FIRST.year, FIRST.month, FIRST.day, tzinfo=UTC)
        credited = {handed["site_of"](egg, when) for egg in HOSTS}
        assert credited == {(egg, lat + 1.0, lon) for egg, (_, lat, lon) in HOSTS.items()}
        for radius in (50.0, 100.0, 200.0):
            assert set(handed["log_pop"][radius]) == credited

    def test_a_central_record_whose_statistic_the_battery_does_not_rebuild_is_refused(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
    ) -> None:
        """Round 8, R4. Oracle: where the central rule carries, §6.9.1 and §6.9.3 stratify Test A's
        central contrast and §7.7 attributes its rejection by them, so the battery's network
        stratum is that contrast and its MMD² the Phase-3 record's statistic, which Phase 3's own
        grid computes (:func:`_test_a_central`). The written run's record carries it; a record
        stating another statistic (the planted 2.5e-6) is refused, and nothing is written. Until
        2026-12-08 nothing compared the two, so a battery built on another contrast was written."""
        statistic = e2e["test_a_central"]
        assert e2e["docs"]["central"]["evaluation"]["network_mmd2"] == statistic
        untied = json.loads(world["phase3"]["untied"].read_text(encoding="utf-8"))
        assert untied["test_a_decision"]["statistic"] != statistic
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(
                _argv(world, out, carrier="central", phase3_record=world["phase3"]["untied"])
            )
        assert refused.value.code not in (0, None, 3)
        assert not (out / br.RECORD_FILE).exists()

    def test_a_period_record_whose_statistic_the_battery_does_not_rebuild_is_refused(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        period_apart: pb.PeriodAccumulator,
        tmp_path: Path,
    ) -> None:
        """Round 9, the behaviour lens's lead. Oracle: where the period rule carries, §6.9.1 and
        §6.9.3 stratify its carrying half (§6.9, amendment 2026-11-26, second entry), so the
        battery's network stratum is that half and its statistic the Phase-3 record's, which
        Phase 3's own rule computes on its blocks (:func:`_test_a_period`, the flip half the
        planted records carry). The written run's record carries it within the tie's tolerance;
        a record stating another statistic (the planted 2.5e-6) is refused, and nothing is
        written. Until 2026-12-09 only the central reading was tied.

        The tie is read in the carrying half's unit (:func:`pb.period_term_scale` on the tiles
        built apart, :func:`period_apart`): a record off by the geometric mean of the two halves'
        tolerances is within the sign-keeping half's and outside the carrying sign-flipping
        half's, so it is refused, and a tie read on the wrong half would pass it."""
        statistic = _test_a_period(world["blocks"])
        recorded = e2e["docs"]["period"]["evaluation"]["network_keep"]
        assert recorded == pytest.approx(statistic, rel=1e-9, abs=0.0)
        untied = json.loads(world["phase3"]["untied_period"].read_text(encoding="utf-8"))
        assert untied["test_a_decision"]["statistic"] != pytest.approx(statistic, rel=1e-3)
        out = tmp_path / "out"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(
                _argv(world, out, carrier="period", phase3_record=world["phase3"]["untied_period"])
            )
        assert refused.value.code not in (0, None, 3)
        assert not (out / br.RECORD_FILE).exists()
        network = period_apart.network(_k(world)["c_phi"])
        keep, flip = pb.period_term_scale(network, "keep"), pb.period_term_scale(network, "flip")
        assert keep > 16 * flip
        near = _phase3_record(
            tmp_path / "near",
            "period",
            tuple(world["blocks"].event_ids),
            world["registry_file"],
            statistic=statistic + br.NETWORK_TIE_RTOL * math.sqrt(keep * flip),
        )
        out = tmp_path / "out-near"
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(_argv(world, out, carrier="period", phase3_record=near))
        assert refused.value.code not in (0, None, 3)
        assert not (out / br.RECORD_FILE).exists()

    def test_the_record_states_section_9_4_s_kappa_beside_the_whole_sheet_s_and_the_limit(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Round 8, S2. Oracle: §9.4, κ "is computed on the tuning-set events" and κ < 0.6 demotes
        §6.9.3 (the lock's κ, ``scripts/study1_battery_lockin.py``'s ``coding_of``), computed here
        from its definition. The world's archive holds main-set events only, so the plan's
        tuning set is stood in by events 1 to 7, through the reader the driver calls, which is
        shown the run's registry. Event 2, where the sheets differ, is among them, so the two κ
        differ. Until 2026-12-08 the record stated only the whole sheet's, as "κ".

        §9.4's κ reads a window two tuning events register identically once (the owner's decision
        of 2026-12-09, item 3 (a)): the plan's copies are stood in too, event 8 read through
        event 2 and event 11 through event 5, through the reader the driver calls. κ reads
        neither copy, and each is stated with whether each rater coded it as they coded the event
        reading its window: by hand from the sheets, which code e as CATEGORIES[e % 3] but for the
        second rater's event 2, so 8 and 2 alike for the first rater only, 11 and 5 for both.

        Beside them, the second rater's model and its limit, which §6.9.3 has the report state
        beside κ (amendment 2026-12-05, third entry; :data:`SECOND_RATER`)."""
        seen: list[Any] = []
        tuning = [1, 2, 3, 4, 5, 6, 7]
        copies = [{"event": 8, "read_by": 2}, {"event": 11, "read_by": 5}]

        def plan_tuning(registry: Any) -> list[int]:
            seen.append(registry)
            return tuning

        def plan_copies(registry: Any) -> list[dict[str, int]]:
            seen.append(registry)
            return copies

        monkeypatch.setattr(br, "tuning_event_ids", plan_tuning)
        monkeypatch.setattr(br, "tuning_read_once", plan_copies)
        assert prepared_once.main(_argv(world, tmp_path / "out")) == 0
        doc = json.loads((tmp_path / "out" / br.RECORD_FILE).read_text(encoding="utf-8"))
        first, second = world["first_coding"], world["second_coding"]
        lock = float(cohens_kappa({e: first[e] for e in tuning}, {e: second[e] for e in tuning}))
        whole = float(cohens_kappa(first, second))
        assert lock != whole
        assert len(seen) == 2 and all(r is world["registry"] for r in seen)
        assert doc["inputs"]["kappa"] == {
            "tuning_set": {
                "events": 7,
                "kappa": lock,
                "undefined": None,
                "read_once": [
                    {"event": 8, "read_by": 2, "coded_alike": {"first": True, "second": False}},
                    {"event": 11, "read_by": 5, "coded_alike": {"first": True, "second": True}},
                ],
            },
            "all_coded": {"events": 14, "kappa": whole, "undefined": None},
            "second_rater": SECOND_RATER,
        }

    def test_beside_a_phase5_with_no_carrier_section_6_9_9_reads_no_window_and_the_rest_run(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Amendment 2026-12-10, second entry (the owner's decision of 2026-12-10 on round 3's I1):
        beside a Phase 5 with neither reading run, whose record names no carrier, §6.9.9 has no
        windows and its entry reads "no reading: Phase 5 has no carrying reading", recorded as a
        failed egg-host file's is; §6.9.1–§6.9.4 read nothing of Phase 5 and run as usual. Oracle:
        the end-to-end period run, whose Phase-5 record is this one with its carrier named: every
        primary entry and the evaluation are that run's, and §6.9.9's entry is the no-reading
        entry typed by hand. No excess is built: ``mask_family_excesses`` reads only a rule's
        windows. Until 2026-12-10 the run refused such a record and wrote nothing."""
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        doc["primary"]["reading"]["carrier"] = None
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")

        def never(*a: Any, **kw: Any) -> Any:
            raise AssertionError("§6.9.9's excesses built beside a Phase 5 with no carrier")

        monkeypatch.setattr(br, "mask_family_excesses", never)
        assert prepared_once.main(_argv(world, tmp_path / "out", phase5_record=other)) == 0
        record = json.loads((tmp_path / "out" / br.RECORD_FILE).read_text(encoding="utf-8"))
        assert record["phase5_record"] == {
            "path": str(other.resolve()),
            "sha256": hashlib.sha256(other.read_bytes()).hexdigest(),
            "carrier": None,
        }
        assert record["mask_family"] == {
            "section": "§6.9.9",
            "verdict": "demoted",
            "demoted": "no reading: Phase 5 has no carrying reading",
            "undefined": None,
            "n_events": None,
            "pairs_left_out": None,
        }
        carried = e2e["docs"]["period"]
        assert carried["phase5_record"]["carrier"] == "central"
        assert record["primary"] == carried["primary"]
        assert record["evaluation"] == carried["evaluation"]
        assert record["reading"] == carried["reading"]

    @pytest.mark.parametrize("field", ["events", "period_events"])
    def test_a_phase5_record_whose_events_no_rebuild_gives_is_refused_before_a_window(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        field: str,
    ) -> None:
        """Round 8, C4. Oracle: §6.9.9 reads the windows "of the Phase-5 reading that carried", so
        a record whose matched events, or whose period-rule events, are not the ones Phase 5's
        match rebuilds here was not written on this archive by this code. The record's own events
        are reordered (matches and blocks are read in order); every other field is the world's,
        which the end-to-end runs read. Refused once the matches are rebuilt and before any window
        is read. Until 2026-12-08 the battery read neither field and ran on such a record."""
        doc = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        assert len(doc[field]) > 1
        doc[field] = list(reversed(doc[field]))
        other = tmp_path / "phase5_record.json"
        other.write_text(json.dumps(doc), encoding="utf-8")

        def reached(*a: Any, **kw: Any) -> Any:
            raise _ReachedError

        monkeypatch.setattr(br, "build_window", reached)
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(_argv(world, tmp_path / "out", phase5_record=other))
        assert refused.value.code not in (0, None, 3)
        assert not (tmp_path / "out" / br.RECORD_FILE).exists()

    def test_period_blocks_that_are_not_the_phase3_record_s_events_are_refused(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        prepared = e2e["prepared"]
        moved = replace(
            prepared, period=replace(prepared.period, event_ids=prepared.period.event_ids[::-1])
        )
        monkeypatch.setattr(prepared_once, "prepare_phase3", lambda *a, **kw: moved)
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(_argv(world, tmp_path / "out"))
        assert refused.value.code not in (0, None, 3)
        assert not (tmp_path / "out" / br.RECORD_FILE).exists()

    def test_a_headline_event_outside_the_period_reading_is_coded_or_demotes_section_6_9_3(
        self,
        prepared_once: Any,
        e2e: dict[str, Any],
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """§6.9.5 reads every headline event's category, carrier or not. The period rule leaves
        out an event with fewer than five weeks or no kept position, so a headline event can be
        outside its reading; the coding is held to it too, and a coding that leaves it out fails
        §6.9.3's check: §10 demotes §6.9.3, §6.9.5 reports no composition, the run goes on. Here a
        headline match under an event id (99) neither the period blocks nor the coding hold."""
        prepared = e2e["prepared"]
        planned, match = prepared.headline_matched[0]
        extra = (replace(planned, event_id=99), match)
        assert 99 not in prepared.period.event_ids
        more = replace(prepared, headline_matched=(*prepared.headline_matched, extra))
        monkeypatch.setattr(prepared_once, "prepare_phase3", lambda *a, **kw: more)
        assert prepared_once.main(_argv(world, tmp_path / "out")) == 0
        doc = json.loads((tmp_path / "out" / br.RECORD_FILE).read_text(encoding="utf-8"))
        failure = doc["inputs"]["auxiliary_failures"]["event_category"]
        assert "[99]" in failure
        assert failure in doc["primary"]["event_category"]["demoted"]
        assert doc["primary"]["event_category"]["verdicts"] is None
        assert doc["exploratory"]["§6.9.5"]["composition"] is None

    @pytest.mark.parametrize("tree", ["moved", "unmoved"])
    def test_a_real_run_whose_tree_moved_writes_no_record(
        self,
        prepared_once: Any,
        world: dict[str, Any],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        tree: str,
    ) -> None:
        """Mirror (``unmoved``): the same real run writes its record, naming the Phase-1 verdict
        and, by arm, the cleaning it read as the reading returned it (2026-12-06)."""
        asked: list[str] = []

        def moved(commit: str, driver: Path) -> None:
            asked.append(commit)
            if tree == "moved":
                raise RuntimeError("src/ moved")

        doc = json.loads(world["phase3"]["period"].read_text(encoding="utf-8"))
        monkeypatch.setattr(prepared_once, "start_state", lambda _driver: "c" * 40)
        monkeypatch.setattr(prepared_once, "admit_archive_run", lambda *a, **kw: dict(HOLD))
        monkeypatch.setattr(
            prepared_once, "read_released_cleaning", lambda *a, **kw: dict(CLEANING)
        )
        monkeypatch.setattr(
            sr,
            "read_carrying_reading",
            lambda *a, **kw: sr.CarryingReading(
                carrier="period",
                carrying_half="flip",
                period_event_ids=tuple(doc["period_rule"]["event_ids"]),
                # The record's own statistic, Test A's on the world's blocks, which the battery's
                # period network stratum is tied to (round 9).
                statistic=float(doc["test_a_decision"]["statistic"]),
                path=str(world["phase3"]["period"]),
                sha256="e" * 64,
            ),
        )
        phase5 = json.loads(world["phase5"]["central"].read_text(encoding="utf-8"))
        monkeypatch.setattr(
            br,
            "read_phase5_carrier",
            lambda *a, **kw: sr._phase5_carrier(
                phase5, path=str(world["phase5"]["central"]), sha256="f" * 64
            ),
        )
        monkeypatch.setattr(prepared_once, "unmoved", moved)
        argv = _argv(world, tmp_path / "out", "--real", phase1_verdict="v")
        if tree == "unmoved":
            assert prepared_once.main(argv) == 0
            record = json.loads((tmp_path / "out" / br.RECORD_FILE).read_text(encoding="utf-8"))
            assert record["phase1_verdict"] == HOLD and record["synthetic_stand_in"] is False
            assert record["phase1_cleaning"] == {"primary": CLEANING}
            # The era decision its era hold released it on (amendment 2026-12-06, fourth entry).
            assert record["era_check"] == ERA_RELEASED.record
            assert asked == ["c" * 40]
            return
        with pytest.raises(SystemExit) as refused:
            prepared_once.main(argv)
        assert refused.value.code not in (0, None, 3)
        assert asked == ["c" * 40]
        assert not (tmp_path / "out" / br.RECORD_FILE).exists()


# ----------------------------------------------------------------------- §10: only its readers

#: Each failure run: the rule that carries, the dataset that fails, and how (the manifest's frozen
#: value for it, or a locked coding that is not the sheets' reconciliation, frozen as it is).
FAILURES: dict[str, tuple[str, str]] = {
    "raster": ("period", "raster"),
    "egghosts-period": ("period", "egghosts"),
    "egghosts-central": ("central", "egghosts"),
    "locked-hash": ("period", "event_category"),
    "locked-not-reconciled": ("central", "event_category"),
    "coding-never-frozen": ("period", "event_category"),
}
#: The primary tests each dataset is read by, written out from §6.9's "Auxiliary data" paragraphs.
READ_BY: dict[str, set[str]] = {
    "raster": {"population_density"},
    "egghosts": {"device_family", "population_density", "mask_family"},
    "event_category": {"event_category"},
}


@pytest.fixture(scope="module")
def failed(e2e: dict[str, Any], world: dict[str, Any]) -> dict[str, Any]:
    """The driver end to end once per failure, the end-to-end run's prepare standing in for its
    own, and the failed dataset's reader made to fail loudly if it is called: its record."""
    module = _job()
    tmp = world["tmp"]
    unreconciled = _sheet(
        tmp / "unreconciled.csv", {**world["coding"], 2: world["first_coding"][2]}
    )
    docs: dict[str, Any] = {}
    for case, (carrier, dataset) in FAILURES.items():
        change: dict[str, Any] = {}
        files = dict(world["files"])
        frozen: dict[str, str | None] = {dataset: "0" * 64}
        if case == "locked-not-reconciled":
            files["event_category"], frozen = unreconciled, {}
            change["coding_locked"] = unreconciled
        if case == "coding-never-frozen":
            # Nothing frozen for the coding and none given: §10's "cannot be obtained".
            frozen = {"event_category": None}
            change |= dict.fromkeys(("coding_locked", "coding_first", "coding_second"))

        def unread(*a: Any, **kw: Any) -> Any:
            raise AssertionError("a dataset that failed its check was read")

        with pytest.MonkeyPatch.context() as mp:
            _setup(mp, module, world)
            mp.setattr(module, "prepare_phase3", lambda *a, **kw: e2e["prepared"])
            if dataset == "raster":
                mp.setattr(rasterio, "open", unread)
            if dataset == "egghosts":
                mp.setattr(eh, "read_locked", unread)
                mp.setattr(br, "mask_family_excesses", unread)
            if case in ("locked-hash", "coding-never-frozen"):
                mp.setattr(module, "read_coding_sheet", unread)
            manifest = _manifest(tmp / f"manifest-{case}.yaml", files, **frozen)
            out = tmp / f"failed-{case}"
            argv = _argv(world, out, carrier=carrier, auxiliary_manifest=manifest, **change)
            assert module.main(argv) == 0
        docs[case] = json.loads((out / br.RECORD_FILE).read_text(encoding="utf-8"))
    return docs


class TestAFailedDatasetDemotesOnlyItsReaders:
    """§10 as the owner read it on 2026-12-05: a dataset that cannot be obtained or fails its §11
    hash is not read, the tests that read it carry no verdict and §10's reason, and every other
    test's entry is the one the clean run wrote."""

    @pytest.mark.parametrize("case", list(FAILURES))
    def test_its_readers_are_demoted_and_every_other_entry_is_the_clean_run_s(
        self, failed: dict[str, Any], e2e: dict[str, Any], case: str
    ) -> None:
        carrier, dataset = FAILURES[case]
        doc, clean = failed[case], e2e["docs"][carrier]
        failure = doc["inputs"]["auxiliary_failures"]
        assert set(failure) == {dataset}
        readers = READ_BY[dataset]
        for test, entry in doc["primary"].items():
            if test in readers:
                assert entry["verdicts"] is None and entry["demoted"].count("§10") == 1
                assert failure[dataset] in entry["demoted"]
            else:
                assert entry == clean["primary"][test]
        if "mask_family" in readers:
            mask = doc["mask_family"]
            assert mask["verdict"] == "demoted" and "result" not in mask
            assert failure[dataset] in mask["demoted"]
        else:
            assert doc["mask_family"] == clean["mask_family"]
        assert doc["exploratory"]["§6.9.6"] == clean["exploratory"]["§6.9.6"]
        dow_now, dow_clean = doc["exploratory"]["§6.9.5"], clean["exploratory"]["§6.9.5"]
        assert dow_now["schemes"] == dow_clean["schemes"]
        if dataset == "event_category":
            assert (
                dow_now["composition"] is None and failure[dataset] in dow_now["composition_unread"]
            )
            assert doc["inputs"]["coding_note"]
        else:
            assert dow_now["composition"] == dow_clean["composition"]
        # κ is the sheets': none where they were not read, the clean run's wherever they were.
        if case in ("locked-hash", "coding-never-frozen"):
            assert doc["inputs"]["kappa"] is None
        else:
            assert doc["inputs"]["kappa"] == clean["inputs"]["kappa"] is not None

    def test_the_check_that_failed_is_in_the_record(self, failed: dict[str, Any]) -> None:
        for case, (_, dataset) in FAILURES.items():
            if case == "coding-never-frozen":
                # None was given, so none was checked; the failure is the run's own.
                assert dataset not in failed[case]["inputs"]["auxiliary"]
                assert "not frozen" in failed[case]["inputs"]["auxiliary_failures"][dataset]
                continue
            checked = failed[case]["inputs"]["auxiliary"][dataset]
            if case == "locked-not-reconciled":
                # Its hash passed; §6.9.3's own check failed it.
                assert checked["failure"] is None
                assert "reconciled" in failed[case]["inputs"]["auxiliary_failures"][dataset]
            else:
                assert checked["frozen"] == "0" * 64 and checked["failure"] is not None


def test_the_dates_are_the_pseudo_archive_s() -> None:
    assert (FIRST, LAST) == (date(2010, 1, 4), date(2010, 2, 14))
