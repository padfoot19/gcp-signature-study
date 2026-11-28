r"""§6.8.2's replicate-scheme study: whether 200 shuffled placements sharing one archive depend on it.

The design is ``docs/preregistration_design_notes.md`` 2026-11-28, second to fourth entries, fixed
before any replicate and approved by the owner on 2026-11-28. §6.8.2 reads 200 placements of the
one tuning archive. Within an archive they are drawn independently, so if overlap does no harm each
stream's p-values carry no archive effect. This driver tests that on 100 synthetic archives, reading
no archive file.

**The substrate.** The tuning span's 518 days, each day's roster the egg-host periods open at its
noon (the snapshot and mapping of 2026-11-20, §4.2's seven eggs out), 1998-08-01 to 04 absent as in
GCP's listing, Binomial(200, ½) trials, every second valid. :class:`SyntheticArchive` serves its
windows as ``build_window`` serves the cleaned archive's, and its index as ``build_archive_index``
builds one. A window crossing a midnight where the roster changes holds an egg for part of it, as
the archive's would.

**A placement** is the §6.8.2 runner's own, :func:`gcpsig.controls.runners.shuffled_event.
draw_placement`: whole-day shifts with the time of day kept, a redraw on a collision or an unmatched
window, Phase 5's own exact-set baselines. It is read through production's compositions, each given
the synthetic archive as its window source:
- Test A's central contrast (``contrast_features``, ``run_test_a_on_features``);
- the period rule's blocks (``prepare_period_blocks``, on the real and placed registered windows)
  and their reading (``period_reading``);
- Phase 5's central joint headline (``central_windows``, ``run_phase5`` read event by event) and
  its period reading (``period_triples``, ``period_phase5_test``).

Every permutation is drawn from the placement's own seed, at B = 1,000, declared. Phase 5's
windows are standardised against one null table of 1,000,000 draws per egg count at T = 900 s, the
construction's limit for every-second-valid windows, declared. A partial window reads its own
1,000 draws, as production does.

**Tasks.**
- *Table:* one task per egg count, the null table's moments.
- *Overlap:* each archive's 200 placements share it, one task an archive.

**The line, fixed before any replicate** (the owner, 2026-11-28, on the sizing of
``docs/phase6_diagnostics.md`` 2026-11-28, second entry). For each of the five streams (Test A's central, keep and
flip; Phase 5's central and period), a one-way ANOVA F-test across the archives of the placements'
probit p-values, Φ⁻¹(p − ½/(B + 1)), each at :data:`LEVEL`, a family of 0.05.
- *Stands* if no stream rejects.
- *Fails* if any does; a remedy is then the owner's decision.

**Reported, with no line:**
- each stream's estimated intra-archive correlation, with its 95% interval;
- the dispersion χ² of its per-archive counts below 0.05 against Binomial(200, 0.05);
- the K–S of its per-archive K–S p-values;
- the arms' false-block rates over the archives, read by production's arm reader, against the
  measured independent references;
- redraws by cause, events read on the central rule only, and Phase 5 fallbacks.

The seed is this measurement's own (amendment 2026-10-08), fixed here before any replicate.

Usage::

    plan     --registry pred_formal_2026-09-26.html --egghosts markers.xml --out plan.json
    count    --plan plan.json --part table|overlap
    task     --plan plan.json --part table --index k --out tables/
    task     --plan plan.json --part overlap --registry … --tables tables/ --index k --out records/
    compose  --plan plan.json --records records/ --out study.json

References
----------
- ``docs/preregistration_design_notes.md`` 2026-09-26; 2026-11-28 (all four entries).
- ``docs/phase6_diagnostics.md`` 2026-11-28, second entry (the sizing).
- ``docs/pre_registration.md`` §6.8 item 2, §4.5, §5.3, §6.7.
- Searle, S. R. (1971). *Linear Models*, §9.7: the one-way random-effects ANOVA and the interval on
  its intra-class correlation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import chi2, f, kstest, norm

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry, parse_registry_html
from gcpsig.config import TUNING_SET
from gcpsig.controls.phase4_control_run import run_provenance, start_state
from gcpsig.controls.phase4_scan_run import write_exclusive
from gcpsig.controls.runners.pseudorandom_substrate import ArmVerdict, split_level_arm
from gcpsig.controls.runners.shuffled_event import REDRAW_CAUSES, Placement, draw_placement
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, plan_event_windows
from gcpsig.network.inputs import central_windows, period_triples
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import NULL_DRAWS, NullTable, null_moments, run_phase5
from gcpsig.paths.window import Window
from gcpsig.supervised.period_rule import combined_p
from gcpsig.supervised.phase3.features import contrast_features
from gcpsig.supervised.phase3.period import period_reading, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_KERNEL, HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

F64 = npt.NDArray[np.float64]

#: Fixed here before any replicate, and recorded with the result (amendment 2026-10-08).
SEED: Final[int] = 2026112801
PLACEMENTS: Final[int] = 200
ARCHIVES: Final[int] = 100
B: Final[int] = 1_000
C_PHI: Final[float] = 0.5
TAU: Final[int] = 3
T: Final[int] = HEADLINE_T
DEPTH: Final[int] = HEADLINE_DEPTH
TABLE_DRAWS: Final[int] = 1_000_000
#: Each stream's ANOVA level: a family of 0.05 over the five (design note 2026-11-28, fourth entry).
LEVEL: Final[float] = 0.01
ALPHA: Final[float] = 0.05
#: The arms' false-block rates for independent calibrated replicates, reported beside the cell's:
#: Test A's measured on 4,000 (``docs/phase6_diagnostics.md`` 2026-11-27, second entry), Phase 5's
#: under the standardised construction on 2,000 (2026-11-28, third entry).
REFERENCES: Final[Mapping[str, float | None]] = {"test_a": 0.097, "phase5": 0.093}
#: The days GCP's listing does not serve in the tuning span (``docs/phase1_diagnostics.md``
#: 2026-11-07).
MISSING_DAYS: Final[tuple[date, ...]] = tuple(date(1998, 8, d) for d in range(1, 5))
#: The ids the placed events carry beside the real ones, in the registry the period rule reads.
PSEUDO_OFFSET: Final[int] = 1_000_000
TEST_A_STREAMS: Final[tuple[str, ...]] = ("central", "keep", "flip")
PHASE5_STREAMS: Final[tuple[str, ...]] = ("p5_central", "p5_period")
STREAMS: Final[tuple[str, ...]] = (*TEST_A_STREAMS, *PHASE5_STREAMS)
PARTS: Final[tuple[str, ...]] = ("table", "overlap")
REASON: Final[str] = (
    "§6.8.2's replicate-scheme study (docs/preregistration_design_notes.md 2026-11-28, second "
    "entry): B = 1,000 and Phase 5's null table, declared"
)
#: Seed coordinates: the archives, the table, and a placement's draws.
_CELL_CODE: Final[Mapping[str, int]] = {"overlap": 11, "table": 13, "replication": 21}
_PLACE, _TEST_A, _PERIOD, _P5, _P5_PERIOD = 1, 2, 3, 4, 5


def _seq(*parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence([SEED, *parts])


def _int_seed(*parts: int) -> int:
    return int(_seq(*parts).generate_state(1)[0])


# --- the substrate -----------------------------------------------------------------------------


def daily_rosters(egghosts: Path) -> dict[date, tuple[int, ...]]:
    """Return each tuning day's roster: the eggs whose egg-host period covers its noon, §4.2's out.

    Raises
    ------
    ValueError
        If the snapshot is not the one the family mapping was written for.
    """
    from gcpsig.alternatives import egghosts as eh

    mapping = eh.load_mapping(
        Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml"
    )
    if eh.snapshot_sha256(egghosts) != mapping.snapshot_sha256:
        raise ValueError("the egg-host snapshot is not the one the mapping was written for")
    periods = eh.build_periods(eh.parse_markers(egghosts.read_text(encoding="utf-8")), mapping)
    out: dict[date, tuple[int, ...]] = {}
    day = TUNING_SET[0]
    while day <= TUNING_SET[1]:
        noon = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
        out[day] = tuple(
            sorted({p.egg_id for p in periods if p.covers(noon)} - UNSYNCHRONISED_EGGS)
        )
        day += timedelta(days=1)
    return out


def archive_index(rosters: Mapping[date, Sequence[int]], missing: Sequence[date]) -> ArchiveIndex:
    """Return the index of an every-second-valid archive on these rosters: the trials do not enter."""
    gone = set(missing)
    return ArchiveIndex(
        first_day=TUNING_SET[0],
        last_day=TUNING_SET[1],
        days={
            d: DayCells(
                day=d,
                egg_ids=tuple(eggs),
                packed=np.packbits(np.ones((len(eggs), DAY_SECONDS), dtype=bool), axis=1),
            )
            for d, eggs in rosters.items()
            if d not in gone and eggs
        },
    )


class SyntheticArchive:
    """Binomial(200, ½) trials on every held day's roster, drawn an hour at a time on first read.

    An hour's trials are keyed on the archive's seed, its day and its hour, so a second reads the
    same trial whichever window reads it; only the hours some window reads are drawn.
    :meth:`window` serves a window as ``build_window`` serves the cleaned archive's: its active
    eggs in order, float32 trial sums, NaN and invalid where an egg did not report.
    """

    def __init__(self, index: ArchiveIndex, seed: Sequence[int]) -> None:
        self.index = index
        self._seed = tuple(seed)
        self._hours: dict[tuple[date, int], npt.NDArray[np.uint8]] = {}

    def hour(self, d: date, h: int) -> npt.NDArray[np.uint8]:
        """Return a held day's hour ``h``: ``(3600, eggs)`` trial sums."""
        if (d, h) not in self._hours:
            eggs = self.index.days[d].egg_ids
            rng = np.random.default_rng(np.random.SeedSequence([*self._seed, d.toordinal(), h]))
            self._hours[(d, h)] = rng.binomial(200, 0.5, size=(3_600, len(eggs))).astype(np.uint8)
        return self._hours[(d, h)]

    def day(self, d: date) -> npt.NDArray[np.uint8]:
        """Return a held day's ``(86400, eggs)`` trial sums, its hours in order."""
        return np.concatenate([self.hour(d, h) for h in range(24)])

    def _seconds(self, d: date, within: int, length: int) -> npt.NDArray[np.uint8]:
        first, last = within // 3_600, (within + length - 1) // 3_600
        block = np.concatenate([self.hour(d, h) for h in range(first, last + 1)])
        return block[within - 3_600 * first : within - 3_600 * first + length]

    def window(self, start: datetime, seconds: int) -> Window:
        """Return the window ``[start, start + seconds)``."""
        first = int(start.timestamp())
        pieces: list[tuple[int, date, int, int]] = []
        t = first
        while t < first + seconds:
            d = datetime.fromtimestamp(t, UTC).date()
            day_start = int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())
            stop = min(first + seconds, day_start + DAY_SECONDS)
            pieces.append((t - first, d, t - day_start, stop - t))
            t = stop
        eggs = sorted(
            {e for _, d, _, _ in pieces if d in self.index.days for e in self.index.days[d].egg_ids}
        )
        column = {e: i for i, e in enumerate(eggs)}
        sums = np.full((seconds, len(eggs)), np.nan, dtype=np.float32)
        valid = np.zeros((seconds, len(eggs)), dtype=bool)
        for offset, d, within, length in pieces:
            if d not in self.index.days:
                continue
            cols = [column[e] for e in self.index.days[d].egg_ids]
            sums[offset : offset + length, cols] = self._seconds(d, within, length)
            valid[offset : offset + length, cols] = True
        active: npt.NDArray[np.bool_] = np.asarray(valid.any(axis=0), dtype=bool)
        return Window(
            t_start=start,
            duration_seconds=seconds,
            egg_ids=tuple(e for e, a in zip(eggs, active, strict=True) if a),
            trial_sums=sums[:, active],
            valid_mask=valid[:, active],
        )


