r"""§9.5's sizing reach probe: the one step of §9.5's driver kept after §9.5's retirement.

**§9.5 is retired** (amendment 2026-12-08, seventh entry). E, §7.8-D2's roster-epoch count, is ten
by rule (:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNT`), K's writer composes it from that constant,
and the lock-in gate waits for no §9.5 verdict. §9.5 runs nothing. This driver's real run, its
pre-R pilot and its synthetic stand-in are removed with their steps (``place``, ``run``, the
calibration's ``compose``) and the plan kinds that drove them (``--real``, ``--pilot``,
``--synthetic-stand-in``); the real run's lock-in job
(``scripts/hpc/lockin/study1_e_calibration.pbs``) is withdrawn. What is kept is the sizing reach
probe the amendment rests on (``docs/phase6_diagnostics.md`` 2026-12-07, second entry), so that it
can be run again as it ran. Its harness is :mod:`gcpsig.controls.runners.e_calibration`.

**Reproduction routes.** Each dated measurement this driver made is re-derived at the commit it ran:

- the pilot (``docs/phase6_diagnostics.md`` 2026-12-07): the driver at ``f4801d6a``, whose module
  docstring is §9.5's design note's design half; its job
  ``scripts/hpc/calibration/study1_e_calibration_pilot.pbs`` pins ``c7c07c73``. The ``--pilot``
  kind is not here.
- the reach probe (``docs/phase6_diagnostics.md`` 2026-12-07, second entry): Vanda job ``1712269``
  at ``d3bcf9ab``, code ``4944dcd7``, the pin of its job
  ``scripts/hpc/calibration/study1_e_sizing_probe.pbs``. The steps below are that code's probe
  path, kept with the tests written for it.
- the sum engine at the sizing's geometry (``docs/phase6_diagnostics.md`` 2026-12-07, third entry,
  ``scripts/study1_era_engine_bench.py`` part C): Vanda job ``1710654`` from a clone at
  ``1476fe38``, whose plan was this driver's ``plan --synthetic-stand-in``, not here.

The superseded design (the real run's read over E ∈ {1, …, 10}, its bisection sizing the plant, its
selection, the Lock-in clause's order it ran under, and its verdict) is in
``docs/drafts/s9_5_design_note.md`` and this file's docstring at ``f4801d6a``.

**The probe** (``plan --sizing-probe``; 2026-12-07). The pilot's sizing read 0 of 4 at
a = a_max = 4 (``docs/phase6_diagnostics.md`` 2026-12-07), which four replicates could not tell
from the 0.10 target. If the real sizing had read below 0.10 there, §9.5 would have selected no E
and returned to the owner (amendment 2026-12-07, third entry), so the owner measured that fork
before choosing G and R: the sizing's first read alone, as a dated pre-R measurement. Fixed before
any replicate (:data:`PROBE_SHAPE`):

- the real sizing's geometry: every main-set event on the pinned registry snapshot at its
  registered window (§4.2: a window two events register identically is read once, through
  :func:`gcpsig.controls.era_freeze.main_set_plan`), against §4.5 baselines matched on the
  coverage index, and the egg-host snapshot the pilot read (``--snapshot`` under the draft
  mapping's pin). The coverage is §9.4's: each egg with an egg-host period open, thinned at random
  year by year to at most 65 eggs by §9.4's own draw at its lock-in seed
  (:func:`thinned_rosters`), reporting every second its period is open in a year that keeps it
  (:func:`~gcpsig.controls.runners.e_calibration.coverage_of`), §4.2's seven unsynchronised eggs
  dropped;
- the plant: a smooth calendar drift in per-egg trial variance, linear over the main set,
  ``s(t) = 1 + a·(t − t0)/(t1 − t0)``, each trial drawn by inverse CDF from Binomial(200, ½) on a
  counter-based uniform and the planted one ``100 + √s(t)·(x − 100)`` on the same uniform
  (:class:`~gcpsig.controls.runners.e_calibration.TrialArchive`);
- the headline's pooled Test A on the era check's sum engine (Q12, the owner's decision of
  2026-12-06), B = 10,000, c = 0.5 (the provisional c every §9.5 price was measured at);
- 400 replicates read at a = 4 (one read, no bisection), each with its own match and trials, on
  §9.5's sizing streams 9_503 to 9_505;
- beside it, the owner's diagnostic reads beyond the bracket (2026-12-07): a = 40 and a = 400
  (:data:`~gcpsig.controls.runners.e_calibration.PROBE_DIAGNOSTIC_MAGNITUDES`) on the same 400
  replicates, each replicate's match drawn once and read at all three magnitudes with its one
  trial key and one permutation seed, so the three reads are paired;
- its own seed, :data:`~gcpsig.controls.runners.e_calibration.PROBE_SEED` (2026120701), fixed in
  code before any replicate (amendment 2026-10-08).

It takes the span, the registry's pin and B from the code, refuses another registry, and takes no
flag its shape fixes. The plan still records the cut at every E of the grid, as it did when it ran.

Steps
-----
- ``plan --sizing-probe --registry R --snapshot S --out OUT``: the geometry, the coverage, the
  cuts, the seed and the counts, written once to ``OUT/plan.json``. Reads no archive file.
- ``size --task K --tasks N --workers W --out OUT``: the sizing matches not yet drawn, and each
  replicate's p at every magnitude owed (:func:`sizing_reads_owed`), on the sum engine. Exits 4
  while another round is owed.
- ``compose --out OUT``: ``OUT/sizing_probe.json`` under
  :data:`~gcpsig.controls.runners.e_calibration.SIZING_PROBE_ID`: the read at a = 4, its Type-I
  (the share of p < 0.05) with its Clopper–Pearson interval, and whether it reaches 0.10 by the
  bisection's own rule (:func:`~gcpsig.controls.runners.e_calibration.sizing_reach`), decided
  there alone; the reads at a = 40 and 400 as ``diagnostic_beyond_bracket``, recorded as diagnosis
  that decides nothing; and each replicate's mean span position, events against baselines
  (:func:`~gcpsig.controls.runners.e_calibration.span_positions`), so the drift's first-order
  contrast ``a·(b − e)/(1 + a·e)`` sits beside each rate. It refuses a plan written at another
  commit, a record without its seed, its commit or its pieces' timings, and one scored on another
  engine than the plan's. A plan of a retired kind (a pilot's, a real run's, a stand-in's) is
  refused by ``size`` and ``compose`` alike.
- ``status --out OUT``: what is recorded.

Each recording step refuses a tree that cannot vouch for a run and checks nothing moved before each
record (:func:`gcpsig.controls.runners._verdict.start_state`, :func:`~gcpsig.controls.runners.
_verdict.unmoved`). Any refusal exits 1.

The probe's job is ``scripts/hpc/calibration/study1_e_sizing_probe.pbs``.

References
----------
- ``docs/pre_registration.md`` §9.5 (retired), §7.8-D2, §9.4 (Geometry), §4.5, §6.1; amendments
  2026-12-05 (second entry), 2026-12-07 (third entry), 2026-12-08 (seventh entry).
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry, item 7; sixth entry, item 2;
  ninth entry, item 1).
- ``docs/phase3_diagnostics.md`` 2026-12-06: the matcher's read at the main set's scale.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Final

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_battery_calibration as cal
import study1_battery_lockin as lockin

import gcpsig.controls.era_freeze as ef
import gcpsig.controls.runners.e_calibration as ec
import gcpsig.controls.runners.null_control_records as store
from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.alternatives import egghosts as eh
from gcpsig.config import MAIN_SET
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners._verdict import start_state, unmoved, write_verdict
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, match_contrast
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import B_PREREG, ProtocolViolationError
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE

PLAN_FILE = store.PLAN_FILE
#: ``size``'s exit while another round is owed.
PENDING = 4
PROBE = ec.PROBE_KIND
PROBE_RESULT_FILE = "sizing_probe.json"
#: §9.5's plan kinds that are retired with it (amendment 2026-12-08, seventh entry): a plan of
#: one of them, written before the retirement, is refused by ``size`` and ``compose``.
RETIRED_KINDS: Final[tuple[str, ...]] = ("real", "pilot", "synthetic_stand_in")
#: §9.4's thinning: "at most 65 eggs, the late-era network size of §6.8.7", every main-set year.
NETWORK_SIZE: Final[int] = 65
#: The sizing reach probe's shape (2026-12-07), fixed before any replicate: the sizing's first read
#: alone, at the bracket's top a_max = 4, on the real sizing's 400 replicates, no bisection (one
#: read), at the provisional c every §9.5 price was measured at; and beside it the owner's
#: diagnostic reads beyond the bracket, a = 40 and 400, on the same replicates, matches and seeds,
#: which decide nothing. No E is read: it places and checks nothing.
PROBE_SHAPE: Final[dict[str, Any]] = {
    "epochs": [],
    "sets": 1,
    "redraws": 1,
    "sizing_replicates": ec.SIZING_REPLICATES,
    "sizing_steps": 1,
    "a_max": ec.A_MAX,
    "magnitude": None,
    "c_phi": ec.PILOT_C_PHI,
    "diagnostic_magnitudes": list(ec.PROBE_DIAGNOSTIC_MAGNITUDES),
}

PROBE_REASON = (
    "§9.5's sizing reach probe: a dated pre-R measurement at its own seed and the provisional c, "
    "the sizing's first read alone; it sizes no plant and selects nothing"
)

#: The sizing's Test A engine by the plan's kind (:func:`gcpsig.controls.runners.e_calibration.
#: sizing_p`): the era check's sum engine for the probe (the owner's decision of 2026-12-06, Q12;
#: design notes ninth entry). Written into the plan and every sizing record. (The retired kinds'
#: were the sum engine for a real run and a stand-in and production's for the pilot.)
SIZING_ENGINE: Final[dict[str, str]] = {PROBE: ec.SIZING_ENGINE_SUM}
#: The probe's seed, a dated measurement's own (amendment 2026-10-08), fixed in code before any
#: replicate.
SEED: Final[dict[str, int]] = {PROBE: ec.PROBE_SEED}

_REFUSED = (
    ValueError,
    TypeError,
    FileExistsError,
    FileNotFoundError,
    RuntimeError,
    KeyError,
    LookupError,
    ProtocolViolationError,
)

_WORKER: dict[str, Any] = {}


# ----------------------------------------------------------------------------------- plumbing


def _start() -> str:
    try:
        return start_state(Path(__file__))
    except RuntimeError as exc:
        raise SystemExit(f"FATAL: {exc}") from None


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _read(path: Path) -> dict[str, Any]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path} is not a JSON object")
    return doc


def _write_once(path: Path, doc: Mapping[str, Any], commit: str) -> None:
    unmoved(commit, Path(__file__))
    write_exclusive(path, (json.dumps(doc, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def _plan(out: Path) -> dict[str, Any]:
    plan = _read(out / PLAN_FILE)
    if plan.get("control_id") != ec.E_CALIBRATION_ID:
        raise ValueError(f"{out / PLAN_FILE} is not a §9.5 plan")
    return plan


def _span(plan: Mapping[str, Any]) -> tuple[date, date]:
    return date.fromisoformat(plan["first"]), date.fromisoformat(plan["last"])


def _pool_map(fn: Callable[[Any], Any], units: Sequence[Any], workers: int, write: Any) -> None:
    if workers <= 1:
        for unit in units:
            write(fn(unit))
        return
    context = multiprocessing.get_context("fork")
    with ProcessPoolExecutor(max_workers=workers, mp_context=context) as pool:
        futures = [pool.submit(fn, unit) for unit in units]
        for future in as_completed(futures):
            write(future.result())


def _mine(units: Sequence[Any], task: int, tasks: int) -> list[Any]:
    if not 0 <= task < tasks:
        raise ValueError(f"--task {task} is outside 0 .. {tasks - 1}")
    return [u for k, u in enumerate(units) if k % tasks == task]


def _write(out: Path, directory: str, record: Mapping[str, Any], commit: str) -> None:
    store.write_record(
        out,
        directory,
        record,
        commit=commit,
        contact=None,
        unmoved=lambda: unmoved(commit, Path(__file__)),
    )


# -------------------------------------------------------------------------------------- plan


def _periods(args: argparse.Namespace) -> tuple[list[eh.Period], dict[str, Any]]:
    """Return the egg-host periods of the snapshot the pilot read, under the draft mapping's pin.

    Read through :func:`eh.read_plan_periods`, as §9.4's harness reads a draft.
    """
    return eh.read_plan_periods(
        egghosts=None,
        snapshot=Path(args.snapshot),
        mapping_path=Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml",
    )


def thinned_rosters(
    periods: Sequence[eh.Period], planned: Sequence[PlannedWindow]
) -> tuple[dict[int, tuple[int, ...]], dict[int, list[int]]]:
    """Return §9.4's thinned roster of each event and the eggs each year keeps.

    An event's roster is every egg with a period open at its start; the thinning is §9.4's draw
    (:func:`study1_battery_calibration.thin_rosters`) at its lock-in seed, 65 eggs a year.
    """
    starts = {w.event_id: w.t_start for w in planned}
    rosters = {
        e: tuple(sorted({p.egg_id for p in periods if p.covers(t)})) for e, t in starts.items()
    }
    years = {e: t.year for e, t in starts.items()}
    sizes = dict.fromkeys(sorted(set(years.values())), NETWORK_SIZE)
    thinned = cal.thin_rosters(rosters, years, sizes, lockin.lock_seed("central") + 7)
    kept: dict[int, set[int]] = {}
    for e, roster in thinned.items():
        kept.setdefault(years[e], set()).update(roster)
    return thinned, {y: sorted(eggs) for y, eggs in sorted(kept.items())}


def _registry(plan: Mapping[str, Any]) -> tuple[EventRegistry, list[PlannedWindow]]:
    path = Path(plan["registry"])
    if _sha256(path) != plan["registry_sha256"]:
        raise ValueError(f"{path} is not the registry the plan was written on")
    registry = load_event_registry(path)
    first, last = _span(plan)
    planned = [w for w in ef.main_set_plan(registry) if first <= w.t_start.date() <= last]
    return registry, planned


def cmd_plan(args: argparse.Namespace) -> int:
    """Fix the probe's geometry, coverage, cuts, seed and counts, once; read no archive file."""
    commit = _start()
    out = Path(args.out)
    kind = PROBE
    shape: dict[str, Any] = {
        **PROBE_SHAPE,
        "epochs": list(PROBE_SHAPE["epochs"]),
        "diagnostic_magnitudes": [float(a) for a in PROBE_SHAPE["diagnostic_magnitudes"]],
    }
    # The real sizing's geometry and B: the whole main set's events on the pinned registry
    # snapshot, each against §4.5 baselines on the coverage index, at B = 10,000.
    replicates = ef.PLACEMENTS_PER_EPOCH
    permutations = B_PREREG
    first, last = MAIN_SET
    if _sha256(Path(args.registry)) != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError("the sizing reach probe reads the pinned registry snapshot")
    seed = SEED[kind]
    registry_path = Path(args.registry)
    registry = load_event_registry(registry_path)
    planned = [w for w in ef.main_set_plan(registry) if first <= w.t_start.date() <= last]
    periods, source = _periods(args)
    _thinned, kept = thinned_rosters(periods, planned)
    coverage = ec.coverage_of(periods, kept, first_day=first, last_day=last)
    rosters = coverage.header_rosters({"coverage": "synthetic, §9.5 fork (a)", **source})
    cuts = {}
    for n in ec.E_GRID:
        cut = ef.cut_main_set(rosters, n)
        calendar = RosterEpochs.from_cut(cut)
        events = ef.events_by_epoch(planned, calendar)
        cuts[str(n)] = {
            "epochs": calendar.as_record(),
            "event_counts": {label: len(events[label]) for label in calendar.labels},
            "disagreement": cut.disagreement,
            "optimum_unique": cut.optimum_unique,
        }
    doc = {
        "control_id": ec.E_CALIBRATION_ID,
        "kind": kind,
        "git_commit": commit,
        "seed": seed,
        "first": first.isoformat(),
        "last": last.isoformat(),
        "registry": str(registry_path.resolve()),
        "registry_sha256": _sha256(registry_path),
        "events": len(planned),
        "egghosts": source,
        "central_plan_sha256": None,
        "thinning": {"seed": lockin.lock_seed("central") + 7, "network_size": NETWORK_SIZE},
        "kept_by_year": {str(y): eggs for y, eggs in kept.items()},
        "coverage": coverage.as_record(),
        "rosters_sha256": rosters.as_record()["rosters_sha256"],
        "cuts": cuts,
        "replicates": replicates,
        "n_permutations": permutations,
        "exploratory_reason": PROBE_REASON,
        "sizing_engine": SIZING_ENGINE[kind],
        "lock_state": None,
        **shape,
    }
    out.mkdir(parents=True, exist_ok=True)
    _write_once(out / PLAN_FILE, doc, commit)
    print(
        f"planned {kind}: {len(planned)} events, seed {seed}, c = {shape['c_phi']}, sizing on the "
        f"{doc['sizing_engine']} engine"
    )
    return 0


