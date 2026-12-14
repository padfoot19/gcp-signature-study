"""Tests for ``gcpsig.acquisition.reproduction`` — §11's two checks.

Oracle: ``docs/pre_registration.md`` §11 as amended 2026-11-10 (seventh entry), quoted in the tests
that turn on a clause. The compositions are checked against their definitions written out here with
``scipy``, not against the module's own helpers, and each event's pipeline Z against Recipe #1
computed by hand from the trial values the test wrote.

**What the parser's tests are not.** The HTML here is written in the shape GCP's results table was
described to have (its column headers and two example rows, 2026-11-10), with the two forms the
page itself showed when the reader first ran on it on 2026-11-13: a tilde on the event number and a
value with no digit before the point. The page is GCP's and is not committed, so no test reads it
(``docs/testing_instructions.md`` §2.8); that run is recorded in ``docs/phase1_diagnostics.md``
2026-11-13. The values are invented; none is GCP's.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from collections.abc import Iterable
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from typing import ClassVar

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from scipy import optimize, stats

from gcpsig.acquisition import phase1_run, reproduction
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.days_not_held import DaysNotHeld, parse_days_not_held
from gcpsig.acquisition.registry import EventRecord, EventRegistry, IncludeStatus, ParseError
from gcpsig.acquisition.reproduction import (
    NO_DIFFERENCES,
    PIPELINE_BAND,
    PIPELINE_FLOOR_PERCENT,
    PUBLISHED_EVENT_COUNT,
    PUBLISHED_RECORD_BAND,
    PUBLISHED_TOTAL_Z,
    SAME_EVENT_MIN_WORD,
    SAME_EVENT_PREFIX,
    SAME_EVENT_SLACK_DAYS,
    Composition,
    LeaveOutReason,
    Phase1Reproduction,
    PublishedCorrespondence,
    PublishedResults,
    PublishedRow,
    Recipe2Event,
    Recipe2Formula,
    SameEventFailureKind,
    archive_days_held,
    check_pipeline_against_published,
    check_published_record,
    chi2_600_composite,
    choose_recipe_2_formula,
    compose,
    event_days,
    load_published_results,
    parse_published_results_html,
    pipeline_floor,
    recipe_not_implemented,
    reproduce_published_result,
    reproduction_report,
    same_event_reading,
    stouffer_composite,
    z_to_equivalent_chi2_600,
)
from gcpsig.acquisition.validate import (
    PHASE1_REPRODUCTION_TOLERANCE,
    PHASE1_TARGET_Z,
    RecipeKind,
    composite_z,
    evaluate_event,
    reproduce_stouffer_z,
)

UTC = timezone.utc
RECIPE_1 = "Stouffer Z Meanshift"
UNSUPPORTED_RECIPE = "Device Variance"
#: How far ``composite_z`` of one χ² on 600 df may sit from the Z its p was read from: the
#: identity holds to 7.5e-14 on the grid (``docs/phase1_diagnostics.md`` 2026-12-07), where it
#: was off by up to 0.08 before; ten times the measured worst.
IDENTITY_TOLERANCE = 1e-12
#: §4.1's record of the days not held, listing none: check 2's second reason then reads the
#: cleaned archive and GCP's four removed days alone.
NO_DAYS_NOT_HELD: DaysNotHeld = parse_days_not_held(b"day,outcome,seen,evidence\n")


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _event(
    event_id: int,
    *,
    recipe: str = RECIPE_1,
    windows: tuple[tuple[datetime, datetime], ...] | None = None,
    include_status: IncludeStatus = "accepted",
    resolution: str = "1-sec",
    description: str | None = None,
) -> EventRecord:
    if windows is None:
        start = _default_day(event_id)
        windows = ((start, start + timedelta(seconds=59)),)
    return EventRecord(
        id=event_id,
        asterisk=False,
        description=f"synthetic-{event_id}" if description is None else description,
        windows=windows,
        resolution=resolution,
        recipe=recipe,
        statistic="Chisquare 600 df weight",
        include_status=include_status,
        include_note=None,
        include_hedged=False,
        is_excluded=include_status == "rejected",
    )


def _default_day(event_id: int) -> datetime:
    """The start of :func:`_event`'s default window: one day a number, from 2001-01-01."""
    return datetime(2001, 1, 1, tzinfo=UTC) + timedelta(days=event_id)


def _published_row(number: int, *, event: EventRecord | None = None) -> PublishedRow:
    """A table row that is ``event`` by title and date, or :func:`_event`'s default event
    ``number`` with none (check 1's same-event rule, amendment 2026-12-08, fifth entry)."""
    if event is None or not event.windows:
        day = _default_day(number).date()
        return PublishedRow(number, f"synthetic-{number}", False, day, day)
    first = min(a for a, _ in event.windows).astimezone(UTC).date()
    last = max(b for _, b in event.windows).astimezone(UTC).date()
    return PublishedRow(number, event.description, False, first, last)


def _rows(numbers: Iterable[int], registry: EventRegistry | None = None) -> dict[int, PublishedRow]:
    events = {} if registry is None else {e.id: e for e in registry.events}
    return {n: _published_row(n, event=events.get(n)) for n in numbers}


def _published(
    z_by_event: dict[int, float], registry: EventRegistry | None = None
) -> PublishedResults:
    """A table whose every row is its own number's event by title and date: ``registry``'s
    where it holds the number, :func:`_event`'s default otherwise."""
    return PublishedResults(
        z_by_event=dict(z_by_event),
        events_without_z=(),
        unreadable_rows=(),
        rows=_rows(z_by_event, registry),
    )


def _stouffer_by_definition(values: np.ndarray) -> float:
    return float(values.sum() / math.sqrt(values.size))


def _chi2_composite_by_definition(values: np.ndarray) -> float:
    """``recipe.html`` steps 6 and 7 written out: each Z's p as a χ² on 600 df, summed."""
    chi2 = stats.chi2.isf(stats.norm.sf(values), 600)
    return float(stats.norm.isf(stats.chi2.sf(chi2.sum(), 600 * values.size)))


def _draws(seed: int, n: int = PUBLISHED_EVENT_COUNT) -> np.ndarray:
    """Per-event Z-scores with unit spread and a mean near the published total's."""
    rng = np.random.default_rng(seed)
    return rng.standard_normal(n) + PUBLISHED_TOTAL_Z / math.sqrt(n)


def _with_stouffer(values: np.ndarray, total: float) -> np.ndarray:
    """Shift ``values`` so that ΣZ/√n is ``total``."""
    return values + (total - _stouffer_by_definition(values)) / math.sqrt(values.size)


def _with_chi2_composite(values: np.ndarray, total: float) -> np.ndarray:
    """Shift ``values`` so that the χ² composite is ``total``."""
    shift = float(
        optimize.brentq(
            lambda s: _chi2_composite_by_definition(values + s) - total, -1.0, 1.0, xtol=1e-13
        )
    )
    return values + shift


def _record_inputs(
    values: np.ndarray,
) -> tuple[PublishedResults, EventRegistry, PublishedCorrespondence]:
    """A table and a registry that agree number for number, so no difference is named."""
    ids = range(1, values.size + 1)
    registry = EventRegistry(events=tuple(_event(i) for i in ids))
    return _published(dict(zip(ids, values.tolist(), strict=True))), registry, NO_DIFFERENCES


def _correspondence(
    published: PublishedResults,
    *,
    renumbered: dict[int, int] | None = None,
    table_only: set[int] | frozenset[int] = frozenset(),
    without_value: set[int] | frozenset[int] = frozenset(),
) -> PublishedCorrespondence:
    """A correspondence built against ``published``'s snapshot."""
    return PublishedCorrespondence(
        snapshot_sha256=published.sha256,
        renumbered=dict(renumbered or {}),
        published_without_registry_row=frozenset(table_only),
        accepted_without_published_value=frozenset(without_value),
    )


# ---------------------------------------------------------------------------
# The cuts
# ---------------------------------------------------------------------------


class TestTheCutsArePinned:
    """§11's three numbers, and that no call can move one."""

    def test_the_three_cuts_are_the_ones_section_11_states(self) -> None:
        """§11: "must number 500 and compose to 7.310 within **0.002**"; "within **0.05**"."""
        assert PUBLISHED_EVENT_COUNT == 500
        assert PUBLISHED_TOTAL_Z == 7.310
        assert PUBLISHED_RECORD_BAND == 0.002
        assert PIPELINE_BAND == 0.05

    def test_the_total_and_the_pipeline_band_are_bound_to_the_validators_constants(self) -> None:
        """Asserted on the source: equal floats cannot show a binding
        (``TestPhase1ToleranceIsPinned`` in ``test_validate.py``)."""
        source = inspect.getsource(reproduction)
        assert "PUBLISHED_TOTAL_Z: Final[float] = PHASE1_TARGET_Z" in source
        assert "PIPELINE_BAND: Final[float] = PHASE1_REPRODUCTION_TOLERANCE" in source
        assert PUBLISHED_TOTAL_Z == PHASE1_TARGET_Z
        assert PIPELINE_BAND == PHASE1_REPRODUCTION_TOLERANCE

    @pytest.mark.parametrize(
        "function",
        [check_published_record, check_pipeline_against_published, reproduce_published_result],
    )
    def test_no_check_takes_a_cut_as_an_argument(self, function: object) -> None:
        """``reproduce_stouffer_z`` takes ``target_z`` and ``tolerance``; these take neither, so
        §11's cuts cannot be moved at a call site."""
        allowed = {"processed_dir", "registry", "published", "record", "correspondence"}
        # §4.1's record of the days not held is a record, read when check 2 runs, not a cut.
        allowed |= {"days_not_held"}
        assert set(inspect.signature(function).parameters) <= allowed  # type: ignore[arg-type]

    def test_the_first_check_has_no_archive_argument(self) -> None:
        """§11: "This check reads GCP's published results and no RNG data"."""
        assert list(inspect.signature(check_published_record).parameters) == [
            "published",
            "registry",
            "correspondence",
        ]


# ---------------------------------------------------------------------------
# Compositions
# ---------------------------------------------------------------------------


class TestTheRoundingExcess:
    """§11, check 1 (amendment 2026-11-13, fourth entry): "The 500 values compose to 7.3119 as
    ΣZ/√n, within the band by 0.0019. Rounding alone would put them within about 0.001 ... this
    is reported beside the check" (round 11's K7 = C4). Oracle: that sentence's figures."""

    def test_rounding_alone_is_section_11s_figure(self) -> None:
        assert reproduction.PUBLISHED_ROUNDING_ALONE == 0.001

    def test_the_2026_11_13_composite_departs_beyond_rounding(self) -> None:
        excess = reproduction.rounding_excess(Composition.STOUFFER, 7.3119)
        assert excess.departure == pytest.approx(0.0019, abs=1e-12)
        assert excess.beyond_rounding is True
        assert excess.as_record() == {
            "composition": "stouffer",
            "composite": 7.3119,
            "total": 7.31,
            "departure": excess.departure,
            "rounding_alone": 0.001,
            "beyond_rounding": True,
        }

    @pytest.mark.parametrize(
        ("composite", "beyond"), [(7.3105, False), (7.3085, True), (7.309, False)]
    )
    def test_the_departure_is_signed_and_read_by_its_size(
        self, composite: float, beyond: bool
    ) -> None:
        excess = reproduction.rounding_excess(Composition.STOUFFER, composite)
        assert excess.departure == pytest.approx(composite - 7.31, abs=1e-12)
        assert excess.beyond_rounding is beyond

    @pytest.mark.parametrize(
        ("composition", "composite"),
        [(None, 7.3119), (Composition.STOUFFER, None), (Composition.CHI2_600, math.nan)],
    )
    def test_nothing_is_computed_without_a_composition_or_a_composite(
        self, composition: Composition | None, composite: float | None
    ) -> None:
        excess = reproduction.rounding_excess(composition, composite)
        assert (excess.composition, excess.composite, excess.departure) == (None, None, None)
        assert excess.beyond_rounding is None