# --- a placement -------------------------------------------------------------------------------


def _pseudo_registry(registry: EventRegistry, placement: Placement) -> EventRegistry:
    by_id = {e.id: e for e in registry.events}
    return EventRegistry(
        events=(
            *registry.events,
            *(
                replace(by_id[e.event_id], id=PSEUDO_OFFSET + e.event_id, windows=e.windows)
                for e in placement.events
            ),
        )
    )


def read_central(
    archive: SyntheticArchive,
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    parts: Sequence[int],
) -> dict[str, Any]:
    """Draw one placement on ``archive`` and return Test A's central p alone, and its redraws.

    The replication's reading (``docs/preregistration_design_notes.md`` 2026-11-29): the same
    placement step and the same central contrast as :func:`read_placement`, the period tiles and
    Phase 5 not read.
    """
    first_day, last_day = TUNING_SET
    placement = draw_placement(
        registry,
        planned,
        index=archive.index,
        first_day=first_day,
        last_day=last_day,
        tau=TAU,
        rng=np.random.default_rng(_seq(*parts, _PLACE)),
    )
    windows = [e.t_window for e in placement.events]
    contrast = contrast_features(
        None, list(zip(windows, placement.test_a, strict=True)), tau=TAU, window_of=archive.window
    )
    events, baselines = contrast.at_depth(DEPTH)
    central = run_test_a_on_features(
        events,
        baselines,
        depth=DEPTH,
        T_seconds=T,
        c_phi=C_PHI,
        kernel=HEADLINE_KERNEL,
        B=B,
        seed=_int_seed(*parts, _TEST_A),
        exploratory_reason=REASON,
    )
    return {
        "central": float(central.p_value),
        "central_only": len(placement.central_only),
        "redraws": dict(placement.redraws),
    }


