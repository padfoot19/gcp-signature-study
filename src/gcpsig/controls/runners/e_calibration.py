r"""§9.5's sizing reach probe, the one part of §9.5's harness kept after its retirement.

**§9.5 is retired** (amendment 2026-12-08, seventh entry): E, the number of §7.8-D2's roster
epochs, is ten by rule (:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNT`), K's writer composes it from
that constant, and the lock-in gate waits for no §9.5 verdict. §9.5 runs nothing. Its selection
(the E maximising P(adopt | planted) − P(adopt | clean) over E ∈ {1, …, 10}), the bisection that
would have sized its plant for the real run, the real run's plan, its checks and its verdict, with
the reader K's writer and the gate held it by, are removed from this module and from its driver
(``scripts/study1_e_calibration.py``), and its lock-in job is withdrawn. What is left serves the
reach probe, which still runs from here, the sum-engine bench, and §9.4's egg-host lock.

**What is kept, and why.**

- **The sizing reach probe** (:data:`PROBE_KIND`; ``docs/phase6_diagnostics.md`` 2026-12-07,
  second entry), the measurement the amendment rests on: the sizing's first read alone, at the
  bracket's top on the real sizing's geometry, a dated pre-R measurement at its own seed
  (:data:`PROBE_SEED`). Its record is :class:`SizingReachResult` under :data:`SIZING_PROBE_ID`,
  the read's Type-I with its interval and whether it reaches the target
  (:func:`sizing_reach`, :func:`sizing_state` at one step), the owner's diagnostic reads beyond
  the bracket (:data:`PROBE_DIAGNOSTIC_MAGNITUDES`, :func:`diagnostic_beyond_bracket`), and each
  replicate's mean span positions, events against baselines (:func:`span_positions`), from which
  the drift's first-order contrast (:func:`first_order_contrast`). Kept whole, with what it reads:
  the synthetic coverage (:class:`Coverage`, :func:`coverage_of`), the clean and planted trials
  (:class:`TrialArchive`, :func:`drift_scale`), the sizing's streams and its Test A on either
  engine (:func:`sizing_p`), and the record contract (:func:`record_failures`).
- **The sum-engine bench's part C** (``scripts/study1_era_engine_bench.py``;
  ``docs/phase6_diagnostics.md`` 2026-12-07, third entry) reads :class:`Coverage`,
  :class:`TrialArchive`, :func:`sizing_record`, the sizing's seeds and :func:`sizing_p`; they are
  the probe's own.
- **The egg-host lock's reader** (:func:`egghosts_failures`, :func:`locked_egghosts_sha256`,
  :class:`EggHostsNotLockedError`, :data:`AUXILIARY_MANIFEST`), which §9.4's lock-in battery
  (``scripts/study1_battery_lockin.py``) holds its central plan to. It is §9.4's now; it stays here
  so that the battery's driver and its tests are unchanged by this retirement.

**Reproduction routes.** A dated measurement is re-derived at the commit it ran, not at HEAD:

- the pilot (``docs/phase6_diagnostics.md`` 2026-12-07): the driver at ``f4801d6a``, its job
  ``scripts/hpc/calibration/study1_e_calibration_pilot.pbs`` pinned to ``c7c07c73``. Its kind, its
  placements, checks and composed verdict are removed here; that commit holds them.
- the reach probe (``docs/phase6_diagnostics.md`` 2026-12-07, second entry): Vanda job ``1712269``
  at ``d3bcf9ab``, code ``4944dcd7``, the pin of its job
  ``scripts/hpc/calibration/study1_e_sizing_probe.pbs``. Its ``plan --sizing-probe``, ``size``
  and ``compose`` are kept here, with the tests written for them, so it also runs from HEAD.
- the sum engine at the sizing's geometry (``docs/phase6_diagnostics.md`` 2026-12-07, third
  entry): Vanda job ``1710654`` from a clone at ``1476fe38``
  (``docs/preregistration_design_notes.md``), whose plan was the driver's
  ``plan --synthetic-stand-in``, a kind removed here.

All three commits are in this branch's history.

**The superseded design** is recorded where it was decided: ``docs/drafts/s9_5_design_note.md``,
the driver's docstring at ``f4801d6a``, and the registry entry ``s1-era-epoch-count-calibration``'s
history.

References
----------
- ``docs/pre_registration.md`` §9.5 (retired), §7.8-D2, §9.4 (Geometry), §4.5; amendments
  2026-12-05 (second entry), 2026-12-07 (third entry) and 2026-12-08 (seventh entry: §9.5 retired).
- ``docs/phase6_diagnostics.md`` 2026-12-07 (first to third entries).
- ``docs/preregistration_design_notes.md`` 2026-12-06 (fourth entry), item 7: the decided forks;
  (ninth entry), item 1: the sizing's engine (Q12).
- ``docs/optimization_ledger.md`` row 26: the sum engine, measured against production.
- Salmon, Moraes, Dror & Shaw (2011), "Parallel random numbers: as easy as 1, 2, 3" (SC11): the
  Philox counter-based generator.
- Clopper & Pearson (1934), Biometrika 26:404–413: the interval on each rate.
"""

from __future__ import annotations

import math
import resource
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.stats import binom

