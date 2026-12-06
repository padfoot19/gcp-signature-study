"""Tests for ``gcpsig.supervised.ledger`` — the §12.1 multiple-comparison ledger.

``s1-multiple-comparison-ledger``. Two oracles, kept apart:

- **The real document** for *which* entries the ledger holds. §12.1: "Every analysis the
  document labels exploratory, at the moment it is so labelled — the four categories named above,
  plus anything added by amendment and marked exploratory." The tests read
  ``docs/pre_registration.md`` itself — its ``*exploratory*`` headings, §7.8's supplementary
  bullets, §12.1's list of categories — never a fixture written in the shape the parser expects
  (``docs/testing_instructions.md`` §2.8). They fail when an amendment labels a new analysis
  exploratory and the ledger does not list it, and when an entry is dropped while the document
  still labels it: an entry leaves the ledger only when the document stops labelling it, which
  after lock-in is an amendment (§12.1, "No entry is promoted to confirmatory without an
  amendment").
- **Each producer's own fields** for what a built entry carries. These are transcriptions, so the
  fixtures plant distinct, recognisable values in the real result types, so that reading a
  neighbouring field (the joint test's p for D²'s, say) gives a different number and fails.

The entries the lock-in join demotes are read from :func:`assemble_reported_outcome`'s real
output, not from a hand-typed standing.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import fields, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pytest

import gcpsig.alternatives.battery_run as br
import gcpsig.alternatives.day_of_week as dow
from gcpsig.alternatives.day_of_week import DayOfWeekResult, StratumEffect
from gcpsig.alternatives.spectral_band import BandComparison, SpectralBandResult
from gcpsig.audit._text import FENCE, heading_label
from gcpsig.audit.commitments import _HEADING_NUMBER, _SECTION_HEADING
from gcpsig.controls.runners.aggregator import OUTCOME8_SET_CONTROL_ID, battery_test_key
from gcpsig.controls.runners.mask_family_validation import (
    CONTROL_ID as MASK_FAMILY_VALIDATION_CONTROL_ID,
)
from gcpsig.controls.runners.xor_ablation import CONTROL_ID as XOR_ABLATION_CONTROL_ID
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.mmd import PermutationResult
from gcpsig.network.lagged import (
    LaggedCorrelationResult,
    LaggedPeriodResult,
    ShadowComparison,
    SummaryComparison,
)
from gcpsig.network.phase5 import Phase5Diagnostics, Phase5Result, SecondMomentTest, run_phase5
from gcpsig.paths.window import Window
from gcpsig.supervised import ledger as ledger_module
from gcpsig.supervised.ledger import (
    LEDGER_ITEMS,
    NO_P_DEMOTED_OUTCOME,
    NO_P_DEMOTED_TEST,
    NO_P_EXPLORATORY_BATTERY,
    NO_P_INVERSE_IPR,
    NO_P_LEFT_OUT_TEST,
    NO_P_SUPPLEMENTARY,
    UNREAD_BATTERY_DEMOTIONS,
    UNREAD_BATTERY_RUN,
    UNREAD_UNDETERMINED_STANDING,
    Category,
    EntryState,
    LedgerEntry,
    LedgerItem,
    LedgerStatistic,
    MultipleComparisonLedger,
    Phase5LedgerValues,
    assemble_ledger,
)
from gcpsig.supervised.outcome import (
    BaseOutcome,
    GenuinenessGate,
    LockInStanding,
    ReportedOutcome,
    assemble_reported_outcome,
    attributed_standing,
)
from gcpsig.supervised.supplementary import (
    CategoryLevel1,
    EventScan,
    OriginStratification,
    PerEventContributions,
    StratumStatistic,
    SubWindowScanResult,
)

from .test_outcome_lock_in import (
    _EIGHT_AND_THIRTEEN,
    _NOT_YET_IMPLEMENTABLE,
    _inputs,
    _pattern,
    _record,
)

_PREREG = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"

#: The five §7.8 supplementaries, none of them run, and A1's period half not run; a test supplying
#: one overrides its key.
_NO_SUPPLEMENTARIES: dict[str, Any] = {
    "lagged_correlation": None,
    "lagged_correlation_period": None,
    "sub_window_scan": None,
    "per_category_level1": None,
    "per_event_distribution": None,
    "origin_type_stratification": None,
}


def _prereg() -> str:
    return FENCE.sub("", _PREREG.read_text(encoding="utf-8"))


def _sections() -> dict[str, str]:
    """The real document's sections, by number or label, as the registry gate splits them."""
    text = _prereg()
    heads = list(_SECTION_HEADING.finditer(text))
    out: dict[str, str] = {}
    for i, head in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        title = head.group("text").strip()
        number = _HEADING_NUMBER.match(title)
        out[number.group(1) if number else heading_label(title)] = text[head.start() : end]
    return out


def _items(category: Category) -> list[str]:
    return [item.label for item in LEDGER_ITEMS if item.category is category]


# ---------------------------------------------------------------------------
# Which entries: the real document
# ---------------------------------------------------------------------------


class TestTheEntriesAreTheDocuments:
    def test_section_12_1_names_the_four_categories_the_ledger_holds(self) -> None:
        """§12.1: "Several sections above consign an analysis to 'the multiple-comparison ledger'
        (…)", the parenthesis naming four categories. Each is a ledger category, by the document's
        own words, and the ledger has no other document category."""
        sentence = re.search(
            r"Several sections above consign an analysis[^(]*\(([^)]*)\)", _prereg()
        )
        assert sentence, "§12.1's opening sentence has moved"
        named = [part.strip() for part in sentence.group(1).split(", ")]
        demotions = {Category.LOCK_IN_DEMOTION, Category.BATTERY_TEST_DEMOTION}
        document_categories = [c for c in Category if c not in demotions]
        assert named == [c.value for c in document_categories]

    def test_the_battery_entries_are_the_headings_marked_exploratory(self) -> None:
        """Every heading the document marks ``— *exploratory*`` is a battery entry, by its title.
        Today's real instances are §6.9.5 to §6.9.8; §6.9.9 is marked primary and is not one."""
        marked = re.findall(r"^#{2,4} (\d+(?:\.\d+)*) (.+?) — \*exploratory\*\s*$", _prereg(), re.M)
        assert [number for number, _ in marked] == ["6.9.5", "6.9.6", "6.9.7", "6.9.8"]
        assert [
            (item.section, item.label)
            for item in LEDGER_ITEMS
            if item.category is Category.EXPLORATORY_BATTERY
        ] == marked

    def test_the_supplementaries_are_the_bullets_under_their_paragraph(self) -> None:
        """§7.8: "**Supplementary analyses (all exploratory; descriptive; do not gate any §7.4
        outcome).**", then one bullet each. The ledger's labels are the bullets' own bold words."""
        section = _sections()["7.8"]
        head = "**Supplementary analyses (all exploratory; descriptive; do not gate any §7.4 outcome).**"
        assert head in section
        block = section.split(head, 1)[1].strip().split("\n\n", 1)[0]
        bullets = re.findall(r"^- \*\*(.+?):\*\*", block, re.M)
        assert len(bullets) == len(block.splitlines()), "a bullet the pattern did not read"
        assert _items(Category.SUPPLEMENTARY) == bullets
        assert len(bullets) == 5

    def test_d2_is_labelled_where_the_ledger_says(self) -> None:
        section = _sections()["6.7"]
        assert "**Exploratory — nature of the coupling (D²).**" in section
        assert "D² is **exploratory**, sits in the multiple-comparison ledger" in section
        assert [(i.section, i.label) for i in LEDGER_ITEMS if i.category is Category.D2] == [
            ("6.7", "Nature of the coupling (D²)")
        ]

    def test_1_ipr_is_labelled_where_the_ledger_says(self) -> None:
        section = _sections()["7.8"]
        assert (
            "**leading-eigenvector inverse participation ratio** 1/IPR is logged as an "
            "*exploratory* diagnostic (multiple-comparison ledger, §12.1; gating no outcome)"
        ) in section
        assert [
            (i.section, i.label) for i in LEDGER_ITEMS if i.category is Category.INVERSE_IPR
        ] == [("7.8", "Leading-eigenvector inverse participation ratio 1/IPR")]

    def test_the_ledger_holds_eleven_entries_from_the_document(self) -> None:
        """The registry's count at the §12.1 reconciliation (2026-10-08), re-derived 2026-11-28
        from the document as it stands: 1 + 1 + 5 + 4. A change-detector over the four tests
        above (``docs/testing_instructions.md`` §5)."""
        assert len(LEDGER_ITEMS) == 11
        assert len({item.key for item in LEDGER_ITEMS}) == 11

    #: Every section of the real document that uses the word "exploratory", and what it labels.
    #: This is the derivation, executable: a section that starts using the word fails the test
    #: below until it is read and classified here.
    _CLASSIFIED: ClassVar[dict[str, str]] = {
        "3.4": "the boundary: an analysis the document does not specify is exploratory (§12's open class)",
        "5.1": "D²'s inputs, and the retired per-egg kernels; D² is labelled in §6.7",
        "6.7": "LEDGER: D²",
        "6.8": "the D² null stream in §6.8.1/§6.8.2, a calibration of the D² entry; (iv) calibrates D²",
        "6.9": "the battery preamble naming §6.9.5-§6.9.8, which are labelled in their own sections",
        "6.9.1": "§10 contingency: a primary test demoted on a calibration failure",
        "6.9.2": "§10 contingency: a primary test demoted on a calibration failure",
        "6.9.5": "LEDGER: exploratory battery test",
        "6.9.6": "LEDGER: exploratory battery test",
        "6.9.7": "LEDGER: exploratory battery test",
        "6.9.8": "LEDGER: exploratory battery test",
        "6.9.9": "§10 contingency: a primary test demoted on a power shortfall",
        "7.4": "names D² (Outcome 8) and §6.9.6 (Outcome 9); Outcome 13's history of §7.5",
        "7.5": "the exploratory interpretation of an unanticipated pattern, not an analysis",
        "7.7": "§6.9.5-§6.9.8 as corroboration",
        "7.8": "LEDGER: 1/IPR (B1) and the five supplementaries; C1's reading of its own figure; "
        "C2's lag reading, 'not an exploratory analysis'",
        "8": "the arms' table stands beside the ledger and is not part of it",
        "9.4": "§10 contingency (a primary below its power target); the exploratory tests' scope",
        "10": "the lock-in contingencies: a demoted phase, outcome or battery test",
        "11": "§6.9.8's origin coding",
        "12": "the list of the document's exploratory content; the open class",
        "12.1": "the ledger's definition",
        "Appendix A": "rows naming §6.9.5-§6.9.8 and §6.9.6's bands",
    }

    def test_every_section_using_the_word_is_classified(self) -> None:
        using = {
            label for label, body in _sections().items() if re.search(r"(?i)\bexploratory\b", body)
        }
        assert using == set(self._CLASSIFIED)
        ledger_sections = {
            label for label, why in self._CLASSIFIED.items() if why.startswith("LEDGER")
        }
        assert ledger_sections == {item.section for item in LEDGER_ITEMS}