def read_placement(
    archive: SyntheticArchive,
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    table: NullTable,
    parts: Sequence[int],
) -> dict[str, Any]:
    """Draw one placement on ``archive`` and return its five underlying p-values and the rest.

    Raises
    ------
    RuntimeError
        If the period rule's blocks are not the placement's own events and shadow weeks.
    """
    first_day, last_day = TUNING_SET
    placement = draw_placement(
        registry,
        planned,
        index=archive.index,
        first_day=first_day,
        last_day=last_day,
        tau=TAU,
        rng=np.random.default_rng(_seq(*parts, _PLACE)),
    )
    windows = [e.t_window for e in placement.events]
    contrast = contrast_features(
        None, list(zip(windows, placement.test_a, strict=True)), tau=TAU, window_of=archive.window
    )
    events, baselines = contrast.at_depth(DEPTH)
    central = run_test_a_on_features(
        events,
        baselines,
        depth=DEPTH,
        T_seconds=T,
        c_phi=C_PHI,
        kernel=HEADLINE_KERNEL,
        B=B,
        seed=_int_seed(*parts, _TEST_A),
        exploratory_reason=REASON,
    )
    blocks = prepare_period_blocks(
        None,
        _pseudo_registry(registry, placement),
        [PSEUDO_OFFSET + e.event_id for e in placement.events],
        index=archive.index,
        first_day=first_day,
        last_day=last_day,
        tau=TAU,
        sample_set="tuning",
        window_of=archive.window,
    )
    mine = {PSEUDO_OFFSET + e.event_id: e.weeks for e in placement.events}
    if any(mine[k] != w for k, w in zip(blocks.event_ids, blocks.weeks, strict=True)) or any(
        (why == "fewer_than_five_weeks") != (mine[k] is None) for k, why in blocks.left.items()
    ):
        raise RuntimeError("the period rule's blocks are not the placement's events and weeks")
    period = period_reading(
        blocks,
        c_phi=C_PHI,
        n_permutations=B,
        exploratory_reason=REASON,
        seed=_int_seed(*parts, _PERIOD),
    )
    central5 = central_windows(
        None, list(zip(windows, placement.phase5, strict=True)), window_of=archive.window
    )
    phase5 = run_phase5(
        central5.events,
        central5.baselines,
        B=B,
        seed=_int_seed(*parts, _P5),
        exploratory_reason=REASON,
        active_set_shortfall_reason=central5.shortfall_reason(),
        baseline_events=central5.baseline_events,
        null_table=table,
    )
    phase5_period = period_phase5_test(
        period_triples(
            None, blocks, exploratory_reason=REASON, null_table=table, window_of=archive.window
        ),
        n_permutations=B,
        seed=_int_seed(*parts, _P5_PERIOD),
        exploratory_reason=REASON,
    )
    return {
        "central": float(central.p_value),
        "keep": float(period.p_keep),
        "flip": float(period.p_flip),
        "combined_a": float(combined_p(central.p_value, period.p_pair)[0]),
        "p5_central": float(phase5.joint_headline.p_value),
        "p5_period": float(phase5_period.p),
        "combined_5": float(combined_p(phase5.joint_headline.p_value, phase5_period.p)[0]),
        "d2": float(phase5.second_moment.result.p_value),
        "blocks": len(blocks.event_ids),
        "central_only": len(placement.central_only),
        "fell_back": len(central5.fell_back),
        "redraws": dict(placement.redraws),
    }


