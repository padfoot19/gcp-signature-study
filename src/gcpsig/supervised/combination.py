"""§7.1/§7.2/§7.3 — decision zones, the combined verdict, and the replication rule.

Study 1's confirmatory path ends here: every Phase-3 test produces a p-value and an effect
measure, and *this* is the pre-registered function that turns them into the single verdict
the protocol commits to. Until 2026-07-29 it did not exist — the tests were built, the
zones were specified, and nothing composed them.

That absence was not neutral. A combination rule written *after* the tests have run is a
rule chosen knowing what it would conclude, which is the ordering pre-registration exists
to forbid. Building it now, with the archive gone and no test ever executed, is the only
way it can be what it claims to be.

Governing text — read the amendment, not the original
------------------------------------------------------
§7.2 was **rewritten** by ``docs/amendments.md`` 2026-07-08 ("§7.1 gap cell closed; §7.2
rewritten as an exhaustive (A × B × C × D) table"). The original prose combined
``{A, B, C, D, E}`` with a "≥ 3 clean" rule that was both **stale** (Test E was removed
2026-06-01) and **uncountable** (C had no p or effect floor; D is a robustness curve, not a
rejection). Implementing §7.2 as first written would have encoded a superseded rule. The
table below is transcribed from the rewritten §7.2, and the cell counts it states are
asserted by an exhaustive test over all 128 combinations — so a transcription error fails
the suite rather than silently changing Study 1's verdict.

The two-step rule
-----------------
A base verdict from the (A, B, C) zones, then the Test-D gate. Its stated principles:

- **Test A is required for any rejection** — it is the primary.
- **B and C corroborate**; a strong rejection needs A clean **and** ≥ 1 of B/C clean
  **and** D robust.
- **D fragile caps any rejection at Outcome 3 (fragile signal).**

The one non-obvious cell is a clean, window-robust Test A with weak B and C, which is
**Suggestive confirmation rather than Inconclusive**. The reason is an identity, not a
convention: Test B's total ``MMD²_{≤L}`` *is* Test A's statistic, so B **cannot contradict**
A — it can only fail to *localize* the same rejection across levels. Test C is an
independent classifier and can genuinely diverge, so a clean C strengthens toward Strong
rejection while a null C merely withholds corroboration.

References
----------
- ``docs/pre_registration.md`` §7.1 (five zones), §7.2 (the table), §7.3 (replication).
- ``docs/amendments.md`` 2026-07-08 (the §7.2 rewrite and the §7.1 gap cell).
- ``docs/verdict_surface_audit_2026-11-09.md`` (the three faults the input checks close).
"""

from __future__ import annotations

from enum import Enum
from typing import Final

import numpy as np

#: §7.1 zone boundaries on the permutation p.
P_CLEAN: Final[float] = 0.005
P_MARGINAL: Final[float] = 0.05
P_INDETERMINATE: Final[float] = 0.20


class Zone(str, Enum):
    """§7.1's five decision zones for an individual test."""

    CLEAN_REJECTION = "clean_rejection"
    MARGINAL = "marginal"
    INDETERMINATE = "indeterminate"
    CLEAN_NULL = "clean_null"
    #: The 2026-07-08 gap cell: p ≥ 0.20 *and* the effect-size CI **excludes** zero — a
    #: genuine power/estimation tension. Reported descriptively, and treated as
    #: indeterminate for the §7.2 combination (a treatment rule, not a reclassification).
    POWER_ESTIMATION_TENSION = "power_estimation_tension"


class Corroboration(str, Enum):
    """The B×C corroboration class the §7.2 table is indexed by."""

    P = "P"  # ≥ 1 of B, C in clean rejection
    Q = "Q"  # no clean rejection, but ≥ 1 in marginal
    Z = "Z"  # both in indeterminate or clean null


class Verdict(str, Enum):
    """The combined Phase-3 verdict — exactly one per cell of the 128-cell space."""

    STRONG_REJECTION = "strong_rejection"
    SUGGESTIVE_CONFIRMATION = "suggestive_confirmation"
    FRAGILE_SIGNAL = "fragile_signal"
    SUGGESTIVE_NULL = "suggestive_null"
    INCONCLUSIVE = "inconclusive"


class FinalStatus(str, Enum):
    """§7.3's disposition of the main verdict after the replication set is read."""

    STANDS = "stands"
    DOWNGRADED = "downgraded"
    REOPENED = "reopened"  # §7.5: a replication rejection against a null/inconclusive main


