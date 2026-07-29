"""Tests for §7.1/§7.2/§7.3 — Study 1's zones, combined verdict and replication rule.

The load-bearing test is :func:`test_the_128_cell_table_matches_the_pre_registration`: it
enumerates the entire 4x4x4x2 space and asserts the per-row cell counts the rewritten §7.2
states. A transcription slip anywhere in the table moves at least one count, so the suite
fails rather than Study 1's verdict changing silently.
"""

from __future__ import annotations

import itertools

import pytest

from gcpsig.supervised.combination import (
    P_CLEAN,
    P_INDETERMINATE,
    P_MARGINAL,
    Corroboration,
    FinalStatus,
    Verdict,
    Zone,
    combined_verdict,
    corroboration_class,
    final_verdict,
    zone_for_combination,
    zone_of,
)

#: The four zone classes §7.2 combines over (the gap cell folds into indeterminate).
COMBINING_ZONES = (Zone.CLEAN_REJECTION, Zone.MARGINAL, Zone.INDETERMINATE, Zone.CLEAN_NULL)

#: (A zone, B×C class, D robust) -> (verdict, cell count), transcribed from §7.2's table.
TABLE: dict[tuple[Zone, Corroboration, bool], tuple[Verdict, int]] = {
    (Zone.CLEAN_REJECTION, Corroboration.P, True): (Verdict.STRONG_REJECTION, 7),
    (Zone.CLEAN_REJECTION, Corroboration.P, False): (Verdict.FRAGILE_SIGNAL, 7),
    (Zone.CLEAN_REJECTION, Corroboration.Q, True): (Verdict.SUGGESTIVE_CONFIRMATION, 5),
    (Zone.CLEAN_REJECTION, Corroboration.Q, False): (Verdict.FRAGILE_SIGNAL, 5),
    (Zone.CLEAN_REJECTION, Corroboration.Z, True): (Verdict.SUGGESTIVE_CONFIRMATION, 4),
    (Zone.CLEAN_REJECTION, Corroboration.Z, False): (Verdict.FRAGILE_SIGNAL, 4),
    (Zone.MARGINAL, Corroboration.P, True): (Verdict.SUGGESTIVE_CONFIRMATION, 7),
    (Zone.MARGINAL, Corroboration.P, False): (Verdict.FRAGILE_SIGNAL, 7),
}


def test_zone_boundaries_match_section_7_1() -> None:
    hi, lo = True, False
    assert (
        zone_of(0.001, effect_exceeds_threshold=hi, effect_ci_excludes_zero=lo)
        is Zone.CLEAN_REJECTION
    )
    # p < 0.005 but effect below the §9.2 threshold is MARGINAL, not a rejection.
    assert zone_of(0.001, effect_exceeds_threshold=lo, effect_ci_excludes_zero=lo) is Zone.MARGINAL
    assert (
        zone_of(P_CLEAN, effect_exceeds_threshold=hi, effect_ci_excludes_zero=lo) is Zone.MARGINAL
    )
    assert zone_of(0.03, effect_exceeds_threshold=hi, effect_ci_excludes_zero=lo) is Zone.MARGINAL
    assert (
        zone_of(P_MARGINAL, effect_exceeds_threshold=hi, effect_ci_excludes_zero=lo)
        is Zone.INDETERMINATE
    )
    assert (
        zone_of(0.1, effect_exceeds_threshold=hi, effect_ci_excludes_zero=lo) is Zone.INDETERMINATE
    )
    assert (
        zone_of(P_INDETERMINATE, effect_exceeds_threshold=lo, effect_ci_excludes_zero=lo)
        is Zone.CLEAN_NULL
    )
    assert zone_of(0.9, effect_exceeds_threshold=lo, effect_ci_excludes_zero=lo) is Zone.CLEAN_NULL


def test_the_gap_cell_is_its_own_zone_but_combines_as_indeterminate() -> None:
    """The 2026-07-08 fifth cell: p >= 0.20 with a CI excluding zero.

    It must keep its own identity for reporting (it is a genuine power/estimation tension)
    while combining as indeterminate — a treatment rule, not a reclassification of the p.
    """
    gap = zone_of(0.5, effect_exceeds_threshold=False, effect_ci_excludes_zero=True)
    assert gap is Zone.POWER_ESTIMATION_TENSION
    assert zone_for_combination(gap) is Zone.INDETERMINATE


@pytest.mark.parametrize(
    ("b", "c", "expected"),
    [
        (Zone.CLEAN_REJECTION, Zone.CLEAN_NULL, Corroboration.P),
        (Zone.CLEAN_NULL, Zone.CLEAN_REJECTION, Corroboration.P),
        (Zone.MARGINAL, Zone.INDETERMINATE, Corroboration.Q),
        (Zone.INDETERMINATE, Zone.CLEAN_NULL, Corroboration.Z),
        (Zone.POWER_ESTIMATION_TENSION, Zone.CLEAN_NULL, Corroboration.Z),
    ],
)
def test_corroboration_classes(b: Zone, c: Zone, expected: Corroboration) -> None:
    assert corroboration_class(b, c) is expected