from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.alternatives import auxiliary as aux
from gcpsig.alternatives.egghosts import Period
from gcpsig.config import MAIN_SET
from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners.level_locus_followup import clopper_pearson
from gcpsig.controls.runners.null_stream import TYPE_I_RATE_LEVEL
from gcpsig.eventset.epochs import ERA_EPOCH_COUNTS
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import (
    linear_sum_permutation_test,
    require_prereg_permutations,
)
from gcpsig.paths.features import N_CHANNELS, phi_weight
from gcpsig.paths.signature import HEADLINE_DEPTH
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3.run import HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

#: The id §9.5's plan carries (``plan.json``'s ``control_id``), the probe's among them. A composed
#: calibration carried it as its control id until §9.5 was retired (amendment 2026-12-08, seventh
#: entry); the lock-in gate no longer knows it.
E_CALIBRATION_ID: Final[str] = "§9.5 (E calibration)"
#: §9.5's grid, the era check's own (:data:`gcpsig.eventset.epochs.ERA_EPOCH_COUNTS`): the probe's
#: plan records the cut at each E of it, as the retired plan did.
E_GRID: Final[tuple[int, ...]] = tuple(ERA_EPOCH_COUNTS)
#: The planted archive's size: the headline's pooled Test A Type-I on the synthetic main set, twice
#: nominal (§9.5). Compared exactly.
TARGET_TYPE_I: Final[Fraction] = Fraction(1, 10)
#: The sizing's bracket top, ``a_max`` = 4 (the owner's decision of 2026-12-06, the note's Q6): the
#: magnitude the probe's deciding read is at. (The retired real sizing read it first and bisected
#: below it, 8 reads in all.)
A_MAX: Final[float] = 4.0
#: The sizing's replicates a read (the design note's §6, "The replicates. 400."): the probe's count,
#: the retired real run's.
SIZING_REPLICATES: Final[int] = 400

#: The sizing's streams, each under the run's seed: the match, the trials and the Test A
#: permutations. (§9.5's placement and check-trial streams, 9_501 and 9_502, are retired with its
#: checks.) The era check's own placement and permutation streams are 7_823 and 7_821; §9.4's
#: lock-in streams are 9_401 and 9_402.
SIZING_MATCH_STREAM: Final[int] = 9_503
SIZING_TRIAL_STREAM: Final[int] = 9_504
SIZING_TEST_A_STREAM: Final[int] = 9_505


#: §9.5's sizing reach probe (2026-12-07): the sizing's first read alone, at the bracket's top
#: (``a_max``) on the real sizing's geometry and count, a dated pre-R measurement of whether the
#: real sizing could reach its target. It could not, and §9.5 was retired (amendment 2026-12-08,
#: seventh entry). It sizes no plant and selects nothing; its record is :class:`SizingReachResult`
#: under :data:`SIZING_PROBE_ID`, which nothing at lock-in reads.
PROBE_KIND: Final[str] = "sizing_probe"
#: The probe's seed, a dated measurement's own (amendment 2026-10-08), fixed here before any
#: replicate and different from every other seed §9.5 drew from: ``RNG_SEED`` (the retired real
#: run's and a stand-in's), 2026120621 (the pilot's, at ``f4801d6a``) and the sizing-engine bench's
#: 2026120634 (``scripts/study1_era_engine_bench.py``).
PROBE_SEED: Final[int] = 2026120701
#: The control id the probe's record carries. The lock-in gate does not know it, so a probe's record
#: in a verdict directory is refused as any unknown id is.
SIZING_PROBE_ID: Final[str] = "§9.5 (sizing reach probe)"
#: The probe's diagnostic reads beyond the bracket (the owner's request, 2026-12-07): a = 40 and
#: a = 400, on the same replicates, matches, trial keys and permutation seeds as its read at a_max,
#: so every difference between the three reads is paired. They are recorded as diagnosis and decide
#: nothing (:func:`diagnostic_beyond_bracket`): whether the real sizing reaches is read at a_max = 4
#: alone, and the bracket's a_max stays 4.
PROBE_DIAGNOSTIC_MAGNITUDES: Final[tuple[float, ...]] = (40.0, 400.0)

#: The probe's c, and the pilot's: the provisional value (``docs/phase6_diagnostics.md`` 2026-08-24;
#: register S10). The retired real run would have read §9.1's selected c.
PILOT_C_PHI: Final[float] = 0.5

#: The sizing's two Test A engines (:func:`sizing_p`). ``"production"`` is Test A's feature entry,
#: :func:`gcpsig.supervised.test_a.run_test_a_on_features`, which rebuilds three Grams a draw and
#: which headline Test A runs on. ``"sum"`` is the era check's engine,
#: :func:`gcpsig.mmd.permutation.linear_sum_permutation_test`: the same draws, each draw's
#: statistic from sufficient sums, a draw near the observed statistic handed back to production's
#: estimator (``docs/optimization_ledger.md`` row 26). The probe's sizing scores on the sum engine,
#: as the retired real run's would have (the owner's decision of 2026-12-06, Q12,
#: ``docs/preregistration_design_notes.md`` 2026-12-06, ninth entry); the pilot, built before it,
#: scored on production's, which the sum-engine bench reads beside it.
SIZING_ENGINE_PRODUCTION: Final[str] = "production"
SIZING_ENGINE_SUM: Final[str] = "sum"
SIZING_ENGINES: Final[tuple[str, str]] = (SIZING_ENGINE_PRODUCTION, SIZING_ENGINE_SUM)

