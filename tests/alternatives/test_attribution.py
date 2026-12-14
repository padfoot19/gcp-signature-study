"""§7.7's attribution rules: every pattern of the battery's verdicts, and the cases the text names.

Oracles, by part:

- **The whole table**: §7.7's signature table typed here as data (what each signature asks of each
  test), read in the rules' order; and the number of patterns each rule takes, counted by hand.
- **The named cases**: §7.7's and §10's own examples, sentence by sentence. §10's two bullets for a
  test without a verdict are read apart (the owner's decision of 2026-12-08 on review round 2's K1,
  option (a)): one demoted on power "is modified", the not-supported coordinate dropped; one a
  failed auxiliary dataset left with no reading blocks every signature naming it, since "no outcome
  requiring it can be asserted".
- **A base Outcome 8**: §6.9.9's two-tier rule, which alone attributes it (§7.7's scope paragraph,
  amendment 2026-11-20, second entry).
- **The residual's reading at zero**: an exact line through zero at the least-exposed unit, whose
  residual interval is (0.0, 0.0) by arithmetic, read against §6.9.2's "excludes zero".
"""

from __future__ import annotations

from collections import Counter
from itertools import product

import pytest

from gcpsig.alternatives import attribution as at
from gcpsig.alternatives import population_density as pd_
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
ALL = (C.CONSISTENT, C.NOT_SUPPORTED, C.UNDERPOWERED, C.DEMOTED, C.NO_READING)
TIMING = (C.CONSISTENT, C.NOT_SUPPORTED, C.DEMOTED, C.NO_READING)
#: §7.7's table, in the rules' order: device, population, category, timing. "c" consistent,
#: "n" not supported, "-" not constraining.
TABLE = ((10, "nnnc"), (9, "-cc-"), (7, "cnnn"), (None, "nnnn"))


LEFT_OUT = (C.UNDERPOWERED, C.DEMOTED, C.NO_READING)


def _asked(letter: str, value: C, rule: int) -> bool:
    if letter == "-":
        return True
    if letter == "c":
        return value is C.CONSISTENT
    # A test demoted on power is dropped from a signature that asks it to be not supported (§10's
    # power bullet); one with no reading is not (§10's auxiliary-data bullet). Rule 4 leaves out
    # an underpowered test and one with no reading too (amendment 2026-11-20, second entry; §7.7's
    # rule 4, "a test that is underpowered or demoted is left out").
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
    # By hand, of the 5 × 5 × 5 × 4 = 500 patterns: rule 1 takes timing consistent with three
    # quiet tests (not supported or demoted on power; not one with no reading), 2³; rule 2 two
    # consistent with the others free, 5 × 4; rule 3 device consistent with three quiet, 2³. Rule
    # 4 takes the four each not supported, underpowered, demoted or with no reading (timing cannot
    # be underpowered), 4³ × 3 = 192, less the 3³ × 2 = 54 with none not supported, which rule 4
    # leaves empty and sends to §7.5. Rule 5 takes the rest, 500 − 8 − 20 − 8 − 138 − 54 = 272.
    assert rules == {1: 8, 2: 20, 3: 8, 4: 138, None: 54, 5: 272}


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
    assert survivor.no_reading == ()
    # The test a signature rests on cannot be demoted: no §6.9.4, no Outcome 10.
    assert at.attribute(base, BatteryVerdicts(n, n, n, x)).outcome == 6
    # With every test left out the battery tested nothing: §7.5, with its caveat.
    u = C.UNDERPOWERED
    for verdicts in (BatteryVerdicts(x, x, x, x), BatteryVerdicts(u, u, u, x)):
        nothing = at.attribute(base, verdicts)
        assert (nothing.rule, nothing.outcome) == (None, None)
        assert nothing.section_7_5 == at.SECTION_7_5_BATTERY_NOT_ENGAGED
        assert len(nothing.demoted) + len(nothing.underpowered) == 4