def _index(plan: Mapping[str, Any]) -> ArchiveIndex:
    return ec.Coverage.from_record(plan["coverage"]).index()


# ------------------------------------------------------------------------------------- sizing


def _sizing_dir(magnitude: float | None) -> str:
    return "sizing/match" if magnitude is None else f"sizing/a{magnitude!r}"


def sizing_rates(out: Path, plan: Mapping[str, Any], commit: str) -> dict[float, tuple[int, int]]:
    """Return each magnitude's Type-I count over the sizing replicates, where all are recorded."""
    n = int(plan["sizing_replicates"])
    rates: dict[float, tuple[int, int]] = {}
    root = out / "sizing"
    if not root.exists():
        return rates
    for folder in sorted(root.glob("a*")):
        magnitude = float(folder.name[1:])
        directory = _sizing_dir(magnitude)
        if store.recorded_by_commit(out, directory, n).get(commit, 0) < n:
            continue
        records = store.read_records(out, directory, n, commit)
        rates[magnitude] = ec.type_i_count(float(r["p"]) for r in records)
    return rates


def sizing_of(out: Path, plan: Mapping[str, Any], commit: str) -> ec.SizingState:
    """Return the bisection's state from what is recorded."""
    return ec.sizing_state(
        sizing_rates(out, plan, commit), a_max=float(plan["a_max"]), steps=int(plan["sizing_steps"])
    )


