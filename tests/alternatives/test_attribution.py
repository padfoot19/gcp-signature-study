"""§7.7's attribution rules: every pattern of the battery's verdicts, and the cases the text names.

Oracles, by part:

- **The whole table**: §7.7's signature table typed here as data (what each signature asks of each
  test), read in the rules' order; and the number of patterns each rule takes, counted by hand.
- **The named cases**: §7.7's and §10's own examples, sentence by sentence.
- **A base Outcome 8**: §6.9.9's two-tier rule, and the two clauses of §7.7 that disagree.
"""

from __future__ import annotations

from collections import Counter
from itertools import product

import pytest

from gcpsig.alternatives import attribution as at
from gcpsig.alternatives.attribution import BatteryVerdicts, Coordinate, MaskFamily
from gcpsig.supervised.outcome import BaseOutcome

C = Coordinate

VISIBLE = (
    BaseOutcome.STRONG_CONFIRMATION,
    BaseOutcome.LOCALISED_TO_CORRELATION,
    BaseOutcome.AGGREGATE_WITHOUT_COORDINATION,
    BaseOutcome.DIRECTIONAL_SHIFT_SURVIVING_XOR,
)
EIGHT = BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
ALL = (C.CONSISTENT, C.NOT_SUPPORTED, C.UNDERPOWERED, C.DEMOTED)
TIMING = (C.CONSISTENT, C.NOT_SUPPORTED, C.DEMOTED)
#: §7.7's table, in the rules' order: device, population, category, timing. "c" consistent,
#: "n" not supported, "-" not constraining.
TABLE = ((10, "nnnc"), (9, "-cc-"), (7, "cnnn"), (None, "nnnn"))


def _asked(letter: str, value: C) -> bool:
    if letter == "-":
        return True
    if letter == "c":
        return value is C.CONSISTENT
    # A demoted test is dropped from a signature that asks it to be not supported (§10).
    return value in (C.NOT_SUPPORTED, C.DEMOTED)


def _from_table(values: tuple[C, C, C, C]) -> tuple[int, int | None]:
    for rule, (outcome, asks) in enumerate(TABLE, start=1):
        if all(_asked(letter, value) for letter, value in zip(asks, values, strict=True)):
            return rule, outcome
    return 5, None


def test_the_base_outcomes_and_the_sections_are_section_7_7_s() -> None:
    assert {int(b) for b in VISIBLE} == {1, 4, 6, 12} and int(EIGHT) == 8
    assert at.SECTIONS == {
        "device_family": "§6.9.1",
        "population_density": "§6.9.2",
        "event_category": "§6.9.3",
        "timing_archive": "§6.9.4",
    }
    assert (at.OUTCOME_ARCHIVE_HANDLING, at.OUTCOME_SOCIOLOGICAL_EM, at.OUTCOME_INSTRUMENTAL) == (
        10,
        9,
        7,
    )


@pytest.mark.parametrize("base", VISIBLE)
def test_every_pattern_reads_as_the_signature_table_does_in_the_rules_order(
    base: BaseOutcome,
) -> None:
    rules: Counter[int] = Counter()
    for d, p, c, t in product(ALL, ALL, ALL, TIMING):
        got = at.attribute(base, BatteryVerdicts(d, p, c, t))
        rule, outcome = _from_table((d, p, c, t))
        assert got.rule == rule and got.undetermined is None and got.base is base
        assert got.outcome == (int(base) if rule == 4 else outcome)
        assert (got.section_7_5 is not None) == (rule == 5)
        assert (got.mechanism is not None) == (rule in (1, 2, 3))
        rules[rule] += 1
    # By hand, of the 4 × 4 × 4 × 3 = 192 patterns: rule 1 takes timing consistent with three
    # quiet tests, 2³; rule 2 two consistent with the others free, 4 × 3; rule 3 device consistent
    # with three quiet, 2³; rule 4 four quiet, 2⁴.
    assert rules == {1: 8, 2: 12, 3: 8, 4: 16, 5: 148}


