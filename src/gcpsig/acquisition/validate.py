"""Phase 1 validation — reproduce GCP's cumulative Stouffer Z.

Implements the analysis recipes documented at
``https://global-mind.org/recipe.html``:

- **Recipe #1** ("Standard Analysis", ~388 registry events under
  *Stouffer Z Meanshift*) — z-score using **theoretical** mean=100 and
  variance=50, per-second Stouffer Z, ``chi² = sum Z²`` over seconds.
- **Recipe #1.5** — Recipe #1 with an additional sign-flip step for
  windows carrying a negative-going prediction. Because chi² is computed
  from ``Z²``, and a uniform per-window sign flip is invariant under
  squaring, **Recipe #1.5 chi² is mathematically identical to Recipe #1
  chi²**. ``_recipe_1_chi2`` therefore *accepts* an optional
  ``sign_per_second`` array, but **no production path supplies one** —
  ``evaluate_event`` routes both RECIPE_1 and RECIPE_1_5 through the unsigned
  call, which is correct precisely because applying the flip provably changes
  nothing — verified exhaustively over all 2⁶ sign patterns on a fixture with
  missing seconds by ``TestRecipe15SignInvarianceIsExhaustive``
  (``tests/acquisition/test_validate.py``). *That sweep is real as of 2026-09-09;
  before then this sentence cited a verification present in neither the tests nor
  the diagnostics — the claim was true, the evidence was not there (review finding
  L8).* A signed-Z statistic would additionally need a direction
  field, which ``EventRecord`` does not carry. ``docs/phase1_diagnostics.md``
  states the accurate form ("accepts a ``sign_per_second`` parameter"); this
  block said "is applied" until 2026-09-09.
- **Recipe #2** ("15-minute resolution", ~34 events under *Sum Variance
  (Sum block Z²)*) — per-egg, per-15-min block ``W = Sum[z]/Sqrt[900]``,
  ``chi² = Sum[W²]``, on the recipe page's ``df = (number of blocks) ×
  (number of regs)``, the regs being the eggs that measured at least one second
  in the event's windows, so an all-NaN window has no reg and no df (until
  2026-09-09 the shape was counted, and an all-NaN window scored identically to
  perfect data). Beside it §11's check 2 computes Bancel and Nelson 2008's
  Eq. 4.1, ``W = Σz/√k`` over a block's ``k`` measured seconds, on one df for
  each (block, egg) cell holding a measured second (their Eq. 4.2), each formula
  on its own source's df (amendment 2026-12-08, fourth entry).

Recipe #3 (Device Variance, ~20 events) is deferred — it requires
permutation testing per event and is not on the critical path for the
headline cumulative Z. Affected events are recorded under
``StoufferReport.unsupported_recipe_events``.

References
----------
- ``docs/phase1_acquisition_spec.md`` §9 — **for the recipe routing and the composite
  only.** That document's §6.5, §9 step 3 and §13 specify an *empirical per-egg variance*
  z-denominator and a signed per-event Z composition; this module implements neither, and
  deliberately. The z-denominator was settled against ``recipe.html`` step 3 in
  ``docs/phase1_diagnostics.md`` 2026-05-06 (*"Resolved: theoretical variance σ² = 50 is
  the locked choice"*), and the composite is chi²-on-600-df per ``recipe.html`` step 6, not
  ΣZ/√n. The two compose *different statistics on the same data*: on two events of equal and
  opposite network shift the spec's ΣZ/√n cancels them (−0.889) while the implemented
  chi²-600 route adds them (+4.190) — the sign-blindness the XOR-cancellation critique turns
  on. The spec's stale sentences were annotated 2026-09-08; the code is unchanged.
- ``https://global-mind.org/recipe.html`` — recipes #1, #1.5, #2, #3.
- Bancel, P. A., & Nelson, R. D. (2008). The GCP event experiment: design, analytical methods,
  results. *Journal of Scientific Exploration*, 22(3), 309–333; p. 9, Eq. 4.1–4.2 (the project's
  copy, sha256 ``ea0df31a…``). Recipe #2's second formula and its degrees of freedom.
- ``docs/phase1_diagnostics.md`` (recipe routing table, theoretical-var
  confirmation, Recipe #1.5 sign-invariance note).
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Final, NamedTuple

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from scipy import stats
from scipy.special import ndtri_exp

from gcpsig.acquisition.registry import (
    EventRecord,
    EventRegistry,
    check_include_status_consistency,
    load_event_registry,
)

logger = logging.getLogger(__name__)

#: Per-event composite degrees-of-freedom target — recipe step 6's
#: "equivalent chi² on 600 df" gives every event equal weight regardless
#: of its raw window length.
COMPOSITE_DF_PER_EVENT: Final[int] = 600

#: Natural log of the smallest positive float, the clamp both log-space tail routes use.
#:
#: `chi2_to_equivalent_chi2_600` already clamped its two routes at `5e-324`; `composite_z`
#: did not, so `ndtri_exp(-inf)` propagated a bare `±inf` (review finding L1, 2026-09-09).
#: `ndtri_exp(LOG_P_FLOOR)` is `-38.44`, which is the ceiling `composite_z`'s docstring had
#: been claiming since the morning of the same day.
LOG_P_FLOOR: Final[float] = math.log(5e-324)

#: Recipe #2 block size — 15 minutes = 900 seconds (per recipe page).
RECIPE_2_BLOCK_SECONDS: Final[int] = 900

#: Theoretical mean and standard deviation of a 200-bit XOR-folded trial
#: sum, per recipe page step 3 ("mean = 100 and var = 50"). Locked.
THEORETICAL_MEAN: Final[float] = 100.0
THEORETICAL_STD: Final[float] = math.sqrt(50.0)

#: Published Stouffer Z the §11 Phase-1 integrity gate must reproduce.
#:
#: **Pre-registered verbatim**: §11 says "the published Stouffer Z = 7.31 must be
#: reproduced from the cleaned archive". Since amendment 2026-11-10 (seventh entry) §11 also
#: says what "reproduced" means; ``reproduction.py`` does that and this gate does not.
#:
#: Named for the reason the tolerance was (review finding S3, 2026-09-09). The gate's
#: predicate is ``abs(z_value - target_z) < tolerance`` — a **two**-endpoint cut, and
#: binding only the tolerance left the other end a bare keyword default. Measured: one
#: keyword at a call site (``target_z=-1.73``) turns a failing null archive into
#: ``tolerance_passed=True``, with the moved value recorded nowhere but the report's own
#: ``target_z`` field and no constant to diff it against. The parameter stays overridable —
#: tests sweep it, and the spec's 4.02 waypoint needs it — but moving it in production is
#: now a diff, not a keyword.
PHASE1_TARGET_Z: Final[float] = 7.31

#: Band of §11's second check, and of this module's own gate, ``|Z − 7.31| < tolerance``.
#:
#: **§11 fixes 0.05 since amendment 2026-11-10 (seventh entry), on another comparison.**
#: There the pipeline's composite is read against the composite of GCP's published per-event
#: values *for the same events*, once those values are shown to compose to 7.310: built in
#: ``gcpsig.acquisition.reproduction`` (2026-11-11), which reads its band from here. The gate
#: below reads the events it can compute against 7.31 itself, which a pipeline with no error
#: fails about six in seven times (``docs/phase1_diagnostics.md`` 2026-11-10): not §11's.
#:
#: Named rather than left as a bare keyword default so the gate's decision cut cannot be
#: widened at a call site without an amendment — the analytical-flexibility hazard this
#: project exists to foreclose. The value came from ``docs/phase1_acquisition_spec.md`` §8
#: and the amendment kept it; it did not come from a run. Measuring a cut and setting it
#: are two acts (``CLAUDE.md`` do-not list).
PHASE1_REPRODUCTION_TOLERANCE: Final[float] = 0.05

#: Intermediate reproduction waypoint at the 2004-09-08 cutoff, and its band.
#:
#: **Spec, not protocol** — ``docs/phase1_acquisition_spec.md`` **§8** (the configuration
#: table, where both numbers appear together) and §2's milestone gate; a non-binding design
#: record either way. §11 fixes only the full-archive 7.31. Named alongside the §11 pair
#: because the same call-site hazard applies (review finding R1, 2026-09-09), and named
#: *separately* so the difference in authority stays visible: widening this one is a spec
#: change, widening ``PHASE1_REPRODUCTION_TOLERANCE`` is an amendment.
#:
#: *Attribution corrected 2026-09-09 (review finding L6): this read "§9", which contains
#: neither number — and ``reproduce_stouffer_z``'s own Notes, written earlier the same day,
#: already said so ("§9 ... never mentions 4.02 at all"). Measured: 4.02 appears in §2, §5,
#: §8, §10 and §14; 0.10 in §8 and §14. The whole point of these being two constants rather
#: than one pair is that the authority stays visible, so naming it wrongly defeats them.*
SPEC_CUTOFF_WAYPOINT_Z: Final[float] = 4.02
SPEC_CUTOFF_WAYPOINT_TOLERANCE: Final[float] = 0.10


class RecipeKind(Enum):
    """The implementation kind a registry recipe string routes to."""

    RECIPE_1 = "RECIPE_1"
    RECIPE_1_5 = "RECIPE_1_5"
    RECIPE_2 = "RECIPE_2"
    UNSUPPORTED = "UNSUPPORTED"


# ---------------------------------------------------------------------------
# Recipe routing — see docs/phase1_diagnostics.md for the full table.
# ---------------------------------------------------------------------------


_EXACT_RECIPE_ROUTE: Final[dict[str, RecipeKind]] = {
    "Stouffer Z Meanshift": RecipeKind.RECIPE_1,
    "Stouffer Z": RecipeKind.RECIPE_1,
    "Sig Avg Stouffer Z Meanshift": RecipeKind.RECIPE_1,
    "Stouffer Z Meanshift concatenation": RecipeKind.RECIPE_1,
    "Serial Concatenation Stouffer Z": RecipeKind.RECIPE_1,
    "Negative Stouffer Z": RecipeKind.RECIPE_1_5,
    "Sum Variance (Sum block Z²)": RecipeKind.RECIPE_2,
    "Sum Variance": RecipeKind.RECIPE_2,
}

#: The same table keyed case-folded. The literal above keeps the registry's canonical
#: spellings readable; lookups go through this, so the exact route matches case the way
#: ``_PATTERN_RECIPE_ROUTE``'s ``re.IGNORECASE`` always has.
_EXACT_RECIPE_ROUTE_FOLDED: Final[dict[str, RecipeKind]] = {
    key.casefold(): kind for key, kind in _EXACT_RECIPE_ROUTE.items()
}

_PATTERN_RECIPE_ROUTE: Final[list[tuple[re.Pattern[str], RecipeKind]]] = [
    # "Stouffer Z Sig Avg <N> <M>-min Epochs" / "Stouffer Z Sig Avg <N> <M> min epochs"
    (
        re.compile(r"^Stouffer Z\s+Sig Avg\s+\d+\s+\d+[\s-]min Epochs?$", re.IGNORECASE),
        RecipeKind.RECIPE_1,
    ),
    # "Concatenate <N> Hrs Stouffer Z" / "Concatenate <N>x<M>hrs Stouffer Z"
    (
        re.compile(r"^Concatenate\s+\d+\s+Hrs?\s+Stouffer Z$", re.IGNORECASE),
        RecipeKind.RECIPE_1,
    ),
    (
        re.compile(r"^Concatenate\s+\d+x\d+\s*hrs\s+Stouffer Z$", re.IGNORECASE),
        RecipeKind.RECIPE_1,
    ),
    # "Composite of <N> Stouffer Z Chisquares"
    (
        re.compile(r"^Composite of \d+ Stouffer Z Chisquares?$", re.IGNORECASE),
        RecipeKind.RECIPE_1,
    ),
]


def route_recipe(recipe: str) -> RecipeKind:
    """Map a registry ``recipe`` string to a :class:`RecipeKind`.

    The match is whitespace-normalised but otherwise exact for the major
    families, with a small set of regex patterns covering parameterised
    aggregation variants (``Stouffer Z Sig Avg N M-min Epochs`` and
    similar). Unknown strings route to ``UNSUPPORTED`` — the affected
    events surface in ``StoufferReport.unsupported_recipe_events`` rather
    than being silently dropped (``docs/phase1_acquisition_spec.md`` §13, quoted in
    full: "Do not silently drop events **that fail to reproduce their per-event Z**.
    Report all events; failures are diagnostic." — attributed to ``CLAUDE.md`` until
    2026-09-09, where it has never appeared at any commit, and clipped in a way that
    read as a blanket prohibition).
    """
    normalised = re.sub(r"\s+", " ", recipe.strip())
    # Case-folded for the exact table too. Until 2026-09-09 the exact entries matched
    # case-SENSITIVELY while the regex table beside them carried `re.IGNORECASE`, so
    # one capital letter split the behaviour: "Sum Variance (Sum Block Z²)" routed to
    # UNSUPPORTED while "…(Sum block Z²)" routed to RECIPE_2, and an UNSUPPORTED route
    # DROPS the event from `chi2_600_values` — the composite is then computed over a
    # different event set. The recipe cell is stored verbatim from HTML across ~500
    # hand-maintained registry rows, and the committed fixture already shows two
    # spellings of one family surviving only because that family goes through the
    # IGNORECASE regex.
    folded = normalised.casefold()
    if not normalised:
        return RecipeKind.UNSUPPORTED
    if folded in _EXACT_RECIPE_ROUTE_FOLDED:
        return _EXACT_RECIPE_ROUTE_FOLDED[folded]
    for pattern, kind in _PATTERN_RECIPE_ROUTE:
        if pattern.match(normalised):
            return kind
    return RecipeKind.UNSUPPORTED


# ---------------------------------------------------------------------------
# StoufferReport
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StoufferReport:
    """Summary of one ``reproduce_stouffer_z`` invocation.

    Attributes
    ----------
    z_value
        Cumulative Z derived from the chi²-based composition across all
        supported events. ``NaN`` if no event was supported.
    n_events_total
        Number of registry events the run *considered* (after the
        ``through_date`` filter, before exclusions). Excludes any
        ``is_excluded`` registry rows.
    n_events_supported
        Number of events that produced a usable chi² and contribute to
        the composite Z.
    n_events_excluded
        ``unsupported`` + ``excluded`` count.
    per_event_chi2
        Per-event 600-df-equivalent chi². Keyed by event id.
    per_event_recipe
        Per-event recipe-kind name. Includes events that were
        unsupported or excluded so callers can audit routing.
    unsupported_recipe_events
        Event ids whose recipe routed to ``RecipeKind.UNSUPPORTED``.
    excluded_events
        ``(event_id, reason)`` pairs for events that routed to a known
        recipe but produced no usable statistic (e.g. all-null window,
        no parquet rows in the event window). ``reason`` is human-
        readable.
    tolerance_passed
        ``abs(z_value − target_z) < tolerance``.
    target_z
        The target Z value the run is checked against (default 7.31 for
        the full archive, 4.02 for the 2004-09-08 cutoff per spec §8/§2).
    tolerance
        Allowable absolute difference between ``z_value`` and ``target_z``.
    through_date
        The cutoff date passed in (or ``None`` for the full archive).
    """

    z_value: float
    n_events_total: int
    n_events_supported: int
    n_events_excluded: int
    per_event_chi2: dict[int, float]
    per_event_recipe: dict[int, str]
    unsupported_recipe_events: list[int]
    excluded_events: list[tuple[int, str]]
    tolerance_passed: bool
    target_z: float
    tolerance: float
    through_date: date | None
    #: Registry rows the parser could not read, as ``(row_index, raw_id, message)`` — copied
    #: from ``EventRegistry.parse_errors``, which this report did not surface until
    #: 2026-09-09 (review finding S2).
    #:
    #: The first element was labelled ``line_no`` until 2026-09-09 (review finding S7),
    #: which is true of the pipe-delimited path only: on the PRIMARY HTML path it is the
    #: ``<tbody>`` row ordinal, and there is no line number. Measured on one logical row,
    #: the two parsers report 4 and 1. ``raw_id`` is the field that means the same thing on
    #: every path, and is the one that matches the event numbers in
    #: ``docs/phase1_diagnostics.md``.
    #:
    #: An unparsed row is invisible in every other field: ``n_events_total`` counts parsed
    #: rows only, and the two lists built to make dropping visible —
    #: ``unsupported_recipe_events`` and ``excluded_events`` — never see it. That contradicts
    #: the rule ``route_recipe`` quotes from spec §13 ("Do not silently drop events...
    #: Report all events; failures are diagnostic"), and the failure is reachable: the
    #: registry's Include cell is case-sensitive, so ``"YES"`` raises a ``ParseError`` where
    #: ``"Yes"`` yields an accepted event — measured, across ~500 hand-maintained rows. A
    #: ``ParseError`` carries no include status, so nothing downstream can establish that a
    #: dropped row was one the analysis did not want.
    parse_errors: tuple[tuple[int, str, str], ...] = ()


# ---------------------------------------------------------------------------
# Recipe implementations — pure functions on numpy arrays for testability
# ---------------------------------------------------------------------------


def _recipe_1_chi2(
    trial_sums: npt.NDArray[np.floating],
    sign_per_second: npt.NDArray[np.floating] | None = None,
) -> tuple[float, int]:
    """Recipe #1 (and #1.5) chi² on raw df.

    Parameters
    ----------
    trial_sums
        Shape ``(n_seconds, n_eggs)``. ``NaN`` marks missing or excluded
        trials (rotten or — when ``exclude_out_of_bound`` is on — out-of-
        bound). The per-second Stouffer Z divides by the square root of the
        count of valid eggs at that second; seconds with zero valid eggs contribute
        nothing to chi² *and* are not counted in the df.
    sign_per_second
        Optional shape ``(n_seconds,)`` array of ``+1`` / ``−1`` for
        Recipe #1.5's sign-flip step. ``None`` is equivalent to all
        ``+1``. **Note**: chi² is invariant under uniform per-window
        (or per-second) sign flips because ``Z² = (−Z)²``; the parameter
        is honoured for completeness and to keep the call site uniform
        with future signed-Z statistics, but does not change the
        returned chi² value when applied at second granularity.

    Returns
    -------
    (chi², df) — chi² is the sum of ``Z(t)²`` over seconds with at least
    one valid egg; df is the count of those seconds.
    """
    z = (trial_sums.astype(np.float64) - THEORETICAL_MEAN) / THEORETICAL_STD
    if sign_per_second is not None:
        z = z * sign_per_second.astype(np.float64).reshape(-1, 1)
    valid = ~np.isnan(z)
    n_per_sec = valid.sum(axis=1)
    z_filled = np.where(valid, z, 0.0)
    sum_z = z_filled.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        z_sec = np.where(
            n_per_sec > 0,
            sum_z / np.sqrt(n_per_sec.astype(np.float64)),
            0.0,
        )
    chi2 = float((z_sec * z_sec).sum())
    df = int((n_per_sec > 0).sum())
    return chi2, df


def _recipe_2_chi2(trial_sums: npt.NDArray[np.floating]) -> tuple[float, int]:
    """Recipe #2 chi² by the recipe's own formula, ``W = Σz/√900``, and its df.

    :attr:`Recipe2Chi2.recipe` and :attr:`Recipe2Chi2.recipe_df` of :func:`_recipe_2_chi2_both`,
    kept for the callers that read the recipe's formula alone (the acquisition spec's 2004
    waypoint, :func:`reproduce_stouffer_z`). §11's check 2 reads both formulas.
    """
    both = _recipe_2_chi2_both(trial_sums)
    return both.recipe, both.recipe_df


class Recipe2Chi2(NamedTuple):
    """Recipe #2's χ² by each of §11's two formulas, each on its own source's df."""

    #: ``Σ W²`` with ``W = Σz/√900`` over every (block, egg) cell, an unmeasured second as 0.
    recipe: float
    #: ``recipe.html`` step 5's ``blocks × regs``: one for each block and each egg that measured
    #: at least one second in the event's windows, an empty cell (W = 0) counting one.
    recipe_df: int
    #: ``Σ Z_B²`` with ``Z_B = Σz/√k`` over each cell's ``k ≥ 1`` measured seconds (Bancel and
    #: Nelson 2008, Eq. 4.1); an empty cell has no ``Z_B``.
    corrected: float
    #: Their Eq. 4.2's B: one for each cell holding a ``Z_B``, that is with ``k ≥ 1``.
    corrected_df: int