class TestCompositions:
    def test_stouffer_is_the_sum_over_root_n(self) -> None:
        assert stouffer_composite([1.0, 2.0, 3.0]) == pytest.approx(6.0 / math.sqrt(3.0), rel=1e-15)

    @pytest.mark.parametrize("z", [0.0, 0.5, 1.96, 3.209, 5.0, 8.0])
    def test_the_equivalent_chi2_has_the_z_scores_upper_tail_p(self, z: float) -> None:
        """``recipe.html`` step 6: "an equivalent chi^2 on 600df (p-values are identical)"."""
        chi2 = z_to_equivalent_chi2_600(z)
        # abs=0: at z = 8 the p is 6e-16, under approx's default absolute tolerance of 1e-12.
        assert float(stats.chi2.sf(chi2, 600)) == pytest.approx(
            float(stats.norm.sf(z)), rel=1e-9, abs=0.0
        )

    @pytest.mark.parametrize("z", [-0.5, -2.06, -4.0, -9.0])
    def test_a_negative_z_keeps_its_lower_tail_p(self, z: float) -> None:
        """Read through the cdf: at z = -9 the upper-tail p is 1 to sixteen digits and carries
        nothing of the score."""
        chi2 = z_to_equivalent_chi2_600(z)
        # abs=0, or a χ² of 0 would pass at z = -9, where the p is 1e-19.
        assert float(stats.chi2.cdf(chi2, 600)) == pytest.approx(
            float(stats.norm.cdf(z)), rel=1e-9, abs=0.0
        )

    @pytest.mark.parametrize("z", [-4.0, -2.06, -0.3, 0.0, 0.421, 3.209, 5.0])
    def test_one_events_chi2_composite_is_its_own_z(self, z: float) -> None:
        assert chi2_600_composite([z]) == pytest.approx(z, abs=1e-8)

    def test_one_events_chi2_composite_is_its_own_z_at_every_thousandth(self) -> None:
        """The identity :func:`z_to_equivalent_chi2_600` states, "``composite_z`` on the one
        value returns ``z``", at every thousandth from -8.3 to 8.3. Oracle: the identity itself,
        the two functions reading one p each way. Round 11's C2: it failed from -8.29 to -5.63,
        by up to 0.08, where ``composite_z`` read the lower tail out of the last bits of an
        upper-tail p just below 1; the seven scores above never entered that band. Check 2
        reads each event's Z through ``composite_z`` (``recipe_z``, ``corrected_z``,
        ``pipeline_z``), against a Recipe #2 tie of 0.0005 an event."""
        grid = [k / 1000 for k in range(-8300, 8301)]
        errors = [abs(composite_z([z_to_equivalent_chi2_600(z)]) - z) for z in grid]
        worst = max(range(len(grid)), key=errors.__getitem__)
        assert errors[worst] < IDENTITY_TOLERANCE, (grid[worst], errors[worst])

    def test_the_chi2_composite_is_the_recipes_on_several_events(self) -> None:
        values = _draws(seed=5, n=40)
        expected = _chi2_composite_by_definition(values)
        assert chi2_600_composite(values.tolist()) == pytest.approx(expected, abs=1e-10)

    def test_the_two_compositions_are_different_statistics(self) -> None:
        """Without this, a check that picked the wrong one could not be told from one that
        picked the right one. On two opposite scores Stouffer cancels and the χ² route does not."""
        assert stouffer_composite([3.0, -3.0]) == 0.0
        assert chi2_600_composite([3.0, -3.0]) != pytest.approx(0.0, abs=0.05)

    def test_compose_dispatches_on_the_composition(self) -> None:
        values = _draws(seed=6, n=25).tolist()
        assert compose(values, Composition.STOUFFER) == stouffer_composite(values)
        assert compose(values, Composition.CHI2_600) == chi2_600_composite(values)

    def test_no_events_compose_to_nan(self) -> None:
        assert math.isnan(stouffer_composite([]))
        assert math.isnan(chi2_600_composite([]))

    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
    @pytest.mark.parametrize("function", [stouffer_composite, chi2_600_composite])
    def test_a_value_that_is_not_finite_is_refused(self, function: object, bad: float) -> None:
        with pytest.raises(ValueError):
            function([1.0, bad])  # type: ignore[operator]

    @pytest.mark.parametrize("composition", ["stouffer", None, 0])
    def test_a_composition_that_is_not_one_is_refused(self, composition: object) -> None:
        """``Composition`` is a ``str`` enum: the string compares equal to the member."""
        with pytest.raises(TypeError):
            compose([1.0], composition)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Check 1
# ---------------------------------------------------------------------------


class TestThePublishedRecordCheck:
    """§11, check 1: the published values "must number 500 and compose to 7.310 within 0.002,
    either as ΣZ/√n or as the recipe's composite"."""

    def test_a_record_that_composes_by_stouffer_passes_and_names_stouffer(self) -> None:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        # The χ² route must miss here, or this could not show which composition was chosen.
        assert abs(_chi2_composite_by_definition(values) - PUBLISHED_TOTAL_Z) > 0.004
        check = check_published_record(*_record_inputs(values))
        assert check.passed and check.count_matches
        assert check.composition is Composition.STOUFFER
        assert check.returns_total == {Composition.STOUFFER: True, Composition.CHI2_600: False}
        assert check.composites[Composition.STOUFFER] == pytest.approx(PUBLISHED_TOTAL_Z, abs=1e-9)
        assert check.composites[Composition.CHI2_600] == pytest.approx(
            _chi2_composite_by_definition(values), abs=1e-9
        )
        assert check.event_ids == tuple(range(1, 501))

    def test_a_record_that_composes_by_the_recipe_alone_names_the_recipe(self) -> None:
        """§11: "The composition that returns the total is the one check 2 uses"."""
        values = _with_chi2_composite(_draws(seed=1), PUBLISHED_TOTAL_Z)
        assert abs(_stouffer_by_definition(values) - PUBLISHED_TOTAL_Z) > 0.004
        check = check_published_record(*_record_inputs(values))
        assert check.passed
        assert check.composition is Composition.CHI2_600
        assert check.returns_total == {Composition.STOUFFER: False, Composition.CHI2_600: True}

    def test_when_both_return_the_total_it_is_stouffer(self) -> None:
        """§11: "if both return it, ΣZ/√n, the name the table gives its total"."""
        # The first seed whose χ² composite also lands inside the band once ΣZ/√n is exact.
        values = next(
            v
            for v in (_with_stouffer(_draws(seed), PUBLISHED_TOTAL_Z) for seed in range(200))
            if abs(_chi2_composite_by_definition(v) - PUBLISHED_TOTAL_Z) < 0.0015
        )
        check = check_published_record(*_record_inputs(values))
        assert check.returns_total == {Composition.STOUFFER: True, Composition.CHI2_600: True}
        assert check.passed and check.composition is Composition.STOUFFER

    def test_a_record_neither_composition_returns_fails_and_names_none(self) -> None:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z + 0.01)
        assert abs(_chi2_composite_by_definition(values) - PUBLISHED_TOTAL_Z) > 0.004
        check = check_published_record(*_record_inputs(values))
        assert not check.passed
        assert check.composition is None
        assert check.count_matches, "the count is right; it is the composition that fails"

    @pytest.mark.parametrize(
        ("offset", "returns"),
        [(0.0019, True), (-0.0019, True), (0.0021, False), (-0.0021, False)],
    )
    def test_the_band_is_0_002_either_side(self, offset: float, returns: bool) -> None:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z + offset)
        check = check_published_record(*_record_inputs(values))
        assert check.returns_total[Composition.STOUFFER] is returns
        assert check.passed is returns

    @pytest.mark.parametrize("n", [498, 499, 501])
    def test_a_record_of_another_count_fails_though_it_composes(self, n: int) -> None:
        """The registry's accepted events numbered 498 on the 2026-05-05 snapshot. The
        composition is still named, so the second check can be computed for the diagnosis."""
        values = _with_stouffer(_draws(seed=2, n=n), PUBLISHED_TOTAL_Z)
        check = check_published_record(*_record_inputs(values))
        assert check.returns_total[Composition.STOUFFER]
        assert not check.count_matches and not check.passed
        assert check.composition is Composition.STOUFFER
        assert len(check.event_ids) == n

    @staticmethod
    def _with_900_and_901(*, starred: bool) -> tuple[PublishedResults, EventRegistry]:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        published, registry, _ = _record_inputs(values)
        table = _published(dict(published.z_by_event) | {900: 25.0, 901: -25.0})
        rows = dict(table.rows) | {n: replace(table.rows[n], starred=starred) for n in (900, 901)}
        rejected = _event(900, include_status="rejected")
        return replace(table, rows=rows), EventRegistry(events=(*registry.events, rejected))

    def test_a_rejected_events_published_value_is_not_composed(self) -> None:
        """§11: "Over the events the registry's Include column does not reject". Rows 900 and
        901 are starred, outside GCP's 500, so the same-event rule does not read them."""
        table, registry = self._with_900_and_901(starred=True)
        check = check_published_record(table, registry, NO_DIFFERENCES)
        assert check.passed
        assert check.composites[Composition.STOUFFER] == pytest.approx(PUBLISHED_TOTAL_Z, abs=1e-9)
        # 900 is rejected by the registry and 901 is not in it at all.
        assert check.published_not_accepted == (900, 901)
        assert 900 not in check.event_ids

    def test_an_unstarred_row_read_as_no_accepted_event_fails(self) -> None:
        """Amendment 2026-12-08 (fifth entry): "read number for number it flags exactly the five
        rows the correspondence names, 344 to 347 and 508", 508 being a published event the
        registry holds no row for: "A difference it does not name fails the check"
        (``docs/phase1_diagnostics.md`` 2026-12-07, third entry, B2: "508 (no registry
        event)"). A row read as an event the Include column rejects is read alike, as the
        rule's measurement reads it (``docs/drafts/study1_phase1_check2_records.py``, part B).
        The values are composed as before; only the rule fails."""
        table, registry = self._with_900_and_901(starred=False)
        check = check_published_record(table, registry, NO_DIFFERENCES)
        assert check.composites[Composition.STOUFFER] == pytest.approx(PUBLISHED_TOTAL_Z, abs=1e-9)
        assert check.count_matches and check.composition is Composition.STOUFFER
        assert check.same_event.failures == (
            reproduction.SameEventFailure(SameEventFailureKind.NO_ACCEPTED_EVENT, 900, 900),
            reproduction.SameEventFailure(SameEventFailureKind.NO_ACCEPTED_EVENT, 901, 901),
        )
        assert not check.passed

    def test_an_accepted_event_with_no_published_value_fails_the_check(self) -> None:
        """The owner's reading (2026-11-13, lock-in reminder 22): every accepted event must carry
        a published value. Until then 500 values beside two accepted events with none passed;
        the composition and the count are right here, so only that reading can fail it."""
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        published, registry, _ = _record_inputs(values)
        check = check_published_record(
            published,
            EventRegistry(events=(*registry.events, _event(700), _event(600))),
            NO_DIFFERENCES,
        )
        assert check.accepted_without_published_z == (600, 700)
        assert check.count_matches and check.composition is Composition.STOUFFER
        assert not check.passed

    def test_an_accepted_event_named_as_having_no_value_passes(self) -> None:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        published, registry, _ = _record_inputs(values)
        named = _correspondence(published, without_value={600, 700})
        check = check_published_record(
            published, EventRegistry(events=(*registry.events, _event(700), _event(600))), named
        )
        assert check.accepted_without_published_z == (600, 700)
        assert check.passed

    @pytest.mark.parametrize("named", [{600}, {600, 700, 800}])
    def test_the_named_events_without_a_value_must_be_exactly_the_ones_found(
        self, named: set[int]
    ) -> None:
        """One found and not named fails, and so does one named and not found: the
        correspondence then describes another pair of pages."""
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        published, registry, _ = _record_inputs(values)
        check = check_published_record(
            published,
            EventRegistry(events=(*registry.events, _event(700), _event(600))),
            _correspondence(published, without_value=named),
        )
        assert check.count_matches and check.composition is Composition.STOUFFER
        assert not check.passed

    def test_the_composite_does_not_depend_on_the_registrys_order(self) -> None:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        published, registry, _ = _record_inputs(values)
        reordered = EventRegistry(events=tuple(reversed(registry.events)))
        check = check_published_record(published, reordered, NO_DIFFERENCES)
        assert check.event_ids == tuple(range(1, 501))
        assert (
            check.composites
            == check_published_record(published, registry, NO_DIFFERENCES).composites
        )

    def test_no_published_values_at_all_fail_without_raising(self) -> None:
        check = check_published_record(
            _published({}), EventRegistry(events=(_event(1),)), NO_DIFFERENCES
        )
        assert not check.passed and check.composition is None
        assert math.isnan(check.composites[Composition.STOUFFER])
        assert check.accepted_without_published_z == (1,)

    def test_two_accepted_events_with_one_number_are_refused(self) -> None:
        registry = EventRegistry(events=(_event(1), _event(1)))
        with pytest.raises(ValueError):
            check_published_record(_published({1: 0.5}), registry, NO_DIFFERENCES)

    def test_a_record_whose_include_fields_disagree_is_refused(self) -> None:
        inconsistent = replace(_event(1), is_excluded=True)
        with pytest.raises(ValueError):
            check_published_record(
                _published({1: 0.5}), EventRegistry(events=(inconsistent,)), NO_DIFFERENCES
            )

    def test_rows_neither_reader_could_read_reach_the_result(self) -> None:
        published = PublishedResults(
            z_by_event={1: 0.5},
            events_without_z=(),
            unreadable_rows=((7, "x", "the event cell is not a number"),),
            sha256="ab" * 32,
            rows=_rows([1]),
        )
        registry = EventRegistry(
            events=(_event(1),), parse_errors=(ParseError(row_index=3, raw_num="12", message="m"),)
        )
        check = check_published_record(published, registry, NO_DIFFERENCES)
        assert check.unreadable_published_rows == ((7, "x", "the event cell is not a number"),)
        assert check.registry_parse_errors == ((3, "12", "m"),)
        assert check.snapshot_sha256 == "ab" * 32


# ---------------------------------------------------------------------------
# The correspondence between GCP's two pages
# ---------------------------------------------------------------------------

_SNAPSHOT = "ab" * 32


def _pinned(
    z_by_event: dict[int, float],
    sha256: str | None = _SNAPSHOT,
    registry: EventRegistry | None = None,
) -> PublishedResults:
    return replace(_published(z_by_event, registry), sha256=sha256)