def test_a_survivor_keeps_its_base_outcome() -> None:
    quiet = BatteryVerdicts(C.NOT_SUPPORTED, C.NOT_SUPPORTED, C.NOT_SUPPORTED, C.NOT_SUPPORTED)
    for base in VISIBLE:
        got = at.attribute(base, quiet)
        assert (got.rule, got.outcome, got.mechanism) == (4, int(base), None)
        assert got.underpowered == () and got.demoted == ()


def test_the_three_mechanisms_are_named_with_their_outcomes() -> None:
    n, c = C.NOT_SUPPORTED, C.CONSISTENT
    base = BaseOutcome.STRONG_CONFIRMATION
    assert at.attribute(base, BatteryVerdicts(n, n, n, c)).outcome == 10
    assert at.attribute(base, BatteryVerdicts(n, n, n, c)).mechanism == "archive handling"
    assert at.attribute(base, BatteryVerdicts(n, c, c, n)).outcome == 9
    assert at.attribute(base, BatteryVerdicts(c, n, n, n)).outcome == 7
    assert at.attribute(base, BatteryVerdicts(c, n, n, n)).mechanism == "instrumental/hardware"


def test_a_full_gradient_is_outcome_9_whatever_the_other_two_read() -> None:
    # §7.7 rule 2: §6.9.1 may also be consistent, and §6.9.4 may be either.
    for d, t in product(ALL, TIMING):
        got = at.attribute(
            BaseOutcome.LOCALISED_TO_CORRELATION, BatteryVerdicts(d, C.CONSISTENT, C.CONSISTENT, t)
        )
        assert (got.rule, got.outcome) == (2, 9)


def test_a_partial_gradient_or_two_signatures_at_once_go_to_section_7_5() -> None:
    n, c = C.NOT_SUPPORTED, C.CONSISTENT
    base = BaseOutcome.STRONG_CONFIRMATION
    # §7.7 rule 5's examples: §6.9.2 consistent with §6.9.3 not supported, or the reverse.
    for verdicts in (BatteryVerdicts(n, c, n, n), BatteryVerdicts(n, n, c, n)):
        got = at.attribute(base, verdicts)
        assert (got.rule, got.outcome) == (
            5,
            None,
        ) and got.section_7_5 == at.SECTION_7_5_NO_SIGNATURE
    # Device concentration and an archive signal together are neither rule 1 nor rule 3.
    assert at.attribute(base, BatteryVerdicts(c, n, n, c)).rule == 5


def test_an_underpowered_coordinate_that_defines_a_signature_blocks_it_and_is_named() -> None:
    n, c, u = C.NOT_SUPPORTED, C.CONSISTENT, C.UNDERPOWERED
    base = BaseOutcome.STRONG_CONFIRMATION
    # The survivor's signature asks all four: one underpowered family and Outcome 1 is not kept.
    got = at.attribute(base, BatteryVerdicts(u, n, n, n))
    assert (got.rule, got.outcome, got.underpowered) == (5, None, ("§6.9.1",))
    # Outcome 10's and Outcome 7's ask all four as well.
    assert at.attribute(base, BatteryVerdicts(n, u, n, c)).rule == 5
    assert at.attribute(base, BatteryVerdicts(c, n, u, n)).rule == 5
    # Outcome 9's asks §6.9.2 and §6.9.3 alone: an underpowered §6.9.1 does not block it.
    kept = at.attribute(base, BatteryVerdicts(u, c, c, n))
    assert (kept.rule, kept.outcome, kept.underpowered) == (2, 9, ("§6.9.1",))
    assert at.attribute(base, BatteryVerdicts(n, u, c, n)).rule == 5


