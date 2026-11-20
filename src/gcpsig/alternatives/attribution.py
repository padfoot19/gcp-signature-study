"""§7.7's attribution rules: what the battery's verdicts make of a base outcome.

A base outcome that holds a Phase-3 or Phase-5 rejection (Outcomes 1, 4, 6, 8 and 12) passes
through the §6.9 battery. The battery's primary verdicts are coordinates on a few candidate
mechanisms, and five precedence-ordered rules map their joint pattern to one reading:

1. **Archive handling, Outcome 10**: §6.9.4 consistent, and §6.9.1, §6.9.2 and §6.9.3 not
   supported.
2. **Sociological-electromagnetic, Outcome 9**: §6.9.2 and §6.9.3 both consistent; the other two
   do not constrain it.
3. **Instrumental, Outcome 7**: the §6.8.6 gate survived, §6.9.1 consistent, and §6.9.2, §6.9.3
   and §6.9.4 not supported.
4. **Survives the battery**: every engaged test not supported. The base outcome stands.
5. **Otherwise, §7.5**, with every verdict described and no single attribution.

**Three readings this module makes, each from the text.**

- *An underpowered coordinate.* A signature it defines cannot be asserted, so rules 1, 3 and 4
  do not match where any of the four is underpowered, and rule 2 does not where §6.9.2 or §6.9.3
  is. The result then falls to rule 5 with the coordinate named (§7.7, "Underpowered
  coordinates").
- *A demoted test* (§10) is excluded from the rules, and a signature that requires it is
  modified. Where a signature asks the test to be not supported, the coordinate is dropped.
  Where it asks the test to be consistent, the signature cannot be asserted: with §6.9.2 or
  §6.9.3 demoted the other alone is not Outcome 9, which is §10's own example.
- *The gate.* Outcomes 1, 4, 6 and 12 are reached only past a surviving gate, so rule 3's
  precondition holds for them. A base Outcome 8 has a Test A in the null zone and no gate
  verdict, so rule 3 does not apply to it.

**One place the text disagrees with itself, returned as undetermined.** For a base Outcome 8,
§7.7's scope paragraph says the §6.9.1–§6.9.4 rules do not apply and §6.9.9 alone decides. Its
base-outcome note, rule 4, the fallback's divisor of five and Outcomes 9 and 10 as §7.4 writes
them say the four tests are engaged for it too. The two readings agree where none of the four is
consistent or underpowered, and that case is routed by §6.9.9. Any other is refused with both
clauses named (:data:`UNDETERMINED_OUTCOME_8_BATTERY`): a finding for the owner.

Nothing here runs a test. It reads verdicts.

References
----------
- ``docs/pre_registration.md`` §7.7 (the rules, the signature table, underpowered coordinates),
  §6.9.9 (the two-tier rule for a base Outcome 8), §7.4 (Outcomes 7, 9 and 10), §10 (a demoted
  test).
- :mod:`gcpsig.supervised.outcome` (the base outcome this overlay is applied to).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final

from gcpsig.supervised.outcome import BATTERY_OVERLAY_OUTCOMES, BaseOutcome


class Coordinate(str, Enum):
    """One primary test's verdict, as the rules read it."""

    CONSISTENT = "consistent"
    NOT_SUPPORTED = "not_supported"
    UNDERPOWERED = "underpowered"
    #: §10: the test failed its §9.4 target, or its auxiliary data could not be had. Not engaged.
    DEMOTED = "demoted"


class MaskFamily(str, Enum):
    """§6.9.9's verdict, read for a base Outcome 8."""

    MAGNITUDE_AND_SIGN = "magnitude_and_sign"
    MAGNITUDE_ONLY = "magnitude_only"
    NOT_SUPPORTED = "not_supported"
    #: Unbuilt, or demoted on a power shortfall (§6.9.9's calibration; §10).
    DEMOTED = "demoted"