class TestTheCorrespondence:
    """§11, check 1, as amended 2026-11-13 (fourth entry): the table is read through a pinned
    correspondence naming each way it differs from the registry. Oracles are the mappings
    written out by hand in each test."""

    def test_renumbered_rows_are_keyed_by_the_registrys_numbers(self) -> None:
        table = _pinned({9: 0.9, 10: 1.0, 11: 1.1, 12: 1.2})
        by_registry, table_only = reproduction.published_by_registry_number(
            table, _correspondence(table, renumbered={10: 11, 11: 12}, table_only={12})
        )
        assert by_registry == {9: 0.9, 11: 1.0, 12: 1.1}
        assert table_only == {12: 1.2}

    def test_a_published_event_with_no_registry_row_is_composed_into_the_500(self) -> None:
        """GCP's total is over it, so check 1 composes it, beside the registry's 499."""
        values = _with_stouffer(_draws(seed=3), PUBLISHED_TOTAL_Z)
        table = _pinned(dict(zip(range(1, 501), values.tolist(), strict=True)))
        registry = EventRegistry(events=tuple(_event(i) for i in range(1, 500)))
        check = check_published_record(table, registry, _correspondence(table, table_only={500}))
        assert check.passed and check.count_matches
        assert check.event_ids == tuple(range(1, 500))
        assert check.published_without_registry_row == (500,)
        assert check.composites[Composition.STOUFFER] == pytest.approx(
            _stouffer_by_definition(values), abs=1e-12
        )

    def test_without_the_correspondence_the_same_pages_fail(self) -> None:
        values = _with_stouffer(_draws(seed=3), PUBLISHED_TOTAL_Z)
        table = _pinned(dict(zip(range(1, 501), values.tolist(), strict=True)))
        registry = EventRegistry(events=tuple(_event(i) for i in range(1, 500)))
        check = check_published_record(table, registry, NO_DIFFERENCES)
        assert not check.count_matches and not check.passed

    def test_a_renumbered_events_value_is_its_own_rows(self) -> None:
        """Read by number, registry 2 would take the value of the table's row 2, another event."""
        table = _pinned({1: 0.5, 2: -3.0, 3: 2.0})
        registry = EventRegistry(events=(_event(1), _event(3)))
        check = check_published_record(
            table, registry, _correspondence(table, renumbered={2: 3}, table_only={3})
        )
        assert check.event_ids == (1, 3)
        assert check.published_without_registry_row == (3,)
        assert check.composites[Composition.STOUFFER] == pytest.approx(
            (0.5 - 3.0 + 2.0) / math.sqrt(3), abs=1e-12
        )

    def test_one_built_against_another_snapshot_is_refused(self) -> None:
        table = _pinned({1: 0.5, 2: 1.0})
        other = replace(_correspondence(table, table_only={2}), snapshot_sha256="cd" * 32)
        with pytest.raises(ValueError):
            check_published_record(table, EventRegistry(events=(_event(1),)), other)

    def test_naming_no_difference_applies_to_any_snapshot(self) -> None:
        table = _pinned({1: 0.5})
        check = check_published_record(table, EventRegistry(events=(_event(1),)), NO_DIFFERENCES)
        assert check.event_ids == (1,)

    @pytest.mark.parametrize(
        "named",
        [{"renumbered": {7: 8}}, {"table_only": {7}}],
    )
    def test_one_naming_a_row_the_table_lacks_is_refused(self, named: dict[str, object]) -> None:
        table = _pinned({1: 0.5, 8: 1.0})
        with pytest.raises(ValueError):
            check_published_record(
                table,
                EventRegistry(events=(_event(1), _event(8))),
                _correspondence(table, **named),  # type: ignore[arg-type]
            )

    def test_two_rows_landing_on_one_registry_number_are_refused(self) -> None:
        table = _pinned({10: 1.0, 11: 1.1})
        with pytest.raises(ValueError):
            reproduction.published_by_registry_number(
                table, _correspondence(table, renumbered={10: 11})
            )


def _write_correspondence(tmp_path: Path, **fields: object) -> Path:
    document: dict[str, object] = {
        "schema_version": 1,
        "snapshot_sha256": _SNAPSHOT,
        "renumbered": [{"table": 10, "registry": 11, "rationale": "r"}],
        "published_without_registry_row": [{"table": 12, "rationale": "r"}],
        "accepted_without_published_value": [{"registry": 13, "rationale": "r"}],
    }
    document.update(fields)
    path = tmp_path / "correspondence.json"
    path.write_text(json.dumps(document))
    return path


class TestTheCorrespondenceFile:
    def test_it_reads_each_named_difference(self, tmp_path: Path) -> None:
        loaded = reproduction.load_published_correspondence(_write_correspondence(tmp_path))
        assert loaded.snapshot_sha256 == _SNAPSHOT
        assert dict(loaded.renumbered) == {10: 11}
        assert loaded.published_without_registry_row == frozenset({12})
        assert loaded.accepted_without_published_value == frozenset({13})

    @pytest.mark.parametrize(
        "fields",
        [
            {"schema_version": 2},
            {"schema_version": True},
            {"snapshot_sha256": None},
            {"snapshot_sha256": "AB" * 32},
            {"renumbered": [{"table": 10, "registry": 11, "rationale": " "}]},
            {"renumbered": [{"table": 10, "registry": 11}]},
            {"renumbered": [{"table": "10", "registry": 11, "rationale": "r"}]},
            {"renumbered": [{"table": True, "registry": 11, "rationale": "r"}]},
            {
                "renumbered": [
                    {"table": 10, "registry": 11, "rationale": "r"},
                    {"table": 10, "registry": 14, "rationale": "r"},
                ]
            },
            {
                "renumbered": [
                    {"table": 10, "registry": 11, "rationale": "r"},
                    {"table": 15, "registry": 11, "rationale": "r"},
                ]
            },
            {"published_without_registry_row": [{"table": 10, "rationale": "r"}]},
            {
                "accepted_without_published_value": [
                    {"registry": 13, "rationale": "r"},
                    {"registry": 13, "rationale": "r"},
                ]
            },
        ],
    )
    def test_a_malformed_file_is_refused(self, tmp_path: Path, fields: dict[str, object]) -> None:
        with pytest.raises(ValueError):
            reproduction.load_published_correspondence(_write_correspondence(tmp_path, **fields))

    def test_a_file_naming_nothing_needs_no_snapshot(self, tmp_path: Path) -> None:
        path = _write_correspondence(
            tmp_path,
            snapshot_sha256=None,
            renumbered=[],
            published_without_registry_row=[],
            accepted_without_published_value=[],
        )
        assert reproduction.load_published_correspondence(path).names_nothing

    def test_the_committed_file_names_the_differences_found_on_2026_11_13(self) -> None:
        """Oracle: ``docs/phase1_diagnostics.md`` 2026-11-13, the two pages read side by side by
        hand. The snapshot itself is GCP's page and is not committed, so no test reads it; the
        check's pass on it is recorded there."""
        loaded = reproduction.load_published_correspondence(
            reproduction.DEFAULT_CORRESPONDENCE_PATH
        )
        assert loaded.snapshot_sha256 == (
            "e13d7abe3365296fc58679c2b7cf8635618e35f25e4632b91883fee2bd1cb064"
        )
        assert dict(loaded.renumbered) == {344: 345, 345: 346, 346: 347}
        assert loaded.published_without_registry_row == frozenset({347, 508})
        assert loaded.accepted_without_published_value == frozenset({344})


# ---------------------------------------------------------------------------
# The reader of GCP's table
# ---------------------------------------------------------------------------

_HEADER = (
    "Event",
    "Description",
    "Timeframe",
    "Hypothesis Source",
    "REGs",
    "Resolution",
    "Z-score",
    "Probability",
)


def _row(event: str, z: str, *, tag: str = "td") -> str:
    cells = (event, "an invented event", "20010101", "nobody", "30", "1-sec", z, "0.500")
    return "<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>"


def _table(*rows: str, header_tag: str = "th", header: tuple[str, ...] = _HEADER) -> str:
    head = "<tr>" + "".join(f"<{header_tag}>{name}</{header_tag}>" for name in header) + "</tr>"
    return "<table>" + head + "".join(rows) + "</table>"


def _page(*tables: str) -> str:
    summary = (
        "<table><tr><th>Category</th><th>Number of Events</th><th>Stouffer Z</th></tr>"
        "<tr><td>Rigorously Defined Events</td><td>3</td><td>1.234</td></tr></table>"
    )
    return "<html><body><h2>Table 1</h2>" + summary + "".join(tables) + "</body></html>"


class TestTheResultsTableReader:
    def test_it_reads_each_events_z_score_from_the_named_columns(self) -> None:
        html = _page(_table(_row("1", "1.250"), _row("2", "-2.060"), _row("3", "0.4210")))
        results = parse_published_results_html(html)
        assert dict(results.z_by_event) == {1: 1.25, 2: -2.06, 3: 0.421}
        assert results.events_without_z == () and results.unreadable_rows == ()
        assert results.sha256 is None and results.source is None

    def test_the_summary_table_beside_it_is_not_read(self) -> None:
        """The page's first table carries the total under "Stouffer Z", which is not the
        per-event column's name; its 1.234 must not appear."""
        results = parse_published_results_html(_page(_table(_row("1", "0.100"))))
        assert list(results.z_by_event.values()) == [0.1]

    def test_the_columns_are_found_by_name_not_by_position(self) -> None:
        header = ("Z-score", "Timeframe", "Description", "Event")
        rows = "<tr><td>2.500</td><td>20090302</td><td>d</td><td>41</td></tr>"
        results = parse_published_results_html(_page(_table(rows, header=header)))
        assert dict(results.z_by_event) == {41: 2.5}
        assert results.rows[41] == PublishedRow(41, "d", False, date(2009, 3, 2), date(2009, 3, 2))

    def test_each_rows_title_and_timeframe_are_read_for_the_same_event_rule(self) -> None:
        """Amendment 2026-12-08 (fifth entry): the rule reads the table's "timeframe" and title.
        A timeframe's first and last eight-digit dates are its first and last day; a row with
        no value is a row too."""
        cells = ("9", "Earth Day 2004", "20040422 00:00 - 20040423 23:59", "x", "30", "1-sec")
        row = "<tr>" + "".join(f"<td>{c}</td>" for c in (*cells, "", "")) + "</tr>"
        results = parse_published_results_html(_page(_table(_row("1", "0.5"), row)))
        assert results.events_without_z == (9,)
        assert results.rows[9] == PublishedRow(
            9, "Earth Day 2004", False, date(2004, 4, 22), date(2004, 4, 23)
        )
        assert results.rows[1].first_day == results.rows[1].last_day == date(2001, 1, 1)

    @pytest.mark.parametrize(
        ("event_cell", "description", "starred"),
        [
            ("12*", "an event", True),
            ("12", "an event*", True),
            ("12", "an event *", True),
            ("12", "an event", False),
            ("~12", "an event", False),
        ],
    )
    def test_a_row_is_starred_by_an_asterisk_on_its_number_or_its_description(
        self, event_cell: str, description: str, starred: bool
    ) -> None:
        """GCP marks the events outside its formal series with an asterisk, on the number or at
        the end of the description; the same-event rule reads the unstarred rows. The title is
        read without it."""
        cells = (event_cell, description, "20010101", "x", "30", "1-sec", "0.25", "0.5")
        row = "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
        published = parse_published_results_html(_page(_table(row))).rows[12]
        assert published.starred is starred
        assert published.title == "an event"

    @pytest.mark.parametrize("timeframe", ["", "sometime in 2001", "20011301"])
    def test_a_row_whose_timeframe_gives_no_date_is_not_read(self, timeframe: str) -> None:
        """Without a date the rule cannot read the row, so its value is not read either."""
        cells = ("3", "an event", timeframe, "x", "30", "1-sec", "0.25", "0.5")
        row = "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"
        results = parse_published_results_html(_page(_table(_row("1", "0.5"), row)))
        assert dict(results.z_by_event) == {1: 0.5}
        assert 3 not in results.rows
        assert [number for _, number, _ in results.unreadable_rows] == ["3"]

    def test_a_row_whose_value_is_not_read_has_no_row_either(self) -> None:
        results = parse_published_results_html(_page(_table(_row("4", "n/a"))))
        assert results.rows == {} and results.z_by_event == {}

    @pytest.mark.parametrize("missing", ["Description", "Timeframe"])
    def test_a_table_without_a_title_or_timeframe_column_is_refused(self, missing: str) -> None:
        header = tuple(name for name in _HEADER if name != missing)
        row = "<tr>" + "<td>1</td>" * len(header) + "</tr>"
        with pytest.raises(ValueError):
            parse_published_results_html(_page(_table(row, header=header)))

    @pytest.mark.parametrize("header_tag", ["th", "td"])
    def test_a_header_in_either_kind_of_cell_is_found(self, header_tag: str) -> None:
        html = _page(_table(_row("5", "1.000"), header_tag=header_tag))
        assert dict(parse_published_results_html(html).z_by_event) == {5: 1.0}

    def test_the_header_is_matched_whatever_its_case_and_spacing(self) -> None:
        header = tuple(f"  {name.upper()} " for name in _HEADER)
        html = _page(_table(_row("5", "1.000"), header=header))
        assert dict(parse_published_results_html(html).z_by_event) == {5: 1.0}

    def test_a_table_laid_out_inside_another_is_still_one_table(self) -> None:
        inner = _table(_row("5", "1.000"), _row("6", "2.000"))
        html = f"<html><body><table><tr><td>{inner}</td><td>side</td></tr></table></body></html>"
        assert dict(parse_published_results_html(html).z_by_event) == {5: 1.0, 6: 2.0}

    def test_a_typographic_minus_and_a_plus_sign_are_read(self) -> None:
        html = _page(_table(_row("1", "\u22122.060"), _row("2", "+0.500")))
        assert dict(parse_published_results_html(html).z_by_event) == {1: -2.06, 2: 0.5}

    def test_an_asterisk_on_the_event_number_is_dropped(self) -> None:
        html = _page(_table(_row("12*", "0.250")))
        assert dict(parse_published_results_html(html).z_by_event) == {12: 0.25}

    def test_a_number_written_with_a_tilde_is_read_and_recorded(self) -> None:
        """GCP's page writes every number from 317 as ``~317`` (2026-11-13 snapshot). The
        number is read; the tilde is recorded, since it marks numbers that are not always the
        registry's."""
        html = _page(_table(_row("316", "0.276"), _row("~317", "0.887"), _row("~318", "0.829")))
        results = parse_published_results_html(html)
        assert dict(results.z_by_event) == {316: 0.276, 317: 0.887, 318: 0.829}
        assert results.approximate_numbers == (317, 318)
        assert results.unreadable_rows == ()

    @pytest.mark.parametrize("cell", ["~", "~~3", "3~", "~ 3"])
    def test_a_tilde_anywhere_else_is_not_read(self, cell: str) -> None:
        results = parse_published_results_html(_page(_table(_row(cell, "0.100"))))
        assert results.z_by_event == {} and len(results.unreadable_rows) == 1

    def test_a_value_with_no_digit_before_the_point_is_read(self) -> None:
        """Event 104's value is printed ``-.064`` on GCP's page."""
        html = _page(_table(_row("104", "-.064"), _row("105", ".5"), _row("106", "+.250")))
        assert dict(parse_published_results_html(html).z_by_event) == {
            104: -0.064,
            105: 0.5,
            106: 0.25,
        }

    @pytest.mark.parametrize("z", ["-.", ".", "1.", "-"])
    def test_a_point_or_sign_alone_is_not_a_value(self, z: str) -> None:
        results = parse_published_results_html(_page(_table(_row("7", z))))
        assert results.z_by_event == {} and len(results.unreadable_rows) == 1

    def test_an_event_with_an_empty_z_cell_has_no_published_value(self) -> None:
        results = parse_published_results_html(_page(_table(_row("1", ""), _row("2", "0.5"))))
        assert results.events_without_z == (1,)
        assert dict(results.z_by_event) == {2: 0.5}

    def test_a_row_that_cannot_be_read_is_returned_not_guessed(self) -> None:
        html = _page(
            _table(
                _row("1", "0.500"),
                "<tr><td>2</td><td>short row</td></tr>",
                _row("three", "0.500"),
                _row("4", "n/a"),
                "<tr>" + "<td></td>" * 8 + "</tr>",
                _row("6", "0.750"),
            )
        )
        results = parse_published_results_html(html)
        assert dict(results.z_by_event) == {1: 0.5, 6: 0.75}
        assert results.unreadable_rows == (
            (2, "2", "expected 8 cells, got 2"),
            (3, "three", "the event cell is not a number"),
            (4, "4", "the Z-score cell 'n/a' is not a decimal"),
        )

    @pytest.mark.parametrize("n_cells", [7, 9])
    def test_a_row_one_cell_short_or_long_is_not_read(self, n_cells: int) -> None:
        """Its Z-score column still holds something: on a row one cell short it is the
        probability, 0.500 here, which would be read as the event's Z."""
        cells = ["2", "an invented event", "20010101", "nobody", "30", "1-sec", "1.750", "0.500"]
        cells = cells[:5] + cells[6:] if n_cells == 7 else [*cells, "extra"]
        odd = "<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>"
        results = parse_published_results_html(_page(_table(_row("1", "0.250"), odd)))
        assert dict(results.z_by_event) == {1: 0.25}
        assert results.unreadable_rows == ((2, "2", f"expected 8 cells, got {n_cells}"),)

    def test_a_table_inside_a_cell_gives_no_event(self) -> None:
        """A table nested in a description cell has rows of its own, and one of eight cells
        there would otherwise be read as event 99."""
        nested = "<table>" + _row("99", "9.999") + "</table>"
        outer = (
            f"<tr><td>1</td><td>{nested}</td><td>20010101</td><td>nobody</td><td>30</td>"
            "<td>1-sec</td><td>0.250</td><td>0.500</td></tr>"
        )
        results = parse_published_results_html(_page(_table(outer, _row("2", "0.500"))))
        assert dict(results.z_by_event) == {1: 0.25, 2: 0.5}
        assert results.unreadable_rows == ()

    @pytest.mark.parametrize("twice", ["Event", "Z-score"])
    def test_a_header_naming_a_column_twice_is_not_the_table(self, twice: str) -> None:
        """Which of the two columns holds the value would be a guess."""
        header = (*_HEADER, twice)
        row = "<tr>" + "<td>1</td>" * 9 + "</tr>"
        with pytest.raises(ValueError):
            parse_published_results_html(_page(_table(row, header=header)))

    def test_an_event_given_twice_is_refused(self) -> None:
        with pytest.raises(ValueError):
            parse_published_results_html(_page(_table(_row("1", "0.5"), _row("1", "0.6"))))

    def test_an_event_given_once_with_and_once_without_a_value_is_refused(self) -> None:
        with pytest.raises(ValueError):
            parse_published_results_html(_page(_table(_row("1", ""), _row("1", "0.6"))))

    def test_a_page_without_the_table_is_refused(self) -> None:
        with pytest.raises(ValueError):
            parse_published_results_html(_page())

    def test_a_page_with_two_such_tables_is_refused(self) -> None:
        """Which of the two is the record would be a guess."""
        html = _page(_table(_row("1", "0.5")), _table(_row("2", "0.6")))
        with pytest.raises(ValueError):
            parse_published_results_html(html)

    def test_a_header_repeated_inside_the_table_is_refused(self) -> None:
        repeated = "<tr>" + "".join(f"<th>{name}</th>" for name in _HEADER) + "</tr>"
        with pytest.raises(ValueError):
            parse_published_results_html(_page(_table(_row("1", "0.5"), repeated)))

    def test_bytes_are_read_as_text_is(self) -> None:
        html = _page(_table(_row("1", "1.250"), _row("2", "\u22122.060")))
        from_bytes = parse_published_results_html(html.encode("utf-8"))
        assert dict(from_bytes.z_by_event) == {1: 1.25, 2: -2.06}