def test_a_demoted_test_is_dropped_where_it_was_asked_to_be_quiet_and_blocks_where_it_was_not() -> (
    None
):
    n, c, x = C.NOT_SUPPORTED, C.CONSISTENT, C.DEMOTED
    base = BaseOutcome.AGGREGATE_WITHOUT_COORDINATION
    # §10's own example: with §6.9.2 demoted, §6.9.3 alone is not Outcome 9. And the reverse.
    assert at.attribute(base, BatteryVerdicts(n, x, c, n)).rule == 5
    assert at.attribute(base, BatteryVerdicts(n, c, x, n)).rule == 5
    # The signatures that asked it to be quiet stand without it.
    assert at.attribute(base, BatteryVerdicts(x, n, n, c)).outcome == 10
    assert at.attribute(base, BatteryVerdicts(c, x, n, n)).outcome == 7
    survivor = at.attribute(base, BatteryVerdicts(n, x, n, x))
    assert (survivor.rule, survivor.outcome, survivor.demoted) == (4, 6, ("§6.9.2", "§6.9.4"))
    # The test a signature rests on cannot be demoted: no §6.9.4, no Outcome 10.
    assert at.attribute(base, BatteryVerdicts(n, n, n, x)).outcome == 6
    # With every test demoted the battery engaged nothing, and the base outcome stands by rule 4.
    nothing = at.attribute(base, BatteryVerdicts(x, x, x, x))
    assert (nothing.rule, nothing.outcome) == (4, 6) and len(nothing.demoted) == 4


@pytest.mark.parametrize(
    ("mask", "outcome", "mechanism", "report"),
    [
        (MaskFamily.NOT_SUPPORTED, 8, None, None),
        (MaskFamily.MAGNITUDE_ONLY, None, None, at.SECTION_7_5_MASK_MAGNITUDE_ONLY),
        (MaskFamily.MAGNITUDE_AND_SIGN, None, "deterministic-mask route", None),
        (MaskFamily.DEMOTED, None, None, at.SECTION_7_5_MASK_NOT_ENGAGED),
    ],
)
def test_a_base_outcome_8_is_routed_by_section_6_9_9_s_two_tiers(
    mask: MaskFamily, outcome: int | None, mechanism: str | None, report: str | None
) -> None:
    for d, p, c, t in product((C.NOT_SUPPORTED, C.DEMOTED), repeat=4):
        got = at.attribute(EIGHT, BatteryVerdicts(d, p, c, t, mask))
        assert (got.outcome, got.mechanism, got.section_7_5) == (outcome, mechanism, report)
        assert got.undetermined is None


def test_a_base_outcome_8_with_a_test_that_is_not_quiet_is_refused_with_both_clauses() -> None:
    n = C.NOT_SUPPORTED
    for verdicts in (
        BatteryVerdicts(n, n, n, C.CONSISTENT, MaskFamily.NOT_SUPPORTED),
        BatteryVerdicts(n, C.CONSISTENT, C.CONSISTENT, n, MaskFamily.NOT_SUPPORTED),
        BatteryVerdicts(C.UNDERPOWERED, n, n, n, MaskFamily.NOT_SUPPORTED),
    ):
        got = at.attribute(EIGHT, verdicts)
        assert got.undetermined == at.UNDETERMINED_OUTCOME_8_BATTERY
        assert (got.rule, got.outcome, got.section_7_5, got.mechanism) == (None, None, None, None)


def test_the_mask_family_verdict_is_read_for_a_base_outcome_8_alone() -> None:
    n = C.NOT_SUPPORTED
    for mask in MaskFamily:
        got = at.attribute(BaseOutcome.STRONG_CONFIRMATION, BatteryVerdicts(n, n, n, n, mask))
        assert (got.rule, got.outcome) == (4, 1)


def test_an_outcome_the_battery_does_not_modify_and_a_verdict_no_test_returns_are_refused() -> None:
    n = C.NOT_SUPPORTED
    for base in (
        BaseOutcome.FULL_NULL,
        BaseOutcome.FRAGILE_SIGNAL,
        BaseOutcome.INSUFFICIENT_RESOLUTION,
    ):
        with pytest.raises(ValueError):
            at.attribute(base, BatteryVerdicts(n, n, n, n))
    with pytest.raises(ValueError):
        BatteryVerdicts(n, n, n, C.UNDERPOWERED)
    with pytest.raises(TypeError):
        BatteryVerdicts("not_supported", n, n, n)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        BatteryVerdicts(n, n, n, n, "not_supported")  # type: ignore[arg-type]