def sizing_engine(plan: Mapping[str, Any]) -> str:
    """Return the plan's sizing engine, refusing a plan that is not the probe's or names another.

    The one refusal ``size`` and ``compose`` read a plan's kind by. A plan of any kind but the
    probe's is refused, a retired kind's (:data:`RETIRED_KINDS`, written before §9.5's retirement,
    amendment 2026-12-08, seventh entry) among them, whatever engine it names or if it names none;
    so is a probe's plan that names another engine than :data:`SIZING_ENGINE`'s.
    """
    kind = str(plan.get("kind"))
    expected = SIZING_ENGINE.get(kind)
    if expected is None:
        why = (
            f"§9.5's {kind} run is retired (amendment 2026-12-08, seventh entry)"
            if kind in RETIRED_KINDS
            else "it is not a kind this driver plans"
        )
        raise ValueError(f"a {kind!r} plan: {why}; only the sizing reach probe runs here")
    engine = plan.get("sizing_engine")
    if engine != expected:
        raise ValueError(
            f"a {kind!r} plan sizes on the {expected!r} engine; this one names {engine!r}"
        )
    return expected


def sizing_match(
    plan: Mapping[str, Any],
    *,
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    index: ArchiveIndex,
    seed: int,
    replicate: int,
) -> tuple[MatchedWindow, ...]:
    """Return a sizing replicate's §4.5 match on the coverage index, as ``size`` draws it.

    Every event's window in registry order, matched with the occupancy carried
    (``match_contrast``, τ_s = 3) over the plan's span, on the replicate's own stream
    (:func:`~gcpsig.controls.runners.e_calibration.sizing_match_rng`).
    """
    first, last = _span(plan)
    return match_contrast(
        [(p.t_start, p.duration_seconds) for p in planned],
        tau=SUBPATH_TAU_HEADLINE,
        index=index,
        first_day=first,
        last_day=last,
        registry=registry,
        rng=ec.sizing_match_rng(seed, replicate),
    )


