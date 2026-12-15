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
4. **Survives the battery**: every engaged test not supported, an underpowered or demoted test
   left out and named. The base outcome stands. With every test left out the result goes to
   §7.5, with the caveat that the battery could not have attributed it.
5. **Otherwise, §7.5**, with every verdict described and no single attribution.

**How a test that did not run in full is read.** §10 has two bullets for a primary test that
gives no verdict, and they are read apart (the owner's decision of 2026-12-08 on review round 2's
K1, option (a): §10 as written).

- *An underpowered coordinate.* A signature of rules 1 to 3 that it defines cannot be asserted:
  rules 1 and 3 do not match where any of the four is underpowered, and rule 2 does not where
  §6.9.2 or §6.9.3 is (§7.7, "Underpowered coordinates"). Rule 4 leaves it out and names it
  (amendment 2026-11-20, second entry).
- *A test demoted on power* (§10's battery-power bullet: it failed its §9.4 target, K's
  demotion; :attr:`Coordinate.DEMOTED`) is excluded from the rules, and a signature that requires
  it "is modified". Where a signature asks the test to be not supported, the coordinate is
  dropped. Where it asks the test to be consistent, the signature cannot be asserted: with §6.9.2
  or §6.9.3 demoted the other alone is not Outcome 9, which is §10's own example.
- *A test with no reading* (§10's auxiliary-data bullet: a locked dataset it reads could not be
  obtained or failed integrity, :mod:`gcpsig.alternatives.auxiliary`; :attr:`Coordinate.NO_READING`)
  is demoted too, and "no outcome requiring it can be asserted". It has no reading at all, so its
  null cannot be claimed: every signature that names it blocks, the not-supported coordinates of
  rules 1 and 3 included, and the result falls to rule 5 (§7.5). A coordinate a signature marks
  "—" does not constrain it, so rule 2 is not blocked by §6.9.1 or §6.9.4. Rule 4 leaves it out
  and names it, as it does a test demoted on power: rule 4's text leaves out "a test that is
  underpowered or demoted", and §7.7's scope paragraph reads §6.9.9 left out by a failed egg-host
  file the same way.
- *The gate.* Outcomes 1, 4, 6 and 12 are reached only past a surviving gate, so rule 3's
  precondition holds for them.

**A base Outcome 8** engages §6.9.9 alone, read on its two tiers: §7.7's scope paragraph governs
since amendment 2026-11-20, second entry. §6.9.1–§6.9.4 stratify the aggregate statistic, which is
null for it, and are reported for it descriptively.

**The residual and the attributable fraction** (§7.7, amendment 2026-12-06, fifth entry). They are
estimable only for an Outcome-9 attribution (rule 2), whose signature includes §6.9.2's slope;
every other attribution reports them not estimable (:func:`attributable_fraction`). The residual is
§6.9.2's fitted line at the least-exposed unit, computed beside the slope
(:func:`gcpsig.alternatives.population_density.residual_fraction`); :func:`residual_reading` reads
its interval against the units' mean effect Δ̄, the one derivation the estimator and the record's
reader share. A **substantial** residual, its interval wholly on Δ̄'s side of zero, sends the
attribution to §7.5 as "mechanism present but partial, residual signal remains". Any other is "no
residual shown", never "mechanism sufficient"; one wholly on the other side is reported with its
sign and routes nowhere. The fraction decides nothing.

Nothing here runs a test. It reads verdicts.

References
----------
- ``docs/pre_registration.md`` §7.7 (the rules, the signature table, underpowered coordinates,
  estimability, the residual and the fraction), §6.9.9 (the two-tier rule for a base Outcome 8),
  §7.4 (Outcomes 7, 9 and 10), §7.5, §10 (a test demoted on power; a failed auxiliary dataset).
- ``docs/amendments.md`` 2026-11-20, second entry (rule 4, and a base Outcome 8); 2026-12-06, fifth
  entry (the residual and the fraction).
- The owner's decision of 2026-12-08 on review round 2's K1 (option (a)): a failed auxiliary
  dataset blocks every signature that names the test it demotes; a power demotion is "modified".