# --- the plan and its tasks --------------------------------------------------------------------


@dataclass(frozen=True)
class Task:
    """One task: a table key or an archive."""

    part: str
    number: int

    @property
    def name(self) -> str:
        """The record's file stem."""
        return (
            f"table_n{self.number:03d}" if self.part == "table" else f"overlap_a{self.number:04d}"
        )


def tasks(design: Mapping[str, Any], part: str) -> list[Task]:
    """Return one part's task table."""
    if part == "table":
        return [Task("table", int(n)) for n in design["table_keys"]]
    if part == "overlap":
        return [Task("overlap", a) for a in range(int(design["archives"]))]
    raise ValueError(f"unknown part {part!r}")


def design_digest(design: Mapping[str, Any]) -> str:
    """Return the sha256 a record names its design by."""
    return hashlib.sha256(json.dumps(design, sort_keys=True).encode("utf-8")).hexdigest()


def build_plan(
    registry_html: Path, egghosts: Path, *, archives: int = ARCHIVES, replication: bool = False
) -> dict[str, Any]:
    """Return what every task is computed under."""
    registry = parse_registry_html(registry_html.read_text(encoding="utf-8"))
    planned = plan_event_windows(registry, durations=LOCKED_DURATIONS).of("tuning", T)
    rosters = daily_rosters(egghosts)
    extra: dict[str, Any] = {"replication": True} if replication else {}
    return {
        **extra,
        "seed": SEED,
        "B": B,
        "c_phi": C_PHI,
        "tau": TAU,
        "T": T,
        "depth": DEPTH,
        "placements": PLACEMENTS,
        "archives": archives,
        "table_draws": TABLE_DRAWS,
        "level": LEVEL,
        "registry_sha256": hashlib.sha256(registry_html.read_bytes()).hexdigest(),
        "egghosts_sha256": hashlib.sha256(egghosts.read_bytes()).hexdigest(),
        "planned": [
            {
                "event_id": w.event_id,
                "t_start": w.t_start.isoformat(),
                "duration": w.duration_seconds,
                "sub_duration": w.sub_duration,
                "include_rejected": w.include_rejected,
            }
            for w in planned
        ],
        "rosters": {d.isoformat(): list(eggs) for d, eggs in rosters.items()},
        "missing": [d.isoformat() for d in MISSING_DAYS],
        "table_keys": sorted({len(e) for e in rosters.values() if e}),
    }