def sizing_reads_owed(out: Path, plan: Mapping[str, Any], commit: str) -> tuple[float, ...]:
    """Return the magnitudes the probe reads next, in order; empty once nothing is owed.

    The bisection's first magnitude at a_max (:func:`sizing_of`, one step), and each of the
    probe's diagnostic reads beyond the bracket (``diagnostic_magnitudes``) not yet recorded in
    full.
    """
    state = sizing_of(out, plan, commit)
    owed: tuple[float, ...] = () if state.next_magnitude is None else (float(state.next_magnitude),)
    done = sizing_rates(out, plan, commit)
    owed += tuple(float(a) for a in plan["diagnostic_magnitudes"] if float(a) not in done)
    return owed


def _sizing_match_record(replicate: int) -> dict[str, Any]:
    """Return a sizing replicate's match: the one recorded, else drawn now and recorded once."""
    w = _WORKER
    out, plan, commit, seed = w["out"], w["plan"], w["commit"], int(w["seed"])
    path = store.record_path(out, _sizing_dir(None), replicate)
    if path.exists():
        recorded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))["record"]
        return recorded
    started = time.perf_counter()
    matched = sizing_match(
        plan,
        registry=w["registry"],
        planned=w["planned"],
        index=w["index"],
        seed=seed,
        replicate=replicate,
    )
    matching = {"wall_s": time.perf_counter() - started, "peak_rss_gb": ec.peak_rss_gb()}
    match = {
        **ec.sizing_record(replicate, w["planned"], matched),
        "seed": seed,
        "pieces": {"matching": matching},
    }
    _write(out, _sizing_dir(None), match, commit)
    return match