def test_the_128_cell_table_matches_the_pre_registration() -> None:
    """THE GATE: enumerate all 4x4x4x2 cells and check every stated count.

    §7.2 states a per-row cell count for each (A zone, B×C class, D) row. Reproducing those
    counts from an independent enumeration is a strong check that the transcription is
    faithful: any misplaced cell moves at least two counts.
    """
    counts: dict[tuple[Zone, Corroboration, bool], int] = {}
    verdicts: dict[tuple[Zone, Corroboration, bool], set[Verdict]] = {}
    total = 0
    for a, b, c, d in itertools.product(
        COMBINING_ZONES, COMBINING_ZONES, COMBINING_ZONES, (True, False)
    ):
        total += 1
        key = (a, corroboration_class(b, c), d)
        counts[key] = counts.get(key, 0) + 1
        verdicts.setdefault(key, set()).add(combined_verdict(a, b, c, window_robust=d))

    assert total == 128, "the space must be exactly 4 x 4 x 4 x 2"
    for key, (expected_verdict, expected_count) in TABLE.items():
        assert counts[key] == expected_count, f"{key}: cell count {counts[key]} != {expected_count}"
        assert verdicts[key] == {expected_verdict}, f"{key}: {verdicts[key]} != {expected_verdict}"

    # Rows the table groups across D: verdict must not depend on D there.
    for a, klass, expected, n in [
        (Zone.MARGINAL, Corroboration.Q, Verdict.INCONCLUSIVE, 10),
        (Zone.MARGINAL, Corroboration.Z, Verdict.INCONCLUSIVE, 8),
        (Zone.CLEAN_NULL, Corroboration.Z, Verdict.SUGGESTIVE_NULL, 8),
    ]:
        cells = counts[(a, klass, True)] + counts[(a, klass, False)]
        assert cells == n, f"({a},{klass}): {cells} != {n}"
        assert verdicts[(a, klass, True)] | verdicts[(a, klass, False)] == {expected}

    # A indeterminate: all 32 cells inconclusive, regardless of B, C, D.
    indet = {v for k, vs in verdicts.items() if k[0] is Zone.INDETERMINATE for v in vs}
    assert indet == {Verdict.INCONCLUSIVE}
    assert sum(n for k, n in counts.items() if k[0] is Zone.INDETERMINATE) == 32

    # A clean null with any corroboration: 24 inconclusive.
    cn = sum(
        n for k, n in counts.items() if k[0] is Zone.CLEAN_NULL and k[1] is not Corroboration.Z
    )
    assert cn == 24

    # Every A zone accounts for exactly 32 cells.
    for a in COMBINING_ZONES:
        assert sum(n for k, n in counts.items() if k[0] is a) == 32


def test_test_a_is_required_for_any_rejection() -> None:
    """The stated principle: A is primary; no rejection without it."""
    for b, c, d in itertools.product(COMBINING_ZONES, COMBINING_ZONES, (True, False)):
        for a in (Zone.INDETERMINATE, Zone.CLEAN_NULL):
            assert combined_verdict(a, b, c, window_robust=d) is not Verdict.STRONG_REJECTION


def test_fragile_test_d_caps_every_rejection() -> None:
    """D fragile caps any rejection at Outcome 3 — never a strong rejection."""
    for a, b, c in itertools.product(COMBINING_ZONES, COMBINING_ZONES, COMBINING_ZONES):
        assert combined_verdict(a, b, c, window_robust=False) is not Verdict.STRONG_REJECTION


def test_a_lone_clean_window_robust_test_a_is_suggestive_not_inconclusive() -> None:
    """The identity-driven cell: B cannot contradict A, only fail to localize it."""
    assert (
        combined_verdict(Zone.CLEAN_REJECTION, Zone.CLEAN_NULL, Zone.CLEAN_NULL, window_robust=True)
        is Verdict.SUGGESTIVE_CONFIRMATION
    )


# ------------------------------------------------------------------ §7.3 replication rule


def test_strong_rejection_stands_only_with_replication_support() -> None:
    for rep in (Verdict.STRONG_REJECTION, Verdict.SUGGESTIVE_CONFIRMATION):
        assert final_verdict(Verdict.STRONG_REJECTION, rep) == (
            Verdict.STRONG_REJECTION,
            FinalStatus.STANDS,
        )
    for rep in (Verdict.INCONCLUSIVE, Verdict.SUGGESTIVE_NULL, Verdict.FRAGILE_SIGNAL):
        assert final_verdict(Verdict.STRONG_REJECTION, rep) == (
            Verdict.SUGGESTIVE_CONFIRMATION,
            FinalStatus.DOWNGRADED,
        )


def test_the_replication_set_can_never_upgrade() -> None:
    """§7.3 is explicit: it downgrades or reopens; it does not promote a claim."""
    for rep in Verdict:
        verdict, _ = final_verdict(Verdict.SUGGESTIVE_CONFIRMATION, rep)
        assert verdict is Verdict.SUGGESTIVE_CONFIRMATION


def test_a_replication_rejection_reopens_a_null_or_inconclusive_main() -> None:
    for main in (Verdict.SUGGESTIVE_NULL, Verdict.INCONCLUSIVE):
        assert final_verdict(main, Verdict.STRONG_REJECTION) == (main, FinalStatus.REOPENED)
        assert final_verdict(main, Verdict.SUGGESTIVE_CONFIRMATION) == (main, FinalStatus.REOPENED)
        assert final_verdict(main, Verdict.INCONCLUSIVE) == (main, FinalStatus.STANDS)


def test_fragile_signal_stands_and_cannot_be_upgraded() -> None:
    """The 2026-07-29 amendment: report the replication set, do not reclassify.

    Test-D fragility is a property of the MAIN analysis's window-robustness, so no
    replication verdict — not even a strong rejection — moves it.
    """
    for rep in Verdict:
        assert final_verdict(Verdict.FRAGILE_SIGNAL, rep) == (
            Verdict.FRAGILE_SIGNAL,
            FinalStatus.STANDS,
        )
