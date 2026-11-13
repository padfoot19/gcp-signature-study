"""Tests for §7.1/§7.2/§7.3 — Study 1's zones, combined verdict and replication rule.

The load-bearing test is :func:`test_the_128_cell_table_matches_the_pre_registration`: it
enumerates the entire 4x4x4x2 space and asserts the per-row cell counts the rewritten §7.2
states. A transcription slip anywhere in the table moves at least one count, so the suite
fails rather than Study 1's verdict changing silently.
"""

from __future__ import annotations

import itertools

import numpy as np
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


def test_zone_boundary_constants_carry_the_literal_section_7_1_values() -> None:
    """Pin the three boundaries as literals, not as whichever value the module holds.

    Every boundary assertion below references ``P_CLEAN`` / ``P_MARGINAL`` /
    ``P_INDETERMINATE`` symbolically, so rescaling all three moves the test with
    the code and the suite stays green — the only literal p-values used (0.001,
    0.03, 0.1, 0.9) sit far enough inside each band to survive a 10 % shift. These
    are pre-registered decision thresholds; §7.1 states them as numbers, and
    changing one is an amendment, not a refactor.

    References
    ----------
    - ``docs/pre_registration.md`` §7.1 zone table: "Clean rejection | p < 0.005",
      "Marginal | 0.005 <= p < 0.05", "Indeterminate | 0.05 <= p < 0.20",
      "Clean null | p >= 0.20".
    """
    assert P_CLEAN == 0.005
    assert P_MARGINAL == 0.05
    assert P_INDETERMINATE == 0.20


@pytest.mark.parametrize(
    ("p_value", "expected"),
    [
        # Straddling each §7.1 boundary from both sides, at literals close enough
        # that a boundary which had moved by 10 % would land on the wrong zone.
        (0.0049, Zone.CLEAN_REJECTION),
        (0.005, Zone.MARGINAL),
        (0.0051, Zone.MARGINAL),
        (0.0499, Zone.MARGINAL),
        (0.05, Zone.INDETERMINATE),
        (0.0501, Zone.INDETERMINATE),
        (0.1999, Zone.INDETERMINATE),
        (0.20, Zone.CLEAN_NULL),
        (0.2001, Zone.CLEAN_NULL),
    ],
)
def test_zone_boundaries_are_half_open_upward_at_the_literal_values(
    p_value: float, expected: Zone
) -> None:
    """A p exactly on a boundary takes the *upper* zone (§7.1's half-open intervals)."""
    assert (
        zone_of(p_value, effect_exceeds_threshold=True, effect_ci_excludes_null=False) is expected
    )


def test_zone_boundaries_match_section_7_1() -> None:
    hi, lo = True, False
    assert (
        zone_of(0.001, effect_exceeds_threshold=hi, effect_ci_excludes_null=lo)
        is Zone.CLEAN_REJECTION
    )
    # p < 0.005 but effect below the §9.2 threshold is MARGINAL, not a rejection.
    assert zone_of(0.001, effect_exceeds_threshold=lo, effect_ci_excludes_null=lo) is Zone.MARGINAL
    assert (
        zone_of(P_CLEAN, effect_exceeds_threshold=hi, effect_ci_excludes_null=lo) is Zone.MARGINAL
    )
    assert zone_of(0.03, effect_exceeds_threshold=hi, effect_ci_excludes_null=lo) is Zone.MARGINAL
    assert (
        zone_of(P_MARGINAL, effect_exceeds_threshold=hi, effect_ci_excludes_null=lo)
        is Zone.INDETERMINATE
    )
    assert (
        zone_of(0.1, effect_exceeds_threshold=hi, effect_ci_excludes_null=lo) is Zone.INDETERMINATE
    )
    assert (
        zone_of(P_INDETERMINATE, effect_exceeds_threshold=lo, effect_ci_excludes_null=lo)
        is Zone.CLEAN_NULL
    )
    assert zone_of(0.9, effect_exceeds_threshold=lo, effect_ci_excludes_null=lo) is Zone.CLEAN_NULL


def test_the_gap_cell_is_its_own_zone_but_combines_as_indeterminate() -> None:
    """The 2026-07-08 fifth cell: p >= 0.20 with a CI excluding zero.

    It must keep its own identity for reporting (it is a genuine power/estimation tension)
    while combining as indeterminate — a treatment rule, not a reclassification of the p.
    """
    gap = zone_of(0.5, effect_exceeds_threshold=False, effect_ci_excludes_null=True)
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