def _size_one(unit: tuple[int, tuple[float, ...]]) -> list[dict[str, Any]]:
    """Score one sizing replicate at each of its owed magnitudes, every one on the same match.

    The match is drawn (or read) once (:func:`_sizing_match_record`), and each magnitude reads it
    at the replicate's one trial key and one permutation seed: every difference between the
    magnitudes is paired (common random numbers).
    """
    replicate, magnitudes = unit
    w = _WORKER
    plan, seed, engine = w["plan"], int(w["seed"]), w["engine"]
    match = _sizing_match_record(replicate)
    records = []
    for magnitude in magnitudes:
        archive = ec.TrialArchive(
            w["index"], ec.sizing_trial_key(seed, replicate), magnitude=magnitude
        )
        p, pieces = ec.sizing_p(
            match,
            source=archive.window,
            c_phi=float(plan["c_phi"]),
            n_permutations=int(plan["n_permutations"]),
            seed=ec.sizing_test_a_seed(seed, replicate),
            engine=engine,
            exploratory_reason=plan["exploratory_reason"],
        )
        records.append(
            {
                "replicate": replicate,
                "magnitude": magnitude,
                "seed": seed,
                "engine": engine,
                "p": p,
                "pieces": pieces,
            }
        )
    return records


def cmd_size(args: argparse.Namespace) -> int:
    """Read the sizing replicates at the magnitudes owed (:func:`sizing_reads_owed`)."""
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    engine = sizing_engine(plan)
    owed = sizing_reads_owed(out, plan, commit)
    if not owed:
        state = sizing_of(out, plan, commit)
        print(f"sizing done: a = {state.sized} (reachable: {state.reachable}); path {state.path}")
        return 0
    todo = []
    for s in _mine(range(int(plan["sizing_replicates"])), args.task, args.tasks):
        magnitudes = tuple(a for a in owed if not store.recorded(out, _sizing_dir(a), s, commit))
        if magnitudes:
            todo.append((s, magnitudes))
    print(f"sizing at a = {list(owed)} on the {engine} engine: {len(todo)} replicates here")
    registry, planned = _registry(plan)
    _WORKER.update(
        out=out,
        plan=plan,
        commit=commit,
        registry=registry,
        planned=planned,
        index=_index(plan),
        seed=plan["seed"],
        engine=engine,
    )

    def write(records: list[dict[str, Any]]) -> None:
        for record in records:
            _write(out, _sizing_dir(record["magnitude"]), record, commit)
            print(
                f"sizing a = {record['magnitude']} {record['replicate']}: p = {record['p']:.4f}",
                flush=True,
            )

    _pool_map(_size_one, todo, args.workers, write)
    return PENDING if sizing_reads_owed(out, plan, commit) else 0