class TestTheSnapshotIsPinned:
    """§11: "the snapshot of the table it reads is fixed by its sha256"."""

    @staticmethod
    def _snapshot(tmp_path: Path) -> tuple[Path, str]:
        content = _page(_table(_row("1", "1.250"), _row("2", "0.500"))).encode("utf-8")
        path = tmp_path / "results.html"
        path.write_bytes(content)
        return path, hashlib.sha256(content).hexdigest()

    def test_the_digest_is_of_the_files_bytes(self, tmp_path: Path) -> None:
        path, digest = self._snapshot(tmp_path)
        results = load_published_results(path, expected_sha256=None)
        assert results.sha256 == digest
        assert results.source == path
        assert dict(results.z_by_event) == {1: 1.25, 2: 0.5}

    def test_the_recorded_digest_is_accepted_in_either_case(self, tmp_path: Path) -> None:
        path, digest = self._snapshot(tmp_path)
        assert load_published_results(path, expected_sha256=digest).sha256 == digest
        assert load_published_results(path, expected_sha256=f" {digest.upper()}\n").sha256 == digest

    def test_a_snapshot_that_is_not_the_recorded_one_is_refused(self, tmp_path: Path) -> None:
        path, digest = self._snapshot(tmp_path)
        path.write_bytes(path.read_bytes() + b"\n")
        with pytest.raises(ValueError):
            load_published_results(path, expected_sha256=digest)

    def test_the_pin_has_no_default(self, tmp_path: Path) -> None:
        """Reading an unpinned snapshot is stated by the caller, with ``None``."""
        path, _ = self._snapshot(tmp_path)
        with pytest.raises(TypeError):
            load_published_results(path)  # type: ignore[call-arg]

    def test_a_missing_snapshot_is_a_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_published_results(tmp_path / "absent.html", expected_sha256=None)


# ---------------------------------------------------------------------------
# Check 2
# ---------------------------------------------------------------------------

_DAY = datetime(2003, 6, 10, tzinfo=UTC)


def _trial_rows(
    start: datetime, values: np.ndarray, eggs: tuple[int, ...] = (1, 28, 37)
) -> list[dict[str, object]]:
    """Parquet rows for ``values`` of shape (seconds, eggs), one second apart from ``start``."""
    rows: list[dict[str, object]] = []
    for second in range(values.shape[0]):
        for column, egg in enumerate(eggs):
            rows.append(
                {
                    "timestamp": start + timedelta(seconds=second),
                    "egg_id": egg,
                    "trial_sum": float(values[second, column]),
                    "out_of_bound": False,
                    "rotten": False,
                }
            )
    return rows