# ---------------------------------------------------------------------------
# What an entry carries: the producers' fields
# ---------------------------------------------------------------------------


def _null_windows(n: int, seed0: int) -> list[Window]:
    generator = BinomialNullGenerator()
    return [
        Window(
            t_start=datetime(2000, 1, 1, tzinfo=timezone.utc),
            duration_seconds=200,
            egg_ids=tuple(range(1, 7)),
            trial_sums=generator.generate(200, 6, seed=seed0 + k),
            valid_mask=np.ones((200, 6), dtype=bool),
        )
        for k in range(n)
    ]


@pytest.fixture(scope="module")
def phase5() -> Phase5Result:
    """A real ``run_phase5`` result with D² and 1/IPR replaced by planted, distinct values."""
    real = run_phase5(
        _null_windows(5, 10),
        _null_windows(5, 900),
        B=100,
        seed=3,
        exploratory_reason="unit test: which fields of the result the ledger reads",
    )
    planted_p = 0.75
    assert planted_p not in real.primary_p_values.values(), "the planted p must be distinct"
    return replace(
        real,
        second_moment=SecondMomentTest(
            event_mean=0.25,
            baseline_mean=0.125,
            result=PermutationResult(
                observed=0.375,
                permutation_distribution=np.zeros(3),
                p_value=planted_p,
                B=3,
            ),
            event_pairs_left_out=real.second_moment.event_pairs_left_out,
            baseline_pairs_left_out=real.second_moment.baseline_pairs_left_out,
        ),
        diagnostics=Phase5Diagnostics(
            event_inverse_participation=5.5, baseline_inverse_participation=4.5
        ),
    )


#: The seven-way scheme's strata, typed as the producer names them, each with a distinct MMD²
#: (odd 32nds, none equal to the contrast's 0.5, 0.75 or 0.25); Wednesday's stratum has too few
#: events for one, as the producer reports such a stratum (``None``).
_SEVEN_WAY: dict[str, float | None] = {
    "Mon": 1 / 32,
    "Tue": 3 / 32,
    "Wed": None,
    "Thu": 7 / 32,
    "Fri": 9 / 32,
    "Sat": 11 / 32,
    "Sun": 13 / 32,
}


def _day_of_week() -> dict[str, DayOfWeekResult]:
    """§6.9.5 under both its schemes, as the battery's run reads it: one weekday/weekend contrast,
    as the producer computes it whatever the scheme, and each scheme's own strata."""
    pair = DayOfWeekResult(
        scheme="weekday_weekend",
        strata=(
            StratumEffect("weekday", 9, 0.75, 0.5, 1.0),
            StratumEffect("weekend", 8, 0.25, 0.0, 0.5),
        ),
        weekday_mmd_squared=0.75,
        weekend_mmd_squared=0.25,
        weekday_weekend_difference=0.5,
        n_baseline_windows=17,
        config_echo={},
    )
    seven = replace(
        pair,
        scheme="seven_way",
        strata=tuple(
            StratumEffect(day, 2 if value is not None else 1, value, None, None)
            for day, value in _SEVEN_WAY.items()
        ),
    )
    return {"weekday_weekend": pair, "seven_way": seven}


def _restrata(
    results: dict[str, DayOfWeekResult], scheme: str, index: int, **change: Any
) -> dict[str, DayOfWeekResult]:
    """``results`` with ``scheme``'s stratum at ``index`` changed by ``change``."""
    strata = list(results[scheme].strata)
    strata[index] = replace(strata[index], **change)
    return {**results, scheme: replace(results[scheme], strata=tuple(strata))}


def _spectral_band() -> SpectralBandResult:
    def band(name: str, low: float, high: float, share: float) -> BandComparison:
        return BandComparison(
            name=name,
            f_low=low,
            f_high=high,
            event_mean_share=share + 1.0,
            baseline_mean_share=1.0,
            share_difference=share,
            share_ci95_low=share - 0.0625,
            share_ci95_high=share + 0.0625,
            event_mean_power=7.0,
            baseline_mean_power=6.0,
            power_difference=1.0,
        )

    return SpectralBandResult(
        bands=(
            band("low", 0.0011, 0.01, 0.125),
            band("mid", 0.01, 0.1, -0.25),
            band("high", 0.1, 0.5, 0.375),
        ),
        n_event_windows=10,
        n_baseline_windows=20,
        config_echo={},
    )


def _confirmatory() -> ReportedOutcome:
    reported = assemble_reported_outcome(_pattern(1), _record())
    assert reported.standing is LockInStanding.CONFIRMATORY
    return reported