def _recipe_2_chi2_both(
    trial_sums: npt.NDArray[np.floating], *, eggs: int | None = None
) -> Recipe2Chi2:
    """Recipe #2 chi² under both of §11's formulas, over 15-minute (900-second) per-egg blocks.

    ``recipe.html`` step 5 scores each egg's block as ``W = Sum[z]/Sqrt[900]`` and defines it
    for complete data only. §11's check 2 computes it two ways and lets GCP's published values
    choose (:func:`gcpsig.acquisition.reproduction.choose_recipe_2_formula`), each formula on its
    own source's degrees of freedom (amendment 2026-12-08, fourth entry):

    - **the recipe's**: ``W = Σz/√900``, an unmeasured second counted as ``z = 0``, on
      ``df = blocks × regs``, one for each block and each egg that measured at least one second
      in the event's windows. A cell in which such an egg measured no second has ``W = 0`` and
      counts one degree of freedom. A block with ``k`` measured seconds has ``E[W²] = k/900``, so
      the statistic tracks coverage as well as deviation, and the direction is deflationary
      (``docs/phase1_diagnostics.md`` 2026-09-09);
    - **Bancel and Nelson 2008's Eq. 4.1** (the "corrected" formula, as this code has named it
      since 2026-12-04): ``Z_B = Σz/√k`` over the cell's ``k`` measured seconds, on their
      Eq. 4.2's B degrees of freedom, one for each cell holding a ``Z_B``, that is with
      ``k ≥ 1``. A cell with none adds nothing to χ² or df.

    On a complete block ``k = 900``, so the two χ² are the same arithmetic and agree to the bit;
    they agree in df too when every egg measured a second in every block. An empty cell leaves
    the χ² equal and the dfs not (the amendment's "through their dfs alone").

    Until 2026-12-08 both formulas took Eq. 4.1's df, the cells holding a measured second
    (amendment 2026-12-04, second entry, decision 1), which took a dark egg-block out of the
    recipe's ``blocks × regs``: on round 11's synthetic case an egg-block going from 1 measured
    second to 0 moved the recipe's Z by +0.104.

    Parameters
    ----------
    trial_sums
        Shape ``(n_seconds, n_eggs)``, **one row per second of clock time**: a second the archive
        does not hold is a row of ``NaN`` (:func:`_load_recipe_2_array` builds it so). Rows are
        cut into blocks by position, which is clock time only on such an array. Trailing rows
        that do not fill a block are dropped; :func:`_load_recipe_2_array` cuts each window to
        whole blocks first and reports what it dropped.
    eggs
        The regs: the number of eggs that measured at least one second in the event's windows.
        :func:`_load_recipe_2_array`'s columns are exactly those eggs, a part-block it dropped
        included, so :func:`evaluate_event` passes its column count. ``None`` counts the columns
        of ``trial_sums`` holding a finite value, so an all-NaN array has no reg and no df.

    Returns
    -------
    Recipe2Chi2

    References
    ----------
    - GCP, ``https://global-mind.org/recipe.html``, step 5 (Recipe #2, "Sum Variance").
    - Bancel, P. A., & Nelson, R. D. (2008). The GCP event experiment: design, analytical
      methods, results. *Journal of Scientific Exploration*, 22(3), 309–333; p. 9, Eq. 4.1
      ("N is the number of terms in the sum") and Eq. 4.2 ("chi-squared with B degrees of
      freedom"): "The normalization of Z_B by N in Eq. 4.1 removes complications from trial
      vacancies (nulls) when summing over a block."
    - ``docs/amendments.md`` 2026-12-04 (second entry), 2026-12-08 (fourth entry);
      ``docs/pre_registration.md`` §11, Appendix A ("Phase-1 reproduction, Recipe #2's
      formula").
    """
    z = (trial_sums.astype(np.float64) - THEORETICAL_MEAN) / THEORETICAL_STD
    n_seconds, n_columns = z.shape
    regs = int(np.isfinite(z).any(axis=0).sum()) if eggs is None else eggs
    if not 0 <= regs <= n_columns:
        raise ValueError(f"{regs} regs for an array of {n_columns} eggs")
    n_blocks = n_seconds // RECIPE_2_BLOCK_SECONDS
    if n_blocks == 0 or n_columns == 0:
        return Recipe2Chi2(recipe=0.0, recipe_df=0, corrected=0.0, corrected_df=0)
    z_block = z[: n_blocks * RECIPE_2_BLOCK_SECONDS].reshape(
        n_blocks, RECIPE_2_BLOCK_SECONDS, n_columns
    )
    block_sum = np.nan_to_num(z_block, nan=0.0).sum(axis=1)  # (n_blocks, n_eggs)
    measured = np.isfinite(z_block).sum(axis=1)  # k, per (block, egg) cell
    w_recipe = block_sum / math.sqrt(float(RECIPE_2_BLOCK_SECONDS))
    with np.errstate(invalid="ignore", divide="ignore"):
        w_corrected = np.where(measured > 0, block_sum / np.sqrt(measured.astype(np.float64)), 0.0)
    return Recipe2Chi2(
        recipe=float((w_recipe * w_recipe).sum()),
        recipe_df=n_blocks * regs,
        corrected=float((w_corrected * w_corrected).sum()),
        corrected_df=int((measured > 0).sum()),
    )