def test_a_replication_fragile_signal_does_not_reopen_a_null_main() -> None:
    """Amendment 2026-11-13 (second entry), the owner's reading of §7.3: a replication fragile
    signal is not "a replication rejection". §7.2 caps it, and §7.3's downgrade branch does not let
    a fragile replication save a strong rejection either. No test held this cell before the
    ``supervised/`` round's chunk 2, lens 1 (K2)."""
    for main in (Verdict.SUGGESTIVE_NULL, Verdict.INCONCLUSIVE):
        assert final_verdict(main, Verdict.FRAGILE_SIGNAL) == (main, FinalStatus.STANDS)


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


class TestWhatIsNotAnInputIsRefused:
    """Oracle: ``docs/verdict_surface_audit_2026-11-09.md``'s probes, each an input the rules read
    silently as a verdict: a NaN p as a clean null, p = -0.5 as a clean rejection, three clean
    rejections given as strings as Inconclusive, ``window_robust="no"`` as robust, and a strong
    rejection given as a string standing without §7.3's downgrade."""

    @pytest.mark.parametrize("p", [float("nan"), float("inf"), -float("inf"), -0.5, 1.7, -1e-12])
    def test_a_p_that_is_not_a_probability_is_refused(self, p: float) -> None:
        with pytest.raises(ValueError):
            zone_of(p, effect_exceeds_threshold=True, effect_ci_excludes_null=False)

    @pytest.mark.parametrize("p", [None, "0.3", True])
    def test_a_p_that_is_not_a_number_is_refused(self, p: object) -> None:
        with pytest.raises(TypeError):
            zone_of(p, effect_exceeds_threshold=True, effect_ci_excludes_null=False)  # type: ignore[arg-type]

    @pytest.mark.parametrize("flag", ["effect_exceeds_threshold", "effect_ci_excludes_null"])
    @pytest.mark.parametrize("value", ["False", None, 0, 1])
    def test_a_flag_that_is_not_a_bool_is_refused(self, flag: str, value: object) -> None:
        kwargs = {"effect_exceeds_threshold": True, "effect_ci_excludes_null": False, flag: value}
        with pytest.raises(TypeError):
            zone_of(0.3, **kwargs)  # type: ignore[arg-type]

    def test_the_ends_of_the_unit_interval_and_numpy_inputs_are_read(self) -> None:
        """The accepted side: a permutation p is in (0, 1], and NumPy gives np.float64 and np.bool_."""
        assert zone_of(1.0, effect_exceeds_threshold=False, effect_ci_excludes_null=False) is (
            Zone.CLEAN_NULL
        )
        assert zone_of(0.0, effect_exceeds_threshold=True, effect_ci_excludes_null=False) is (
            Zone.CLEAN_REJECTION
        )
        assert (
            zone_of(
                np.float64(0.001),
                effect_exceeds_threshold=np.bool_(True),
                effect_ci_excludes_null=np.bool_(False),
            )
            is Zone.CLEAN_REJECTION
        )

    @pytest.mark.parametrize("position", range(3))
    def test_a_zone_given_as_a_string_is_refused(self, position: int) -> None:
        zones: list[object] = [Zone.CLEAN_REJECTION] * 3
        zones[position] = "clean_rejection"
        with pytest.raises(TypeError):
            combined_verdict(*zones, window_robust=True)  # type: ignore[arg-type]

    @pytest.mark.parametrize("value", ["no", None, 1, 0])
    def test_a_window_robust_that_is_not_a_bool_is_refused(self, value: object) -> None:
        with pytest.raises(TypeError):
            combined_verdict(
                Zone.CLEAN_REJECTION,
                Zone.CLEAN_REJECTION,
                Zone.CLEAN_NULL,
                window_robust=value,  # type: ignore[arg-type]
            )

    def test_numpy_s_bool_is_a_window_robust(self) -> None:
        assert (
            combined_verdict(
                Zone.CLEAN_REJECTION,
                Zone.CLEAN_REJECTION,
                Zone.CLEAN_NULL,
                window_robust=np.bool_(False),
            )
            is Verdict.FRAGILE_SIGNAL
        )

    @pytest.mark.parametrize("which", ["main", "replication"])
    def test_a_verdict_given_as_a_string_is_refused(self, which: str) -> None:
        args = {"main": Verdict.STRONG_REJECTION, "replication": Verdict.INCONCLUSIVE}
        args[which] = args[which].value  # type: ignore[assignment]
        with pytest.raises(TypeError):
            final_verdict(args["main"], args["replication"])

    @pytest.mark.parametrize("zone", ["indeterminate", None])
    def test_the_combination_helpers_refuse_a_string_zone(self, zone: object) -> None:
        with pytest.raises(TypeError):
            zone_for_combination(zone)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            corroboration_class(Zone.CLEAN_NULL, zone)  # type: ignore[arg-type]