# ------------------------------------------------------------------------------------ compose


def _records(out: Path, directory: str, n: int) -> list[dict[str, Any]]:
    docs = []
    for r in range(n):
        path = store.record_path(out, directory, r)
        if not path.exists():
            raise FileNotFoundError(f"{directory} replicate {r} is not recorded")
        docs.append(_read(path))
    return docs


def _checked(
    docs: Iterable[Mapping[str, Any]], *, seed: int, commit: str, pieces: Sequence[str], where: str
) -> list[dict[str, Any]]:
    records = []
    for doc in docs:
        failures = ec.record_failures(doc, seed=seed, commit=commit, pieces=pieces)
        if failures:
            raise ValueError(f"{where}: a record cannot be composed: {'; '.join(failures)}")
        records.append(dict(doc["record"]))
    return records


def _cost(entries: Sequence[Mapping[str, float]]) -> dict[str, Any]:
    walls = [float(e["wall_s"]) for e in entries]
    return {
        "n": len(walls),
        "wall_s_total": sum(walls),
        "wall_s_mean": sum(walls) / len(walls) if walls else None,
        "wall_s_max": max(walls) if walls else None,
        "peak_rss_gb_max": max((float(e["peak_rss_gb"]) for e in entries), default=None),
    }


#: The plan's fields the probe's record echoes (``config_echo``), with the commit it was written
#: at: the retired calibration's echo, unchanged, so the record reads as it did when it ran.
ECHOED: Final[tuple[str, ...]] = (
    "kind",
    "seed",
    "first",
    "last",
    "registry_sha256",
    "events",
    "egghosts",
    "central_plan_sha256",
    "thinning",
    "rosters_sha256",
    "replicates",
    "n_permutations",
    "epochs",
    "sets",
    "redraws",
    "sizing_replicates",
    "sizing_steps",
    "a_max",
    "magnitude",
    "c_phi",
    "sizing_engine",
    "exploratory_reason",
    "lock_state",
)