#: The five §7.8 supplementaries' real result types, with distinct, recognisable values planted,
#: so that reading a neighbouring field gives a different number and fails.
_SUPPLEMENTARIES: dict[str, Any] = {
    "lagged_correlation": LaggedCorrelationResult(
        lags_seconds=(-15, 0, 15),
        summaries=(
            SummaryComparison("offdiagonal_mean", 1.5, 0.5, 1.0),
            SummaryComparison("spectral_radius", 2.25, 0.25, 2.0),
            SummaryComparison("participation_ratio", -1.0, 2.0, -3.0),
        ),
        n_event_windows=4,
        n_baseline_windows=8,
        null_draws=1_000,
        maximum="signed",
    ),
    "sub_window_scan": SubWindowScanResult(
        events=(EventScan(1, 3.25, 6, (1.0, 2.0)),),
        events_left_out=(2,),
        n_baselines_left_out=1,
        event_mean_maximum=3.25,
        matched_baseline_mean_maximum=1.5,
        difference=1.75,
        baseline_maximum_sd=0.5,
        standardised_difference=3.5,
    ),
    "per_category_level1": CategoryLevel1(
        reading="central rule",
        pooled=0.125,
        categories=(
            StratumStatistic("broadcast_synchronous", 10, 30, 0.375),
            StratumStatistic("diffuse_onset", 9, 27, -0.0625),
            StratumStatistic("scheduled_low_broadcast", 1, 3, None),
        ),
        n_unclassifiable=2,
        valence=(
            StratumStatistic("positive", 11, 33, 0.5),
            StratumStatistic("negative", 8, 24, 0.625),
        ),
        n_valence_unassigned=3,
    ),
    "per_event_distribution": PerEventContributions(
        reading="central rule",
        event_ids=(3, 1, 2),
        contributions=(0.5, 0.25, -0.125),
        statistic=0.625,
    ),
    "origin_type_stratification": OriginStratification(
        reading="central rule",
        pooled=0.875,
        localised=StratumStatistic("localised", 12, 36, 1.25),
        diffuse=StratumStatistic("diffuse", 13, 39, 0.25),
        difference=1.0,
    ),
}

#: A1's period half (the owner's decision of 2026-12-05), its values distinct from the central
#: half's and from one another.
_LAGGED_PERIOD = LaggedPeriodResult(
    lags_seconds=(-15, 0, 15),
    summaries=(
        ShadowComparison("offdiagonal_mean", 0.75, 0.125, 0.625),
        ShadowComparison("spectral_radius", 4.5, 3.0, 1.5),
        ShadowComparison("participation_ratio", -2.5, 0.375, -2.875),
    ),
    event_ids=(4, 6),
    n_blocks=2,
    n_tiles=(1, 3),
    null_draws=1_000,
    maximum="signed",
)

#: What A1's period half adds to A1's entry, read off the planted values above.
_PERIOD_STATISTICS: dict[str, float | None] = {
    "lag-augmented offdiagonal_mean, period tiles: event mean": 0.75,
    "lag-augmented offdiagonal_mean, period tiles: shadow mean": 0.125,
    "lag-augmented offdiagonal_mean, period tiles: event less shadow": 0.625,
    "lag-augmented spectral_radius, period tiles: event mean": 4.5,
    "lag-augmented spectral_radius, period tiles: shadow mean": 3.0,
    "lag-augmented spectral_radius, period tiles: event less shadow": 1.5,
    "lag-augmented participation_ratio, period tiles: event mean": -2.5,
    "lag-augmented participation_ratio, period tiles: shadow mean": 0.375,
    "lag-augmented participation_ratio, period tiles: event less shadow": -2.875,
}

#: What each supplementary's entry carries, read off the planted values above.
_SUPPLEMENTARY_STATISTICS: dict[str, dict[str, float | None]] = {
    "lagged_correlation": {
        "lag-augmented offdiagonal_mean: event mean": 1.5,
        "lag-augmented offdiagonal_mean: baseline mean": 0.5,
        "lag-augmented offdiagonal_mean: event less baseline": 1.0,
        "lag-augmented spectral_radius: event mean": 2.25,
        "lag-augmented spectral_radius: baseline mean": 0.25,
        "lag-augmented spectral_radius: event less baseline": 2.0,
        "lag-augmented participation_ratio: event mean": -1.0,
        "lag-augmented participation_ratio: baseline mean": 2.0,
        "lag-augmented participation_ratio: event less baseline": -3.0,
    },
    "sub_window_scan": {
        "mean event maximum sub-window MMD²": 3.25,
        "mean matched-baseline maximum": 1.5,
        "event less matched-baseline maximum": 1.75,
        "difference over the baseline maxima's SD": 3.5,
    },
    "per_category_level1": {
        "pooled level-1 MMD²": 0.125,
        "level-1 MMD², broadcast_synchronous": 0.375,
        "level-1 MMD², diffuse_onset": -0.0625,
        "level-1 MMD², scheduled_low_broadcast": None,
        "level-1 MMD², positive valence": 0.5,
        "level-1 MMD², negative valence": 0.625,
    },
    "per_event_distribution": {
        "headline MMD², the contributions' sum": 0.625,
        "median per-event contribution": 0.25,
        "largest per-event contribution": 0.5,
        "smallest per-event contribution": -0.125,
    },
    "origin_type_stratification": {
        "pooled headline MMD²": 0.875,
        "localised-origin MMD²": 1.25,
        "diffuse-origin MMD²": 0.25,
        "localised less diffuse": 1.0,
    },
}


def _entry(ledger: MultipleComparisonLedger, key: str) -> LedgerEntry:
    (entry,) = [e for e in ledger.entries if e.key == key]
    return entry


def _stats(entry: LedgerEntry) -> dict[str, float | None]:
    return {s.name: s.value for s in entry.statistics}


class TestTheSupplementaries:
    """§7.8's five supplementaries, "all exploratory; descriptive", name no test: each entry
    carries the statistics its bullet names, read from its producer's fields, and no p (§12.1,
    as amended 2026-11-28, sixth entry)."""

    @pytest.mark.parametrize("key", list(_SUPPLEMENTARY_STATISTICS))
    def test_each_carries_its_statistics_and_no_p(self, key: str) -> None:
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **(_NO_SUPPLEMENTARIES | {key: _SUPPLEMENTARIES[key]}),
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, key)
        assert entry.state is EntryState.REPORTED
        assert entry.category is Category.SUPPLEMENTARY and entry.section == "7.8"
        assert entry.p_value is None and entry.no_p_value == NO_P_SUPPLEMENTARY
        assert _stats(entry) == _SUPPLEMENTARY_STATISTICS[key]
        others = set(_SUPPLEMENTARY_STATISTICS) - {key}
        assert {e.key for e in ledger.entries if e.state is EntryState.NOT_RUN} >= others

    def test_a_result_under_another_bullets_argument_is_refused(self) -> None:
        """A result given to the wrong argument would be read under the wrong bullet."""
        swapped = _NO_SUPPLEMENTARIES | {
            "sub_window_scan": _SUPPLEMENTARIES["per_event_distribution"]
        }
        with pytest.raises(TypeError):
            assemble_ledger(
                phase5=None,
                day_of_week=None,
                spectral_band=None,
                **swapped,
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )

    @pytest.mark.parametrize(
        ("central", "period", "expected"),
        [
            pytest.param(True, True, "both", id="both-halves"),
            pytest.param(False, True, "period", id="the-period-half-alone"),
            pytest.param(True, False, "central", id="the-central-half-alone"),
        ],
    )
    def test_a1_s_period_half_joins_a1_s_one_entry(
        self, central: bool, period: bool, expected: str
    ) -> None:
        """Oracle: the planted values' statistics written out, the central half's then the
        period half's, under A1's one entry; reported where either half ran."""
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **(
                _NO_SUPPLEMENTARIES
                | {
                    "lagged_correlation": _SUPPLEMENTARIES["lagged_correlation"]
                    if central
                    else None,
                    "lagged_correlation_period": _LAGGED_PERIOD if period else None,
                }
            ),
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "lagged_correlation")
        want = {
            "both": [
                *_SUPPLEMENTARY_STATISTICS["lagged_correlation"].items(),
                *_PERIOD_STATISTICS.items(),
            ],
            "period": list(_PERIOD_STATISTICS.items()),
            "central": list(_SUPPLEMENTARY_STATISTICS["lagged_correlation"].items()),
        }[expected]
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None and entry.no_p_value == NO_P_SUPPLEMENTARY
        assert [(s.name, s.value) for s in entry.statistics] == want
        assert len(ledger.entries) == len(LEDGER_ITEMS)

    def test_with_neither_half_a1_is_not_run(self) -> None:
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert _entry(ledger, "lagged_correlation").state is EntryState.NOT_RUN

    def test_a_central_result_given_as_the_period_half_is_refused(self) -> None:
        with pytest.raises(TypeError):
            assemble_ledger(
                phase5=None,
                day_of_week=None,
                spectral_band=None,
                **(
                    _NO_SUPPLEMENTARIES
                    | {"lagged_correlation_period": _SUPPLEMENTARIES["lagged_correlation"]}
                ),
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )

    def test_the_reason_quotes_section_7_8(self) -> None:
        """The quoted words in :data:`NO_P_SUPPLEMENTARY` are §7.8's own."""
        quoted = re.search(r"'(all exploratory[^']*)'", NO_P_SUPPLEMENTARY)
        assert quoted
        assert f"**Supplementary analyses ({quoted.group(1)}).**" in _sections()["7.8"]

    def test_every_named_producer_resolves(self) -> None:
        """Each item's producer is a real callable or class: a typo would list an entry as built."""
        import importlib

        for item in LEDGER_ITEMS:
            if item.producer is None:
                continue
            module, _, name = item.producer.rpartition(".")
            assert callable(getattr(importlib.import_module(module), name)), item.producer