def _write_year(
    out_dir: Path, year: int, rows: list[dict[str, object]], *, row_group_size: int | None = None
) -> None:
    frame = pd.DataFrame(rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame["egg_id"] = frame["egg_id"].astype("int32")
    frame["trial_sum"] = frame["trial_sum"].astype("float32")
    table = pa.Table.from_pandas(frame, schema=PARQUET_SCHEMA, preserve_index=False)
    pq.write_table(table, out_dir / f"{year}.parquet", row_group_size=row_group_size)


def _recipe_1_z_by_hand(values: np.ndarray) -> float:
    """Recipe #1 from ``recipe.html``, written out: per-second Stouffer Z across eggs, χ² the sum
    of its squares on one df a second, and the event's Z the normal score of that χ²'s p."""
    z = (values - 100.0) / math.sqrt(50.0)
    per_second = z.sum(axis=1) / math.sqrt(values.shape[1])
    chi2 = float((per_second**2).sum())
    return float(stats.norm.isf(stats.chi2.sf(chi2, values.shape[0])))


class _Archive:
    """Four computable events of 40 seconds each, on four days of 2003, with their hand Z."""

    def __init__(self, tmp_path: Path, *, seed: int = 11, n_events: int = 4) -> None:
        rng = np.random.default_rng(seed)
        self.dir = tmp_path
        self.events: list[EventRecord] = []
        self.hand_z: dict[int, float] = {}
        rows: list[dict[str, object]] = []
        for k in range(n_events):
            start = _DAY + timedelta(days=k, hours=3)
            values = rng.binomial(200, 0.5, size=(40, 3)).astype(np.float64)
            rows += _trial_rows(start, values)
            event = _event(k + 1, windows=((start, start + timedelta(seconds=39)),))
            self.events.append(event)
            self.hand_z[event.id] = _recipe_1_z_by_hand(values)
        self.rows = rows
        _write_year(tmp_path, 2003, rows)

    def registry(self, *extra: EventRecord) -> EventRegistry:
        return EventRegistry(events=(*self.events, *extra))


def _second_check(
    archive: _Archive,
    published: dict[int, float],
    *extra: EventRecord,
    composition: Composition = Composition.STOUFFER,
    days_not_held: DaysNotHeld = NO_DAYS_NOT_HELD,
) -> reproduction.PipelineCheck:
    """Check 2 on ``archive`` with ``composition`` named.

    Four events do not compose to 7.310, so check 1 names no composition for them. Check 2 reads
    two things from check 1's result, the composition and the events, and the first is set here.
    """
    registry = archive.registry(*extra)
    table = _published(published, registry)
    record = replace(
        check_published_record(table, registry, NO_DIFFERENCES), composition=composition
    )
    return check_pipeline_against_published(
        archive.dir, registry, table, record, days_not_held=days_not_held
    )


def _reasons(check: reproduction.PipelineCheck) -> list[tuple[int, LeaveOutReason]]:
    """Each event left out, with its reason's class (§11, check 2's (i) to (iii))."""
    return [(e.event_id, e.reason) for e in check.left_out]


class TestThePipelineCheck:
    """§11, check 2: "the pipeline's composite must lie within **0.05** of the composite of GCP's
    published values for the same events"."""

    def test_a_renumbered_events_published_value_is_its_own_rows(self, tmp_path: Path) -> None:
        """Check 2 reads the table through check 1's correspondence: registry 4's published
        value is the table's row 5, and the table's row 4 is another event's."""
        archive = _Archive(tmp_path)
        table = _pinned(
            {1: archive.hand_z[1], 2: archive.hand_z[2], 3: archive.hand_z[3], 4: 9.0}
            | {5: archive.hand_z[4] + 0.25}
        )
        registry = archive.registry()
        correspondence = _correspondence(table, renumbered={5: 4}, table_only={4})
        record = replace(
            check_published_record(table, registry, correspondence),
            composition=Composition.STOUFFER,
        )
        check = check_pipeline_against_published(
            archive.dir, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
        )
        published = {c.event_id: c.published_z for c in check.compared}
        assert published[4] == archive.hand_z[4] + 0.25
        assert {c.event_id: c.difference for c in check.compared}[4] == pytest.approx(-0.25)

    def test_a_published_event_with_no_registry_row_is_left_out_by_its_table_number(
        self, tmp_path: Path
    ) -> None:
        """Round 11's K2 and I5. §11: "The events left out, each with its reason ... are reported";
        the table's row 4 is an event of check 1 with no registry row, so check 2 cannot compute
        it and leaves it out for that reason. Its table number is the registry number of another
        event, registry 4 (the table's row 5), as the committed correspondence's table 347 has
        no registry row and the registry's 347 is the table's 346: the row must not read as
        registry 4's, which is compared.
        Oracle: the correspondence, written out here, counted by hand: four registry events and
        one table row, five values."""
        archive = _Archive(tmp_path)
        table = _pinned(
            {1: archive.hand_z[1], 2: archive.hand_z[2], 3: archive.hand_z[3], 4: 9.0}
            | {5: archive.hand_z[4]}
        )
        registry = archive.registry()
        correspondence = _correspondence(table, renumbered={5: 4}, table_only={4})
        record = replace(
            check_published_record(table, registry, correspondence),
            composition=Composition.STOUFFER,
        )
        check = check_pipeline_against_published(
            archive.dir, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
        )
        assert record.count == 5 and record.event_ids == (1, 2, 3, 4)
        assert [c.event_id for c in check.compared] == [1, 2, 3, 4]
        assert check.left_out == ()
        assert check.left_out_without_registry_row == ((4, reproduction.NO_REGISTRY_ROW),)
        report = reproduction_report(Phase1Reproduction(published_record=record, pipeline=check))
        published_record = report["published_record"]
        assert isinstance(published_record, dict)
        assert published_record["count"] == 5
        assert published_record["count_registry_events"] == 4
        assert published_record["count_without_registry_row"] == 1
        pipeline = report["pipeline"]
        assert isinstance(pipeline, dict)
        assert pipeline["left_out"] == [
            {
                "event_id": None,
                "table_number": 4,
                "reason_class": None,
                "reason": reproduction.NO_REGISTRY_ROW,
            }
        ]
        coverage = phase1_run.window_coverage(
            archive.dir, archive.events, Phase1Reproduction(published_record=record, pipeline=check)
        )
        row = next(r for r in coverage if r["event_id"] == 4)
        assert row["compared"] is True and row["left_out_reason"] is None

    def test_each_events_pipeline_z_is_recipe_1_by_hand(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        check = _second_check(archive, dict(archive.hand_z))
        assert [c.event_id for c in check.compared] == [1, 2, 3, 4]
        for comparison in check.compared:
            assert comparison.pipeline_z == pytest.approx(
                archive.hand_z[comparison.event_id], abs=1e-9
            )
            assert comparison.recipe_kind is RecipeKind.RECIPE_1
        assert check.left_out == ()

    def test_every_computed_events_difference_is_reported(self, tmp_path: Path) -> None:
        """§11: "every computed event's difference from its published value" is reported."""
        archive = _Archive(tmp_path)
        offsets = {1: 0.4, 2: -0.25, 3: 0.0, 4: 1.5}
        published = {i: archive.hand_z[i] - offsets[i] for i in offsets}
        check = _second_check(archive, published)
        for comparison in check.compared:
            assert comparison.published_z == published[comparison.event_id]
            assert comparison.difference == pytest.approx(offsets[comparison.event_id], abs=1e-9)

    @pytest.mark.parametrize(
        ("per_event_offset", "passes"),
        # Four events: ΣZ/√4 moves by twice the per-event offset.
        [(0.0, True), (0.024, True), (-0.024, True), (0.026, False), (-0.026, False)],
    )
    def test_the_band_is_0_05_on_the_stouffer_composite(
        self, tmp_path: Path, per_event_offset: float, passes: bool
    ) -> None:
        archive = _Archive(tmp_path)
        published = {i: z - per_event_offset for i, z in archive.hand_z.items()}
        check = _second_check(archive, published)
        hand = np.array([archive.hand_z[i] for i in (1, 2, 3, 4)])
        assert check.pipeline_composite == pytest.approx(_stouffer_by_definition(hand), abs=1e-9)
        assert check.published_composite == pytest.approx(
            _stouffer_by_definition(hand - per_event_offset), abs=1e-12
        )
        assert check.difference == pytest.approx(2 * per_event_offset, abs=1e-9)
        assert check.passed is passes
        assert check.composition is Composition.STOUFFER and check.band == 0.05

    @pytest.mark.parametrize(("per_event_offset", "passes"), [(0.0, True), (0.3, False)])
    def test_the_recipes_composition_is_used_on_both_sides_when_check_1_names_it(
        self, tmp_path: Path, per_event_offset: float, passes: bool
    ) -> None:
        """§11: the composition check 1 identifies "is the one check 2 uses on both sides"."""
        archive = _Archive(tmp_path)
        published = {i: z - per_event_offset for i, z in archive.hand_z.items()}
        check = _second_check(archive, published, composition=Composition.CHI2_600)
        hand = np.array([archive.hand_z[i] for i in (1, 2, 3, 4)])
        expected_pipeline = _chi2_composite_by_definition(hand)
        expected_published = _chi2_composite_by_definition(hand - per_event_offset)
        # The two compositions must differ on these events, or this would pass with either.
        assert abs(expected_pipeline - _stouffer_by_definition(hand)) > 1e-3
        assert check.pipeline_composite == pytest.approx(expected_pipeline, abs=1e-8)
        assert check.published_composite == pytest.approx(expected_published, abs=1e-8)
        assert check.passed is passes
        assert check.composition is Composition.CHI2_600

    def test_an_event_does_not_leave_the_comparison_on_its_value(self, tmp_path: Path) -> None:
        """§11: "No event enters or leaves the comparison on its value". One event 20 units from
        its published value stays compared, and the check fails."""
        archive = _Archive(tmp_path)
        published = dict(archive.hand_z) | {2: archive.hand_z[2] - 20.0}
        check = _second_check(archive, published)
        assert [c.event_id for c in check.compared] == [1, 2, 3, 4]
        assert not check.passed

    def test_an_unimplemented_recipe_is_left_out_with_its_reason(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        other = _event(9, recipe=UNSUPPORTED_RECIPE, windows=archive.events[0].windows)
        check = _second_check(archive, dict(archive.hand_z) | {9: 4.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.RECIPE_NOT_IMPLEMENTED)]
        assert [c.event_id for c in check.compared] == [1, 2, 3, 4]
        assert check.passed, "the event left out does not enter either composite"

    def test_an_event_on_a_day_the_archive_does_not_hold_is_left_out(self, tmp_path: Path) -> None:
        """§11: compared are the events "for every day of whose window the archive holds data"."""
        archive = _Archive(tmp_path)
        absent = _DAY + timedelta(days=30)
        other = _event(9, windows=((absent, absent + timedelta(seconds=59)),))
        check = _second_check(archive, dict(archive.hand_z) | {9: 4.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.DAY_NOT_HELD)]
        assert "2003-07-10" in check.left_out[0].why

    def test_a_window_reaching_into_a_day_not_held_is_left_out_whole(self, tmp_path: Path) -> None:
        """The first day has data, so the event has a statistic; without this rule it would be
        computed on the part of its window the archive holds."""
        archive = _Archive(tmp_path, n_events=1)
        start = archive.events[0].windows[0][0]
        long = _event(9, windows=((start, start + timedelta(days=2)),))
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, long)
        assert _reasons(check) == [(9, LeaveOutReason.DAY_NOT_HELD)]
        assert "2003-06-11, 2003-06-12" in check.left_out[0].why

    def test_an_event_in_a_year_with_no_file_is_left_out(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        start = datetime(2007, 3, 1, tzinfo=UTC)
        other = _event(9, windows=((start, start + timedelta(seconds=59)),))
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.DAY_NOT_HELD)]
        assert "2007-03-01" in check.left_out[0].why

    def test_an_event_without_windows_is_left_out(self, tmp_path: Path) -> None:
        """§11 (iii): "It has no window"."""
        archive = _Archive(tmp_path)
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, _event(9, windows=()))
        assert _reasons(check) == [(9, LeaveOutReason.NO_USABLE_STATISTIC)]

    def test_an_event_whose_trials_are_all_masked_is_left_out_with_that_reason(
        self, tmp_path: Path
    ) -> None:
        """The day is held, so this is not an absent day: the values are unusable.

        The reason in words is the evaluation's own (``LeftOutEvent.why``'s docstring), which tells
        a masked window from an absent one (review S8). Oracle: ``evaluate_event`` run here on the
        same archive and event, as check 2 runs it; equality pins where the words come from, not
        what they say."""
        start = _DAY + timedelta(hours=1)
        rows = _trial_rows(start, np.full((30, 3), np.nan))
        _write_year(tmp_path, 2003, rows)
        event = _event(1, windows=((start, start + timedelta(seconds=29)),))
        registry = EventRegistry(events=(event,))
        table = _published({1: 0.5}, registry)
        record = replace(
            check_published_record(table, registry, NO_DIFFERENCES),
            composition=Composition.STOUFFER,
        )
        check = check_pipeline_against_published(
            tmp_path, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
        )
        assert _reasons(check) == [(1, LeaveOutReason.NO_USABLE_STATISTIC)]
        own = evaluate_event(event, tmp_path, exclude_out_of_bound=True).excluded_reason
        assert own is not None and check.left_out[0].why == own
        assert check.compared == () and not check.passed
        # One event the first two reasons leave: the floor is one, and none was compared.
        assert (check.n_eligible, check.floor) == (1, 1)
        assert math.isnan(check.pipeline_composite)

    def test_the_recipe_is_read_before_the_days(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        absent = _DAY + timedelta(days=30)
        other = _event(
            9, recipe=UNSUPPORTED_RECIPE, windows=((absent, absent + timedelta(seconds=9)),)
        )
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.RECIPE_NOT_IMPLEMENTED)]

    def test_out_of_bound_trials_are_removed_as_gcp_removes_them(self, tmp_path: Path) -> None:
        """§11's reproduction follows GCP's procedure, which nulls a trial 45 or more from the
        mean; the analysis retains it (§4.2)."""
        start = _DAY + timedelta(hours=1)
        values = np.random.default_rng(3).binomial(200, 0.5, size=(40, 3)).astype(np.float64)
        rows = _trial_rows(start, values)
        rows[0]["trial_sum"] = 150.0
        rows[0]["out_of_bound"] = True
        _write_year(tmp_path, 2003, rows)
        event = _event(1, windows=((start, start + timedelta(seconds=39)),))
        registry = EventRegistry(events=(event,))
        table = _published({1: 0.0}, registry)
        record = replace(
            check_published_record(table, registry, NO_DIFFERENCES),
            composition=Composition.STOUFFER,
        )
        check = check_pipeline_against_published(
            tmp_path, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
        )
        removed = values.copy()
        removed[0, 0] = np.nan
        z = (removed - 100.0) / math.sqrt(50.0)
        per_second = np.nansum(z, axis=1) / np.sqrt(np.sum(~np.isnan(z), axis=1))
        expected = float(stats.norm.isf(stats.chi2.sf(float((per_second**2).sum()), 40)))
        retained = values.copy()
        retained[0, 0] = 150.0
        assert abs(expected - _recipe_1_z_by_hand(retained)) > 0.5, "the arms must differ here"
        assert check.compared[0].pipeline_z == pytest.approx(expected, abs=1e-9)

    def test_a_record_with_no_composition_cannot_be_compared_by(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        registry, table = archive.registry(), _published(dict(archive.hand_z))
        record = check_published_record(table, registry, NO_DIFFERENCES)
        assert record.composition is None
        with pytest.raises(ValueError):
            check_pipeline_against_published(
                archive.dir, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
            )

    def test_a_record_from_another_registry_or_table_is_refused(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        registry, table = archive.registry(), _published(dict(archive.hand_z))
        record = replace(
            check_published_record(table, registry, NO_DIFFERENCES),
            composition=Composition.STOUFFER,
        )
        fewer = EventRegistry(events=tuple(archive.events[:3]))
        with pytest.raises(ValueError):
            check_pipeline_against_published(
                archive.dir, fewer, table, record, days_not_held=NO_DAYS_NOT_HELD
            )
        with pytest.raises(ValueError):
            check_pipeline_against_published(
                archive.dir,
                registry,
                _published({1: 0.0}),
                record,
                days_not_held=NO_DAYS_NOT_HELD,
            )


class TestTheDaysAnEventTouches:
    def test_a_window_inside_one_day_touches_that_day(self) -> None:
        event = _event(1, windows=((_DAY, _DAY + timedelta(hours=23, minutes=59, seconds=59)),))
        assert event_days(event) == {date(2003, 6, 10)}

    def test_both_ends_are_included(self) -> None:
        """The loader reads a window's last second, so a window ending at midnight reads the
        first second of the next day."""
        event = _event(1, windows=((_DAY, _DAY + timedelta(days=1)),))
        assert event_days(event) == {date(2003, 6, 10), date(2003, 6, 11)}

    def test_every_day_between_the_ends_is_touched(self) -> None:
        event = _event(1, windows=((_DAY + timedelta(hours=22), _DAY + timedelta(days=3)),))
        assert event_days(event) == {date(2003, 6, 10 + k) for k in range(4)}

    def test_the_days_of_every_window_are_united(self) -> None:
        later = _DAY + timedelta(days=5)
        event = _event(
            1, windows=((_DAY, _DAY + timedelta(seconds=9)), (later, later + timedelta(seconds=9)))
        )
        assert event_days(event) == {date(2003, 6, 10), date(2003, 6, 15)}

    def test_the_day_is_the_utc_day_whatever_zone_the_window_is_written_in(self) -> None:
        plus_five = timezone(timedelta(hours=5))
        start = datetime(2003, 6, 11, 2, 0, tzinfo=plus_five)  # 21:00 UTC on the 10th
        event = _event(1, windows=((start, start + timedelta(minutes=10)),))
        assert event_days(event) == {date(2003, 6, 10)}

    def test_an_event_without_windows_touches_no_day(self) -> None:
        assert event_days(_event(1, windows=())) == frozenset()


class TestTheDaysTheArchiveHolds:
    def test_a_day_is_held_when_it_has_a_row(self, tmp_path: Path) -> None:
        rows = _trial_rows(
            _DAY + timedelta(hours=23, minutes=59, seconds=58), np.full((4, 1), 100.0), (1,)
        )
        rows += _trial_rows(_DAY + timedelta(days=5), np.full((1, 1), 100.0), (1,))
        _write_year(tmp_path, 2003, rows)
        # Four seconds from 23:59:58 run into the 11th; the 12th to the 14th have no row.
        assert archive_days_held(tmp_path, [2003]) == {
            date(2003, 6, 10),
            date(2003, 6, 11),
            date(2003, 6, 15),
        }

    def test_a_day_of_null_rows_is_held(self, tmp_path: Path) -> None:
        _write_year(tmp_path, 2003, _trial_rows(_DAY, np.full((3, 2), np.nan), (1, 28)))
        assert archive_days_held(tmp_path, [2003]) == {date(2003, 6, 10)}

    def test_a_year_with_no_file_holds_nothing(self, tmp_path: Path) -> None:
        _write_year(tmp_path, 2003, _trial_rows(_DAY, np.full((1, 1), 100.0), (1,)))
        assert archive_days_held(tmp_path, [2004]) == frozenset()
        assert archive_days_held(tmp_path, [2003, 2004]) == {date(2003, 6, 10)}

    def test_only_the_years_asked_for_are_read(self, tmp_path: Path) -> None:
        _write_year(tmp_path, 2003, _trial_rows(_DAY, np.full((1, 1), 100.0), (1,)))
        other = datetime(2004, 2, 2, tzinfo=UTC)
        _write_year(tmp_path, 2004, _trial_rows(other, np.full((1, 1), 100.0), (1,)))
        assert archive_days_held(tmp_path, [2004]) == {date(2004, 2, 2)}

    def test_every_row_group_is_read(self, tmp_path: Path) -> None:
        """A file the cleaner writes has a row group or more a day; reading only the first would
        hold one day."""
        rows: list[dict[str, object]] = []
        for k in range(6):
            rows += _trial_rows(_DAY + timedelta(days=k), np.full((5, 2), 100.0), (1, 28))
        _write_year(tmp_path, 2003, rows, row_group_size=7)
        assert pq.ParquetFile(tmp_path / "2003.parquet").num_row_groups > 6
        assert archive_days_held(tmp_path, [2003]) == {date(2003, 6, 10 + k) for k in range(6)}


# ---------------------------------------------------------------------------
# Both checks
# ---------------------------------------------------------------------------


def _full_scenario(
    tmp_path: Path, *, total: float = PUBLISHED_TOTAL_Z, pipeline_offset: float = 0.0
) -> tuple[_Archive, EventRegistry, PublishedResults]:
    """500 accepted events whose published values compose to ``total`` by ΣZ/√n.

    Events 1-4 are in the archive, their published values the hand Z less ``pipeline_offset``.
    Events 5-490 fall on days the archive does not hold and 491-500 use a recipe the pipeline does
    not implement. The 496 values the pipeline never sees are shifted to set the total.
    """
    archive = _Archive(tmp_path)
    others = [_event(i) for i in range(5, 491)]
    others += [_event(i, recipe=UNSUPPORTED_RECIPE) for i in range(491, 501)]
    published = {i: z - pipeline_offset for i, z in archive.hand_z.items()}
    rest = np.random.default_rng(21).standard_normal(496)
    shortfall = total * math.sqrt(500) - sum(published.values()) - float(rest.sum())
    rest = rest + shortfall / rest.size
    published |= dict(zip(range(5, 501), rest.tolist(), strict=True))
    registry = archive.registry(*others)
    return archive, registry, _published(published, registry)


class TestBothChecks:
    """§11: "Reproduced means that two checks both pass"."""

    def test_reproduced_when_both_pass(self, tmp_path: Path) -> None:
        archive, registry, table = _full_scenario(tmp_path)
        result = reproduce_published_result(
            archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
        )
        assert result.published_record.passed
        assert result.pipeline is not None and result.pipeline.passed
        assert result.reproduced
        assert [c.event_id for c in result.pipeline.compared] == [1, 2, 3, 4]
        assert len(result.pipeline.left_out) == 496
        reasons = dict(_reasons(result.pipeline))
        assert set(reasons) == set(range(5, 501))
        assert {reasons[i] for i in range(5, 491)} == {LeaveOutReason.DAY_NOT_HELD}
        assert {reasons[i] for i in range(491, 501)} == {LeaveOutReason.RECIPE_NOT_IMPLEMENTED}
        # The first two reasons leave four events, all compared: the floor is four.
        assert (result.pipeline.n_eligible, result.pipeline.floor) == (4, 4)

    def test_not_reproduced_when_the_pipeline_misses_the_published_composite(
        self, tmp_path: Path
    ) -> None:
        archive, registry, table = _full_scenario(tmp_path, pipeline_offset=0.05)
        result = reproduce_published_result(
            archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
        )
        assert result.published_record.passed
        assert result.pipeline is not None and not result.pipeline.passed
        assert not result.reproduced

    def test_not_reproduced_when_the_published_record_does_not_compose(
        self, tmp_path: Path
    ) -> None:
        """The pipeline matches every event it computes and the record still fails: no
        composition is named, so the second check is not computed at all."""
        archive, registry, table = _full_scenario(tmp_path, total=PUBLISHED_TOTAL_Z + 0.2)
        result = reproduce_published_result(
            archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
        )
        assert not result.published_record.passed
        assert result.pipeline is None
        assert not result.reproduced

    def test_not_reproduced_on_a_wrong_count_though_the_pipeline_matches(
        self, tmp_path: Path
    ) -> None:
        """Check 2 is computed, for the diagnosis, and passes; check 1's count decides."""
        archive, registry, table = _full_scenario(tmp_path)
        fewer = EventRegistry(events=tuple(e for e in registry.events if e.id != 500))
        # Without event 500 the 499 values must still compose, so its value is put on event 499.
        values = dict(table.z_by_event)
        moved = PUBLISHED_TOTAL_Z * math.sqrt(499) - sum(
            v for i, v in values.items() if i not in (499, 500)
        )
        result = reproduce_published_result(
            archive.dir,
            fewer,
            _published({i: v for i, v in values.items() if i != 500} | {499: moved}, fewer),
            NO_DIFFERENCES,
            days_not_held=NO_DAYS_NOT_HELD,
        )
        assert result.published_record.returns_total[Composition.STOUFFER]
        assert not result.published_record.count_matches
        assert result.pipeline is not None and result.pipeline.passed
        assert not result.reproduced

    def test_the_old_gate_fails_the_same_archive_the_two_checks_pass(self, tmp_path: Path) -> None:
        """Why §11 was amended: a band on 7.31 itself is read against the events the pipeline can
        compute, four here, and fails a pipeline with no error."""
        archive, registry, table = _full_scenario(tmp_path)
        assert reproduce_published_result(
            archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
        ).reproduced
        old = reproduce_stouffer_z(processed_dir=archive.dir, registry=registry)
        assert not old.tolerance_passed


class TestTheReport:
    """§11: the events left out and every difference "are reported whatever the result"."""

    def test_the_report_is_plain_data_and_carries_both_checks(self, tmp_path: Path) -> None:
        archive, registry, table = _full_scenario(tmp_path)
        result = reproduce_published_result(
            archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
        )
        report = json.loads(json.dumps(reproduction_report(result)))
        assert report["reproduced"] is True
        record = report["published_record"]
        assert record["count"] == 500 and record["expected_count"] == 500
        assert record["total"] == 7.31 and record["band"] == 0.002
        assert record["composition"] == "stouffer"
        assert record["returns_total"]["stouffer"] is True
        assert record["composites"]["stouffer"] == pytest.approx(7.31, abs=1e-9)
        pipeline = report["pipeline"]
        assert pipeline["band"] == 0.05 and pipeline["n_compared"] == 4
        assert [row["event_id"] for row in pipeline["compared"]] == [1, 2, 3, 4]
        assert pipeline["compared"][0]["pipeline_z"] == pytest.approx(archive.hand_z[1], abs=1e-9)
        assert pipeline["compared"][0]["recipe_kind"] == "RECIPE_1"
        assert len(pipeline["left_out"]) == 496
        assert pipeline["left_out"][-1] == {
            "event_id": 500,
            "reason_class": "recipe_not_implemented",
            "reason": f"recipe not implemented: {UNSUPPORTED_RECIPE!r}",
        }
        assert pipeline["within_band"] is True
        assert (pipeline["n_eligible"], pipeline["floor_percent"], pipeline["floor"]) == (4, 95, 4)
        assert pipeline["days_not_held_sha256"] == NO_DAYS_NOT_HELD.sha256
        assert record["same_event"] == {
            "rule": {"min_word": 3, "prefix": 4, "slack_days": 1},
            "pairs_on_both": 500,
            "pairs_on_one": 0,
            "failures": [],
        }

    def test_a_failing_result_reports_the_same_fields(self, tmp_path: Path) -> None:
        archive, registry, table = _full_scenario(tmp_path)
        passing = reproduction_report(
            reproduce_published_result(
                archive.dir, registry, table, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
            )
        )
        _, registry_b, table_b = _full_scenario(tmp_path, pipeline_offset=0.05)
        failing = reproduction_report(
            reproduce_published_result(
                archive.dir, registry_b, table_b, NO_DIFFERENCES, days_not_held=NO_DAYS_NOT_HELD
            )
        )
        assert failing["reproduced"] is False
        assert passing.keys() == failing.keys()
        for key in ("published_record", "pipeline"):
            a, b = passing[key], failing[key]
            assert isinstance(a, dict) and isinstance(b, dict)
            assert a.keys() == b.keys()
        pipeline = failing["pipeline"]
        assert isinstance(pipeline, dict)
        assert len(pipeline["compared"]) == 4 and len(pipeline["left_out"]) == 496

    def test_a_result_with_no_second_check_says_so_and_still_serialises(self) -> None:
        record = check_published_record(
            _published({}), EventRegistry(events=(_event(1),)), NO_DIFFERENCES
        )
        report = reproduction_report(Phase1Reproduction(published_record=record, pipeline=None))
        assert report["pipeline"] is None and report["reproduced"] is False
        published_record = report["published_record"]
        assert isinstance(published_record, dict)
        # A composite of no events is NaN, which JSON has no word for.
        assert published_record["composites"] == {"stouffer": None, "chi2_600": None}
        json.dumps(report, allow_nan=False)


# ---------------------------------------------------------------------------
# Check 2's Recipe #2 events (amendment 2026-12-04, second entry)
# ---------------------------------------------------------------------------


def _r2(event_id: int, published: float, recipe: float, corrected: float) -> Recipe2Event:
    return Recipe2Event(
        event_id=event_id,
        published_z=published,
        recipe_z=recipe,
        corrected_z=corrected,
        dropped_seconds=0,
    )


class TestChooseRecipe2Formula:
    """§11: "the formula whose per-event values lie closer to GCP's published ones, by the smaller
    sum of absolute differences; where the two sums differ by less than the published values'
    rounding, 0.0005 for each event on which the formulas disagree, it uses Eq. 4.1's"
    (amendment 2026-12-08, fourth entry; until then the tie went to the recipe's)."""

    def test_the_corrected_formula_wins_when_closer_by_more_than_the_tie(self) -> None:
        choice = choose_recipe_2_formula([_r2(1, 0.0, 1.0, 1.0 - 0.0006)])
        assert choice.formula is Recipe2Formula.CORRECTED
        assert choice.tie == pytest.approx(0.0005)

    def test_the_recipes_closer_by_less_than_the_tie_is_a_tie_and_goes_to_eq_41(self) -> None:
        """Published 0: the recipe's 0.9996 is 0.0004 closer than Eq. 4.1's 1.0, less than the
        one event's 0.0005."""
        choice = choose_recipe_2_formula([_r2(1, 0.0, 1.0 - 0.0004, 1.0)])
        assert choice.recipe_sum < choice.corrected_sum
        assert choice.formula is Recipe2Formula.CORRECTED

    def test_eq_41_closer_by_less_than_the_tie_is_eq_41s_too(self) -> None:
        choice = choose_recipe_2_formula([_r2(1, 0.0, 1.0, 1.0 - 0.0004)])
        assert choice.formula is Recipe2Formula.CORRECTED

    @pytest.mark.parametrize("closer_by", [0.0006, 0.4])
    def test_the_recipes_formula_wins_when_closer_by_the_tie_or_more(
        self, closer_by: float
    ) -> None:
        choice = choose_recipe_2_formula([_r2(1, 0.0, 1.0 - closer_by, 1.0)])
        assert choice.formula is Recipe2Formula.RECIPE

    def test_formulas_that_agree_everywhere_take_eq_41s_with_no_tie(self) -> None:
        """Complete data: the formulas agree to the bit, so nothing distinguishes them and the
        sums are equal, which the tie gives to Eq. 4.1's; the composite is the same either way."""
        choice = choose_recipe_2_formula([_r2(1, 0.3, 0.2, 0.2), _r2(2, -0.1, 0.4, 0.4)])
        assert choice.formula is Recipe2Formula.CORRECTED
        assert choice.tie == 0.0
        assert choice.recipe_sum == choice.corrected_sum == pytest.approx(0.1 + 0.5)

    def test_the_tie_counts_only_the_events_on_which_the_formulas_differ(self) -> None:
        """One event agrees, one is 0.0006 closer: the tie is 0.0005, not 0.0010."""
        choice = choose_recipe_2_formula([_r2(1, 0.0, 0.2, 0.2), _r2(2, 0.0, 1.0, 1.0 - 0.0006)])
        assert choice.tie == pytest.approx(0.0005)
        assert choice.formula is Recipe2Formula.CORRECTED

    def test_differences_are_absolute(self) -> None:
        """Published 0: the recipe's −0.002 is farther than the corrected +0.001."""
        choice = choose_recipe_2_formula([_r2(1, 0.0, -0.002, 0.001)])
        assert choice.recipe_sum == pytest.approx(0.002)
        assert choice.corrected_sum == pytest.approx(0.001)
        assert choice.formula is Recipe2Formula.CORRECTED

    def test_the_events_are_reported_in_order(self) -> None:
        choice = choose_recipe_2_formula([_r2(9, 0.0, 0.1, 0.1), _r2(2, 0.0, 0.1, 0.1)])
        assert [e.event_id for e in choice.events] == [2, 9]


def _recipe_2_z_by_hand(values: np.ndarray, *, corrected: bool) -> float:
    """Recipe #2 written out on a clock-time array (``NaN`` where a second is unmeasured).

    The recipe's (``recipe.html`` step 5): each egg's 900-second block W = Σz/√900, an empty
    block W = 0; χ² = ΣW² on df = blocks × regs, the regs being the eggs that measured a second.
    Bancel and Nelson 2008's Eq. 4.1: W = Σz/√k over the block's k measured seconds, on one df
    for each block of one egg with k ≥ 1 (their Eq. 4.2). The event's Z is the normal score of
    that χ²'s p (amendment 2026-12-08, fourth entry).
    """
    z = (values - 100.0) / math.sqrt(50.0)
    n_blocks = values.shape[0] // 900
    regs = int((~np.isnan(z)).any(axis=0).sum())
    chi2, cells = 0.0, 0
    for block in range(n_blocks):
        for egg in range(values.shape[1]):
            cell = z[block * 900 : (block + 1) * 900, egg]
            measured = cell[~np.isnan(cell)]
            if measured.size == 0:
                continue
            w = measured.sum() / math.sqrt(measured.size if corrected else 900)
            chi2 += w * w
            cells += 1
    df = cells if corrected else n_blocks * regs
    return float(stats.norm.isf(stats.chi2.sf(chi2, df)))


class _ArchiveWithRecipe2(_Archive):
    """``_Archive``'s four Recipe #1 events, and one Recipe #2 event of 1,800 seconds with gaps.

    Egg 1 has no row for seconds 0–999, so its first block is empty: a cell of the recipe's
    df = 2 blocks × 2 regs = 4 and none of Eq. 4.1's 3. Egg 28 lacks 30% of its seconds at
    random. The two formulas then give different Z, which is what lets a published value choose
    between them.
    """

    R2_ID = 5

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        rng = np.random.default_rng(29)
        start = _DAY + timedelta(days=10, hours=5)
        values = rng.binomial(200, 0.5, size=(1800, 2)).astype(np.float64)
        values[0:1000, 0] = np.nan
        values[rng.random(1800) < 0.3, 1] = np.nan
        self.r2_values = values
        rows = [
            row
            for row in _trial_rows(start, np.nan_to_num(values, nan=-1.0), eggs=(1, 28))
            if row["trial_sum"] != -1.0
        ]
        event = _event(
            self.R2_ID,
            recipe="Sum Variance",
            windows=((start, start + timedelta(seconds=1799)),),
            resolution="15-min",
        )
        self.events.append(event)
        self.recipe_z = _recipe_2_z_by_hand(values, corrected=False)
        self.corrected_z = _recipe_2_z_by_hand(values, corrected=True)
        _write_year(tmp_path, 2003, self.rows + rows)


class TestCheck2ReadsRecipe2BothWays:
    """§11, check 2, through ``check_pipeline_against_published``: both formulas are computed, the
    published values choose one for every Recipe #2 event, and both are reported."""

    def test_the_fixture_separates_the_formulas(self, tmp_path: Path) -> None:
        archive = _ArchiveWithRecipe2(tmp_path)
        assert abs(archive.recipe_z - archive.corrected_z) > 0.05

    @pytest.mark.parametrize("formula", [Recipe2Formula.RECIPE, Recipe2Formula.CORRECTED])
    def test_the_published_values_choose_and_the_composite_uses_the_choice(
        self, tmp_path: Path, formula: Recipe2Formula
    ) -> None:
        archive = _ArchiveWithRecipe2(tmp_path)
        chosen = archive.corrected_z if formula is Recipe2Formula.CORRECTED else archive.recipe_z
        published = dict(archive.hand_z) | {archive.R2_ID: chosen}
        check = _second_check(archive, published)

        assert check.recipe_2 is not None
        assert check.recipe_2.formula is formula
        (event,) = check.recipe_2.events
        assert event.recipe_z == pytest.approx(archive.recipe_z, abs=1e-9)
        assert event.corrected_z == pytest.approx(archive.corrected_z, abs=1e-9)
        by_id = {c.event_id: c for c in check.compared}
        assert by_id[archive.R2_ID].pipeline_z == pytest.approx(chosen, abs=1e-9)
        assert by_id[archive.R2_ID].recipe_kind is RecipeKind.RECIPE_2
        for event_id, z in archive.hand_z.items():
            assert by_id[event_id].pipeline_z == pytest.approx(z, abs=1e-9)
        hand = np.array([*(archive.hand_z[i] for i in (1, 2, 3, 4)), chosen])
        assert check.pipeline_composite == pytest.approx(_stouffer_by_definition(hand), abs=1e-9)
        assert check.passed

    def test_the_chi2_composite_uses_the_choice_too(self, tmp_path: Path) -> None:
        archive = _ArchiveWithRecipe2(tmp_path)
        published = dict(archive.hand_z) | {archive.R2_ID: archive.corrected_z}
        check = _second_check(archive, published, composition=Composition.CHI2_600)
        assert check.recipe_2 is not None
        assert check.recipe_2.formula is Recipe2Formula.CORRECTED
        hand = np.array([*(archive.hand_z[i] for i in (1, 2, 3, 4)), archive.corrected_z])
        assert check.pipeline_composite == pytest.approx(
            _chi2_composite_by_definition(hand), abs=1e-9
        )

    def test_no_recipe_2_event_reports_no_choice(self, tmp_path: Path) -> None:
        archive = _Archive(tmp_path)
        check = _second_check(archive, dict(archive.hand_z))
        assert check.recipe_2 is None

    def test_the_report_carries_both_formulas(self, tmp_path: Path) -> None:
        archive = _ArchiveWithRecipe2(tmp_path)
        published = dict(archive.hand_z) | {archive.R2_ID: archive.recipe_z}
        registry = archive.registry()
        table = _published(published, registry)
        record = replace(
            check_published_record(table, registry, NO_DIFFERENCES),
            composition=Composition.STOUFFER,
        )
        check = check_pipeline_against_published(
            archive.dir, registry, table, record, days_not_held=NO_DAYS_NOT_HELD
        )
        report = reproduction_report(Phase1Reproduction(published_record=record, pipeline=check))
        pipeline = report["pipeline"]
        assert isinstance(pipeline, dict)
        block = pipeline["recipe_2"]
        assert isinstance(block, dict)
        assert block["formula"] == "recipe"
        (event,) = block["events"]
        assert event["event_id"] == archive.R2_ID
        assert event["recipe_z"] == pytest.approx(archive.recipe_z, abs=1e-9)
        assert event["corrected_z"] == pytest.approx(archive.corrected_z, abs=1e-9)
        assert event["published_z"] == archive.recipe_z
        assert (event["recipe_df"], event["corrected_df"]) == (4, 3)
        json.dumps(report, allow_nan=False)


# ---------------------------------------------------------------------------
# Check 1's same-event rule (amendment 2026-12-08, fifth entry)
# ---------------------------------------------------------------------------


def _on(event_id: int, day: date, description: str) -> EventRecord:
    """An accepted event of one hour at noon UTC on ``day``."""
    start = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    return _event(event_id, windows=((start, start + timedelta(hours=1)),), description=description)


class TestTheSameEventRule:
    """§11, check 1, as amended 2026-12-08 (fifth entry), quoted in each test.

    Oracle: the rule's text, applied by hand to rows and events written here. The scene is the
    pinned pages' renumbering in small, with the titles the amendment quotes for row 345 and
    registry 346 ("Internat Peace Day" against "International Day of Peace"); the other titles
    and every date are invented.
    """

    EVENTS = (
        _on(344, date(2010, 9, 11), "Earthdance 2010"),
        _on(345, date(2010, 9, 20), "Astrological Moment III.1"),
        _on(346, date(2010, 9, 21), "International Day of Peace"),
        _on(347, date(2010, 10, 16), "Harvest Festival"),
    )
    ROWS = (
        PublishedRow(344, "Astrological Moment III", False, date(2010, 9, 20), date(2010, 9, 20)),
        PublishedRow(345, "Internat Peace Day", False, date(2010, 9, 21), date(2010, 9, 21)),
        PublishedRow(346, "Harvest Festival", False, date(2010, 10, 16), date(2010, 10, 16)),
        PublishedRow(347, "Chilean Miners Rescued", False, date(2010, 10, 13), date(2010, 10, 13)),
        PublishedRow(508, "Internat Peace Day 2015", False, date(2015, 9, 21), date(2015, 9, 21)),
    )

    def _table(self, *extra: PublishedRow) -> PublishedResults:
        rows = {row.number: row for row in (*self.ROWS, *extra)}
        return PublishedResults(
            z_by_event=dict.fromkeys(rows, 0.5),
            events_without_z=(),
            unreadable_rows=(),
            sha256=_SNAPSHOT,
            rows=rows,
        )

    def _read(
        self,
        *extra: PublishedRow,
        renumbered: dict[int, int] | None = None,
        table_only: set[int] | frozenset[int] = frozenset(),
        without_value: set[int] | frozenset[int] = frozenset(),
    ) -> reproduction.SameEventReading:
        table = self._table(*extra)
        correspondence = _correspondence(
            table, renumbered=renumbered, table_only=table_only, without_value=without_value
        )
        return same_event_reading(table, {e.id: e for e in self.EVENTS}, correspondence)

    #: The committed correspondence's shape: the table's 344 to 346 are the registry's 345 to
    #: 347, its 347 and 508 have no registry row, and the registry's 344 has no value.
    PINNED: ClassVar[dict[str, object]] = {
        "renumbered": {344: 345, 345: 346, 346: 347},
        "table_only": {347, 508},
        "without_value": {344},
    }

    def test_the_rule_passes_the_correspondence_that_names_every_difference(self) -> None:
        reading = self._read(**self.PINNED)  # type: ignore[arg-type]
        assert reading.failures == ()
        assert (reading.pairs_on_both, reading.pairs_on_one) == (3, 0)

    def test_number_for_number_it_flags_exactly_the_rows_named(self) -> None:
        """The amendment: "read number for number it flags exactly the five rows the
        correspondence names"; on the pinned pages, B2: "rows 344, 346 and 347 (neither); 345
        (one only, while unclaimed 346 agrees on both); 508 (no registry event)". By hand: row
        345 agrees with registry 345 on date only (21 September against 20), and registry 346,
        read by row 346 with which it agrees on neither, agrees with row 345 on both."""
        kinds = SameEventFailureKind
        assert self._read().failures == (
            reproduction.SameEventFailure(kinds.NEITHER, 344, 344),
            reproduction.SameEventFailure(kinds.RIVAL, 345, 345, (346,)),
            reproduction.SameEventFailure(kinds.NEITHER, 346, 346),
            reproduction.SameEventFailure(kinds.NEITHER, 347, 347),
            reproduction.SameEventFailure(kinds.NO_ACCEPTED_EVENT, 508, 508),
        )

    def test_row_345_read_as_its_own_number_fails_by_the_rival_clause(self) -> None:
        """The amendment: "The rival clause is what catches row 345 ... Either one passes
        everything through the correspondence, but misses row 345 number for number". Name the
        other rows' differences and read 345 as its own number: the row fails by the rival
        clause alone, and registry 346 is then read by no row."""
        reading = self._read(
            renumbered={344: 345, 346: 347}, table_only={347, 508}, without_value={344}
        )
        assert reading.failures == (
            reproduction.SameEventFailure(SameEventFailureKind.RIVAL, 345, 345, (346,)),
            reproduction.SameEventFailure(SameEventFailureKind.UNREAD, None, 346),
        )

    def test_a_rival_read_by_a_row_it_agrees_with_on_both_does_not_fail_a_one_only_pair(
        self,
    ) -> None:
        """ "... and is not itself read by a row it agrees with on both": a second row read as
        registry 346, agreeing with it on both, claims it."""
        twin = PublishedRow(900, "Day of Peace", False, date(2010, 9, 21), date(2010, 9, 21))
        reading = self._read(
            twin,
            renumbered={344: 345, 346: 347, 900: 346},
            table_only={347, 508},
            without_value={344},
        )
        assert reading.failures == ()
        assert (reading.pairs_on_both, reading.pairs_on_one) == (3, 1)

    def test_each_renumbering_left_out_fails(self) -> None:
        """B5: "the pinned one less" each renumbering fails."""
        for left_out in (344, 345, 346):
            renumbered = {k: v for k, v in {344: 345, 345: 346, 346: 347}.items() if k != left_out}
            reading = self._read(renumbered=renumbered, table_only={347, 508}, without_value={344})
            assert reading.failures, left_out

    def test_a_row_named_as_having_no_registry_row_fails_on_an_unread_event(self) -> None:
        """ "A row named as having no registry row fails when such an unread event agrees with
        it on both." Row 345 named so, registry 346 named as having no value: both clauses that
        read 346 against row 345 fail."""
        reading = self._read(
            renumbered={344: 345, 346: 347},
            table_only={345, 347, 508},
            without_value={344, 346},
        )
        assert reading.failures == (
            reproduction.SameEventFailure(SameEventFailureKind.TABLE_ONLY_RIVAL, 345, None, (346,)),
            reproduction.SameEventFailure(
                SameEventFailureKind.NAMED_WITHOUT_VALUE_HAS_ROW, None, 346, (345,)
            ),
        )

    def test_an_event_named_as_having_no_value_fails_when_a_row_agrees_on_both(self) -> None:
        """ "An event named as having no published value fails when any row agrees with it on
        both.\""""
        reading = self._read(
            renumbered={344: 345, 345: 346, 346: 347},
            table_only={347, 508},
            without_value={344, 346},
        )
        assert reading.failures == (
            reproduction.SameEventFailure(
                SameEventFailureKind.NAMED_WITHOUT_VALUE_HAS_ROW, None, 346, (345,)
            ),
        )

    def test_every_accepted_event_must_be_read_or_named(self) -> None:
        """ "Every accepted event must be read by a row or named.\""""
        reading = self._read(renumbered={344: 345, 345: 346, 346: 347}, table_only={347, 508})
        assert reading.failures == (
            reproduction.SameEventFailure(SameEventFailureKind.UNREAD, None, 344),
        )

    @pytest.mark.parametrize("starred", [True, False])
    def test_a_starred_row_is_not_read(self, starred: bool) -> None:
        """§11: "GCP's 500 are the table's rows without an asterisk"; the rule reads those.
        Row 600, alike to registry 347 and with no registry row of its own, fails only
        unstarred."""
        extra = PublishedRow(
            600, "Harvest Festival", starred, date(2010, 10, 16), date(2010, 10, 16)
        )
        reading = self._read(extra, **self.PINNED)  # type: ignore[arg-type]
        expected = (
            ()
            if starred
            else (reproduction.SameEventFailure(SameEventFailureKind.NO_ACCEPTED_EVENT, 600, 600),)
        )
        assert reading.failures == expected

    def test_a_row_without_a_value_is_read(self) -> None:
        """A row the table gives no value for is one of its rows too, and is read."""
        table = PublishedResults(
            z_by_event={},
            events_without_z=(9,),
            unreadable_rows=(),
            rows={9: PublishedRow(9, "Solar Eclipse", False, date(2006, 3, 29), date(2006, 3, 29))},
        )
        accepted = {9: _on(9, date(2001, 1, 1), "Winter Solstice")}
        reading = same_event_reading(table, accepted, NO_DIFFERENCES)
        assert reading.failures == (
            reproduction.SameEventFailure(SameEventFailureKind.NEITHER, 9, 9),
        )

    def test_a_value_without_a_row_cannot_be_read(self) -> None:
        table = PublishedResults(z_by_event={1: 0.5}, events_without_z=(), unreadable_rows=())
        with pytest.raises(ValueError):
            same_event_reading(table, {1: _event(1)}, NO_DIFFERENCES)

    def test_a_row_the_correspondence_names_without_a_row_cannot_be_read(self) -> None:
        table = self._table()
        rows = {n: r for n, r in table.rows.items() if n != 508}
        z = {n: v for n, v in table.z_by_event.items() if n != 508}
        thin = replace(table, rows=rows, z_by_event=z)
        correspondence = _correspondence(thin, table_only={508})
        with pytest.raises(ValueError):
            same_event_reading(thin, {e.id: e for e in self.EVENTS}, correspondence)


class TestAgreement:
    """The rule's two agreements, by the text: "a word being a run of three or more letters, with
    case and apostrophes ignored"; "a word of four letters or more begins a longer word of the
    other"; "read as UTC days, come within one day of each other"."""

    @pytest.mark.parametrize(
        ("text", "words"),
        [
            ("Internat Peace Day", {"internat", "peace", "day"}),
            ("Astrological Moment III.1", {"astrological", "moment", "iii"}),
            ("William & Catherine's Wedding", {"william", "catherines", "wedding"}),
            ("UN 9/11 Day", {"day"}),
            ("New Year\u2019s Eve", {"new", "years", "eve"}),
        ],
    )
    def test_a_title_is_its_runs_of_three_letters_or_more(self, text: str, words: set[str]) -> None:
        assert reproduction.title_words(text) == words

    @pytest.mark.parametrize(
        ("row_title", "event_title", "agree"),
        [
            ("Internat Peace Day", "International Day of Peace", True),  # equal words
            ("Internat Moment", "International Solstice", True),  # 8 letters begin 13
            ("Int Moment", "International Solstice", False),  # a word of three begins none
            ("Peac Rally", "Peace March", True),  # four letters begin a longer word
            ("Pea Rally", "Peace March", False),  # three do not
            ("Earthdance", "Earth Day", True),  # the event's word begins the row's
            ("Royal Wedding", "William & Catherine", False),
        ],
    )
    def test_titles_agree_on_a_shared_word_or_a_prefix_of_four(
        self, row_title: str, event_title: str, agree: bool
    ) -> None:
        row = PublishedRow(1, row_title, False, date(2001, 1, 1), date(2001, 1, 1))
        event = _on(1, date(2001, 1, 1), event_title)
        assert reproduction.agree_on_title(row, event) is agree

    @pytest.mark.parametrize(
        ("offset", "agree"), [(-2, False), (-1, True), (0, True), (1, True), (2, False)]
    )
    def test_dates_agree_within_one_day(self, offset: int, agree: bool) -> None:
        day = date(2010, 9, 20) + timedelta(days=offset)
        row = PublishedRow(1, "x", False, day, day)
        assert reproduction.agree_on_date(row, _on(1, date(2010, 9, 20), "x")) is agree

    def test_a_timeframe_of_several_days_agrees_with_a_window_inside_it(self) -> None:
        row = PublishedRow(1, "x", False, date(2010, 9, 1), date(2010, 9, 30))
        assert reproduction.agree_on_date(row, _on(1, date(2010, 9, 20), "x"))

    def test_the_windows_are_read_as_utc_days(self) -> None:
        """22:00 at UTC−5 on 20 September is 03:00 UTC on the 21st: a row dated the 22nd is
        one UTC day away, and two local days."""
        local = timezone(timedelta(hours=-5))
        start = datetime(2010, 9, 20, 22, tzinfo=local)
        event = _event(1, windows=((start, start + timedelta(hours=1)),))
        row = PublishedRow(1, "x", False, date(2010, 9, 22), date(2010, 9, 22))
        assert reproduction.agree_on_date(row, event)

    def test_an_event_without_a_window_agrees_with_no_date(self) -> None:
        row = PublishedRow(1, "x", False, date(2001, 1, 2), date(2001, 1, 2))
        assert not reproduction.agree_on_date(row, _event(1, windows=()))

    def test_the_rules_settings_are_the_amendments(self) -> None:
        assert (SAME_EVENT_MIN_WORD, SAME_EVENT_PREFIX, SAME_EVENT_SLACK_DAYS) == (3, 4, 1)


def _letters(i: int) -> str:
    """A four-letter word of its own for each ``i`` below 26³: no two share a word or a prefix."""
    a, rest = divmod(i, 26 * 26)
    b, c = divmod(rest, 26)
    return "q" + "".join(chr(ord("a") + d) for d in (a, b, c))


class TestCheck1ReadsTheSameEventRule:
    """Through ``check_published_record``: the amendment's finding, "A correspondence naming none
    of the three passed, and so did one swapping rows 400 and 401", on 500 events of distinct
    titles three days apart."""

    @staticmethod
    def _inputs() -> tuple[PublishedResults, EventRegistry]:
        values = _with_stouffer(_draws(seed=1), PUBLISHED_TOTAL_Z)
        events = tuple(
            _on(i, date(2001, 1, 1) + timedelta(days=3 * i), _letters(i)) for i in range(1, 501)
        )
        registry = EventRegistry(events=events)
        table = _pinned(dict(zip(range(1, 501), values.tolist(), strict=True)), registry=registry)
        return table, registry

    def test_the_pages_read_number_for_number_pass(self) -> None:
        table, registry = self._inputs()
        check = check_published_record(table, registry, _correspondence(table))
        assert check.passed and check.same_event.failures == ()
        assert check.same_event.pairs_on_both == 500

    def test_a_correspondence_swapping_two_rows_fails(self) -> None:
        table, registry = self._inputs()
        swapped = _correspondence(table, renumbered={400: 401, 401: 400})
        check = check_published_record(table, registry, swapped)
        # The swap moves no value out of the composite: every other condition holds.
        assert check.count_matches and check.composition is Composition.STOUFFER
        assert {(f.kind, f.row) for f in check.same_event.failures} == {
            (SameEventFailureKind.NEITHER, 400),
            (SameEventFailureKind.NEITHER, 401),
        }
        assert not check.passed
        report = reproduction_report(Phase1Reproduction(published_record=check, pipeline=None))
        published_record = report["published_record"]
        assert isinstance(published_record, dict)
        same_event = published_record["same_event"]
        assert isinstance(same_event, dict)
        assert same_event["failures"] == [
            {"kind": "neither", "row": 400, "event": 401, "others": []},
            {"kind": "neither", "row": 401, "event": 400, "others": []},
        ]


# ---------------------------------------------------------------------------
# Check 2's three reasons and its floor (amendment 2026-12-08, third entry)
# ---------------------------------------------------------------------------


class TestCheck2sThreeReasons:
    """§11, check 2: "An event is left out, with its reason, for one of three reasons, each read
    from the registry's labels or the archive's coverage and none from a value"."""

    @pytest.mark.parametrize(
        ("recipe", "resolution", "left_out"),
        [
            (UNSUPPORTED_RECIPE, "1-sec", True),  # "a recipe the pipeline does not implement"
            ("Sig Avg Stouffer Z Meanshift", "1-sec", True),  # "contains 'Sig Avg'"
            ("Stouffer Z Sig Avg 10 15-min Epochs", "1-sec", True),
            ("stouffer z SIG AVG 10 15-min epochs", "1-sec", True),
            ("Negative Stouffer Z", "1-sec", True),
            (RECIPE_1, "1-min", True),  # "not the block its recipe is computed at"
            (RECIPE_1, "15-min", True),
            ("Sum Variance", "1-sec", True),
            ("Sum Variance", "1-hour", True),
            (RECIPE_1, "1-sec", False),
            ("Stouffer Z", "1-sec", False),
            ("Sum Variance", "15-min", False),
            ("Sum Variance (Sum block Z²)", "15-min", False),
        ],
    )
    def test_reason_i_is_read_from_the_recipe_and_resolution_cells(
        self, recipe: str, resolution: str, left_out: bool
    ) -> None:
        event = _event(1, recipe=recipe, resolution=resolution)
        assert (recipe_not_implemented(event) is not None) is left_out

    @pytest.mark.parametrize(
        ("recipe", "resolution"),
        [
            ("Sig Avg Stouffer Z Meanshift", "1-sec"),
            ("Negative Stouffer Z", "1-sec"),
            (RECIPE_1, "1-min"),
        ],
    )
    def test_reason_i_leaves_out_an_event_the_archive_could_compute(
        self, tmp_path: Path, recipe: str, resolution: str
    ) -> None:
        """Each label routes to a recipe the pipeline computes, and the event's window is one
        the archive holds: until 2026-12-08 it was compared, on a statistic GCP did not compute
        it by."""
        archive = _Archive(tmp_path)
        other = _event(9, recipe=recipe, resolution=resolution, windows=archive.events[0].windows)
        check = _second_check(archive, dict(archive.hand_z) | {9: 4.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.RECIPE_NOT_IMPLEMENTED)]
        assert [c.event_id for c in check.compared] == [1, 2, 3, 4]

    def test_reason_ii_reads_the_record_of_the_days_not_held(self, tmp_path: Path) -> None:
        """ "a day of its window is one the cleaned archive does not hold, one §4.1 records as
        not held or ...": a day the record lists is not held, though the archive has rows for
        it."""
        archive = _Archive(tmp_path)
        day = archive.events[3].windows[0][0].date()
        assert day in archive_days_held(tmp_path, [day.year])
        record = parse_days_not_held(
            f"day,outcome,seen,evidence\n{day.isoformat()},absent,2026-11-07,HTTP 404\n".encode()
        )
        check = _second_check(archive, dict(archive.hand_z), days_not_held=record)
        assert _reasons(check) == [(4, LeaveOutReason.DAY_NOT_HELD)]
        assert day.isoformat() in check.left_out[0].why
        assert check.days_not_held_sha256 == record.sha256
        assert (check.n_eligible, check.floor) == (3, 3)

    def test_reason_ii_reads_the_four_days_gcps_procedure_removes(self, tmp_path: Path) -> None:
        """ "... or one of the four days GCP's procedure removes (1998-08-05 to 1998-08-08)": the
        archive holds rows for 1998-08-06 here, and the event is still left out."""
        start = datetime(1998, 8, 6, 12, tzinfo=UTC)
        values = np.random.default_rng(5).binomial(200, 0.5, size=(40, 3)).astype(np.float64)
        _write_year(tmp_path, 1998, _trial_rows(start, values))
        archive = _Archive(tmp_path)
        other = _event(9, windows=((start, start + timedelta(seconds=39)),))
        assert date(1998, 8, 6) in archive_days_held(tmp_path, [1998])
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, other)
        assert _reasons(check) == [(9, LeaveOutReason.DAY_NOT_HELD)]
        assert "1998-08-06" in check.left_out[0].why

    def test_reason_ii_is_read_before_reason_iii(self, tmp_path: Path) -> None:
        """An event on a listed day whose values are all removed is left out for the day, and
        so outside the floor's count."""
        start = _DAY + timedelta(days=20)
        archive = _Archive(tmp_path)
        _write_year(tmp_path, 2003, archive.rows + _trial_rows(start, np.full((30, 3), np.nan)))
        other = _event(9, windows=((start, start + timedelta(seconds=29)),))
        record = parse_days_not_held(
            f"day,outcome,seen,evidence\n{start.date()},unreadable,2026-11-07,46 bytes\n".encode()
        )
        check = _second_check(archive, dict(archive.hand_z) | {9: 0.0}, other, days_not_held=record)
        assert _reasons(check) == [(9, LeaveOutReason.DAY_NOT_HELD)]
        assert check.n_eligible == 4


class TestCheck2sFloor:
    """§11, check 2: "At least 95% of the events the first two reasons leave, rounded up, must be
    compared, so that the third cannot hollow out the check: 423 of 445 on the snapshot ... fewer
    fails the check"."""

    def test_the_floor_is_95_percent_rounded_up(self) -> None:
        """Oracle: the ceiling in exact rationals, and the snapshot's 423 of 445."""
        assert PIPELINE_FLOOR_PERCENT == 95
        assert pipeline_floor(445) == 423
        for n in range(1001):
            assert pipeline_floor(n) == math.ceil(Fraction(95, 100) * n), n

    def test_a_negative_count_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pipeline_floor(-1)

    @staticmethod
    def _archive_with_masked(tmp_path: Path, n_computed: int, n_masked: int) -> _Archive:
        """``n_computed`` events the pipeline computes and ``n_masked`` on held days whose every
        value is removed, reason (iii)."""
        archive = _Archive(tmp_path, n_events=n_computed)
        rows = list(archive.rows)
        for k in range(n_masked):
            start = _DAY + timedelta(days=40 + k)
            rows += _trial_rows(start, np.full((30, 3), np.nan))
            archive.events.append(
                _event(100 + k, windows=((start, start + timedelta(seconds=29)),))
            )
        _write_year(tmp_path, 2003, rows)
        return archive

    @pytest.mark.parametrize(
        ("n_computed", "n_masked", "floor", "passes"),
        [
            (4, 0, 4, True),
            (19, 1, 19, True),  # 20 eligible: 19 is 95%
            (19, 2, 20, False),  # 21 eligible: ⌈19.95⌉ = 20
            (10, 1, 11, False),  # 11 eligible: ⌈10.45⌉ = 11, where rounding to nearest gives 10
        ],
    )
    def test_fewer_compared_than_the_floor_fails_within_the_band(
        self, tmp_path: Path, n_computed: int, n_masked: int, floor: int, passes: bool
    ) -> None:
        archive = self._archive_with_masked(tmp_path, n_computed, n_masked)
        published = dict(archive.hand_z) | {100 + k: 0.0 for k in range(n_masked)}
        check = _second_check(archive, published)
        assert len(check.compared) == n_computed
        assert (check.n_eligible, check.floor) == (n_computed + n_masked, floor)
        assert check.within_band and check.difference == pytest.approx(0.0, abs=1e-9)
        assert check.passed is passes