def planned_windows(design: Mapping[str, Any]) -> list[PlannedWindow]:
    """Return the plan's tuning T-windows."""
    return [
        PlannedWindow(
            event_id=int(w["event_id"]),
            duration_seconds=int(w["duration"]),
            t_start=datetime.fromisoformat(w["t_start"]),
            sample_set="tuning",
            sub_duration=bool(w["sub_duration"]),
            include_rejected=bool(w["include_rejected"]),
        )
        for w in design["planned"]
    ]


def design_index(design: Mapping[str, Any]) -> ArchiveIndex:
    """Return the plan's archive index."""
    return archive_index(
        {date.fromisoformat(d): tuple(e) for d, e in design["rosters"].items()},
        [date.fromisoformat(d) for d in design["missing"]],
    )


def load_table(design: Mapping[str, Any], tables: Path) -> NullTable:
    """Return the null table the table tasks wrote.

    Raises
    ------
    ValueError
        If a key has no record, or a record ran under another design or draw count.
    """
    digest = design_digest(design)
    moments = {}
    for t in tasks(design, "table"):
        path = tables / f"{t.name}.json"
        if not path.exists():
            raise ValueError(f"{t.name} has no record")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["design_sha256"] != digest or int(doc["draws"]) != TABLE_DRAWS:
            raise ValueError(f"{t.name} ran under another design")
        moments[(t.number, T)] = np.asarray(doc["moments"], dtype=np.float64)
    return NullTable(draws=TABLE_DRAWS, moments=moments, fallback_draws=NULL_DRAWS)