#: The drift's span: the main set's first second to the second after its last day (§4.3).
DRIFT_START: Final[datetime] = datetime(
    MAIN_SET[0].year, MAIN_SET[0].month, MAIN_SET[0].day, tzinfo=UTC
)
DRIFT_END: Final[datetime] = datetime(
    MAIN_SET[1].year, MAIN_SET[1].month, MAIN_SET[1].day, tzinfo=UTC
) + timedelta(days=1)

#: The pieces a record's cost is read in, each with its wall seconds and the process's peak memory
#: at its end.
PIECE_FIELDS: Final[tuple[str, str]] = ("wall_s", "peak_rss_gb")

#: Binomial(200, ½)'s CDF at 0 … 200, its last entry exactly 1 so no uniform in [0, 1) passes it.
_CDF: Final[npt.NDArray[np.float64]] = np.concatenate(
    [binom.cdf(np.arange(TRIAL_SIZE), TRIAL_SIZE, 0.5), [1.0]]
)


# --------------------------------------------------------------------------------------- seeds


def _state(seed: int, *parts: int) -> np.random.SeedSequence:
    return np.random.SeedSequence(int(seed), spawn_key=tuple(int(p) for p in parts))


def sizing_match_rng(seed: int, replicate: int) -> np.random.Generator:
    """Return a sizing replicate's §4.5 match stream."""
    return np.random.default_rng(_state(seed, SIZING_MATCH_STREAM, replicate))


def sizing_trial_key(seed: int, replicate: int) -> tuple[int, int]:
    """Return a sizing replicate's trial key, the same at every magnitude."""
    words = _state(seed, SIZING_TRIAL_STREAM, replicate).generate_state(2, np.uint64)
    return int(words[0]), int(words[1])


def sizing_test_a_seed(seed: int, replicate: int) -> int:
    """Return a sizing replicate's Test A permutation seed, the same at every magnitude."""
    return int(_state(seed, SIZING_TEST_A_STREAM, replicate).generate_state(1)[0])


# ------------------------------------------------------------------------------------ coverage


def _unix(when: date | datetime) -> int:
    if isinstance(when, datetime):
        if when.tzinfo is None:
            raise ValueError(f"{when} is naive")
        return math.ceil(when.timestamp())
    return int(datetime(when.year, when.month, when.day, tzinfo=UTC).timestamp())