def test_a_test_with_no_reading_blocks_every_signature_that_names_it() -> None:
    """§10's auxiliary-data bullet: "no outcome requiring it can be asserted". A failed dataset
    leaves its test with no reading, so a signature that asks it to be not supported cannot be
    asserted either: rules 1 and 3 fall to rule 5 (§7.5), with it named. Round 2's K1, whose
    reproduction this is: the egg-host file's failure (§6.9.1 and §6.9.2, ``READERS``) under
    §6.9.4 consistent read Outcome 10, and the raster's (§6.9.2) under §6.9.1 consistent Outcome 7.
    Mirror: the same patterns with the tests demoted on power keep those outcomes (§10's power
    bullet, "modified")."""
    n, c, x, o = C.NOT_SUPPORTED, C.CONSISTENT, C.DEMOTED, C.NO_READING
    for base in VISIBLE:
        egg_hosts = at.attribute(base, BatteryVerdicts(o, o, n, c))
        assert (egg_hosts.rule, egg_hosts.outcome, egg_hosts.mechanism) == (5, None, None)
        assert egg_hosts.section_7_5 == at.SECTION_7_5_NO_SIGNATURE
        assert (egg_hosts.no_reading, egg_hosts.demoted) == (("§6.9.1", "§6.9.2"), ())
        raster = at.attribute(base, BatteryVerdicts(c, o, n, n))
        assert (raster.rule, raster.outcome, raster.mechanism) == (5, None, None)
        assert (raster.no_reading, raster.demoted) == (("§6.9.2",), ())
        # The mirror: demoted on power, the not-supported coordinate is dropped.
        on_power = at.attribute(base, BatteryVerdicts(x, x, n, c))
        assert (on_power.rule, on_power.outcome) == (1, 10)
        assert (on_power.demoted, on_power.no_reading) == (("§6.9.1", "§6.9.2"), ())
        assert at.attribute(base, BatteryVerdicts(c, x, n, n)).outcome == 7
    base = BaseOutcome.STRONG_CONFIRMATION
    # Each of the three coordinates rule 1 asks to be quiet blocks it alone; so does each of rule
    # 3's, §6.9.4 among them.
    for quiet in range(3):
        d, p, cat, t = (o if i == quiet else v for i, v in enumerate((n, n, n, c)))
        assert at.attribute(base, BatteryVerdicts(d, p, cat, t)).rule == 5
    for quiet in (1, 2, 3):
        d, p, cat, t = (o if i == quiet else v for i, v in enumerate((c, n, n, n)))
        assert at.attribute(base, BatteryVerdicts(d, p, cat, t)).rule == 5
    # Rule 2's signature does not name §6.9.1 or §6.9.4 ("—"), so neither blocks it.
    for d, t in ((o, n), (n, o), (o, o)):
        kept = at.attribute(base, BatteryVerdicts(d, c, c, t))
        assert (kept.rule, kept.outcome) == (2, 9)
    # Rule 4 leaves it out and names it, as a test demoted on power (§7.7 rule 4), and with every
    # test left out the battery attributed nothing (§7.5, its caveat).
    survivor = at.attribute(base, BatteryVerdicts(o, o, n, n))
    assert (survivor.rule, survivor.outcome, survivor.no_reading) == (4, 1, ("§6.9.1", "§6.9.2"))
    nothing = at.attribute(base, BatteryVerdicts(o, o, x, x))
    assert (nothing.rule, nothing.outcome) == (None, None)
    assert nothing.section_7_5 == at.SECTION_7_5_BATTERY_NOT_ENGAGED
    assert (nothing.no_reading, nothing.demoted) == (("§6.9.1", "§6.9.2"), ("§6.9.3", "§6.9.4"))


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


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_residual_interval_ending_at_zero_shows_no_residual_on_either_side(sign: float) -> None:
    """§7.7's reading of the residual (amendment 2026-12-06, fifth entry): *opposite sign* needs the
    interval wholly on the other side of zero from Δ̄, and an endpoint at zero is not clear of it,
    as §6.9.2's "excludes zero" reads. Oracle, by arithmetic: three units at x = 0, 1, 2 with
    Δ = ±x lie exactly on a line through zero at the least-exposed unit, so β̂ = ±1, every residual
    eᵢ is 0, HC3's variance is 0, Δ̄ = ±1 and r = Δ̄ − β̂·(x̄ − x_min) = 0: the residual's interval is
    (0.0, 0.0), on neither side. An exact fit is the degenerate input that reaches the boundary
    (every residual exactly 0); §6.9.2's test accepts it, and the suite's exact-line fits already
    drive it. Through the production path: §6.9.2's test labels the residual
    (:func:`pd_.residual_fraction`), the record carries it (:func:`pd_.residual_entry`), and an
    Outcome-9 attribution re-reads it (:func:`at.attributable_fraction`). Δ̄ > 0 reaches the
    first clause of *opposite sign* at its boundary, Δ̄ < 0 the second (end mutation campaign,
    ``attribution.py:427``)."""
    units = (0, 1, 2)
    effects = {u: pd_.EggEffect(u, sign * u, 40, 80) for u in units}
    result = pd_.run_population_density_test(
        effects, {100.0: {u: float(u) for u in units}}, min_eggs=3
    )
    assert result.verdict == "consistent" and result.residual is not None
    residual = result.residual
    assert (residual.delta_bar, residual.beta) == (sign, sign)
    assert (residual.residual, residual.residual_interval) == (0.0, (0.0, 0.0))
    assert residual.reading is at.Residual.NO_RESIDUAL_SHOWN
    nine = at.attribute(
        BaseOutcome.STRONG_CONFIRMATION,
        BatteryVerdicts(C.NOT_SUPPORTED, C.CONSISTENT, C.CONSISTENT, C.NOT_SUPPORTED),
    )
    assert nine.outcome == 9
    entry = at.attributable_fraction(nine, pd_.residual_entry(result))
    assert (entry["reading"], entry["section_7_5"], entry["report"]) == (
        "no_residual_shown",
        None,
        at.REPORT_NO_RESIDUAL_SHOWN,
    )