def _echo(out: Path, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Return the plan's construction as a record echoes it, with its commit and bytes' sha256."""
    echo = {key: plan.get(key) for key in ECHOED}
    echo.update(plan_commit=plan["git_commit"], plan_sha256=_sha256(out / PLAN_FILE))
    return echo


def _sizing_read(
    out: Path, plan: Mapping[str, Any], commit: str, magnitude: float, engine: str
) -> list[dict[str, Any]]:
    """Return one magnitude's p records, each checked as the plan's.

    Each is held to the plan's seed, ``commit``, its pieces' timings
    (:func:`~gcpsig.controls.runners.e_calibration.record_failures`) and the plan's engine.
    """
    records = _checked(
        _records(out, _sizing_dir(magnitude), int(plan["sizing_replicates"])),
        seed=int(plan["seed"]),
        commit=commit,
        pieces=("features", "test_a"),
        where=_sizing_dir(magnitude),
    )
    for rec in records:
        if rec.get("engine") != engine:
            raise ValueError(
                f"{_sizing_dir(magnitude)}: replicate {rec.get('replicate')} was scored on "
                f"the {rec.get('engine')!r} engine, not the plan's {engine!r}"
            )
    return records


def sizing_costs(
    out: Path,
    plan: Mapping[str, Any],
    commit: str,
    sizing: ec.SizingState,
    engine: str,
    costs: dict[str, list[dict[str, float]]],
) -> list[dict[str, Any]]:
    """Read every sizing record on ``sizing``'s path into ``costs``, refusing one that cannot vouch.

    Each read's p records (:func:`_sizing_read`) and each replicate's match are held to the plan's
    seed and ``commit`` with their pieces' timings
    (:func:`~gcpsig.controls.runners.e_calibration.record_failures`), and each p to the plan's
    engine. Returns the replicates' match records, as checked; none where nothing is read.
    """
    for magnitude, _, _ in sizing.path:
        for rec in _sizing_read(out, plan, commit, magnitude, engine):
            costs.setdefault("sizing_features", []).append(rec["pieces"]["features"])
            costs.setdefault("sizing_test_a", []).append(rec["pieces"]["test_a"])
    if not sizing.path:
        return []
    matches = _checked(
        _records(out, _sizing_dir(None), int(plan["sizing_replicates"])),
        seed=int(plan["seed"]),
        commit=commit,
        pieces=("matching",),
        where=_sizing_dir(None),
    )
    for rec in matches:
        costs.setdefault("sizing_matching", []).append(rec["pieces"]["matching"])
    return matches


def compose_probe(out: Path, plan: Mapping[str, Any], commit: str) -> ec.SizingReachResult:
    """Return the sizing reach probe's result: its first read's Type-I, interval and reach.

    Its records are read as the retired calibration read a sizing's (:func:`sizing_costs`), and a
    plan of another kind (:func:`sizing_engine`, a retired kind's among them), or written at
    another commit than ``commit``, is refused. Whether it reaches is the bisection's first read at
    a_max alone (:func:`~gcpsig.controls.runners.e_calibration.sizing_reach`). Its diagnostic reads
    beyond the bracket are read the same way (:func:`_sizing_read`) and recorded as diagnosis that
    decides nothing (:func:`~gcpsig.controls.runners.e_calibration.diagnostic_beyond_bracket`),
    each beside the drift's first-order contrast from the replicates' matches
    (:func:`~gcpsig.controls.runners.e_calibration.span_positions`).

    Raises
    ------
    LookupError
        If the first read or a diagnostic read is not recorded on every replicate.
    """
    engine = sizing_engine(plan)
    if plan.get("git_commit") != commit:
        raise ValueError(
            f"the plan was written at {plan.get('git_commit')!r}, not at this commit {commit!r}"
        )
    sizing = sizing_of(out, plan, commit)
    if sizing.reachable is None:
        raise LookupError(f"the sizing's first read is not recorded in full ({sizing.path}); size")
    beyond = [float(a) for a in plan["diagnostic_magnitudes"]]
    recorded = sizing_rates(out, plan, commit)
    missing = [a for a in beyond if a not in recorded]
    if missing:
        raise LookupError(f"the diagnostic reads at a = {missing} are not recorded in full; size")
    costs: dict[str, list[dict[str, float]]] = {}
    matches = sizing_costs(out, plan, commit, sizing, engine, costs)
    counts = {}
    for a in beyond:
        records = _sizing_read(out, plan, commit, a, engine)
        counts[a] = ec.type_i_count(float(r["p"]) for r in records)
        costs.setdefault("diagnostic_features", []).extend(r["pieces"]["features"] for r in records)
        costs.setdefault("diagnostic_test_a", []).extend(r["pieces"]["test_a"] for r in records)
    positions = [ec.span_positions(m) for m in matches]
    reach = ec.sizing_reach(sizing)
    reach["first_order_contrast"] = ec.first_order_contrast(positions, reach["a"])
    return ec.SizingReachResult(
        kind=PROBE,
        config_echo={**_echo(out, plan), "diagnostic_magnitudes": beyond},
        seed=int(plan["seed"]),
        c_phi=float(plan["c_phi"]),
        n_permutations=int(plan["n_permutations"]),
        sizing=ec.sizing_record_of(sizing, engine),
        reach=reach,
        diagnostic_beyond_bracket=ec.diagnostic_beyond_bracket(
            counts, positions, a_max=float(plan["a_max"])
        ),
        span_positions=ec.span_record(positions),
        cost={piece: _cost(entries) for piece, entries in sorted(costs.items())},
    )


def cmd_compose(args: argparse.Namespace) -> int:
    """Write the sizing reach probe's record once, under its own id and file, and print its read.

    A plan of a retired kind is refused (:func:`compose_probe`) and nothing is written.
    """
    commit = _start()
    out = Path(args.out)
    plan = _plan(out)
    probe = compose_probe(out, plan, commit)
    unmoved(commit, Path(__file__))
    write_verdict(
        probe,
        out / PROBE_RESULT_FILE,
        control_id=ec.SIZING_PROBE_ID,
        notes="§9.5's sizing reach probe: the sizing's first read alone, a dated measurement",
        git_commit=commit,
    )
    read = probe.reach
    print(
        f"sizing reach probe at a = {read['a']}: Type-I {read['type_i']['k']} of "
        f"{read['type_i']['n']}, 95% interval {read['type_i']['interval']}; reaches "
        f"{read['target']}: {read['reaches']}; first-order contrast "
        f"{read['first_order_contrast']['mean']:.4%}"
    )
    for d in probe.diagnostic_beyond_bracket["reads"]:
        print(
            f"  diagnosis beyond the bracket, decides nothing: a = {d['a']}: Type-I "
            f"{d['type_i']['k']} of {d['type_i']['n']}, 95% interval {d['type_i']['interval']}; "
            f"first-order contrast {d['first_order_contrast']['mean']:.4%}"
        )
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print what is recorded: the probe's read at a_max, and the reads beyond it."""
    out = Path(args.out)
    plan = _plan(out)
    commit = _start()
    state = sizing_of(out, plan, commit)
    print(f"sizing: path {state.path}, reachable {state.reachable}")
    done = sizing_rates(out, plan, commit)
    beyond = [float(a) for a in plan.get("diagnostic_magnitudes") or []]
    print(f"reads beyond the bracket recorded: {[a for a in beyond if a in done]} of {beyond}")
    return 0


# -------------------------------------------------------------------------------------- main


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("plan")
    p.add_argument(
        "--sizing-probe",
        action="store_true",
        required=True,
        help="the sizing's first read alone, pre-R (§9.5's other kinds are retired)",
    )
    p.add_argument("--registry", required=True)
    p.add_argument("--snapshot", required=True, help="the egg-host snapshot the pilot read")
    p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_plan)
    s = sub.add_parser("size")
    s.add_argument("--task", type=int, default=0)
    s.add_argument("--tasks", type=int, default=1)
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_size)
    for name, fn in (("compose", cmd_compose), ("status", cmd_status)):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.set_defaults(fn=fn)
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    """Parse arguments and run one step; ``size`` exits 4 while a round is owed."""
    args = _parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except _REFUSED as exc:
        print(f"refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