class TestWhatAnEntryCarries:
    def test_d2_carries_its_statistic_and_its_uncorrected_p(self, phase5: Phase5Result) -> None:
        """§12.1, as amended 2026-11-28 (sixth entry): "An entry whose section names a test (the
        §6.7 D² decomposition) is reported with its **uncorrected** p-value". D² has a permutation
        test (``SecondMomentTest``), so it carries both, read from that test and not from the joint
        test or a summary beside it."""
        ledger = assemble_ledger(
            phase5=phase5,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "d2")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value == 0.75
        assert entry.p_value != phase5.joint_headline.p_value
        assert entry.no_p_value is None
        assert _stats(entry) == {
            "MMD² (D² off-diagonal mean)": 0.375,
            "event mean of the D² off-diagonal mean": 0.25,
            "baseline mean of the D² off-diagonal mean": 0.125,
        }

    def test_1_ipr_carries_its_means_and_no_p(self, phase5: Phase5Result) -> None:
        """Phase 5 logs 1/IPR's event and baseline means and runs no test of it: §7.8-B1 names
        none, so it enters with its statistic only (§12.1, amendment 2026-11-28, sixth entry)."""
        ledger = assemble_ledger(
            phase5=phase5,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "inverse_ipr")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None
        assert entry.no_p_value == NO_P_INVERSE_IPR
        assert _stats(entry) == {"event mean of 1/IPR": 5.5, "baseline mean of 1/IPR": 4.5}

    def test_the_two_phase5_entries_read_the_same_from_the_record_s_values(
        self, phase5: Phase5Result
    ) -> None:
        """The post-lock composer has Phase 5's record, not its result: it gives the ledger the six
        numbers the record carries (:class:`Phase5LedgerValues`). Oracle: the result's own path,
        tested above against the fixture's values. The same numbers given as values must give the
        same two entries, field for field."""
        values = Phase5LedgerValues(
            d2_p=0.75,
            d2_statistic=0.375,
            d2_event_mean=0.25,
            d2_baseline_mean=0.125,
            event_inverse_participation=5.5,
            baseline_inverse_participation=4.5,
        )
        assert Phase5LedgerValues.from_result(phase5) == values

        def entries(given: Phase5Result | Phase5LedgerValues) -> tuple[LedgerEntry, LedgerEntry]:
            ledger = assemble_ledger(
                phase5=given,
                day_of_week=None,
                spectral_band=None,
                **_NO_SUPPLEMENTARIES,
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )
            return _entry(ledger, "d2"), _entry(ledger, "inverse_ipr")

        assert entries(values) == entries(phase5)
        moved = entries(replace(values, d2_p=0.5, baseline_inverse_participation=4.0))
        assert moved[0].p_value == 0.5
        assert _stats(moved[1])["baseline mean of 1/IPR"] == 4.0

    def test_day_of_week_carries_its_headline_contrast_once_and_each_stratum(self) -> None:
        """§6.9.5: "The weekday/weekend contrast is the headline descriptive comparison", with "no
        pre-committed sharp null", "per-stratum effect size", and both schemes reported. No p, and
        the entry says no test is named; the contrast once, then each scheme's strata, two and
        seven, named by scheme and stratum (the owner's decision of 2026-12-06, fifth entry, item
        1, option (c); until then each scheme carried the contrast, the seven-way's a repeat). A
        stratum with too few events is entered with no value, not dropped. Oracle: the fixture's
        values, typed again here."""
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=_day_of_week(),
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "day_of_week")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None and entry.no_p_value == NO_P_EXPLORATORY_BATTERY
        assert [(s.name, s.value) for s in entry.statistics] == [
            ("weekday/weekend contrast (MMD² difference)", 0.5),
            ("weekday_weekend: weekday MMD²", 0.75),
            ("weekday_weekend: weekend MMD²", 0.25),
            ("seven_way: Mon MMD²", 0.03125),
            ("seven_way: Tue MMD²", 0.09375),
            ("seven_way: Wed MMD²", None),
            ("seven_way: Thu MMD²", 0.21875),
            ("seven_way: Fri MMD²", 0.28125),
            ("seven_way: Sat MMD²", 0.34375),
            ("seven_way: Sun MMD²", 0.40625),
        ]

    def test_the_schemes_are_the_battery_runs(self) -> None:
        """The ledger reads §6.9.5 under the schemes the battery's run writes, in its order, and
        holds each to its producer's strata."""
        assert ledger_module.DAY_OF_WEEK_SCHEMES == br.DAY_OF_WEEK_SCHEMES
        assert tuple(dow.STRATA) == br.DAY_OF_WEEK_SCHEMES

    def test_the_strata_are_the_producers(self) -> None:
        """Oracle: the strata ``run_day_of_week_analysis`` returns under each scheme, on two
        events, one on a Monday and one on a Saturday (2000-01-03 and 2000-01-08, by the
        calendar), are the ones the ledger holds a result to (``STRATA``), in its order."""

        def at(day: int) -> Window:
            return replace(
                _null_windows(1, 40 + day)[0],
                t_start=datetime(2000, 1, day, 12, tzinfo=timezone.utc),
            )

        events = [at(3), at(8)]
        baselines = [[at(10)], [at(15)]]
        for scheme in br.DAY_OF_WEEK_SCHEMES:
            result = dow.run_day_of_week_analysis(
                events, baselines, depth=4, c_phi=1.0, scheme=scheme, n_boot=10, seed=1
            )
            assert tuple(s.name for s in result.strata) == dow.STRATA[scheme]
        assert dow.STRATA == {
            "weekday_weekend": ("weekday", "weekend"),
            "seven_way": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
        }

    @pytest.mark.parametrize(
        "change",
        [
            pytest.param(
                lambda r: _restrata(r, "seven_way", 0, name="Monday"),
                id="a-stratum-of-another-name",
            ),
            pytest.param(
                lambda r: {
                    **r,
                    "seven_way": replace(
                        r["seven_way"],
                        strata=(
                            r["seven_way"].strata[1],
                            r["seven_way"].strata[0],
                            *r["seven_way"].strata[2:],
                        ),
                    ),
                },
                id="strata-out-of-order",
            ),
            pytest.param(
                lambda r: {
                    **r,
                    "weekday_weekend": replace(
                        r["weekday_weekend"], strata=r["weekday_weekend"].strata[:1]
                    ),
                },
                id="a-stratum-missing",
            ),
            pytest.param(
                lambda r: {
                    **r,
                    "seven_way": replace(r["seven_way"], weekday_weekend_difference=0.25),
                },
                id="a-seven-way-contrast-of-its-own",
            ),
            pytest.param(
                lambda r: {**r, "seven_way": replace(r["seven_way"], weekend_mmd_squared=0.375)},
                id="a-seven-way-weekend-of-its-own",
            ),
            pytest.param(
                lambda r: _restrata(r, "weekday_weekend", 0, mmd_squared=0.625),
                id="weekday-weekend-strata-not-the-contrasts",
            ),
        ],
    )
    def test_day_of_week_the_ledger_would_misread_is_refused(self, change: Any) -> None:
        """The ledger names each stratum by the producer's name and enters the contrast once, so a
        stratum of another name or order, or a contrast that differs between the schemes or from
        the weekday/weekend scheme's strata, would be reported as something it is not: refused.
        Mirror: the unchanged fixture is reported
        (:meth:`test_day_of_week_carries_its_headline_contrast_once_and_each_stratum`)."""
        changed = change(_day_of_week())
        assert len(ledger_module.day_of_week_failures(changed)) == 1
        with pytest.raises(ValueError):
            assemble_ledger(
                phase5=None,
                day_of_week=changed,
                spectral_band=None,
                **_NO_SUPPLEMENTARIES,
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )

    @pytest.mark.parametrize(
        ("given", "error"),
        [
            pytest.param(lambda r: r["weekday_weekend"], TypeError, id="one-result"),
            pytest.param(lambda r: {"weekday_weekend": r["weekday_weekend"]}, ValueError, id="one"),
            pytest.param(
                lambda r: {"weekday_weekend": r["seven_way"], "seven_way": r["weekday_weekend"]},
                ValueError,
                id="swapped",
            ),
            pytest.param(lambda r: {**r, "weekday_weekend": 0.5}, TypeError, id="not-a-result"),
        ],
    )
    def test_day_of_week_is_both_schemes_each_under_its_own_name(
        self, given: Any, error: type[Exception]
    ) -> None:
        """A result read under another scheme's name would be reported under the wrong one."""
        with pytest.raises(error):
            assemble_ledger(
                phase5=None,
                day_of_week=given(_day_of_week()),
                spectral_band=None,
                **_NO_SUPPLEMENTARIES,
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )

    def test_spectral_band_carries_each_bands_share_difference_and_no_p(self) -> None:
        """§6.9.6: "The reported per-band quantity is the **band share**"; one statistic per band."""
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=_spectral_band(),
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "spectral_band")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None and entry.no_p_value == NO_P_EXPLORATORY_BATTERY
        assert _stats(entry) == {
            "low band share difference": 0.125,
            "mid band share difference": -0.25,
            "high band share difference": 0.375,
        }

    def test_a_null_result_is_reported_as_any_other(self, phase5: Phase5Result) -> None:
        """§12.1: "Entries are reported **whatever their result**, including null ones"."""
        null = replace(
            phase5,
            second_moment=replace(
                phase5.second_moment, result=replace(phase5.second_moment.ran(), p_value=1.0)
            ),
        )
        ledger = assemble_ledger(
            phase5=null,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        entry = _entry(ledger, "d2")
        assert entry.state is EntryState.REPORTED and entry.p_value == 1.0


class TestEveryEntryIsListed:
    def test_nothing_supplied_still_lists_all_eleven(self) -> None:
        """An entry is "reported whatever their result" and an unbuilt one is owed, not dropped:
        with no producer's result supplied the ledger still lists all eleven and counts them."""
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert [e.key for e in ledger.entries] == [item.key for item in LEDGER_ITEMS]
        assert ledger.total_entry_count == 11
        states = {e.key: e.state for e in ledger.entries}
        built = {
            "d2",
            "inverse_ipr",
            "day_of_week",
            "spectral_band",
            "lagged_correlation",
            "sub_window_scan",
            "per_category_level1",
            "per_event_distribution",
            "origin_type_stratification",
        }
        assert {k for k, s in states.items() if s is EntryState.NOT_RUN} == built
        assert {k for k, s in states.items() if s is EntryState.OWED} == set(states) - built
        for entry in ledger.entries:
            assert entry.statistics == () and entry.p_value is None and entry.no_p_value is None

    def test_a_built_producer_with_no_reader_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A producer named on an item the assembly cannot read must not be listed as if read."""
        new = LedgerItem("new", "7.8", "A new analysis", Category.SUPPLEMENTARY, "gcpsig.x.y")
        monkeypatch.setattr(ledger_module, "LEDGER_ITEMS", (*LEDGER_ITEMS, new))
        with pytest.raises(RuntimeError):
            assemble_ledger(
                phase5=None,
                day_of_week=None,
                spectral_band=None,
                **_NO_SUPPLEMENTARIES,
                battery_demotions=None,
                battery_left_out=None,
                reported=_confirmatory(),
                attributed=None,
                attributed_beside_section_7_5=False,
            )

    def test_an_unbuilt_entry_stays_owed_whatever_is_supplied(self, phase5: Phase5Result) -> None:
        ledger = assemble_ledger(
            phase5=phase5,
            day_of_week=_day_of_week(),
            spectral_band=_spectral_band(),
            **_SUPPLEMENTARIES,
            lagged_correlation_period=_LAGGED_PERIOD,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        owed = [e.key for e in ledger.entries if e.state is EntryState.OWED]
        assert owed == [item.key for item in LEDGER_ITEMS if item.producer is None]
        assert owed == ["local_time", "distance_decay"]
        assert ledger.total_entry_count == 11


class TestTheJoinsDemotions:
    def test_an_outcome_the_join_reports_exploratory_is_an_entry(self) -> None:
        """§10 reports a demoted outcome "as exploratory, naming the failed control"; the ledger
        lists it, naming the same controls, and counts it."""
        reported = assemble_reported_outcome(
            _pattern(8), _record(demoted={8: (OUTCOME8_SET_CONTROL_ID,)})
        )
        assert reported.standing is LockInStanding.EXPLORATORY
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert ledger.total_entry_count == 12
        entry = ledger.entries[-1]
        assert entry.category is Category.LOCK_IN_DEMOTION
        assert entry.key == "outcome_8"
        assert entry.section == "10"
        assert entry.demoted_by == (OUTCOME8_SET_CONTROL_ID,)
        assert entry.state is EntryState.REPORTED
        assert entry.statistics == () and entry.p_value is None
        assert entry.no_p_value == NO_P_DEMOTED_OUTCOME

    @pytest.mark.parametrize(
        "standing",
        [LockInStanding.CONFIRMATORY, LockInStanding.UNDETERMINED, LockInStanding.NO_NAMED_OUTCOME],
    )
    def test_no_other_standing_adds_an_entry(self, standing: LockInStanding) -> None:
        """The undetermined case reads Outcome 7 on a record holding it with no control named,
        as the gate did until 2026-12-06 (``_NOT_YET_IMPLEMENTABLE``); the gate holds none so
        since, and the default record reads 7 confirmatory."""
        pattern = {
            LockInStanding.CONFIRMATORY: _pattern(1),
            LockInStanding.UNDETERMINED: _pattern(7),
            LockInStanding.NO_NAMED_OUTCOME: replace(_pattern(1), locus=None),
        }[standing]
        record = _record(
            unreachable=_NOT_YET_IMPLEMENTABLE if standing is LockInStanding.UNDETERMINED else None
        )
        reported = assemble_reported_outcome(pattern, record)
        assert reported.standing is standing
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert ledger.total_entry_count == 11
        assert all(e.category is not Category.LOCK_IN_DEMOTION for e in ledger.entries)


class TestASection75ResultsDemotions:
    """§7.5, as amended 2026-11-28 (seventh entry): beside a result satisfying Outcomes 8 and 13
    together, each one's reading is stated with its standing. One a control demotes is reported as
    exploratory (§10: the data meet its conditions), so it is an entry (§12.1, sixth entry)."""

    def _ledger(self, demoted: dict[int, tuple[str, ...]]) -> MultipleComparisonLedger:
        reported = assemble_reported_outcome(
            _inputs(**_EIGHT_AND_THIRTEEN), _record(demoted=demoted)
        )
        assert reported.standing is LockInStanding.NO_NAMED_OUTCOME
        return assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )

    def test_neither_demoted_adds_no_entry(self) -> None:
        assert self._ledger({}).total_entry_count == 11

    def test_the_demoted_one_is_an_entry_and_the_other_is_not(self) -> None:
        ledger = self._ledger({8: (OUTCOME8_SET_CONTROL_ID,)})
        assert ledger.total_entry_count == 12
        entry = ledger.entries[-1]
        assert entry.key == "outcome_8" and entry.category is Category.LOCK_IN_DEMOTION
        assert entry.demoted_by == (OUTCOME8_SET_CONTROL_ID,)
        assert entry.no_p_value == NO_P_DEMOTED_OUTCOME and entry.p_value is None

    def test_both_demoted_are_two_entries_in_section_7_4_order(self) -> None:
        ledger = self._ledger({8: (OUTCOME8_SET_CONTROL_ID,), 13: (XOR_ABLATION_CONTROL_ID,)})
        assert [e.key for e in ledger.entries[11:]] == ["outcome_8", "outcome_13"]
        assert [e.demoted_by for e in ledger.entries[11:]] == [
            (OUTCOME8_SET_CONTROL_ID,),
            (XOR_ABLATION_CONTROL_ID,),
        ]

    def test_a_demoted_base_pattern_is_not_an_entry(self) -> None:
        """A base pattern is not satisfied (§7.7: the gate gives no verdict), so its demotion is
        stated beside the result, and the data do not meet the outcome it would be."""
        reported = assemble_reported_outcome(
            _inputs(genuineness_gate=GenuinenessGate.NOT_APPLICABLE),
            _record(demoted={1: (XOR_ABLATION_CONTROL_ID,)}),
        )
        (reading,) = reported.section_7_5_readings
        assert reading.demoted and not reading.satisfied
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert ledger.total_entry_count == 11


class TestTheAmendedRuleIsTheDocuments:
    """The rule the constants cite, read off the real §12.1 (``docs/testing_instructions.md``
    §2.8), so the code and the document cannot part silently."""

    def test_only_the_entry_whose_section_names_a_test_carries_a_p(
        self, phase5: Phase5Result
    ) -> None:
        section = _sections()["12.1"]
        assert (
            "An entry whose section names a test (the §6.7 D² decomposition) is reported with its "
            "**uncorrected** p-value."
        ) in section
        assert (
            "One whose section names none (the exploratory battery tests §6.9.5–§6.9.8, the 1/IPR "  # noqa: RUF001
            "diagnostic and the §7.8 supplementary analyses) carries no p"
        ) in section
        ledger = assemble_ledger(
            phase5=phase5,
            day_of_week=_day_of_week(),
            spectral_band=_spectral_band(),
            **_SUPPLEMENTARIES,
            lagged_correlation_period=_LAGGED_PERIOD,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert not any(e.state is EntryState.NOT_RUN for e in ledger.entries)
        with_p = {e.category for e in ledger.entries if e.p_value is not None}
        assert with_p == {Category.D2}

    def test_the_exclusions_are_the_documents(self) -> None:
        """§12.1's "Not entries:" sentence names three exclusions; each is classified here as not
        a ledger section, so the derivation and the document agree."""
        section = _sections()["12.1"]
        (sentence,) = re.findall(r"Not entries: [^*]*", section)
        for phrase in (
            "§12's open class",
            "§7.5's interpretive discussion",
            "the calibration streams of §6.8 and §9",
        ):
            assert phrase in sentence
        classified = TestTheEntriesAreTheDocuments._CLASSIFIED
        for label in ("12", "7.5", "6.8"):
            assert not classified[label].startswith("LEDGER"), label


class TestTheCountSaysWhenItIsIncomplete:
    """A count that silently omits entries would defeat §12.1's purpose ("a sceptical reader
    should be able to count how many tests were run"), so what the assembly cannot read is listed."""

    def test_with_no_record_of_the_gates_battery_demotions_they_are_unread(self) -> None:
        """On Outcome 1, which engages the battery, with no battery record given either, the
        battery's run is unread too, after K's demotions (the owner's decision of 2026-12-06,
        fifth entry, item 2; until then only the demotions were listed). Mirror: a battery record
        read (none left out) leaves the demotions alone unread."""
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert ledger.unread_sources == (UNREAD_BATTERY_DEMOTIONS, UNREAD_BATTERY_RUN)
        assert ledger.count_is_complete is False
        read = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out={},
            reported=_confirmatory(),
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert read.unread_sources == (UNREAD_BATTERY_DEMOTIONS,)

    def test_a_failed_control_adds_no_entry_where_the_outcome_stands(self) -> None:
        """§10, as amended 2026-11-28 (seventh entry): a row demotes the outcomes it names, and a
        demoted phase's tests "are not ledger entries". With §6.8.4 failed and Outcome 2 standing,
        nothing enters and nothing is left unread on the control's account."""
        reported = assemble_reported_outcome(
            _pattern(2), _record(demoted={12: (XOR_ABLATION_CONTROL_ID,)})
        )
        assert reported.standing is LockInStanding.CONFIRMATORY
        assert reported.failed_controls == (XOR_ABLATION_CONTROL_ID,)
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert ledger.total_entry_count == 11
        assert ledger.unread_sources == (UNREAD_BATTERY_DEMOTIONS,)

    def test_an_undetermined_standing_is_unread(self) -> None:
        """On a record holding Outcome 7 with no control named, as the gate did until 2026-12-06.
        Mirror: the same pattern on the default record, which reads 7 confirmatory and leaves
        nothing of its own unread."""
        confirmed = assemble_reported_outcome(_pattern(7), _record())
        assert confirmed.standing is LockInStanding.CONFIRMATORY
        assert UNREAD_UNDETERMINED_STANDING not in (
            assemble_ledger(
                phase5=None,
                day_of_week=None,
                spectral_band=None,
                **_NO_SUPPLEMENTARIES,
                battery_demotions=None,
                battery_left_out=None,
                reported=confirmed,
                attributed=None,
                attributed_beside_section_7_5=False,
            ).unread_sources
        )
        reported = assemble_reported_outcome(
            _pattern(7), _record(unreachable=_NOT_YET_IMPLEMENTABLE)
        )
        ledger = assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=None,
            battery_left_out=None,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )
        assert UNREAD_UNDETERMINED_STANDING in ledger.unread_sources

    @staticmethod
    def _ledger(reported: ReportedOutcome, attributed: Any, *, beside: bool = False) -> Any:
        return assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions={},
            battery_left_out=None,
            reported=reported,
            attributed=attributed,
            attributed_beside_section_7_5=beside,
        )

    @pytest.mark.parametrize(
        ("record", "key", "named", "unread"),
        [
            # The base demoted: entered under 10, naming the base's control (it was outcome_12).
            (
                {"demoted": dict.fromkeys((1, 4, 6, 12), ("xor",))},
                "outcome_10",
                ("xor",),
                False,
            ),
            # 10 demoted alone: entered under 10 (it made no entry).
            ({"demoted": {10: ("k10",)}}, "outcome_10", ("k10",), False),
            # Both: the base's control first.
            (
                {"demoted": {**dict.fromkeys((1, 4, 6, 12), ("xor",)), 10: ("k10",)}},
                "outcome_10",
                ("xor", "k10"),
                False,
            ),
            # 10 held with no control named and the base standing: undetermined, unread (the count
            # read complete).
            ({"unreachable": {10: ["held"]}}, None, (), True),
            # Nothing demoted: no entry, nothing unread.
            ({}, None, (), False),
        ],
        ids=["base", "attributed-alone", "both", "attributed-unheld", "none"],
    )
    def test_an_attributed_outcome_is_entered_under_its_own_number(
        self, record: dict[str, Any], key: str | None, named: tuple[str, ...], unread: bool
    ) -> None:
        """§7.7's rule 1 on a base Outcome 12 attributes Outcome 10 (fork B, 2026-12-06). Oracle:
        the join by hand per case. Mirror: the base's own ledger, with no attribution, keys the
        base's demotion by 12 and reads the base's standing."""
        gate = _record(**record)
        reported = assemble_reported_outcome(_pattern(12), gate)
        attributed = attributed_standing(10, reported, gate)
        ledger = self._ledger(reported, attributed)
        outcomes = {e.key: e.demoted_by for e in ledger.entries if e.key.startswith("outcome_")}
        assert outcomes == ({} if key is None else {key: named})
        assert (UNREAD_UNDETERMINED_STANDING in ledger.unread_sources) is unread
        unattributed = self._ledger(reported, None)
        base = {e.key: e.demoted_by for e in unattributed.entries if e.key.startswith("outcome_")}
        assert base == ({"outcome_12": reported.demoted_by} if reported.demoted_by else {})
        assert UNREAD_UNDETERMINED_STANDING not in unattributed.unread_sources

    def test_an_attributed_standing_of_another_base_is_refused(self) -> None:
        """An attribution read from another outcome than the one reported."""
        gate = _record(demoted=dict.fromkeys((1, 4, 6, 12), ("xor",)))
        twelve = assemble_reported_outcome(_pattern(12), gate)
        attributed = attributed_standing(10, twelve, gate)
        with pytest.raises(ValueError):
            self._ledger(assemble_reported_outcome(_pattern(1), gate), attributed)
        with pytest.raises(ValueError):
            self._ledger(assemble_reported_outcome(_pattern(12), _record()), attributed)
        assert self._ledger(twelve, attributed).entries

    @pytest.mark.parametrize("beside", [True, False], ids=["beside-section-7-5", "reported"])
    def test_outcome_9_stated_beside_a_section_7_5_result_says_so(self, beside: bool) -> None:
        """§7.7 (amendment 2026-12-06, ninth entry): a substantial residual makes an Outcome-9
        attribution a §7.5 mixed pattern, and Outcome 9 "is stated beside it, with its own
        standing", the attributed standing (design notes 2026-12-06, tenth entry). Its entry is the
        same entry, keyed by 9 and naming the same controls, and its label says it is stated
        beside a §7.5 mixed pattern and names the residual. Oracle: those sentences, the label
        typed here. Mirror (``reported``): Outcome 9 reported keeps the label an attributed
        outcome has."""
        gate = _record(demoted={9: ("k9",)})
        reported = assemble_reported_outcome(_pattern(12), gate)
        attributed = attributed_standing(9, reported, gate)
        assert attributed.standing is LockInStanding.EXPLORATORY
        ledger = self._ledger(reported, attributed, beside=beside)
        (entry,) = (e for e in ledger.entries if e.key.startswith("outcome_"))
        assert (entry.key, entry.demoted_by, entry.category) == (
            "outcome_9",
            ("k9",),
            Category.LOCK_IN_DEMOTION,
        )
        if beside:
            assert entry.label == (
                "§7.4 Outcome 9, attributed by §7.7 from a base Outcome 12, reported as "
                "exploratory beside a §7.5 mixed pattern: §7.7's residual at the least-exposed "
                "unit is substantial (amendment 2026-12-06, ninth entry)"
            )
            assert "beside a §7.5 mixed pattern" in entry.label and "residual" in entry.label
        else:
            assert entry.label == (
                "§7.4 Outcome 9, attributed by §7.7 from a base Outcome 12, reported as exploratory"
            )
        # The rest of the ledger is the same either way: only that label moves.
        other = self._ledger(reported, attributed, beside=not beside)
        assert [replace(e, label="") for e in ledger.entries] == [
            replace(e, label="") for e in other.entries
        ]
        assert ledger.unread_sources == other.unread_sources

    def test_only_an_outcome_9_attribution_is_stated_beside_by_its_residual(self) -> None:
        """§7.7 reads the residual for an Outcome-9 attribution alone (amendment 2026-12-06, fifth
        entry), so the flag with no attribution, or with Outcome 10's, is refused. Mirror:
        ``test_outcome_9_stated_beside_a_section_7_5_result_says_so``, Outcome 9 read."""
        gate = _record(demoted={9: ("k9",), 10: ("k10",)})
        reported = assemble_reported_outcome(_pattern(12), gate)
        with pytest.raises(ValueError):
            self._ledger(reported, None, beside=True)
        with pytest.raises(ValueError):
            self._ledger(reported, attributed_standing(10, reported, gate), beside=True)
        assert self._ledger(reported, attributed_standing(9, reported, gate), beside=True).entries

    def test_with_nothing_unread_the_count_is_complete(self) -> None:
        ledger = MultipleComparisonLedger(entries=(), unread_sources=())
        assert ledger.count_is_complete is True and ledger.total_entry_count == 0


