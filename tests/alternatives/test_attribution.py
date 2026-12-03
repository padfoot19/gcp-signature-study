"""§7.7's attribution rules: every pattern of the battery's verdicts, and the cases the text names.

Oracles, by part:

- **The whole table**: §7.7's signature table typed here as data (what each signature asks of each
  test), read in the rules' order; and the number of patterns each rule takes, counted by hand.
- **The named cases**: §7.7's and §10's own examples, sentence by sentence.
- **A base Outcome 8**: §6.9.9's two-tier rule, which alone attributes it (§7.7's scope paragraph,
  amendment 2026-11-20, second entry).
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


LEFT_OUT = (C.UNDERPOWERED, C.DEMOTED)


def _asked(letter: str, value: C, rule: int) -> bool:
    if letter == "-":
        return True
    if letter == "c":
        return value is C.CONSISTENT
    # A demoted test is dropped from a signature that asks it to be not supported (§10), and
    # rule 4 leaves out an underpowered one too (amendment 2026-11-20, second entry).
    return value is C.NOT_SUPPORTED or value is C.DEMOTED or (rule == 4 and value in LEFT_OUT)


def _from_table(values: tuple[C, C, C, C]) -> tuple[int | None, int | None]:
    """Return the rule and outcome; ``(None, None)`` where rule 4 leaves out every test."""
    for rule, (outcome, asks) in enumerate(TABLE, start=1):
        if all(_asked(letter, value, rule) for letter, value in zip(asks, values, strict=True)):
            if rule == 4 and all(value in LEFT_OUT for value in values):
                return None, None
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
    rules: Counter[int | None] = Counter()
    for d, p, c, t in product(ALL, ALL, ALL, TIMING):
        got = at.attribute(base, BatteryVerdicts(d, p, c, t))
        rule, outcome = _from_table((d, p, c, t))
        assert got.rule == rule and got.base is base and got.descriptive == ()
        assert got.outcome == (int(base) if rule == 4 else outcome)
        assert got.section_7_5 == {
            5: at.SECTION_7_5_NO_SIGNATURE,
            None: at.SECTION_7_5_BATTERY_NOT_ENGAGED,
        }.get(rule)
        assert (got.mechanism is not None) == (rule in (1, 2, 3))
        rules[rule] += 1
    # By hand, of the 4 × 4 × 4 × 3 = 192 patterns: rule 1 takes timing consistent with three
    # quiet tests (not supported or demoted), 2³; rule 2 two consistent with the others free,
    # 4 × 3; rule 3 device consistent with three quiet, 2³. Rule 4 takes the four each not
    # supported, underpowered or demoted (timing cannot be underpowered), 3³ × 2 = 54, less the
    # 2³ × 1 = 8 with none not supported, which rule 4 leaves empty and sends to §7.5.
    assert rules == {1: 8, 2: 12, 3: 8, 4: 46, None: 8, 5: 110}


def test_a_survivor_keeps_its_base_outcome() -> None:
    quiet = BatteryVerdicts(C.NOT_SUPPORTED, C.NOT_SUPPORTED, C.NOT_SUPPORTED, C.NOT_SUPPORTED)
    for base in VISIBLE:
        got = at.attribute(base, quiet)
        assert (got.rule, got.outcome, got.mechanism) == (4, int(base), None)
        assert got.underpowered == () and got.demoted == () and got.descriptive == ()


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


def test_an_underpowered_coordinate_blocks_rules_1_to_3_and_rule_4_leaves_it_out() -> None:
    n, c, u, x = C.NOT_SUPPORTED, C.CONSISTENT, C.UNDERPOWERED, C.DEMOTED
    base = BaseOutcome.STRONG_CONFIRMATION
    # Rule 4 leaves it out and names it: one underpowered family and Outcome 1 is kept.
    got = at.attribute(base, BatteryVerdicts(u, n, n, n))
    assert (got.rule, got.outcome, got.underpowered) == (4, 1, ("§6.9.1",))
    both = at.attribute(base, BatteryVerdicts(u, x, n, n))
    assert (both.rule, both.underpowered, both.demoted) == (4, ("§6.9.1",), ("§6.9.2",))
    # Outcome 10's and Outcome 7's ask all four, and an underpowered one still blocks them.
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
    # With every test left out the battery tested nothing: §7.5, with its caveat.
    u = C.UNDERPOWERED
    for verdicts in (BatteryVerdicts(x, x, x, x), BatteryVerdicts(u, u, u, x)):
        nothing = at.attribute(base, verdicts)
        assert (nothing.rule, nothing.outcome) == (None, None)
        assert nothing.section_7_5 == at.SECTION_7_5_BATTERY_NOT_ENGAGED
        assert len(nothing.demoted) + len(nothing.underpowered) == 4


@pytest.mark.parametrize(
    ("mask", "outcome", "mechanism", "report"),
    [
        (MaskFamily.NOT_SUPPORTED, 8, None, None),
        (MaskFamily.MAGNITUDE_ONLY, None, None, at.SECTION_7_5_MASK_MAGNITUDE_ONLY),
        (MaskFamily.MAGNITUDE_AND_SIGN, None, "deterministic-mask route", None),
        (MaskFamily.DEMOTED, None, None, at.SECTION_7_5_MASK_NOT_ENGAGED),
    ],
)
def test_a_base_outcome_8_is_routed_by_section_6_9_9_s_two_tiers_whatever_the_four_read(
    mask: MaskFamily, outcome: int | None, mechanism: str | None, report: str | None
) -> None:
    # §7.7's scope paragraph: the four stratify a statistic that is null for Outcome 8, and are
    # reported for it descriptively.
    for d, p, c, t in product(ALL, ALL, ALL, TIMING):
        got = at.attribute(EIGHT, BatteryVerdicts(d, p, c, t, mask))
        assert (got.outcome, got.mechanism, got.section_7_5) == (outcome, mechanism, report)
        assert got.rule == (4 if mask is MaskFamily.NOT_SUPPORTED else None)
        assert got.descriptive == ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4")
        assert got.underpowered == ()
        assert got.demoted == (("§6.9.9",) if mask is MaskFamily.DEMOTED else ())
        # The mask-phase route is reported as low-prior, and nothing else carries a caveat
        # (amendment 2026-12-03).
        low_prior = mask is MaskFamily.MAGNITUDE_AND_SIGN
        assert got.caveat == (at.CAVEAT_MASK_ROUTE_LOW_PRIOR if low_prior else None)


def test_a_full_gradient_does_not_make_a_base_outcome_8_outcome_9() -> None:
    # Amendment 2026-11-20, second entry: Outcomes 9 and 10 need a Phase 3 rejection.
    c, n = C.CONSISTENT, C.NOT_SUPPORTED
    for verdicts in (
        BatteryVerdicts(n, c, c, n, MaskFamily.NOT_SUPPORTED),
        BatteryVerdicts(n, n, n, c, MaskFamily.NOT_SUPPORTED),
    ):
        got = at.attribute(EIGHT, verdicts)
        assert (got.rule, got.outcome, got.mechanism) == (4, 8, None)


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