- :mod:`gcpsig.supervised.outcome` (the base outcome this overlay is applied to).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from typing import Any, Final

from gcpsig.supervised.outcome import BATTERY_OVERLAY_OUTCOMES, BaseOutcome


class Coordinate(str, Enum):
    """One primary test's verdict, as the rules read it."""

    CONSISTENT = "consistent"
    NOT_SUPPORTED = "not_supported"
    UNDERPOWERED = "underpowered"
    #: §10's battery-power bullet: the test failed its §9.4 target (K's demotion). Not engaged; a
    #: signature that asks it to be not supported is modified, the coordinate dropped.
    DEMOTED = "demoted"
    #: §10's auxiliary-data bullet: a locked dataset the test reads could not be obtained or failed
    #: integrity, so the test is demoted and has no reading at all. No signature naming it can be
    #: asserted; rule 4 leaves it out and names it.
    NO_READING = "no_reading"


class MaskFamily(str, Enum):
    """§6.9.9's verdict, read for a base Outcome 8."""

    MAGNITUDE_AND_SIGN = "magnitude_and_sign"
    MAGNITUDE_ONLY = "magnitude_only"
    NOT_SUPPORTED = "not_supported"
    #: Unbuilt, or demoted on a power shortfall (§6.9.9's calibration; §10).
    DEMOTED = "demoted"