def chi2_to_equivalent_chi2_600(chi2: float, df: int) -> float:
    """Convert a (chi², df) to its p-value-preserving chi² on 600 df.

    Recipe step 6: "equivalent chi² on 600df (p-values are identical)".
    Used to compose events with disparate window lengths into a single
    chi² distribution for the cumulative Z.

    Numerical stability: at extreme tails (``p < ~1e-300``) we fall back
    on the log-survival path so the conversion does not collapse to
    infinity.
    """
    if df <= 0:
        return 0.0
    p = float(stats.chi2.sf(chi2, df))
    if p >= 1.0:
        # LOWER tail. Until 2026-09-09 this fell through to `return 0.0`, collapsing
        # the whole deflation tail to one value: at df = 10800 the output dropped from
        # 369.05 at -7.5 sd to 0.0 at -8.0 sd and stayed there at -20 sd, so a mildly
        # deflated event, a catastrophically deflated one and one with no data were
        # indistinguishable — and 0.0 is exactly the input that drove `composite_z` to
        # -inf. Deflation is not an exotic corner here: the XOR-cancellation critique
        # this module's References cite is a claim ABOUT cancellation.
        #
        # AND this tail collapses too, further out — disclosed 2026-09-09 (review finding
        # L2) because the fix above reads as a repair and is really a RELOCATION, exactly
        # as the upper-tail comment below says of its own. `math.exp(log_cdf)` underflows
        # at `log_cdf < -745`, after which `max(..., 5e-324)` is constant and every deeper
        # input returns the same 19.2997. Measured onsets, in chi²/df and sd below the
        # null mean:
        #
        #     df =     60   <= 0.0000    -5.5 sd
        #     df =    600   <= 0.0355   -16.7 sd
        #     df =   3600   <= 0.3521   -27.5 sd
        #     df =  10800   <= 0.5701   -31.6 sd
        #     df = 232800   <= 0.8915   -37.0 sd
        #
        # The upper tail's onset (44.5-68.9 sd) is beyond any real archive; THIS one is not
        # so comfortable at large df — a three-hour Recipe #1 event (df = 10800) with less
        # than 57% of expected variance converts to the same number as one with 18%. That
        # is the deflation regime the XOR-cancellation critique is about, which is the very
        # argument used above for fixing this tail at all.
        #
        # Not fixed, for the reason the upper tail is not: `scipy` offers no log-input
        # `chi2.ppf`, so there is no headroom to move into. Disclosure is the resting state
        # (`CLAUDE.md` do-not list). `composite_z` now clamps rather than propagating the
        # `±inf` this floor used to manufacture (finding L1).
        log_cdf = float(stats.chi2.logcdf(chi2, df))
        return float(stats.chi2.ppf(max(math.exp(log_cdf), 5e-324), COMPOSITE_DF_PER_EVENT))
    if p > 0.5:
        # The lower tail is the small one: carry it through the cdf. `chi2.isf(p, 600)` with p
        # just below 1 reads the tail mass from the last bits of p, so an event deflated to
        # Z in [-8.29, -5.63] converted to a χ² whose Z was off by up to 0.08, the error
        # `composite_z` then read back (review round 11, finding C2; docs/phase1_diagnostics.md
        # 2026-12-07). p <= 0.5 and p rounded to 1 take the branches they took before.
        return float(stats.chi2.ppf(stats.chi2.cdf(chi2, df), COMPOSITE_DF_PER_EVENT))
    if p > 0:
        return float(stats.chi2.isf(p, COMPOSITE_DF_PER_EVENT))
    log_p = float(stats.chi2.logsf(chi2, df))
    # ``stats.chi2.isf`` accepts a probability, so we rebuild p from the
    # finite-precision log-tail. Past the float minimum we saturate at the
    # smallest representable positive p, which gives a finite (but very
    # large) equivalent chi² rather than +inf.
    #
    # AND it collapses distinguishable inputs, which is the half this comment did not say
    # until 2026-09-09. Every input past the floor returns the same
    # ``chi2.isf(5e-324, 600) = 3055.0483``: at df = 600, chi²/df of 5, 6, 8 and 12 are one
    # value. That is the exact mirror of the lower-tail defect fixed above, whose comment
    # states the consequence plainly — and the log-space route that rescued that tail is not
    # available here, because ``scipy``'s ``logsf`` returns ``-inf`` at the same point.
    #
    # Left as is, deliberately. Onset is chi²/df >= 4.977 at df = 600, 2.171 at 3600 and
    # 1.606 at 10800 — 44.5 to 68.9 sd above the null mean, which no genuine RNG archive
    # reaches — and because the composite is a SUM, a saturated event still dominates it, so
    # the §11 gate cannot be made to under-report by this. `E5 · record · latent`.
    # Measured: ``docs/phase1_diagnostics.md`` 2026-09-09 (second entry), §3.
    p_floor = max(math.exp(log_p), 5e-324)
    return float(stats.chi2.isf(p_floor, COMPOSITE_DF_PER_EVENT))