#: The base outcomes §7.7's rule 4 engages the battery on, typed from the owner's decision of
#: 2026-12-06 (fifth entry, item 2): "a base Outcome 1, 4, 6 or 12 (§6.9.1–§6.9.4), or 8 (§6.9.9)".
_ENGAGED: tuple[int, ...] = (1, 4, 6, 8, 12)
#: Every other base outcome the assembly reaches.
_UNENGAGED: tuple[int, ...] = (2, 3, 5, 7, 11, 13)


class TestABatteryRecordNotGiven:
    """The owner's decision of 2026-12-06 (fifth entry, item 2): with no battery record given, the
    ledger lists the battery's archive run unread only where the composed outcome engages the
    battery, as §7.7's rule 4 engages it; elsewhere no record is owed and the count stays complete.
    K's demotions are given (``{}``) throughout, so the run is the only source in question."""

    @staticmethod
    def _ledger(reported: ReportedOutcome, left_out: dict[str, str] | None) -> Any:
        return assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions={},
            battery_left_out=left_out,
            reported=reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )

    def test_every_base_outcome_is_classified(self) -> None:
        assert sorted((*_ENGAGED, *_UNENGAGED)) == sorted(int(o) for o in BaseOutcome)

    @pytest.mark.parametrize("outcome", _ENGAGED)
    def test_an_engaged_outcome_with_no_record_leaves_the_run_unread(self, outcome: int) -> None:
        """Mirror: the record read, leaving nothing out, the count is complete."""
        reported = assemble_reported_outcome(_pattern(outcome), _record())
        assert reported.base.outcome == outcome
        unread = self._ledger(reported, None)
        assert unread.unread_sources == (UNREAD_BATTERY_RUN,)
        assert unread.count_is_complete is False
        read = self._ledger(reported, {})
        assert read.unread_sources == () and read.count_is_complete is True

    @pytest.mark.parametrize("outcome", _UNENGAGED)
    def test_an_unengaged_outcome_owes_no_record(self, outcome: int) -> None:
        reported = assemble_reported_outcome(_pattern(outcome), _record())
        assert reported.base.outcome == outcome
        ledger = self._ledger(reported, None)
        assert ledger.unread_sources == () and ledger.count_is_complete is True

    def test_a_section_7_5_result_owes_no_record(self) -> None:
        """A §7.5 result satisfying Outcomes 8 and 13 names no base outcome, so rule 4 engages
        nothing, as the composer's attribution reads it (not applicable)."""
        reported = assemble_reported_outcome(_inputs(**_EIGHT_AND_THIRTEEN), _record())
        assert reported.base.outcome is None
        assert self._ledger(reported, None).unread_sources == ()