@dataclass(frozen=True)
class BatteryVerdicts:
    """The primary battery's verdicts on one base outcome."""

    device_family: Coordinate
    population_density: Coordinate
    event_category: Coordinate
    timing_archive: Coordinate
    #: §6.9.9's, which only a base Outcome 8 reads.
    mask_family: MaskFamily = MaskFamily.DEMOTED

    def __post_init__(self) -> None:
        """Refuse a verdict that is not one of the enumerations', or one §6.9.4 cannot return."""
        for name in ("device_family", "population_density", "event_category", "timing_archive"):
            if not isinstance(getattr(self, name), Coordinate):
                raise TypeError(f"{name} must be a Coordinate; got {getattr(self, name)!r}")
        if not isinstance(self.mask_family, MaskFamily):
            raise TypeError(f"mask_family must be a MaskFamily; got {self.mask_family!r}")
        if self.timing_archive is Coordinate.UNDERPOWERED:
            raise ValueError(
                "§6.9.4 has no underpowered verdict: its joint MMD rejects or does not"
            )


@dataclass(frozen=True)
class Attribution:
    """What the battery makes of a base outcome.

    One of four: a named outcome (``outcome``, with the ``mechanism`` a rule attributed it to
    where one did); a mechanism §7.4 gives no number (``mechanism`` alone); a §7.5 report
    (``section_7_5``); or a refusal (``undetermined``).
    """

    base: BaseOutcome
    #: The rule that applied, 1 to 5; ``None`` where §6.9.9's own routing decided, or on a refusal.
    rule: int | None
    #: The named outcome reported: 10, 9 or 7 by rules 1 to 3, or the base outcome it retains.
    outcome: int | None
    #: The mechanism the signal is attributed to: by rules 1 to 3, or by §6.9.9's first tier.
    mechanism: str | None
    #: Set where the result is reported under §7.5: what the report must state.
    section_7_5: str | None
    #: Set where the protocol's clauses disagree about this pattern: which. A finding for the
    #: owner, not a routing.
    undetermined: str | None
    #: The tests that returned underpowered, named as §7.7 asks.
    underpowered: tuple[str, ...]
    #: The tests that were demoted and so were not engaged.
    demoted: tuple[str, ...]
    #: The clause this reading rests on.
    basis: str


#: The four tests §7.7's table reads for every base outcome, by section.
SECTIONS: Final[dict[str, str]] = {
    "device_family": "§6.9.1",
    "population_density": "§6.9.2",
    "event_category": "§6.9.3",
    "timing_archive": "§6.9.4",
}
OUTCOME_ARCHIVE_HANDLING: Final[int] = 10
OUTCOME_SOCIOLOGICAL_EM: Final[int] = 9
OUTCOME_INSTRUMENTAL: Final[int] = 7

UNDETERMINED_OUTCOME_8_BATTERY: Final[str] = (
    "The base outcome is Outcome 8 and one of §6.9.1 to §6.9.4 is consistent or underpowered. "
    "§7.7's scope paragraph applies the signature table and the rules to the aggregate-visible "
    "base outcomes and not to a base Outcome 8, which §6.9.9 alone attributes. §7.7's "
    "base-outcome note applies the battery's modifiers to a base Outcome 8 as to Outcome 1, rule "
    "4 names §6.9.1 to §6.9.4 among its engaged tests, the fallback divides by five for it, and "
    "§7.4 writes Outcomes 9 and 10 for a Phase-5 rejection too. The two readings differ here."
)
SECTION_7_5_NO_SIGNATURE: Final[str] = (
    "The battery's verdicts match none of §7.7's rules 1 to 4. Per rule 5 the result is reported "
    "under §7.5 with every battery verdict described and no single attribution."
)
SECTION_7_5_MASK_MAGNITUDE_ONLY: Final[str] = (
    "§6.9.9 finds the deterministic-family pairs' magnitude larger without phase-consistent "
    "signs. Per its two-tier rule the base Outcome 8 is reported under §7.5, with the caveat "
    "that a device-family instrumental effect is present and the mask-phase mechanism is "
    "unconfirmed."
)
SECTION_7_5_MASK_NOT_ENGAGED: Final[str] = (
    "§6.9.9 is not engaged: unbuilt, or demoted. Per §7.7's scope paragraph a base Outcome 8 is "
    "reported under §7.5, with the caveat that the battery could not have attributed it."
)
#: The mechanisms a rule, or §6.9.9's first tier, attributes a signal to.
MECHANISM_ARCHIVE_HANDLING: Final[str] = "archive handling"
MECHANISM_SOCIOLOGICAL_EM: Final[str] = "sociological-electromagnetic coupling"
MECHANISM_INSTRUMENTAL: Final[str] = "instrumental/hardware"
#: §6.9.9's first tier attributes the Outcome-8 signal to this route. §7.4 gives it no number.
MECHANISM_MASK_ROUTE: Final[str] = "deterministic-mask route"