def _require_bool(name: str, value: object) -> bool:
    """Return ``value`` as a ``bool``, refusing anything else; a NumPy bool is a bool.

    A string ``"False"`` is truthy and ``None`` falsy, so either read as a flag decided a zone or a
    verdict without saying so (``docs/verdict_surface_audit_2026-11-09.md``).
    """
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    raise TypeError(f"{name} must be a bool; got {value!r}")


def _require(name: str, value: object, kind: type[Zone] | type[Verdict]) -> None:
    """Refuse a value that is not a member of ``kind``.

    The rules compare members by identity, so a plain string matched no branch: three clean
    rejections given as strings read as Inconclusive, and a strong rejection given as a string
    stood without §7.3's downgrade (``docs/verdict_surface_audit_2026-11-09.md``).
    """
    if not isinstance(value, kind):
        raise TypeError(f"{name} must be a {kind.__name__}; got {value!r}")


def zone_of(
    p_value: float,
    *,
    effect_exceeds_threshold: bool | np.bool_,
    effect_ci_excludes_null: bool | np.bool_,
) -> Zone:
    """Classify one test into a §7.1 zone.

    Parameters
    ----------
    p_value
        The test's permutation p (per-test input is fixed by the §7.2 zone-mapping table:
        Test A's headline p, Test B's Westfall–Young max-statistic p, Test C's
        label-permutation p on the nested-CV AUC).
    effect_exceeds_threshold
        Whether the effect measure exceeds its §9.2-calibrated threshold. Only consulted in
        the ``p < 0.005`` band, where it separates a clean rejection from a marginal one.
    effect_ci_excludes_null
        Whether the effect measure's 95 % CI excludes its null value. Only consulted in the
        ``p ≥ 0.20`` band, where it separates a clean null from the gap cell. For an MMD² (Tests
        A and B, Phase 5's joint-RBF) the interval is the event bootstrap of the §6.9.5
        convention and the null value 0; for Test C it is the AUC interval §6.3 reports and the
        null value 0.5 (amendment 2026-10-07, fifth entry: this read "excludes zero" for every
        test, which an AUC near 0.5 always does), read on the side its p tests, so the input is
        :func:`gcpsig.supervised.test_c.auc_interval_above_chance` (amendment 2026-11-09).

    Raises
    ------
    TypeError
        If ``p_value`` is not a number, or either flag is not a ``bool``.
    ValueError
        If ``p_value`` is not finite or lies outside [0, 1].
    """
    if isinstance(p_value, bool) or not isinstance(p_value, (int, float, np.integer, np.floating)):
        raise TypeError(f"p_value must be a number; got {p_value!r}")
    # A NaN p read as a clean null and a negative one as a clean rejection. The chained comparison
    # is False for NaN and for either infinity, so it refuses them as well.
    if not 0.0 <= p_value <= 1.0:
        raise ValueError(f"p_value must be a probability; got {p_value!r}")
    effect_exceeds_threshold = _require_bool("effect_exceeds_threshold", effect_exceeds_threshold)
    effect_ci_excludes_null = _require_bool("effect_ci_excludes_null", effect_ci_excludes_null)
    if p_value < P_CLEAN:
        return Zone.CLEAN_REJECTION if effect_exceeds_threshold else Zone.MARGINAL
    if p_value < P_MARGINAL:
        return Zone.MARGINAL
    if p_value < P_INDETERMINATE:
        return Zone.INDETERMINATE
    return Zone.POWER_ESTIMATION_TENSION if effect_ci_excludes_null else Zone.CLEAN_NULL


def zone_for_combination(zone: Zone) -> Zone:
    """Map a zone to the four classes §7.2 combines over.

    The gap cell is treated as **indeterminate** — a combination-treatment rule, not a
    reclassification of its p-value, which stays in the ``p ≥ 0.20`` band for reporting.

    Raises
    ------
    TypeError
        If ``zone`` is not a :class:`Zone`.
    """
    _require("zone", zone, Zone)
    return Zone.INDETERMINATE if zone is Zone.POWER_ESTIMATION_TENSION else zone


def corroboration_class(b: Zone, c: Zone) -> Corroboration:
    """Reduce the (B, C) zone pair to its §7.2 corroboration class.

    Raises
    ------
    TypeError
        If either zone is not a :class:`Zone`.
    """
    pair = (zone_for_combination(b), zone_for_combination(c))  # each refuses a non-Zone
    if Zone.CLEAN_REJECTION in pair:
        return Corroboration.P
    if Zone.MARGINAL in pair:
        return Corroboration.Q
    return Corroboration.Z