def composite_z(chi2_600_values: list[float]) -> float:
    """Compose 600-df-equivalent chi² values into a single equivalent Z.

    Per the user-facing protocol: every supported event contributes
    ``(chi²_600, df=600)``; the composition is plain chi² additivity.
    The cumulative Z is the survival-function-derived normal score:
    ``Z = norm.isf(chi2.sf(sum_chi2_600, 600 * N))``. ``NaN`` if no
    events.

    Numerical stability. Until 2026-09-09 this saturated to ``±inf`` on both tails
    while :func:`chi2_to_equivalent_chi2_600` — the function directly above, whose
    output this consumes — carried an explicit fallback "so the conversion does not
    collapse to infinity". Sibling asymmetry inside one module, and the half without
    the fallback was the one producing the §11 gate's reported number. Measured: at
    N = 388 events only **10** zero-scoring events (2.6%) drive the composite to
    ``-inf``, and ``chi2_600 = 0.0`` is exactly what the deflation tail returned
    before it too gained a fallback.

    **The LOWER tail is genuinely extended** — ``chi2.logcdf`` reaches well past the
    point ``sf`` saturates, giving ``-15.21`` and ``-8.29`` where this returned
    ``-inf``. **The UPPER tail is not**: measured, ``chi2.logsf`` underflows at
    exactly the same point ``sf`` does, so that branch buys **no** additional range.
    It is kept because it would become load-bearing if scipy's ``logsf`` improved.

    **Both branches are CLAMPED at the smallest representable positive probability,
    and until 2026-09-09 neither was** (review finding L1). The log-space route only
    moves the saturation point; it does not remove it, and past that point
    ``ndtri_exp(-inf)`` propagates a bare ``±inf`` — which the paragraph above used
    to claim was already ruled out. Two things made that reachable rather than
    theoretical:

    * the sibling above **manufactures** the input. Every event deflated past *its*
      floor returns exactly ``19.29972239093449``, so identical values accumulate;
    * the count needed is ordinary. Measured at N = 388: 10 floor-scoring events give
      ``-8.58`` and 20 give ``-17.31``, but **50 (12.9 %) give ``-inf``**. The
      docstring's own "only 10 events" scenario was not fixed, it was *relocated*.

    Clamping ``log p`` at ``log(5e-324)`` makes the stated ceiling true rather than
    aspirational: ``±LOG_P_FLOOR`` maps to ``Z = ∓38.44``, and no admissible input
    returns a non-finite ``z_value``. The ceiling is not load-bearing — §11's target
    is 7.31 and §7.1's zones top out far below 38 — but a bare ``inf`` is wrong in
    form and destroys the ordering between two archives that differ enormously.
    """
    n = len(chi2_600_values)
    if n == 0:
        return float("nan")
    total_chi2 = float(sum(chi2_600_values))
    total_df = COMPOSITE_DF_PER_EVENT * n
    if not math.isfinite(total_chi2):
        return total_chi2
    p = float(stats.chi2.sf(total_chi2, total_df))
    if p <= 0.0:
        # Upper tail: Z = norm.isf(p) = -norm.ppf(p), carried in log space and
        # clamped exactly as `chi2_to_equivalent_chi2_600` clamps its own two routes.
        log_p = max(float(stats.chi2.logsf(total_chi2, total_df)), LOG_P_FLOOR)
        return float(-ndtri_exp(log_p))
    if p >= 1.0:
        # Lower tail: norm.isf(p) = norm.ppf(1 - p) = norm.ppf(cdf), from log cdf.
        log_cdf = max(float(stats.chi2.logcdf(total_chi2, total_df)), LOG_P_FLOOR)
        return float(ndtri_exp(log_cdf))
    if p > 0.5:
        # The lower tail is the small one: read it through the cdf. `norm.isf(p)` with p just
        # below 1 reads the tail mass from the last bits of p, and was off by up to 0.08 for
        # Z in [-8.29, -5.63] (review round 11, finding C2; docs/phase1_diagnostics.md
        # 2026-12-07). p <= 0.5 and p rounded to 1 take the branches they took before.
        return float(stats.norm.ppf(stats.chi2.cdf(total_chi2, total_df)))
    return float(stats.norm.isf(p))