def run_task(
    design: Mapping[str, Any], target: Task, *, registry: EventRegistry, tables: Path | None
) -> dict[str, Any]:
    """Return one task's record body."""
    if target.part == "table":
        moments = null_moments(
            np.ones((T, target.number), dtype=bool),
            draws=TABLE_DRAWS,
            seed=_seq(_CELL_CODE["table"], target.number, T),
        )
        return {"draws": TABLE_DRAWS, "moments": moments.tolist()}
    if tables is None:
        raise ValueError("a placement task reads the null table")
    index, planned = design_index(design), planned_windows(design)
    if design.get("replication"):
        code = _CELL_CODE["replication"]
        archive = SyntheticArchive(index, (SEED, code, target.number))
        return {
            "rows": [
                read_central(archive, registry, planned, (code, target.number, p))
                for p in range(PLACEMENTS)
            ]
        }
    table = load_table(design, tables)
    code = _CELL_CODE["overlap"]
    archive = SyntheticArchive(index, (SEED, code, target.number))
    return {
        "rows": [
            read_placement(archive, registry, planned, table, (code, target.number, p))
            for p in range(PLACEMENTS)
        ]
    }


# --- the composition ---------------------------------------------------------------------------


def probit(p: npt.ArrayLike) -> F64:
    """Return a permutation p-value's probit, the p less half a permutation step so 1 stays finite.

    Raises
    ------
    ValueError
        If a value is not a permutation p-value at B: below 1 / (B + 1) or above 1, where the
        shift would leave a NaN that no test reads as a rejection.
    """
    values = np.asarray(p, dtype=np.float64)
    if not ((values >= 1.0 / (B + 1) - 1e-12) & (values <= 1.0)).all():
        raise ValueError(f"a permutation p-value at B = {B} lies in [1/(B + 1), 1]")
    return np.asarray(norm.ppf(values - 0.5 / (B + 1)), dtype=np.float64)