def _named(verdicts: BatteryVerdicts, value: Coordinate) -> tuple[str, ...]:
    return tuple(section for name, section in SECTIONS.items() if getattr(verdicts, name) is value)


def attribute(base: BaseOutcome, verdicts: BatteryVerdicts) -> Attribution:
    """Return what §7.7's rules make of ``base`` under the battery's ``verdicts``.

    Raises
    ------
    ValueError
        If ``base`` is not one of the outcomes the battery modifies.
    """
    if base not in BATTERY_OVERLAY_OUTCOMES:
        raise ValueError(f"the battery does not modify {base!r}")
    d, p, c, t = (
        verdicts.device_family,
        verdicts.population_density,
        verdicts.event_category,
        verdicts.timing_archive,
    )
    underpowered = _named(verdicts, Coordinate.UNDERPOWERED)
    demoted = _named(verdicts, Coordinate.DEMOTED)

    def result(
        rule: int | None,
        basis: str,
        *,
        outcome: int | None = None,
        mechanism: str | None = None,
        section_7_5: str | None = None,
        undetermined: str | None = None,
    ) -> Attribution:
        return Attribution(
            base=base,
            rule=rule,
            outcome=outcome,
            mechanism=mechanism,
            section_7_5=section_7_5,
            undetermined=undetermined,
            underpowered=underpowered,
            demoted=demoted,
            basis=basis,
        )

    def quiet(value: Coordinate) -> bool:
        """Whether a coordinate a signature asks to be not supported lets the signature stand."""
        return value in (Coordinate.NOT_SUPPORTED, Coordinate.DEMOTED)

    is_eight = base is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
    if is_eight:
        if not all(quiet(v) for v in (d, p, c, t)):
            return result(None, "§7.7, two clauses", undetermined=UNDETERMINED_OUTCOME_8_BATTERY)
        mask = verdicts.mask_family
        if mask is MaskFamily.NOT_SUPPORTED:
            return result(4, "§7.7 rule 4 and §6.9.9, not supported", outcome=int(base))
        if mask is MaskFamily.MAGNITUDE_ONLY:
            return result(
                None, "§6.9.9, magnitude only", section_7_5=SECTION_7_5_MASK_MAGNITUDE_ONLY
            )
        if mask is MaskFamily.MAGNITUDE_AND_SIGN:
            return result(None, "§6.9.9, magnitude and sign", mechanism=MECHANISM_MASK_ROUTE)
        return result(
            None, "§7.7 scope, §6.9.9 not engaged", section_7_5=SECTION_7_5_MASK_NOT_ENGAGED
        )

    if t is Coordinate.CONSISTENT and quiet(d) and quiet(p) and quiet(c):
        return result(
            1, "§7.7 rule 1", outcome=OUTCOME_ARCHIVE_HANDLING, mechanism=MECHANISM_ARCHIVE_HANDLING
        )
    if p is Coordinate.CONSISTENT and c is Coordinate.CONSISTENT:
        return result(
            2, "§7.7 rule 2", outcome=OUTCOME_SOCIOLOGICAL_EM, mechanism=MECHANISM_SOCIOLOGICAL_EM
        )
    if d is Coordinate.CONSISTENT and quiet(p) and quiet(c) and quiet(t):
        return result(
            3, "§7.7 rule 3", outcome=OUTCOME_INSTRUMENTAL, mechanism=MECHANISM_INSTRUMENTAL
        )
    if all(quiet(v) for v in (d, p, c, t)):
        return result(4, "§7.7 rule 4", outcome=int(base))
    return result(5, "§7.7 rule 5", section_7_5=SECTION_7_5_NO_SIGNATURE)