# ---------------------------------------------------------------------------
# Event evaluation — load parquet, dispatch on recipe kind
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EventEvaluation:
    """Internal: result of running one event through a recipe."""

    kind: RecipeKind
    chi2_raw: float | None
    df_raw: int | None
    chi2_600_equivalent: float | None
    excluded_reason: str | None = None
    #: Recipe #2 only: the χ² on 600 df by Bancel and Nelson 2008's Eq. 4.1, ``W = Σz/√k``, on
    #: its own df, :attr:`recipe_2_corrected_df` (amendments 2026-12-04, second entry, and
    #: 2026-12-08, fourth entry). ``chi2_600_equivalent`` is the recipe's own, ``W = Σz/√900``,
    #: on :attr:`df_raw`. ``None`` for every other recipe and wherever ``chi2_600_equivalent`` is.
    recipe_2_corrected_chi2_600: float | None = None
    #: Recipe #2 only: Eq. 4.1's df, the (block, egg) cells holding a measured second; ``None``
    #: wherever :attr:`recipe_2_corrected_chi2_600` is. :attr:`df_raw` is the recipe's.
    recipe_2_corrected_df: int | None = None
    #: Recipe #2 only: the seconds dropped from the ends of windows that are not a whole number
    #: of 900-second blocks. No registered Recipe #2 window has any.
    dropped_seconds: int = 0