def anova(z: F64) -> dict[str, float]:
    """Return the one-way random-effects ANOVA of ``(archives, placements)`` values (Searle §9.7).

    The F statistic of the variance between archives, its p, the estimated intra-class correlation
    and its 95% interval.
    """
    a, n = z.shape
    means = z.mean(axis=1)
    between = n * float(((means - z.mean()) ** 2).sum()) / (a - 1)
    within = float(((z - means[:, None]) ** 2).sum()) / (a * (n - 1))
    stat = between / within
    lo_f = float(f.ppf(0.975, a - 1, a * (n - 1)))
    hi_f = float(f.ppf(0.025, a - 1, a * (n - 1)))

    def icc(x: float) -> float:
        return float((x - 1.0) / (x + n - 1.0))

    return {
        "F": stat,
        "p": float(f.sf(stat, a - 1, a * (n - 1))),
        "rho": icc(stat),
        "rho_interval_95": [icc(stat / lo_f), icc(stat / hi_f)],
    }


def arms(rows: Sequence[Mapping[str, float]]) -> dict[str, ArmVerdict]:
    """Return one archive's 200 placements read by production's arm reader."""
    column = {k: np.asarray([r[k] for r in rows], dtype=np.float64) for k in STREAMS}
    return {
        "test_a": split_level_arm({k: column[k] for k in TEST_A_STREAMS}, alpha=ALPHA),
        "phase5": split_level_arm({k: column[k] for k in PHASE5_STREAMS}, alpha=ALPHA),
    }