def _merged(intervals: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    out: list[list[int]] = []
    for lo, hi in sorted(intervals):
        if out and lo <= out[-1][1]:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return tuple((lo, hi) for lo, hi in out)


@dataclass(frozen=True)
class Coverage:
    """Each egg's reporting seconds over a span: sorted, disjoint, half-open Unix-second intervals.

    The synthetic archive's whole missingness model (fork (a)): an egg reports every second of
    its intervals and none outside them, and no day is missing.
    """

    first_day: date
    last_day: date
    intervals: Mapping[int, tuple[tuple[int, int], ...]]

    def _days(self) -> list[date]:
        return [
            self.first_day + timedelta(days=k)
            for k in range((self.last_day - self.first_day).days + 1)
        ]

    def eggs_on(self, day: date) -> tuple[int, ...]:
        """Return the eggs reporting at least one second of ``day``, ascending."""
        lo, hi = _unix(day), _unix(day) + DAY_SECONDS
        return tuple(
            egg
            for egg in sorted(self.intervals)
            if any(a < hi and b > lo for a, b in self.intervals[egg])
        )

    def day_rosters(self) -> tuple[frozenset[int], ...]:
        """Return each day's roster, the eggs reporting on it: what the cut reads (§9.5)."""
        return tuple(frozenset(self.eggs_on(d)) for d in self._days())

    def header_rosters(self, inputs: Mapping[str, Any]) -> ef.HeaderRosters:
        """Return the rosters as the real cut reads a fetch's headers, with their inputs."""
        return ef.HeaderRosters(
            first_day=self.first_day,
            last_day=self.last_day,
            rosters=self.day_rosters(),
            inputs=dict(inputs),
        )

    def index(self) -> ArchiveIndex:
        """Return the per-second valid-cell index §4.5's matcher reads.

        A day every egg of which reports throughout shares one read-only packed array per egg
        count, so the index holds little more than the days some period starts or ends in.
        """
        full: dict[int, npt.NDArray[np.uint8]] = {}
        days: dict[date, DayCells] = {}
        for day in self._days():
            lo = _unix(day)
            hi = lo + DAY_SECONDS
            eggs = self.eggs_on(day)
            if not eggs:
                continue
            spans = [
                [
                    (max(a, lo) - lo, min(b, hi) - lo)
                    for a, b in self.intervals[e]
                    if a < hi and b > lo
                ]
                for e in eggs
            ]
            if all(s == [(0, DAY_SECONDS)] for s in spans):
                if len(eggs) not in full:
                    packed = np.packbits(np.ones((len(eggs), DAY_SECONDS), dtype=bool), axis=1)
                    packed.flags.writeable = False
                    full[len(eggs)] = packed
                packed = full[len(eggs)]
            else:
                bits = np.zeros((len(eggs), DAY_SECONDS), dtype=bool)
                for row, pieces in enumerate(spans):
                    for a, b in pieces:
                        bits[row, a:b] = True
                packed = np.packbits(bits, axis=1)
                packed.flags.writeable = False
            days[day] = DayCells(day=day, egg_ids=eggs, packed=packed)
        return ArchiveIndex(first_day=self.first_day, last_day=self.last_day, days=days)

    def as_record(self) -> dict[str, Any]:
        """Return the coverage as its plan records it."""
        return {
            "first_day": self.first_day.isoformat(),
            "last_day": self.last_day.isoformat(),
            "intervals": {
                str(e): [list(iv) for iv in ivs] for e, ivs in sorted(self.intervals.items())
            },
        }

    @classmethod
    def from_record(cls, doc: Mapping[str, Any]) -> Coverage:
        """Read :meth:`as_record` back."""
        return cls(
            first_day=date.fromisoformat(doc["first_day"]),
            last_day=date.fromisoformat(doc["last_day"]),
            intervals={
                int(e): tuple((int(a), int(b)) for a, b in ivs)
                for e, ivs in doc["intervals"].items()
            },
        )


def coverage_of(
    periods: Iterable[Period],
    kept: Mapping[int, Iterable[int]],
    *,
    first_day: date = MAIN_SET[0],
    last_day: date = MAIN_SET[1],
    excluded: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> Coverage:
    """Return each egg's reporting seconds: its egg-host periods, in the years it is kept.

    ``kept`` maps a year to the eggs §9.4's thinning keeps in it; an egg reports in year ``y``
    every second one of its periods is open (:meth:`gcpsig.alternatives.egghosts.Period.covers`)
    if it is kept in ``y``. ``excluded`` are §4.2's unsynchronised eggs, which the real index and
    the real header rosters both drop.

    Raises
    ------
    ValueError
        If the span is empty or a period's bound is naive.
    """
    if last_day < first_day:
        raise ValueError(f"the span {first_day} to {last_day} is empty")
    span = (_unix(first_day), _unix(last_day) + DAY_SECONDS)
    keep = {int(y): frozenset(int(e) for e in eggs) for y, eggs in kept.items()}
    pieces: dict[int, list[tuple[int, int]]] = {}
    for p in periods:
        if p.egg_id in excluded:
            continue
        lo = span[0] if p.valid_from is None else max(span[0], _unix(p.valid_from))
        hi = span[1] if p.valid_to is None else min(span[1], _unix(p.valid_to))
        for year in range(first_day.year, last_day.year + 1):
            if p.egg_id not in keep.get(year, frozenset()):
                continue
            a = max(lo, _unix(date(year, 1, 1)))
            b = min(hi, _unix(date(year + 1, 1, 1)))
            if a < b:
                pieces.setdefault(p.egg_id, []).append((a, b))
    return Coverage(
        first_day=first_day,
        last_day=last_day,
        intervals={egg: _merged(iv) for egg, iv in sorted(pieces.items())},
    )


# ------------------------------------------------------------------------------- trial values


def drift_scale(seconds: npt.NDArray[np.int64], magnitude: float) -> npt.NDArray[np.float64]:
    """Return ``s(t) = 1 + a·(t − t0)/(t1 − t0)`` at Unix seconds ``t``: the planted variance scale."""
    t0, t1 = DRIFT_START.timestamp(), DRIFT_END.timestamp()
    return np.asarray(
        1.0 + magnitude * (seconds.astype(np.float64) - t0) / (t1 - t0), dtype=np.float64
    )


class TrialArchive:
    """Trial values on an index's valid cells: clean at ``magnitude`` 0, planted above it.

    Egg ``e``'s value at Unix second ``t`` is drawn from Philox4x64 under ``key``, at the counter
    ``(t // 4, e, 0, 0)``, lane ``t mod 4``: random access, so every window reading a second reads
    the same value, and nothing is drawn for a second no window reads. The uniform is mapped to
    Binomial(200, ½) by its inverse CDF; the planted value is ``100 + √s(t)·(x − 100)`` on the same
    uniform, so the two archives share every draw (:func:`drift_scale`). :meth:`window` serves a
    window as ``build_window`` serves the cleaned archive's: its active eggs in order, float32
    trial sums, NaN and invalid where an egg did not report.
    """

    def __init__(
        self, index: ArchiveIndex, key: tuple[int, int], *, magnitude: float = 0.0
    ) -> None:
        if not math.isfinite(magnitude) or magnitude < 0:
            raise ValueError(
                f"the plant's magnitude must be finite and non-negative; got {magnitude}"
            )
        self.index = index
        self.key = np.array(key, dtype=np.uint64)
        self.magnitude = float(magnitude)

    def uniforms(self, egg: int, first: int, n: int) -> npt.NDArray[np.float64]:
        """Return egg ``egg``'s uniforms at Unix seconds ``first`` to ``first + n − 1``."""
        block = first // 4
        lane = first - 4 * block
        gen = np.random.Philox(key=self.key, counter=np.array([block, egg, 0, 0], dtype=np.uint64))
        raw = np.asarray(gen.random_raw(lane + n), dtype=np.uint64)[lane:]
        return np.asarray((raw >> np.uint64(11)).astype(np.float64) * 2.0**-53, dtype=np.float64)

    def values(self, egg: int, first: int, n: int) -> npt.NDArray[np.float64]:
        """Return egg ``egg``'s trial values at Unix seconds ``first`` to ``first + n − 1``."""
        x = np.searchsorted(_CDF, self.uniforms(egg, first, n), side="right").astype(np.float64)
        if self.magnitude == 0.0:
            return x
        scale = np.sqrt(drift_scale(np.arange(first, first + n, dtype=np.int64), self.magnitude))
        return np.asarray(
            TRIAL_THEORETICAL_MEAN + scale * (x - TRIAL_THEORETICAL_MEAN), dtype=np.float64
        )

    def window(self, t_start: datetime, duration_seconds: int) -> Window:
        """Return the window ``[t_start, t_start + duration_seconds)``."""
        if t_start.tzinfo is None or t_start.microsecond:
            raise ValueError(f"t_start must be aware and on the whole-second grid; got {t_start}")
        first = int(t_start.timestamp())
        pieces: list[tuple[int, DayCells, int, int]] = []
        t = first
        while t < first + duration_seconds:
            day = datetime.fromtimestamp(t, UTC).date()
            day_start = _unix(day)
            stop = min(first + duration_seconds, day_start + DAY_SECONDS)
            cells = self.index.days.get(day)
            if cells is not None:
                pieces.append((t - first, cells, t - day_start, stop - t))
            t = stop
        eggs = sorted({e for _, cells, _, _ in pieces for e in cells.egg_ids})
        column = {e: i for i, e in enumerate(eggs)}
        valid = np.zeros((duration_seconds, len(eggs)), dtype=bool)
        for offset, cells, within, length in pieces:
            cols = [column[e] for e in cells.egg_ids]
            valid[offset : offset + length, cols] = cells.valid(within, within + length).T
        active: npt.NDArray[np.bool_] = np.asarray(valid.any(axis=0), dtype=bool)
        ids = tuple(e for e, a in zip(eggs, active, strict=True) if a)
        mask = valid[:, active]
        sums = np.full(mask.shape, np.nan, dtype=np.float32)
        for col, egg in enumerate(ids):
            vals = self.values(egg, first, duration_seconds)
            sums[mask[:, col], col] = vals[mask[:, col]]
        return Window(
            t_start=t_start,
            duration_seconds=duration_seconds,
            egg_ids=ids,
            trial_sums=sums,
            valid_mask=mask,
        )


# ------------------------------------------------------------------------------- timed pieces


def peak_rss_gb() -> float:
    """Return the process's peak resident memory so far, in GiB (``ru_maxrss`` is KiB on Linux)."""
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) / 1024**2


def _piece(started: float) -> dict[str, float]:
    """Return a piece's cost: wall seconds since ``started`` and the process's peak memory now."""
    return {"wall_s": time.perf_counter() - started, "peak_rss_gb": peak_rss_gb()}


# ------------------------------------------------------------------------------------- sizing


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def sizing_record(
    replicate: int, planned: Sequence[PlannedWindow], matched: Sequence[MatchedWindow]
) -> dict[str, Any]:
    """Return a sizing replicate's match as a placement record holds one.

    So the era check's readers (:func:`gcpsig.controls.era_freeze.placement_contrast`,
    :func:`~gcpsig.controls.era_freeze.epoch_replicate`) read it unchanged.
    """
    if len(planned) != len(matched):
        raise ValueError(f"{len(planned)} windows but {len(matched)} matches")
    return {
        "replicate": int(replicate),
        "events": [{"t_window": _jsonable(asdict(w))} for w in planned],
        "test_a": [_jsonable(asdict(m)) for m in matched],
    }


def sizing_p(
    record: Mapping[str, Any],
    *,
    source: Callable[[datetime, int], Window],
    c_phi: float,
    n_permutations: int,
    seed: int,
    engine: str,
    exploratory_reason: str | None = None,
) -> tuple[float, dict[str, dict[str, float]]]:
    """Return a sizing replicate's headline pooled Test A p on one archive, and its pieces' costs.

    The headline's Test A: every event's window against its §4.5 baselines, pooled, linear kernel,
    at the headline depth and T, c and ``n_permutations`` permutations seeded by ``seed`` (§6.1),
    on the named ``engine`` (:data:`SIZING_ENGINES`):

    - ``"production"``: Test A's feature entry (``run_test_a_on_features``), three Grams rebuilt
      a draw, as headline Test A runs. The pilot's sizing, built before Q12, scores on it.
    - ``"sum"``: the same test on the era check's engine (``linear_sum_permutation_test``), on the
      same φ-weighted features, ``n_permutations`` and ``seed``: the same draws, each draw's
      statistic from the groups' sums, and a draw within its guard band of the observed statistic
      evaluated by production's estimator, so its p is production's (``docs/optimization_ledger.md``
      row 26). The probe's sizing scores on it, as the retired real run's would have (the owner's
      decision of 2026-12-06, Q12, ``docs/preregistration_design_notes.md`` 2026-12-06, ninth
      entry): about 9.8 s a replicate
      at 468 + 4,680 rows on Vanda against production's 6,646 s. Headline Test A on the archive
      keeps production's engine.

    The B floor and the engine are refused here, before the replicate's features are built, the B
    floor as Test A refuses it; c is refused as Test A's feature entry refuses it.

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below the pre-registered floor and no ``exploratory_reason`` is
        given.
    ValueError
        If ``engine`` is not one of :data:`SIZING_ENGINES`, ``c_phi`` is not positive and finite,
        or as the engine refuses the features.
    """
    require_prereg_permutations(
        n_permutations,
        context="§9.5's sizing (the headline's pooled Test A)",
        exploratory_reason=exploratory_reason,
    )
    if engine not in SIZING_ENGINES:
        raise ValueError(f"the sizing's engine must be one of {SIZING_ENGINES}; got {engine!r}")
    started = time.perf_counter()
    rep = ef.epoch_replicate(None, record, window_of=source)
    features = _piece(started)
    started = time.perf_counter()
    if engine == SIZING_ENGINE_SUM:
        if not (math.isfinite(c_phi) and c_phi > 0.0):
            raise ValueError(f"c_phi must be positive and finite; got {c_phi}")
        x = phi_weight(rep.event_features, c=c_phi, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
        y = phi_weight(rep.baseline_features, c=c_phi, n_channels=N_CHANNELS, depth=HEADLINE_DEPTH)
        p = linear_sum_permutation_test(x, y, n_permutations, seed=seed).p_value
    else:
        p = run_test_a_on_features(
            rep.event_features,
            rep.baseline_features,
            depth=HEADLINE_DEPTH,
            T_seconds=HEADLINE_T,
            c_phi=c_phi,
            kernel="linear",
            B=n_permutations,
            seed=seed,
            exploratory_reason=exploratory_reason,
        ).p_value
    return float(p), {"features": features, "test_a": _piece(started)}


def type_i_count(p_values: Iterable[float]) -> tuple[int, int]:
    """Return how many of ``p_values`` reject at Test A's level, and how many there are."""
    ps = [float(p) for p in p_values]
    return sum(p < TYPE_I_RATE_LEVEL for p in ps), len(ps)


@dataclass(frozen=True)
class SizingState:
    """Where the bisection on the plant's magnitude stands."""

    #: Each magnitude read, in order, with its rejections and replicates.
    path: tuple[tuple[float, int, int], ...]
    #: The magnitude to read next; ``None`` once the bisection is done or cannot reach the target.
    next_magnitude: float | None
    #: The sized magnitude: the smallest read whose Type-I is at least the target.
    sized: float | None
    #: ``False`` if even the bracket's top reads below the target; ``None`` while open.
    reachable: bool | None


def sizing_state(
    rates: Mapping[float, tuple[int, int]],
    *,
    a_max: float,
    steps: int,
    target: Fraction = TARGET_TYPE_I,
) -> SizingState:
    """Return the bisection's state from the Type-I counts read so far.

    The first read is at ``a_max``; if its Type-I is below ``target`` the target is not reachable
    in the bracket and the bisection stops. Each later read is the midpoint of the bracket
    ``[lo, hi]``, ``hi`` moving down to it at a Type-I of at least ``target`` and ``lo`` up to it
    otherwise, for ``steps`` reads in all. The sized magnitude is the last ``hi``. Every read is
    made on the same replicates, so each step compares paired counts (common random numbers).

    Raises
    ------
    ValueError
        If ``a_max`` is not positive and finite, ``steps`` is below 1, or a count is impossible.
    """
    if not (math.isfinite(a_max) and a_max > 0):
        raise ValueError(f"a_max must be positive and finite; got {a_max}")
    if steps < 1:
        raise ValueError(f"steps must be at least 1; got {steps}")
    lo, hi = 0.0, float(a_max)
    a = hi
    path: list[tuple[float, int, int]] = []
    for step in range(steps):
        if a not in rates:
            return SizingState(tuple(path), a, None, None)
        k, n = rates[a]
        if not (n > 0 and 0 <= k <= n):
            raise ValueError(f"an impossible count at {a}: {k} of {n}")
        path.append((a, int(k), int(n)))
        hit = Fraction(int(k), int(n)) >= target
        if step == 0:
            if not hit:
                return SizingState(tuple(path), None, None, False)
        elif hit:
            hi = a
        else:
            lo = a
        a = (lo + hi) / 2
    return SizingState(tuple(path), None, hi, True)


# ---------------------------------------------------------------------------- the probe's reads


def rate(k: int, n: int) -> dict[str, Any]:
    """Return a rate with its Clopper–Pearson 95% interval, as the report carries it."""
    return {"k": k, "n": n, "rate": k / n if n else None, "interval": clopper_pearson(k, n)}


def sizing_reach(state: SizingState) -> dict[str, Any]:
    """Return the sizing's first read as the reach probe reports it (:data:`PROBE_KIND`).

    The magnitude read (``a``, the bracket's top), its Type-I (the share of p below Test A's
    level, :func:`type_i_count`) with its Clopper–Pearson 95% interval (:func:`rate`), the target,
    and whether the read reaches it. ``reaches`` is the bisection's own verdict on that one read,
    :func:`sizing_state` at one step, so the probe says what the real sizing would have concluded
    from the same count: at a share below the target the real run would have stopped there and
    selected no E (amendment 2026-12-07, third entry). It read below, and §9.5 was retired
    (amendment 2026-12-08, seventh entry).

    Raises
    ------
    ValueError
        If the first read is not recorded yet.
    """
    if not state.path:
        raise ValueError("the sizing's first read is not recorded")
    a, k, n = state.path[0]
    first = sizing_state({a: (k, n)}, a_max=a, steps=1)
    return {
        "a": a,
        "type_i": rate(k, n),
        "target": str(TARGET_TYPE_I),
        "reaches": first.reachable is True,
    }


def span_position(start: datetime, duration_seconds: int) -> float:
    """Return a window's mean position in the drift's span, over the seconds it reads.

    ``(t − t0)/(t1 − t0)`` averaged over the window's seconds ``start`` to
    ``start + duration_seconds − 1``, t0 and t1 the drift's span (:data:`DRIFT_START`,
    :data:`DRIFT_END`). The planted scale is linear in t (:func:`drift_scale`), so the window's mean
    planted variance scale is ``1 + a`` times this.
    """
    t0, t1 = DRIFT_START.timestamp(), DRIFT_END.timestamp()
    return (start.timestamp() + (duration_seconds - 1) / 2 - t0) / (t1 - t0)


def span_positions(record: Mapping[str, Any]) -> dict[str, Any]:
    """Return a sizing match's mean span positions: its events', its baselines' and the difference.

    Each window as the pooled Test A reads it (:func:`gcpsig.controls.era_freeze.placement_contrast`,
    one row an event window and one a baseline window), at :func:`span_position`. The difference is
    the baselines' mean minus the events'; at a magnitude ``a`` it gives the drift's first-order
    contrast (:func:`first_order_contrast`).

    Raises
    ------
    ValueError
        If the match has no event or no baseline.
    """
    events: list[float] = []
    baselines: list[float] = []
    for window, match in ef.placement_contrast(record):
        events.append(span_position(window.t_start, window.duration_seconds))
        baselines.extend(span_position(b, match.duration_seconds) for b in match.baselines)
    if not events or not baselines:
        raise ValueError(
            f"replicate {record.get('replicate')!r}: a match with {len(events)} events and "
            f"{len(baselines)} baselines has no contrast"
        )
    e, b = float(np.mean(events)), float(np.mean(baselines))
    return {
        "replicate": int(record["replicate"]),
        "events": e,
        "baselines": b,
        "baselines_minus_events": b - e,
    }


def first_order_contrast(
    positions: Sequence[Mapping[str, Any]], magnitude: float
) -> dict[str, Any]:
    """Return the drift's first-order contrast at ``magnitude`` over the replicates' matches.

    Per replicate, the relative difference of the mean planted variance scale between its
    baselines and its events, ``a·(b − e)/(1 + a·e)`` with ``e`` and ``b`` their mean span positions
    (:func:`span_positions`): the mean variance contrast Test A sees at first order. Its mean, least
    and greatest over the replicates.

    Raises
    ------
    ValueError
        If no replicate is given.
    """
    if not positions:
        raise ValueError("no replicate's span positions")
    a = float(magnitude)
    values = [
        a * float(p["baselines_minus_events"]) / (1.0 + a * float(p["events"])) for p in positions
    ]
    return {"mean": float(np.mean(values)), "least": min(values), "greatest": max(values)}


def span_record(positions: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the probe's span positions as its record carries them.

    The drift's span, each replicate's (:func:`span_positions`), and the difference's mean, least
    and greatest.

    Raises
    ------
    ValueError
        If no replicate is given.
    """
    if not positions:
        raise ValueError("no replicate's span positions")
    differences = [float(p["baselines_minus_events"]) for p in positions]
    return {
        "span": [DRIFT_START.isoformat(), DRIFT_END.isoformat()],
        "replicates": [dict(p) for p in positions],
        "baselines_minus_events": {
            "mean": float(np.mean(differences)),
            "least": min(differences),
            "greatest": max(differences),
        },
    }


def diagnostic_beyond_bracket(
    counts: Mapping[float, tuple[int, int]],
    positions: Sequence[Mapping[str, Any]],
    *,
    a_max: float,
) -> dict[str, Any]:
    """Return the probe's reads beyond the bracket as diagnosis that decides nothing.

    Each magnitude above ``a_max`` (:data:`PROBE_DIAGNOSTIC_MAGNITUDES`), in order: its Type-I with
    its Clopper–Pearson 95% interval (:func:`rate`) and the drift's first-order contrast beside it
    (:func:`first_order_contrast`). ``decides`` is ``False`` and no read carries a ``reaches``:
    whether the sizing reaches its target is the bisection's first read at ``a_max`` alone
    (:func:`sizing_reach`), and a read beyond the bracket moved nothing §9.5 decided.

    Raises
    ------
    ValueError
        If a magnitude is not above ``a_max``, or a count is impossible.
    """
    reads = []
    for a, (k, n) in sorted(counts.items()):
        if not float(a) > float(a_max):
            raise ValueError(f"a diagnostic read at a = {a} is not beyond the bracket's {a_max}")
        if not (n > 0 and 0 <= k <= n):
            raise ValueError(f"an impossible count at {a}: {k} of {n}")
        reads.append(
            {
                "a": float(a),
                "type_i": rate(int(k), int(n)),
                "first_order_contrast": first_order_contrast(positions, float(a)),
            }
        )
    return {"decides": False, "a_max": float(a_max), "reads": reads}


# ------------------------------------------------------------------------------------- records


def record_failures(
    doc: Mapping[str, Any], *, seed: int, commit: str, pieces: Sequence[str]
) -> list[str]:
    """Return why a stored record cannot be composed; empty when it can.

    A record must name the commit that computed it and the seed it drew from, both the run's,
    and carry each of ``pieces`` with its wall seconds and peak memory (:data:`PIECE_FIELDS`), so
    the pilot's prices and the run's provenance are read from the record, not inferred.
    """
    failures: list[str] = []
    if doc.get("git_commit") != commit:
        failures.append(f"computed at {doc.get('git_commit')!r}, not {commit!r}")
    record = doc.get("record")
    if not isinstance(record, Mapping):
        return [*failures, "no record"]
    if record.get("seed") != seed:
        failures.append(f"drawn from seed {record.get('seed')!r}, not {seed}")
    costs = record.get("pieces")
    if not isinstance(costs, Mapping):
        return [*failures, "no piece timings"]
    for piece in pieces:
        cost = costs.get(piece)
        if not isinstance(cost, Mapping) or not all(
            isinstance(cost.get(f), (int, float)) and math.isfinite(cost[f]) for f in PIECE_FIELDS
        ):
            failures.append(f"no {piece} timing")
    return failures


# ------------------------------------------------------------------------ the egg-host lock


class EggHostsNotLockedError(ValueError):
    """The auxiliary manifest pins no egg-host file yet, so no real run can be held to it.

    A real run reads the egg-host locked file (``data/auxiliary/egghosts_locked.csv``), whose
    sha256 ``configs/auxiliary_manifest.yaml`` pins once the owner's mapping review is done
    (:mod:`gcpsig.alternatives.auxiliary`). Until it does, a plan cannot be held to the file the
    protocol locks, and it is refused with this type rather than read (2026-12-07). §9.5's real
    verdict was its first reader; §9.4's lock-in battery is its one reader since §9.5's retirement
    (amendment 2026-12-08, seventh entry).
    """


#: The manifest the egg-host file's sha256 is read from, at call time
#: (:data:`gcpsig.alternatives.auxiliary.DEFAULT_MANIFEST_PATH`, committed at R).
AUXILIARY_MANIFEST: Path = aux.DEFAULT_MANIFEST_PATH
#: The manifest's name for the egg-host locked file.
EGGHOSTS_DATASET: Final[str] = "egghosts"


def locked_egghosts_sha256() -> str:
    """Return the sha256 :data:`AUXILIARY_MANIFEST` pins for the egg-host locked file.

    Raises
    ------
    EggHostsNotLockedError
        If the manifest pins none yet (the egg-host lock is pending the owner's mapping review).
    ValueError
        If the manifest is not in its form (:func:`gcpsig.alternatives.auxiliary.read_manifest`).
    """
    sha = aux.read_manifest(AUXILIARY_MANIFEST)[EGGHOSTS_DATASET]
    if sha is None:
        raise EggHostsNotLockedError(
            f"{AUXILIARY_MANIFEST} pins no egg-host file yet: the egg-host lock is pending the "
            "owner's mapping review, so no real run can be held to the file it locks"
        )
    return sha


def egghosts_failures(echo: Mapping[str, Any]) -> list[str]:
    """Return why the egg-host file a plan read is not the locked one; empty if it is.

    The plan records the locked file it read as ``{"egghosts_locked": path, "sha256": digest}``
    (:func:`gcpsig.alternatives.egghosts.locked_source`; §9.4's central plan, which
    ``scripts/study1_battery_lockin.py`` holds to it); a draft snapshot read under the draft mapping
    is not the locked file.

    Raises
    ------
    EggHostsNotLockedError
        If the manifest pins no egg-host file yet (:func:`locked_egghosts_sha256`).
    """
    locked = locked_egghosts_sha256()
    source = echo.get("egghosts")
    if not isinstance(source, Mapping) or "egghosts_locked" not in source:
        return ["it read no egg-host locked file: a draft snapshot, or nothing"]
    if source.get("sha256") != locked:
        return [
            f"its egg-host file's sha256 {source.get('sha256')!r} is not the one the auxiliary "
            f"manifest pins, {locked}"
        ]
    return []


@dataclass(frozen=True)
class SizingReachResult:
    """§9.5's sizing reach probe, as its record carries it (:data:`SIZING_PROBE_ID`).

    Written by ``scripts/study1_e_calibration.py``'s ``compose`` on a probe's plan
    (:data:`PROBE_KIND`): the sizing's first read alone, at the bracket's top. It sizes no plant,
    runs no check and selects nothing, and nothing at lock-in reads it: K's writer composes E from
    the constant (amendment 2026-12-08, seventh entry).
    """

    #: :data:`PROBE_KIND`.
    kind: str
    #: The plan's construction (the driver's ``ECHOED``), the commit it was written at
    #: (``plan_commit``) and its bytes' sha256.
    config_echo: Mapping[str, Any]
    seed: int
    c_phi: float
    n_permutations: int
    #: The bisection at its first read: ``engine``, ``path``, ``sized``, ``reachable``, ``open``
    #: (:func:`sizing_record_of`).
    sizing: Mapping[str, Any]
    #: The read that decides, at ``a_max``: ``a``, ``type_i`` with its interval, ``target`` and
    #: ``reaches`` (:func:`sizing_reach`), and the drift's ``first_order_contrast`` beside it.
    reach: Mapping[str, Any]
    #: The reads beyond the bracket, at :data:`PROBE_DIAGNOSTIC_MAGNITUDES` on the same replicates:
    #: each Type-I with its interval and contrast, ``decides`` ``False``
    #: (:func:`diagnostic_beyond_bracket`).
    diagnostic_beyond_bracket: Mapping[str, Any]
    #: Each replicate's match's mean span positions, events and baselines (:func:`span_record`).
    span_positions: Mapping[str, Any]
    #: Each piece's price (wall seconds, peak memory): the sizing's match, features and Test A at
    #: a_max, and the diagnostic reads' features and Test A.
    cost: Mapping[str, Any]


def sizing_record_of(state: SizingState, engine: str) -> dict[str, Any]:
    """Return the bisection's state as the probe's record carries it (``sizing``)."""
    return {
        "engine": engine,
        "path": [[a, k, n] for a, k, n in state.path],
        "sized": state.sized,
        "reachable": state.reachable,
        "open": state.next_magnitude is not None,
    }