def evaluate_event(
    event: EventRecord,
    processed_dir: Path | str,
    *,
    exclude_out_of_bound: bool = True,
) -> EventEvaluation:
    """Run one registry event through its routed recipe.

    Returns an :class:`EventEvaluation`; if the event's recipe is
    unsupported, ``chi2_raw`` and ``df_raw`` are ``None`` and the kind
    is ``UNSUPPORTED``. If the recipe is supported but the event window
    has no valid data, ``excluded_reason`` is set (and the chi² fields
    are ``None``).
    """
    kind = route_recipe(event.recipe)
    if kind is RecipeKind.UNSUPPORTED:
        return EventEvaluation(kind=kind, chi2_raw=None, df_raw=None, chi2_600_equivalent=None)

    window_seconds = dropped = 0
    if kind is RecipeKind.RECIPE_2:
        # Clock-time blocks (amendment 2026-12-04, second entry): one row per second of each
        # window, a second the archive lacks a row of NaN, each window cut to whole blocks.
        arr, window_seconds, dropped = _load_recipe_2_array(
            Path(processed_dir), event, exclude_out_of_bound=exclude_out_of_bound
        )
    else:
        arr = _load_event_arrays(
            Path(processed_dir),
            event,
            exclude_out_of_bound=exclude_out_of_bound,
        )
    if arr.shape[1] == 0 or (arr.size == 0 and window_seconds == 0):
        # Three distinguishable producer states reached this one string until 2026-09-09
        # (review finding S8), and one of them has rows: a window whose every trial is
        # §4.2 rotten-masked arrives as `(0, 0)` because `pivot_table` drops all-NaN
        # columns, and was reported as absent data. A pre-registered exclusion and a gap in
        # the archive are not the same fact — and telling them apart is what the >30%-null
        # stratum (`s1-high-null-event-exclusion`) will need.
        return EventEvaluation(
            kind=kind,
            chi2_raw=None,
            df_raw=None,
            chi2_600_equivalent=None,
            excluded_reason=_no_statistic_reason(processed_dir, event, exclude_out_of_bound),
            dropped_seconds=dropped,
        )

    corrected: float | None = None
    corrected_df: int | None = None
    if kind in {RecipeKind.RECIPE_1, RecipeKind.RECIPE_1_5}:
        chi2, df = _recipe_1_chi2(arr)
    elif kind is RecipeKind.RECIPE_2:
        # Each formula on its own source's df (amendment 2026-12-08, fourth entry). The loader's
        # columns are the eggs that measured a second in the event's windows: the regs.
        both = _recipe_2_chi2_both(arr, eggs=arr.shape[1])
        chi2, df = both.recipe, both.recipe_df
        corrected, corrected_df = both.corrected, both.corrected_df
        if df > 0 and corrected_df == 0:
            # Every measured second lies in a part-block the loader dropped: the recipe's
            # blocks are all empty cells and Eq. 4.1 has no Z_B at all, so the windows give the
            # computation nothing to work on (§11, check 2, reason (iii)).
            return EventEvaluation(
                kind=kind,
                chi2_raw=None,
                df_raw=None,
                chi2_600_equivalent=None,
                excluded_reason=(
                    "no measured second in any whole Recipe #2 block of the event window(s)"
                ),
                dropped_seconds=dropped,
            )
    else:  # pragma: no cover - exhaustive above
        raise AssertionError(f"unhandled supported RecipeKind {kind!r}")

    if df == 0:
        # Two distinguishable producer states, as `_no_statistic_reason` splits three
        # a few lines above (S8). Recipe #2 has df = 0 both for an all-NaN window AND for
        # a window too short to hold one 900-second block — measured, a 600-second window
        # with 600 valid egg-seconds was reported as "no valid seconds" (review finding L5,
        # 2026-09-09). `excluded_events` is the record a Phase-1 failure is diagnosed
        # from, so the two must not read alike.
        if kind is RecipeKind.RECIPE_2 and arr.shape[0] == 0:
            reason = (
                f"event window(s) span {window_seconds} second(s), each shorter than Recipe #2's "
                f"{RECIPE_2_BLOCK_SECONDS}-second block"
            )
        else:
            reason = "no valid seconds in event window(s)"
        return EventEvaluation(
            kind=kind,
            chi2_raw=None,
            df_raw=None,
            chi2_600_equivalent=None,
            excluded_reason=reason,
            dropped_seconds=dropped,
        )

    chi2_600 = chi2_to_equivalent_chi2_600(chi2, df)
    return EventEvaluation(
        kind=kind,
        chi2_raw=chi2,
        df_raw=df,
        chi2_600_equivalent=chi2_600,
        recipe_2_corrected_chi2_600=(
            None
            if corrected is None or corrected_df is None
            else chi2_to_equivalent_chi2_600(corrected, corrected_df)
        ),
        recipe_2_corrected_df=corrected_df,
        dropped_seconds=dropped,
    )


# ---------------------------------------------------------------------------
# Parquet → numpy event-window loader
# ---------------------------------------------------------------------------


def _no_statistic_reason(
    processed_dir: Path | str,
    event: EventRecord,
    exclude_out_of_bound: bool,
) -> str:
    """Say WHICH of the three producer states left an event with no usable statistic.

    ``_load_event_arrays`` returns ``(0, 0)`` for three different facts, and until
    2026-09-09 all three were reported as ``"no parquet rows in event window(s)"``:

    1. the event carries no time windows at all (``registry._event_from_json`` accepts
       ``"windows": []``);
    2. the windows lie outside the cleaned archive — genuinely absent data;
    3. the archive **has** the rows and every trial in them is ``NaN`` — §4.2 rotten
       masking, or out-of-bound removal under the Phase-1 default. ``pivot_table`` drops
       all-NaN columns, so a fully-masked window is indistinguishable from an empty one at
       the array level.

    The third is a **pre-registered exclusion**, not a data-availability fact, and reporting
    it as missing data mislabels the archive. ``StoufferReport.excluded_events`` is the
    record a Phase-1 failure is diagnosed from, so the distinction is the difference between
    "the archive is short" and "the protocol removed it".
    """
    if not event.windows:
        return "event has no time windows"
    proc_dir = Path(processed_dir)
    rows = 0
    for start, end in event.windows:
        start_ts = _ensure_utc_timestamp(start)
        end_ts = _ensure_utc_timestamp(end)
        for year in range(start_ts.year, end_ts.year + 1):
            path = proc_dir / f"{year}.parquet"
            if not path.exists():
                continue
            rows += len(_read_year_span(path, start_ts, end_ts))
    if rows == 0:
        return "no parquet rows in event window(s)"
    return (
        f"all {rows} archived row(s) in event window(s) carry no usable trial value "
        f"(\u00a74.2 rotten masking"
        + (", out-of-bound removal" if exclude_out_of_bound else "")
        + ")"
    )


def _load_event_arrays(
    processed_dir: Path,
    event: EventRecord,
    *,
    exclude_out_of_bound: bool,
) -> npt.NDArray[np.float64]:
    """Concatenate per-window arrays into a single ``(n_total_seconds, n_eggs)`` array.

    Per Recipe step 2: "If more than one time period is specified,
    concatenate for each reg." We union the egg-id column space across
    windows and pad missing eggs with ``NaN``.
    """
    per_window: list[tuple[npt.NDArray[np.float64], list[int]]] = []
    for start, end in event.windows:
        arr, eggs = _load_window_array(
            processed_dir, start, end, exclude_out_of_bound=exclude_out_of_bound
        )
        per_window.append((arr, eggs))
    return _align_egg_columns(per_window)


def _align_egg_columns(
    per_window: Sequence[tuple[npt.NDArray[np.float64], list[int]]],
) -> npt.NDArray[np.float64]:
    """Concatenate windows' arrays over the union of their eggs, an absent egg's cells ``NaN``.

    A window with no column (no row in the archive, or every value null) is left out.
    """
    non_empty = [(arr, eggs) for arr, eggs in per_window if arr.shape[1] > 0]
    if not non_empty:
        return np.empty((0, 0), dtype=np.float64)
    all_eggs = sorted({egg for _, eggs in non_empty for egg in eggs})
    egg_to_col = {egg: idx for idx, egg in enumerate(all_eggs)}
    aligned: list[npt.NDArray[np.float64]] = []
    for arr, eggs in non_empty:
        block = np.full((arr.shape[0], len(all_eggs)), np.nan, dtype=np.float64)
        for src_col, egg in enumerate(eggs):
            block[:, egg_to_col[egg]] = arr[:, src_col]
        aligned.append(block)
    return np.concatenate(aligned, axis=0)