def combined_verdict(a: Zone, b: Zone, c: Zone, *, window_robust: bool | np.bool_) -> Verdict:
    """Return the §7.2 combined verdict — the exhaustive table, transcribed.

    ``window_robust`` is Test D's binary gate (§6.4: the Test-A result is robust if its
    p-value stays in the same §7.1 p-value band under all 12 perturbations; amendment 2026-10-07,
    third entry). D is **not** a
    countable rejection; it gates routing, and it is load-bearing only where a rejection
    exists — A clean, or A marginal with class P — reported but non-gating elsewhere.

    Raises
    ------
    TypeError
        If a zone is not a :class:`Zone`, or ``window_robust`` is not a ``bool``.
    """
    a_class = zone_for_combination(a)
    klass = corroboration_class(b, c)
    window_robust = _require_bool("window_robust", window_robust)

    if a_class is Zone.CLEAN_REJECTION:
        if not window_robust:
            return Verdict.FRAGILE_SIGNAL  # D fragile caps any rejection at Outcome 3
        return (
            Verdict.STRONG_REJECTION
            if klass is Corroboration.P
            else Verdict.SUGGESTIVE_CONFIRMATION
        )

    if a_class is Zone.MARGINAL:
        if klass is not Corroboration.P:
            return Verdict.INCONCLUSIVE
        return Verdict.SUGGESTIVE_CONFIRMATION if window_robust else Verdict.FRAGILE_SIGNAL

    if a_class is Zone.INDETERMINATE:
        return Verdict.INCONCLUSIVE

    # A clean null: only a jointly weak B/C reads as a suggestive null.
    return Verdict.SUGGESTIVE_NULL if klass is Corroboration.Z else Verdict.INCONCLUSIVE


#: Verdicts that count as "at least suggestive confirmation" for the §7.3 replication rule.
_AT_LEAST_SUGGESTIVE: Final[frozenset[Verdict]] = frozenset(
    {Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION}
)


def final_verdict(main: Verdict, replication: Verdict) -> tuple[Verdict, FinalStatus]:
    """Apply §7.3 — the replication set can **downgrade** or **reopen**, never upgrade.

    - A **strong rejection** stands only if the replication set reaches at least suggestive
      confirmation; otherwise it is downgraded to suggestive confirmation.
    - A **suggestive confirmation** stands; the replication set is reported alongside and
      explicitly does not upgrade the claim.
    - A **suggestive null or inconclusive** main stands as final only if the replication set
      does not itself reach suggestive confirmation; a replication rejection **reopens** the
      result under §7.5.

    Returns
    -------
    tuple[Verdict, FinalStatus]
        The final verdict and how the replication set disposed of the main one.

    Raises
    ------
    TypeError
        If either verdict is not a :class:`Verdict`.

    - A **fragile signal** stands as fragile; the replication set is reported alongside and
      cannot upgrade it. Added by the 2026-07-29 amendment, which closed a real gap: §7.2
      produces this verdict in 23 of its 128 cells and §7.3 had enumerated only the other
      four. (The amendment first said 32; corrected 2026-08-03 — the 128-cell enumeration
      in ``test_combination.py`` gives 23, and 32 is the A-zone marginal from the §7.2
      table. The rule is unaffected; only its stated motivation was miscounted.) The rule reports rather than reclassifies because **Test-D fragility is a
      property of the main analysis's window-robustness**, which a second dataset does not
      bear on.
    """
    _require("main", main, Verdict)
    _require("replication", replication, Verdict)
    if main is Verdict.FRAGILE_SIGNAL:
        return Verdict.FRAGILE_SIGNAL, FinalStatus.STANDS
    if main is Verdict.STRONG_REJECTION:
        if replication in _AT_LEAST_SUGGESTIVE:
            return Verdict.STRONG_REJECTION, FinalStatus.STANDS
        return Verdict.SUGGESTIVE_CONFIRMATION, FinalStatus.DOWNGRADED
    if main is Verdict.SUGGESTIVE_CONFIRMATION:
        return Verdict.SUGGESTIVE_CONFIRMATION, FinalStatus.STANDS
    # Suggestive null / inconclusive: a replication confirmation reopens under §7.5.
    if replication in _AT_LEAST_SUGGESTIVE:
        return main, FinalStatus.REOPENED
    return main, FinalStatus.STANDS