class TestTheGatesBatteryTestDemotions:
    """§10: a primary battery test short of its §9.4 power target (or §6.9.3 with κ below 0.6
    after its recode, or §6.9.9 by its validation) "is demoted to exploratory: reported
    descriptively", so it is an analysis the protocol labels exploratory and an entry (§12.1, "What
    enters it"). The oracle for each entry is that rule applied by hand to the gate's typed record:
    one entry a demoted test, in section order after the document's eleven and the demoted outcomes,
    naming the gate's keys as a demoted outcome's entry names its controls."""

    #: The gate's record of two demotions, given out of section order on purpose.
    _DEMOTED: ClassVar[dict[str, tuple[str, ...]]] = {
        "§6.9.9": (MASK_FAMILY_VALIDATION_CONTROL_ID,),
        "§6.9.2": (battery_test_key("§6.9.2"),),
    }

    def _ledger(
        self,
        battery_demotions: dict[str, tuple[str, ...]] | None,
        reported: ReportedOutcome | None = None,
        left_out: dict[str, str] | None = None,
    ) -> MultipleComparisonLedger:
        return assemble_ledger(
            phase5=None,
            day_of_week=None,
            spectral_band=None,
            **_NO_SUPPLEMENTARIES,
            battery_demotions=battery_demotions,
            battery_left_out=left_out,
            reported=_confirmatory() if reported is None else reported,
            attributed=None,
            attributed_beside_section_7_5=False,
        )

    def test_each_demoted_test_is_an_entry_naming_the_gates_keys(self) -> None:
        ledger = self._ledger(self._DEMOTED)
        assert ledger.total_entry_count == 13
        assert [e.key for e in ledger.entries[11:]] == ["test_6.9.2", "test_6.9.9"]
        for entry, section in zip(ledger.entries[11:], ("§6.9.2", "§6.9.9"), strict=True):
            assert entry.category is Category.BATTERY_TEST_DEMOTION
            assert entry.section == "10" and section in entry.label
            assert entry.state is EntryState.REPORTED and entry.statistics == ()
            assert entry.p_value is None and entry.no_p_value == NO_P_DEMOTED_TEST
            assert entry.demoted_by == self._DEMOTED[section]

    def test_the_record_read_the_count_is_complete(self) -> None:
        """The gate's record given, nothing of §10's battery demotions is left unread, whether it
        demoted a test or none. Mirror: no record leaves them unread. Outcome 1 engages the
        battery, so a battery record is read here too, leaving nothing out (``left_out={}``):
        without one its run would be unread (the owner's decision of 2026-12-06, fifth entry,
        item 2; :class:`TestABatteryRecordNotGiven`)."""
        for given in (self._DEMOTED, {}):
            ledger = self._ledger(given, left_out={})
            assert ledger.unread_sources == () and ledger.count_is_complete is True
        assert self._ledger({}, left_out={}).total_entry_count == 11
        assert self._ledger(None, left_out={}).unread_sources == (UNREAD_BATTERY_DEMOTIONS,)

    def test_they_follow_the_demoted_outcomes(self) -> None:
        """A battery record read, as Outcome 1 engages the battery (see above)."""
        reported = assemble_reported_outcome(
            _pattern(1), _record(demoted={1: (XOR_ABLATION_CONTROL_ID,)})
        )
        assert reported.standing is LockInStanding.EXPLORATORY
        ledger = self._ledger({"§6.9.1": (battery_test_key("§6.9.1"),)}, reported, left_out={})
        assert [e.key for e in ledger.entries[11:]] == ["outcome_1", "test_6.9.1"]
        assert ledger.unread_sources == ()

    @pytest.mark.parametrize(
        "demoted",
        [
            pytest.param({"§6.9.5": ("x",)}, id="an-exploratory-test"),
            pytest.param({"6.9.1": ("x",)}, id="a-section-misspelt"),
            pytest.param({"§6.9.1": ()}, id="no-key"),
        ],
    )
    def test_a_record_the_gate_does_not_write_is_refused(
        self, demoted: dict[str, tuple[str, ...]]
    ) -> None:
        with pytest.raises(ValueError):
            self._ledger(demoted)

    #: Two tests the battery's run left out for its own causes, given out of section order: §6.9.9
    #: not evaluable, and §6.9.2 for a failed dataset, each with the reason its record states.
    _LEFT_OUT: ClassVar[dict[str, str]] = {
        "§6.9.9": br.UNDEFINED_READING,
        "§6.9.2": "§10: the raster failed its frozen SHA-256 (§11)",
    }

    def test_a_test_the_run_left_out_is_an_entry_with_its_reason(self) -> None:
        """The owner's decision of 2026-12-06: a primary test left out for a failed auxiliary
        dataset (§10) or §6.9.9 "not evaluable" (amendment 2026-12-06, first entry) enters as a
        demoted test does, with its reason and no statistic. Oracle: that form by hand. Mirror:
        without the record's left-out tests, neither is an entry (as before the decision)."""
        ledger = self._ledger({}, left_out=self._LEFT_OUT)
        assert ledger.total_entry_count == 13
        assert [e.key for e in ledger.entries[11:]] == ["test_6.9.2", "test_6.9.9"]
        for entry, section in zip(ledger.entries[11:], ("§6.9.2", "§6.9.9"), strict=True):
            assert entry.category is Category.BATTERY_TEST_DEMOTION
            assert entry.section == "10" and section in entry.label
            assert entry.state is EntryState.REPORTED and entry.statistics == ()
            assert entry.p_value is None and entry.no_p_value == NO_P_LEFT_OUT_TEST
            assert (entry.demoted_by, entry.reasons) == ((), (self._LEFT_OUT[section],))
        assert ledger.count_is_complete is True
        assert self._ledger({}).total_entry_count == 11

    def test_a_test_k_demoted_and_the_run_left_out_is_one_entry_naming_both(self) -> None:
        """§6.9.2 K demoted, its record stating K's reason; §6.9.9 not evaluable, which K did not
        demote. Oracle: one entry per test, the gate's keys where K named it and the record's reason
        beside them."""
        keys = (battery_test_key("§6.9.2"),)
        left_out = {**self._LEFT_OUT, "§6.9.2": br.K_DEMOTED}
        ledger = self._ledger({"§6.9.2": keys}, left_out=left_out)
        rows = [
            (e.key, e.demoted_by, e.reasons, e.no_p_value)
            for e in ledger.entries
            if e.category is Category.BATTERY_TEST_DEMOTION
        ]
        assert rows == [
            ("test_6.9.2", keys, (br.K_DEMOTED,), NO_P_DEMOTED_TEST),
            ("test_6.9.9", (), (br.UNDEFINED_READING,), NO_P_LEFT_OUT_TEST),
        ]

    @pytest.mark.parametrize(
        "left_out",
        [
            pytest.param({"§6.9.5": "x"}, id="an-exploratory-test"),
            pytest.param({"6.9.9": "x"}, id="a-section-misspelt"),
            pytest.param({"§6.9.9": ""}, id="no-reason"),
            pytest.param({"§6.9.9": "  "}, id="a-blank-reason"),
        ],
    )
    def test_a_left_out_test_the_record_does_not_state_is_refused(
        self, left_out: dict[str, str]
    ) -> None:
        with pytest.raises(ValueError):
            self._ledger({}, left_out=left_out)