def _load_recipe_2_array(
    processed_dir: Path,
    event: EventRecord,
    *,
    exclude_out_of_bound: bool,
) -> tuple[npt.NDArray[np.float64], int, int]:
    """Return an event's Recipe #2 array on clock time, each window cut to whole blocks.

    Recipe #2's blocks are consecutive 900-second intervals of each window's clock time, from
    its start (amendment 2026-12-04, second entry). Until then the blocks were cut from the rows
    the archive held, so a window spanning a gap had blocks covering far more than 900 seconds:
    one spanning the four removed days scored as a single block of 346,500 seconds
    (``docs/phase1_diagnostics.md`` 2026-09-09). Here every second of a window is a row, a second
    the archive lacks is a row of ``NaN``, and a trailing interval shorter than a block is
    dropped. Windows are then concatenated, each a whole number of blocks, so no block spans two.

    The columns are the eggs that measured at least one second in the event's windows, which
    the recipe's ``df = blocks × regs`` counts, and every window's blocks are rows, a window in
    which none of them measured a second (no row in the archive, or every value removed)
    included: its cells are the recipe's empty cells, ``W = 0`` and one df each (amendment
    2026-12-08, fourth entry). Until then such a window was left out, and its blocks with it.

    Returns
    -------
    (array, window_seconds, dropped)
        ``array`` is ``(n_seconds, n_eggs)``, ``n_seconds`` a multiple of 900; with no egg
        measured in any window it has no column. ``window_seconds`` counts every second of the
        windows, and ``dropped`` the seconds cut from their ends.
    """
    per_window: list[tuple[npt.NDArray[np.float64], list[int]]] = []
    window_seconds = dropped = 0
    for start, end in event.windows:
        arr, eggs = _load_window_array(
            processed_dir, start, end, exclude_out_of_bound=exclude_out_of_bound, clock_grid=True
        )
        seconds = _clock_seconds(start, end)
        if arr.shape[0] == 0:
            # No row of the archive in the window: every second of it is unmeasured.
            arr, eggs = np.empty((seconds, 0), dtype=np.float64), []
        if arr.shape[0] != seconds:  # pragma: no cover -- the clock grid is the window's
            raise AssertionError(f"a window of {seconds} s loaded as {arr.shape[0]} rows")
        whole = (seconds // RECIPE_2_BLOCK_SECONDS) * RECIPE_2_BLOCK_SECONDS
        window_seconds += seconds
        dropped += seconds - whole
        per_window.append((arr[:whole], eggs))
    eggs_measured = sorted({egg for _, eggs in per_window for egg in eggs})
    column = {egg: index for index, egg in enumerate(eggs_measured)}
    blocks: list[npt.NDArray[np.float64]] = []
    for arr, eggs in per_window:
        block = np.full((arr.shape[0], len(eggs_measured)), np.nan, dtype=np.float64)
        for source, egg in enumerate(eggs):
            block[:, column[egg]] = arr[:, source]
        blocks.append(block)
    if not blocks:
        return np.empty((0, 0), dtype=np.float64), window_seconds, dropped
    return np.concatenate(blocks, axis=0), window_seconds, dropped


def _clock_seconds(start: datetime, end: datetime) -> int:
    """Return the whole seconds of ``[start, end]``: the rows :func:`_load_window_array`'s grid holds."""
    first = _ensure_utc_timestamp(start).ceil("s")
    last = _ensure_utc_timestamp(end).floor("s")
    return max(0, int((last - first).total_seconds()) + 1)


def _load_window_array(
    processed_dir: Path,
    start: datetime,
    end: datetime,
    *,
    exclude_out_of_bound: bool,
    clock_grid: bool = False,
) -> tuple[npt.NDArray[np.float64], list[int]]:
    """Slice the processed parquet to ``[start, end]`` and pivot to ``(n_seconds, n_eggs)``.

    By default the rows are the seconds the archive holds a row for, which is all a per-second
    statistic needs (Recipe #1). With ``clock_grid`` every whole second of ``[start, end]`` is a
    row, a second with no row in the archive a row of ``NaN``: Recipe #2's blocks are cut by
    position, and only then is position clock time (amendment 2026-12-04, second entry). A row
    off the whole-second grid raises ``ValueError`` there, since reindexing would drop it.

    ``rotten`` rows already have ``trial_sum = NaN`` from cleaning;
    ``out_of_bound`` rows retain their raw value and are NaN'd here when
    ``exclude_out_of_bound`` is on — the **Phase-1** default, per
    ``docs/phase1_acquisition_spec.md`` §6.1/§8, because the reproduction must match
    GCP's published removal ("All trialsums that deviate by 45 or more … are removed and
    replaced by nulls"). It is **not** the analysis default: §4.2 and §8 pre-register
    *retention*, so that the exclusion is a reported sensitivity arm rather than an
    invisible pre-processing step.
    """
    start_ts = _ensure_utc_timestamp(start)
    end_ts = _ensure_utc_timestamp(end)
    frames: list[pd.DataFrame] = []
    for year in range(start_ts.year, end_ts.year + 1):
        path = processed_dir / f"{year}.parquet"
        if not path.exists():
            continue
        frames.append(_read_year_span(path, start_ts, end_ts))
    if not frames:
        return np.empty((0, 0), dtype=np.float64), []
    df = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    if df.empty:
        return np.empty((0, 0), dtype=np.float64), []
    if "out_of_bound" not in df.columns:
        # `PARQUET_SCHEMA` declares this column unconditionally and every producer in the
        # repository writes it (`clean._process_year`, `controls.synthetic`, and five test
        # writers — checked). The membership test this replaces read as "optional" and
        # silently swapped the §8 arms instead: measured, an archive missing the column
        # scored `exclude_out_of_bound=True` identically to the RETENTION arm — 20 of 20
        # trial values retained where the schema-complete archive retained 15 (review
        # finding S6, 2026-09-09). `paths.window._read_window_rows` already raises on the
        # same file; this makes the two readers agree.
        raise ValueError(
            f"{processed_dir}: cleaned archive is missing the 'out_of_bound' column "
            f"required by clean.PARQUET_SCHEMA; cannot honour exclude_out_of_bound="
            f"{exclude_out_of_bound}"
        )
    if exclude_out_of_bound:
        df = df.copy()
        df.loc[df["out_of_bound"].astype(bool), "trial_sum"] = np.nan
    pivot = df.pivot_table(
        index="timestamp",
        columns="egg_id",
        values="trial_sum",
        aggfunc="first",
    ).sort_index()
    if clock_grid:
        index = pd.DatetimeIndex(pivot.index)
        grid = pd.date_range(start_ts.ceil("s"), end_ts.floor("s"), freq="s").as_unit(index.unit)
        off_grid = index.difference(grid)
        if len(off_grid):
            raise ValueError(
                f"{processed_dir}: {len(off_grid)} row(s) in [{start_ts}, {end_ts}] are not on "
                f"the whole-second grid (first {off_grid[0]}); Recipe #2's clock-time blocks "
                "cannot place them"
            )
        pivot = pivot.reindex(grid)
    eggs = [int(e) for e in pivot.columns]
    return pivot.to_numpy(dtype=np.float64), eggs


def _read_year_span(path: Path, start_ts: pd.Timestamp, end_ts: pd.Timestamp) -> pd.DataFrame:
    """Return the rows of one cleaned year file with ``start_ts <= timestamp <= end_ts``.

    Every column, in file order. pyarrow's ``filters`` read only the day-level row groups that
    ``clean`` writes and that the span overlaps, and drop the rows outside it. The bounds are
    nanosecond scalars, because a pandas ``Timestamp`` given as a filter value is truncated to
    microseconds, which would move the end bound early. The exact mask is then applied again, so
    the rows returned are those the whole-file read selected, whatever the filter does at a bound.

    Until 2026-11-14 both readers here read the whole year into memory for each window, on the
    order of a billion rows for a late year (lock-in reminder 23). The change is recorded in
    ``docs/optimization_ledger.md`` (row 19) with its byte-identity check.
    """
    ns_utc = pa.timestamp("ns", tz="UTC")
    table = pq.read_table(
        path,
        filters=[
            ("timestamp", ">=", pa.scalar(start_ts.value, type=ns_utc)),
            ("timestamp", "<=", pa.scalar(end_ts.value, type=ns_utc)),
        ],
    )
    df = table.to_pandas()
    return df.loc[(df["timestamp"] >= start_ts) & (df["timestamp"] <= end_ts)]


def _ensure_utc_timestamp(dt: datetime) -> pd.Timestamp:
    if dt.tzinfo is None:
        return pd.Timestamp(dt, tz="UTC")
    return pd.Timestamp(dt).tz_convert("UTC")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def reproduce_stouffer_z(
    processed_dir: Path | str = Path("data/processed"),
    registry: EventRegistry | None = None,
    *,
    through_date: date | None = None,
    target_z: float = PHASE1_TARGET_Z,
    tolerance: float = PHASE1_REPRODUCTION_TOLERANCE,
    exclude_out_of_bound: bool = True,
    registry_path: Path | str = Path("data/raw/registry.json"),
) -> StoufferReport:
    """Compose the events the pipeline computes into one Z and read it against a target.

    Parameters
    ----------
    processed_dir
        Directory of ``{YYYY}.parquet`` files written by
        :func:`gcpsig.acquisition.clean_archive`.
    registry
        Pre-loaded :class:`EventRegistry`. If ``None``, loaded from
        ``registry_path``.
    through_date
        Inclusive cutoff. Events whose last window ends after this date
        are excluded. ``None`` (default) means the full archive.
    target_z
        Target cumulative Z to compare against (defaults to 7.31, the
        full-archive headline of ``docs/phase1_acquisition_spec.md`` **§2**; §9
        mentions 7.31 only to warn that the implemented method gives values "close
        but not equal" to it, and never mentions 4.02 at all). Pass 4.02 for the
        2004-09-08 intermediate.
    tolerance
        Pass criterion: ``abs(z − target) < tolerance``.
    exclude_out_of_bound
        Whether out-of-bound trials (raw values ``≤55`` or ``≥145``)
        are NaN'd before computation. ``True`` is correct **for this reproduction
        only** — GCP removes them, so matching their published Z requires it
        (``docs/phase1_acquisition_spec.md`` §6.1/§8). The pre-registered default for
        the *analysis* is the opposite: §4.2 and §8 retain them and report the exclusion
        as a §8 sensitivity arm (``s1-out-of-bound-sensitivity``).

        Corrected 2026-09-08: both this line and ``_load_window_array`` attributed the
        default to "the §9 default per ``configs/registered.yaml``". That file does not
        exist — §11 records it as "correctly absent: the lock-time calibration artifact
        written by §9 and committed at OSF lock" — this module never reads it, and "§9"
        resolved to the *spec's* §8, not ``pre_registration.md`` §9. Left uncorrected it
        would license writing an archive-wide ``exclude_out_of_bound: true`` into
        ``registered.yaml`` at lock, contradicting §4.2.
    registry_path
        Used only when ``registry`` is ``None``.

    Returns
    -------
    StoufferReport
        Summary including the cumulative Z, per-event chi², and the
        unsupported / excluded event lists.

    Notes
    -----
    **Not §11's check since amendment 2026-11-10 (seventh entry)**: that is
    :func:`gcpsig.acquisition.reproduction.reproduce_published_result`. Recipe-level
    decisions are in ``docs/phase1_diagnostics.md`` (theoretical variance, routing, Recipe
    #1.5 sign-invariance, Recipe #2 partial blocks). The function does *not* parallelise the validation
    (``docs/phase1_acquisition_spec.md`` §13: "Do not parallelise the validation. It
    runs once per Phase 1 attempt; correctness matters more than speed." — attributed
    to ``CLAUDE.md`` until 2026-09-09, where it has never appeared at any commit); a
    single Phase 1 validation run takes seconds-to-minutes on a single core.
    """
    proc_dir = Path(processed_dir)
    reg: EventRegistry
    if registry is None:
        reg = load_event_registry(registry_path)
    else:
        reg = registry

    # `include_status`, not the `is_excluded` convenience copy. `EventRecord` documents the
    # two as equal ("Convenience boolean equal to ``include_status == 'rejected'``"), and
    # three of the four constructors derive it — but `registry._event_from_json` reads
    # `is_excluded` straight from the file, so the JSON path (which this function's own
    # Notes call "the live path") can present an event as `accepted` and still drop it.
    # Measured: flipping only `is_excluded` in a registry snapshot removes the event from
    # `per_event_recipe` entirely — it is not even routed — while the authoritative field
    # still reads `accepted` (review finding S4, 2026-09-09). Filtering on the field the
    # registry treats as authoritative makes the two disagree loudly below rather than
    # silently here.
    candidates = [event for event in reg.events if event.include_status != "rejected"]
    check_include_status_consistency(reg.events)
    if through_date is not None:
        # `event.windows` may be empty: `_event_from_json` accepts `"windows": []`
        # while its sibling `_window_override_from_json` rejects it, and §11 #1 makes a
        # hand-curated JSON snapshot the live path. An unguarded `max()` over that
        # raised `ValueError: max() arg is an empty sequence` on THIS path only —
        # the §2.1 waypoint the spec recommends running first — while the no-cutoff
        # path handled the same record gracefully, routing it to `excluded_events`.
        # Keeping it a candidate preserves that: `evaluate_event` reports it there.
        candidates = [
            event
            for event in candidates
            if not event.windows or max(end.date() for _, end in event.windows) <= through_date
        ]

    per_event_chi2: dict[int, float] = {}
    per_event_recipe: dict[int, str] = {}
    unsupported: list[int] = []
    excluded: list[tuple[int, str]] = []
    chi2_600_values: list[float] = []

    for event in candidates:
        evaluation = evaluate_event(event, proc_dir, exclude_out_of_bound=exclude_out_of_bound)
        per_event_recipe[event.id] = evaluation.kind.value
        if evaluation.kind is RecipeKind.UNSUPPORTED:
            unsupported.append(event.id)
            continue
        if evaluation.excluded_reason is not None:
            excluded.append((event.id, evaluation.excluded_reason))
            continue
        assert evaluation.chi2_600_equivalent is not None
        per_event_chi2[event.id] = evaluation.chi2_600_equivalent
        chi2_600_values.append(evaluation.chi2_600_equivalent)

    z_value = composite_z(chi2_600_values)
    tolerance_passed = not math.isnan(z_value) and abs(z_value - target_z) < tolerance

    report = StoufferReport(
        z_value=z_value,
        n_events_total=len(candidates),
        n_events_supported=len(chi2_600_values),
        n_events_excluded=len(unsupported) + len(excluded),
        per_event_chi2=per_event_chi2,
        per_event_recipe=per_event_recipe,
        unsupported_recipe_events=unsupported,
        excluded_events=excluded,
        tolerance_passed=tolerance_passed,
        target_z=target_z,
        tolerance=tolerance,
        through_date=through_date,
        parse_errors=tuple((err.row_index, err.raw_num, err.message) for err in reg.parse_errors),
    )
    logger.info(
        "reproduce_stouffer_z: z=%.4f n_supported=%d n_unsupported=%d n_excluded=%d "
        "n_unparsed=%d target=%.4f tolerance=%.4f passed=%s",
        z_value,
        report.n_events_supported,
        len(unsupported),
        len(excluded),
        len(report.parse_errors),
        target_z,
        tolerance,
        tolerance_passed,
    )
    return report