class Residual(str, Enum):
    """§7.7's reading of the residual at the least-exposed unit (amendment 2026-12-06, fifth entry)."""

    #: Its interval lies wholly on Δ̄'s side of zero: the attribution goes to §7.5.
    SUBSTANTIAL = "substantial"
    #: Any other residual; never read as "mechanism sufficient".
    NO_RESIDUAL_SHOWN = "no_residual_shown"
    #: Its interval lies wholly on the other side of zero: reported with its sign, routes nowhere.
    OPPOSITE_SIGN = "opposite_sign"
    #: No Outcome-9 attribution, or no §6.9.2 fit to read it on.
    NOT_ESTIMABLE = "not_estimable"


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

    One of three: a named outcome (``outcome``, with the ``mechanism`` a rule attributed it to
    where one did); a mechanism §7.4 gives no number (``mechanism`` alone); or a §7.5 report
    (``section_7_5``).
    """

    base: BaseOutcome
    #: The rule that applied, 1 to 5; ``None`` where §6.9.9's own routing decided, or where rule 4
    #: left out every test.
    rule: int | None
    #: The named outcome reported: 10, 9 or 7 by rules 1 to 3, or the base outcome it retains.
    outcome: int | None
    #: The mechanism the signal is attributed to: by rules 1 to 3, or by §6.9.9's first tier.
    mechanism: str | None
    #: Set where the result is reported under §7.5: what the report must state.
    section_7_5: str | None
    #: The engaged tests that returned underpowered, named as §7.7 asks.
    underpowered: tuple[str, ...]
    #: The engaged tests demoted on power (§10's battery-power bullet), and so left out of the
    #: rules: §6.9.9 for a base Outcome 8 whichever way it was left out.
    demoted: tuple[str, ...]
    #: The engaged tests a failed auxiliary dataset left with no reading (§10's auxiliary-data
    #: bullet): demoted too, and blocking every signature that names them.
    no_reading: tuple[str, ...]
    #: The tests reported descriptively: §6.9.1 to §6.9.4 for a base Outcome 8.
    descriptive: tuple[str, ...]
    #: The clause this reading rests on.
    basis: str
    #: What the report must state beside a named mechanism: for §6.9.9's mask-phase route, that it
    #: is low-prior (amendment 2026-12-03). ``None`` where nothing is owed.
    caveat: str | None = None


#: The four tests §7.7's table reads for a base Outcome 1, 4, 6 or 12, by section.
SECTIONS: Final[dict[str, str]] = {
    "device_family": "§6.9.1",
    "population_density": "§6.9.2",
    "event_category": "§6.9.3",
    "timing_archive": "§6.9.4",
}
#: The one test engaged for a base Outcome 8.
MASK_SECTION: Final[str] = "§6.9.9"
OUTCOME_ARCHIVE_HANDLING: Final[int] = 10
OUTCOME_SOCIOLOGICAL_EM: Final[int] = 9
OUTCOME_INSTRUMENTAL: Final[int] = 7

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
SECTION_7_5_BATTERY_NOT_ENGAGED: Final[str] = (
    "Every one of §6.9.1 to §6.9.4 is underpowered, demoted or without a reading, so rule 4 "
    "leaves out every test. Per §7.7 rule 4 the result is reported under §7.5, with the caveat "
    "that the battery could not have attributed it."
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
#: Reported beside that attribution (amendment 2026-12-03): the route is low-prior.
CAVEAT_MASK_ROUTE_LOW_PRIOR: Final[str] = (
    "The deterministic-mask route is low-prior: it needs a modulation bit-synchronous across eggs "
    "whose bit clocks run independently, and only a bit-rate modulation survives a period-2 mask "
    "(amendment 2026-12-03; docs/phase6_diagnostics.md 2026-09-27). The attribution rests on a "
    "route not known to exist."
)


def _named(verdicts: BatteryVerdicts, value: Coordinate) -> tuple[str, ...]:
    return tuple(section for name, section in SECTIONS.items() if getattr(verdicts, name) is value)


#: §7.7's per-test level before any correction.
ALPHA: Final[float] = 0.05
#: §7.7's Bonferroni divisor: the primary tests engaged for a base Outcome 1, 4, 6 or 12,
#: §6.9.1–§6.9.4 (amendment 2026-11-20, second entry). A test rule 4 leaves out does not change it.
FALLBACK_DIVISOR: Final[int] = 4


def per_test_alpha(base: BaseOutcome, *, fallback_adopted: bool, alpha: float = ALPHA) -> float:
    """Return the level each primary test engaged for ``base`` reads at (§7.7).

    ``alpha`` with no fallback. Under the Bonferroni fallback §9.4 adopts, α/4 = 0.0125 for a base
    Outcome 1, 4, 6 or 12, whose four primary tests §6.9.1–§6.9.4 are engaged; a base Outcome 8
    engages §6.9.9 alone, and one test needs no correction, so it reads ``alpha``.

    References
    ----------
    - ``docs/pre_registration.md`` §7.7 ("Calibration and fallback"), §9.4.
    - ``docs/amendments.md`` 2026-11-20 (second entry).

    Raises
    ------
    ValueError
        If ``base`` is not one of the outcomes the battery modifies, or ``alpha`` is not in (0, 1).
    """
    if base not in BATTERY_OVERLAY_OUTCOMES:
        raise ValueError(f"the battery does not modify {base!r}")
    if not 0.0 < alpha < 1.0:
        raise ValueError(f"alpha must lie in (0, 1); got {alpha}")
    if not fallback_adopted or base is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE:
        return float(alpha)
    return float(alpha) / FALLBACK_DIVISOR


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
    is_eight = base is BaseOutcome.STRUCTURED_CORRELATION_INVISIBLE_TO_AGGREGATE
    underpowered: tuple[str, ...]
    demoted: tuple[str, ...]
    no_reading: tuple[str, ...]
    descriptive: tuple[str, ...]
    if is_eight:
        underpowered = no_reading = ()
        demoted = (MASK_SECTION,) if verdicts.mask_family is MaskFamily.DEMOTED else ()
        descriptive = tuple(SECTIONS.values())
    else:
        underpowered = _named(verdicts, Coordinate.UNDERPOWERED)
        demoted = _named(verdicts, Coordinate.DEMOTED)
        no_reading = _named(verdicts, Coordinate.NO_READING)
        descriptive = ()

    def result(
        rule: int | None,
        basis: str,
        *,
        outcome: int | None = None,
        mechanism: str | None = None,
        section_7_5: str | None = None,
        caveat: str | None = None,
    ) -> Attribution:
        return Attribution(
            base=base,
            rule=rule,
            outcome=outcome,
            mechanism=mechanism,
            section_7_5=section_7_5,
            underpowered=underpowered,
            demoted=demoted,
            no_reading=no_reading,
            descriptive=descriptive,
            basis=basis,
            caveat=caveat,
        )

    def quiet(value: Coordinate) -> bool:
        """Whether a coordinate rules 1 and 3 ask to be not supported lets the signature stand.

        Not supported, or demoted on power, which §10 has drop out of the signature. Not one with
        no reading: a failed auxiliary dataset leaves no null to claim, so no outcome requiring the
        test can be asserted (§10). Not an underpowered one either (§7.7).
        """
        return value in (Coordinate.NOT_SUPPORTED, Coordinate.DEMOTED)

    def left_out(value: Coordinate) -> bool:
        """Whether rule 4 leaves a coordinate out: underpowered, demoted, or with no reading."""
        return value in (Coordinate.UNDERPOWERED, Coordinate.DEMOTED, Coordinate.NO_READING)

    if is_eight:
        mask = verdicts.mask_family
        if mask is MaskFamily.NOT_SUPPORTED:
            return result(4, "§7.7 rule 4 and §6.9.9, not supported", outcome=int(base))
        if mask is MaskFamily.MAGNITUDE_ONLY:
            return result(
                None, "§6.9.9, magnitude only", section_7_5=SECTION_7_5_MASK_MAGNITUDE_ONLY
            )
        if mask is MaskFamily.MAGNITUDE_AND_SIGN:
            return result(
                None,
                "§6.9.9, magnitude and sign",
                mechanism=MECHANISM_MASK_ROUTE,
                caveat=CAVEAT_MASK_ROUTE_LOW_PRIOR,
            )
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
    four = (d, p, c, t)
    if all(v is Coordinate.NOT_SUPPORTED or left_out(v) for v in four):
        if all(left_out(v) for v in four):
            return result(
                None,
                "§7.7 rule 4, every test left out",
                section_7_5=SECTION_7_5_BATTERY_NOT_ENGAGED,
            )
        return result(4, "§7.7 rule 4", outcome=int(base))
    return result(5, "§7.7 rule 5", section_7_5=SECTION_7_5_NO_SIGNATURE)


#: Why the fraction is not estimable for an attribution other than Outcome 9.
FRACTION_NOT_ESTIMABLE: Final[str] = (
    "Not estimable: the residual and the attributable fraction are estimable only where the "
    "matched signature includes §6.9.2's slope, an Outcome-9 attribution (§7.7 rule 2). §6.9.1, "
    "§6.9.3, §6.9.4 and §6.9.9 compare strata or classes and carry no gradient, and rules 4 and 5 "
    "and §6.9.9's routing match no gradient signature (§7.7, amendment 2026-12-06, fifth entry)."
)
#: What the report states where the residual is substantial: the attribution goes to §7.5.
SECTION_7_5_RESIDUAL: Final[str] = (
    "The residual at the least-exposed unit is substantial: its 95% interval lies wholly on the "
    "mean effect's side of zero, so the effect persists, in the mean effect's direction, where the "
    "mechanism's exposure is least. Per §7.7 the attribution is reported under §7.5 as "
    '"mechanism present but partial, residual signal remains".'
)
#: What the report states for a residual that is not substantial (§7.7).
REPORT_NO_RESIDUAL_SHOWN: Final[str] = (
    "No residual shown: the residual's 95% interval does not lie wholly on the mean effect's side "
    'of zero. This is not "mechanism sufficient": an interval that contains zero is not evidence '
    "of sufficiency (§7.7)."
)
#: What the report states for a residual wholly on the other side of zero (§7.7).
REPORT_OPPOSITE_SIGN: Final[str] = (
    "The residual's 95% interval lies wholly on the other side of zero from the mean effect: the "
    "fitted line predicts a reversed effect at the least-exposed unit. It is reported with its "
    'sign, as neither "sufficient" nor "partial", and routes nowhere (§7.7).'
)
_RESIDUAL_REPORTS: Final[dict[Residual, str]] = {
    Residual.SUBSTANTIAL: SECTION_7_5_RESIDUAL,
    Residual.NO_RESIDUAL_SHOWN: REPORT_NO_RESIDUAL_SHOWN,
    Residual.OPPOSITE_SIGN: REPORT_OPPOSITE_SIGN,
}


def residual_reading(interval: tuple[float, float], delta_bar: float) -> Residual:
    """Return §7.7's reading of the residual's 95% ``interval`` against the mean effect ``delta_bar``.

    **Substantial** where the interval lies wholly on Δ̄'s side of zero, **opposite sign** where it
    lies wholly on the other side, and **no residual shown** otherwise. An endpoint at zero is not
    clear of it, as §6.9.2's "excludes zero" reads. Where Δ̄ is zero it has no side, so neither of
    the first two can hold and the residual reads no residual shown (the fraction is then undefined,
    :func:`gcpsig.alternatives.population_density.residual_fraction`).

    The one derivation of the reading: the estimator labels its residual with it, and a reader of
    the record re-derives it from the numbers the record states (:func:`attributable_fraction`).

    Raises
    ------
    ValueError
        If an endpoint or Δ̄ is not finite, or the endpoints are reversed: every comparison with a
        NaN is false, so such an interval would read ``no_residual_shown``, a result.

    References
    ----------
    - ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction".
    - ``docs/amendments.md`` 2026-12-06, fifth entry.
    """
    low, high = interval
    if not (math.isfinite(low) and math.isfinite(high) and low <= high):
        raise ValueError(f"not an interval: ({low}, {high})")
    if not math.isfinite(delta_bar):
        raise ValueError(f"the mean effect must be finite; got {delta_bar}")
    if (delta_bar > 0.0 and low > 0.0) or (delta_bar < 0.0 and high < 0.0):
        return Residual.SUBSTANTIAL
    if (delta_bar > 0.0 and high < 0.0) or (delta_bar < 0.0 and low > 0.0):
        return Residual.OPPOSITE_SIGN
    return Residual.NO_RESIDUAL_SHOWN


def fraction_estimable(attribution: Attribution) -> bool:
    """Whether §7.7's residual and fraction are estimable for ``attribution``: Outcome 9, rule 2."""
    return attribution.rule == 2 and attribution.outcome == OUTCOME_SOCIOLOGICAL_EM