class TestEntryInvariants:
    def _entry(self, **overrides: object) -> LedgerEntry:
        base: dict[str, object] = {
            "key": "d2",
            "section": "6.7",
            "label": "Nature of the coupling (D²)",
            "category": Category.D2,
            "state": EntryState.REPORTED,
            "statistics": (LedgerStatistic("MMD²", 0.5),),
            "p_value": 0.5,
        }
        return LedgerEntry(**(base | overrides))  # type: ignore[arg-type]

    def test_a_reported_entry_has_a_p_or_says_why_not(self) -> None:
        self._entry()
        self._entry(p_value=None, no_p_value=NO_P_INVERSE_IPR)
        with pytest.raises(ValueError):
            self._entry(p_value=None)
        with pytest.raises(ValueError):
            self._entry(no_p_value=NO_P_INVERSE_IPR)

    def test_an_owed_or_unrun_entry_carries_nothing(self) -> None:
        for state in (EntryState.OWED, EntryState.NOT_RUN):
            self._entry(state=state, statistics=(), p_value=None)
            with pytest.raises(ValueError):
                self._entry(state=state)

    def test_only_a_demotion_names_controls(self) -> None:
        with pytest.raises(ValueError):
            self._entry(demoted_by=(XOR_ABLATION_CONTROL_ID,))
        for category in (Category.LOCK_IN_DEMOTION, Category.BATTERY_TEST_DEMOTION):
            with pytest.raises(ValueError):
                self._entry(category=category, p_value=None, no_p_value="x")
            self._entry(category=category, p_value=None, no_p_value="x", demoted_by=("k",))

    def test_only_a_battery_test_carries_the_record_s_reason(self) -> None:
        """A test the battery's run left out names its reason and no gate key; nothing else
        carries a reason, and a reason is never blank."""
        demoted = {"p_value": None, "no_p_value": "x"}
        self._entry(category=Category.BATTERY_TEST_DEMOTION, reasons=("why",), **demoted)
        with pytest.raises(ValueError):
            self._entry(reasons=("why",))
        with pytest.raises(ValueError):
            self._entry(category=Category.LOCK_IN_DEMOTION, reasons=("why",), **demoted)
        with pytest.raises(ValueError):
            self._entry(category=Category.BATTERY_TEST_DEMOTION, reasons=(" ",), **demoted)

    def test_a_p_value_is_a_probability(self) -> None:
        with pytest.raises(ValueError):
            self._entry(p_value=1.5)