def compose(archives: Sequence[Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """Compose the archives' placements into the line's reading and the reports.

    A replication's rows hold Test A's central stream alone, and only it is read; the arms, which
    need every stream, are left out.
    """
    streams: dict[str, Any] = {}
    read = [s for s in STREAMS if s in archives[0][0]]
    for stream in read:
        p = np.asarray([[r[stream] for r in rows] for rows in archives], dtype=np.float64)
        counts = (p < ALPHA).sum(axis=1)
        expected = PLACEMENTS * ALPHA
        x2 = float(((counts - expected) ** 2).sum() / (expected * (1 - ALPHA)))
        streams[stream] = {
            "anova": anova(probit(p)),
            "dispersion": {"chi2": x2, "p": float(chi2.sf(x2, len(archives)))},
            "ks_of_ks_p": float(
                kstest([kstest(row, "uniform").pvalue for row in p], "uniform").pvalue
            ),
        }
        streams[stream]["rejects"] = streams[stream]["anova"]["p"] < LEVEL
    every = [r for rows in archives for r in rows]
    out: dict[str, Any] = {
        "archives": len(archives),
        "reading": "fails" if any(v["rejects"] for v in streams.values()) else "stands",
        "streams": streams,
        "redraws": {c: float(np.mean([r["redraws"][c] for r in every])) for c in REDRAW_CAUSES},
        "central_only": float(np.mean([r["central_only"] for r in every])),
    }
    if read != list(STREAMS):
        return out
    verdicts = [arms(rows) for rows in archives]
    out["false_blocks"] = {
        arm: {
            "rate": float(np.mean([not v[arm].passed for v in verdicts])),
            "reference": REFERENCES[arm],
        }
        for arm in ("test_a", "phase5")
    }
    out["fell_back"] = float(np.mean([r["fell_back"] for r in every]))
    return out


def read_archives(design: Mapping[str, Any], records: Path) -> list[list[dict[str, Any]]]:
    """Return each archive's 200 placements, refusing a missing or foreign record.

    Raises
    ------
    ValueError
        If an archive has no record, a record ran under another design or task, or an archive does
        not hold 200 placements.
    """
    digest = design_digest(design)
    out = []
    for t in tasks(design, "overlap"):
        path = records / f"{t.name}.json"
        if not path.exists():
            raise ValueError(f"{t.name} has no record")
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["design_sha256"] != digest or doc["task"] != asdict(t):
            raise ValueError(f"{t.name} ran under another design or task")
        if len(doc["rows"]) != PLACEMENTS:
            raise ValueError(f"{t.name} holds {len(doc['rows'])} placements")
        out.append(doc["rows"])
    return out


def main() -> int:
    """Write the plan, count a part's tasks, run one, or compose."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    plan = steps.add_parser("plan")
    plan.add_argument("--registry", type=Path, required=True)
    plan.add_argument("--egghosts", type=Path, required=True)
    plan.add_argument("--archives", type=int, default=ARCHIVES)
    plan.add_argument("--replication", action="store_true")
    plan.add_argument("--out", type=Path, required=True)
    count = steps.add_parser("count")
    count.add_argument("--plan", type=Path, required=True)
    count.add_argument("--part", choices=PARTS, required=True)
    task = steps.add_parser("task")
    task.add_argument("--plan", type=Path, required=True)
    task.add_argument("--part", choices=PARTS, required=True)
    task.add_argument("--registry", type=Path, default=None)
    task.add_argument("--tables", type=Path, default=None)
    task.add_argument("--index", type=int, required=True)
    task.add_argument("--out", type=Path, required=True)
    comp = steps.add_parser("compose")
    comp.add_argument("--plan", type=Path, required=True)
    comp.add_argument("--records", type=Path, required=True)
    comp.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if args.step == "plan":
        design = build_plan(
            args.registry, args.egghosts, archives=args.archives, replication=args.replication
        )
        write_exclusive(args.out, json.dumps(design).encode("utf-8"))
        print(
            f"{len(design['planned'])} events, keys {design['table_keys']}, "
            f"{len(tasks(design, 'overlap'))} archives -> {args.out}"
        )
        return 0
    if args.step == "compose":
        if args.out.exists():
            sys.exit(f"refused before reading: {args.out} already exists")
        design = json.loads(args.plan.read_text(encoding="utf-8"))
        if int(design.get("seed", -1)) != SEED:
            sys.exit("refused before reading: the plan was not written at this seed")
        try:
            archives = read_archives(design, args.records)
        except ValueError as refused:
            sys.exit(f"refused: {refused}")
        out = compose(archives)
        write_exclusive(args.out, json.dumps(out, indent=2).encode("utf-8"))
        print(
            json.dumps(
                {"reading": out["reading"], "false_blocks": out.get("false_blocks")}, indent=1
            )
        )
        return 0
    design = json.loads(args.plan.read_text(encoding="utf-8"))
    if int(design.get("seed", -1)) != SEED:
        sys.exit("refused: the plan was not written at this seed")
    table_of = tasks(design, args.part)
    if args.step == "count":
        print(len(table_of))
        return 0
    if not 0 <= args.index < len(table_of):
        sys.exit(f"refused: --index {args.index} is outside the {len(table_of)} tasks")
    target = table_of[args.index]
    path = args.out / f"{target.name}.json"
    if path.exists():
        print(f"{target.name} is already recorded; skipped")
        return 0
    registry = EventRegistry(events=())
    if args.part != "table":
        if args.registry is None:
            sys.exit("refused: a placement task reads the registry")
        if hashlib.sha256(args.registry.read_bytes()).hexdigest() != design["registry_sha256"]:
            sys.exit("refused: the registry is not the plan's")
        registry = parse_registry_html(args.registry.read_text(encoding="utf-8"))
    try:
        head = start_state(Path(__file__))
    except RuntimeError as refused:
        sys.exit(f"refused: {refused}")
    started = datetime.now(UTC)
    clock = time.perf_counter()
    body = run_task(design, target, registry=registry, tables=args.tables)
    doc: dict[str, Any] = {
        "task": asdict(target),
        "design_sha256": design_digest(design),
        **body,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - clock, workers=1, git_head=head
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_exclusive(path, json.dumps(doc).encode("utf-8"))
    print(f"{target.name}: {doc['provenance']['wall_s']:.0f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