def attributable_fraction(
    attribution: Attribution, residual: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Return §7.7's residual and attributable fraction as the report states them for ``attribution``.

    ``residual`` is §6.9.2's entry as the battery record writes it
    (:func:`gcpsig.alternatives.population_density.residual_entry`), or ``None`` where the record
    gives none. For an attribution other than Outcome 9 the result is ``not_estimable`` with
    :data:`FRACTION_NOT_ESTIMABLE`, whatever ``residual`` holds. For Outcome 9 it is the entry's
    reading, re-derived from its interval and Δ̄ (:func:`residual_reading`), with the wording the
    report states and, for a substantial residual, the §7.5 routing (:data:`SECTION_7_5_RESIDUAL`).

    Raises
    ------
    ValueError
        For an Outcome-9 attribution, if ``residual`` is not an estimable entry (rule 2 reads
        §6.9.2 consistent, so its fit has an interval and a residual), or if the reading it states
        is not the one its own interval and Δ̄ give.

    References
    ----------
    - ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction"; §7.5.
    - ``docs/amendments.md`` 2026-12-06, fifth entry.
    """
    if not fraction_estimable(attribution):
        return {
            "estimable": False,
            "reading": Residual.NOT_ESTIMABLE.value,
            "why": FRACTION_NOT_ESTIMABLE,
            "section_7_5": None,
            "report": None,
            "residual": None,
        }
    if residual is None or residual.get("reading") == Residual.NOT_ESTIMABLE.value:
        raise ValueError(
            "an Outcome-9 attribution reads §6.9.2 consistent, so its fit has a residual; the "
            f"record gives none: {residual!r}"
        )
    stated = Residual(residual["reading"])
    low, high = residual["residual_interval"]
    derived = residual_reading((float(low), float(high)), float(residual["delta_bar"]))
    if stated is not derived:
        raise ValueError(
            f"the residual reads {stated.value}, and its interval and Δ̄ give {derived.value}"
        )
    return {
        "estimable": True,
        "reading": stated.value,
        "why": None,
        "section_7_5": SECTION_7_5_RESIDUAL if stated is Residual.SUBSTANTIAL else None,
        "report": _RESIDUAL_REPORTS[stated],
        "residual": dict(residual),
    }