# ---------------------------------------------------------------------------
# The ledger gates nothing (s1-ledger-entries-gate-nothing, kept true)
# ---------------------------------------------------------------------------


class TestTheLedgerGatesNothing:
    """§12.1: "No entry gates any §7.4 outcome." The ledger reads the outcome; nothing on the
    outcome's path or the lock-in gate's reads the ledger."""

    @staticmethod
    def _loaded_after(statement: str) -> bool:
        probe = f"import sys; {statement}; print('gcpsig.supervised.ledger' in sys.modules)"
        out = subprocess.run(
            [sys.executable, "-c", probe], capture_output=True, text=True, check=True
        )
        return out.stdout.strip() == "True"

    def test_the_outcome_path_and_the_gate_do_not_load_it(self) -> None:
        assert not self._loaded_after(
            "import gcpsig.supervised.outcome, gcpsig.controls.runners.aggregator, "
            "gcpsig.alternatives.attribution, gcpsig.supervised.phase3.run"
        )

    def test_the_probe_can_see_it_loaded(self) -> None:
        """The positive control: a probe that could never report True would pass the test above."""
        assert self._loaded_after("import gcpsig.supervised.ledger")

    def test_no_ledger_type_carries_a_verdict(self) -> None:
        names = {f.name for cls in (LedgerEntry, MultipleComparisonLedger) for f in fields(cls)}
        assert not names & {"passed", "rejected", "verdict", "zone", "decision", "gate"}
