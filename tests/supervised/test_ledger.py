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
from typing import ClassVar

import numpy as np
import pytest

from gcpsig.alternatives.day_of_week import DayOfWeekResult, StratumEffect
from gcpsig.alternatives.spectral_band import BandComparison, SpectralBandResult
from gcpsig.audit._text import FENCE, heading_label
from gcpsig.audit.commitments import _HEADING_NUMBER, _SECTION_HEADING
from gcpsig.controls.runners.aggregator import OUTCOME8_SET_CONTROL_ID
from gcpsig.controls.runners.xor_ablation import CONTROL_ID as XOR_ABLATION_CONTROL_ID
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.mmd import PermutationResult
from gcpsig.network.phase5 import Phase5Diagnostics, Phase5Result, SecondMomentTest, run_phase5
from gcpsig.paths.window import Window
from gcpsig.supervised import ledger as ledger_module
from gcpsig.supervised.ledger import (
    LEDGER_ITEMS,
    NO_P_DEMOTED_OUTCOME,
    NO_P_EXPLORATORY_BATTERY,
    NO_P_INVERSE_IPR,
    UNREAD_BATTERY_DEMOTIONS,
    UNREAD_UNDETERMINED_STANDING,
    Category,
    EntryState,
    LedgerEntry,
    LedgerItem,
    LedgerStatistic,
    MultipleComparisonLedger,
    assemble_ledger,
)
from gcpsig.supervised.outcome import (
    GenuinenessGate,
    LockInStanding,
    ReportedOutcome,
    assemble_reported_outcome,
)

from .test_outcome_lock_in import _EIGHT_AND_THIRTEEN, _inputs, _pattern, _record

_PREREG = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"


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
        document_categories = [c for c in Category if c is not Category.LOCK_IN_DEMOTION]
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
        ),
        diagnostics=Phase5Diagnostics(
            event_inverse_participation=5.5, baseline_inverse_participation=4.5
        ),
    )


def _day_of_week() -> DayOfWeekResult:
    return DayOfWeekResult(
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


def _entry(ledger: MultipleComparisonLedger, key: str) -> LedgerEntry:
    (entry,) = [e for e in ledger.entries if e.key == key]
    return entry


def _stats(entry: LedgerEntry) -> dict[str, float | None]:
    return {s.name: s.value for s in entry.statistics}


class TestWhatAnEntryCarries:
    def test_d2_carries_its_statistic_and_its_uncorrected_p(self, phase5: Phase5Result) -> None:
        """§12.1, as amended 2026-11-28 (sixth entry): "An entry whose section names a test (the
        §6.7 D² decomposition) is reported with its **uncorrected** p-value". D² has a permutation
        test (``SecondMomentTest``), so it carries both, read from that test and not from the joint
        test or a summary beside it."""
        ledger = assemble_ledger(
            phase5=phase5, day_of_week=None, spectral_band=None, reported=_confirmatory()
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
            phase5=phase5, day_of_week=None, spectral_band=None, reported=_confirmatory()
        )
        entry = _entry(ledger, "inverse_ipr")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None
        assert entry.no_p_value == NO_P_INVERSE_IPR
        assert _stats(entry) == {"event mean of 1/IPR": 5.5, "baseline mean of 1/IPR": 4.5}

    def test_day_of_week_carries_its_headline_contrast_and_no_p(self) -> None:
        """§6.9.5: "The weekday/weekend contrast is the headline descriptive comparison", with "no
        pre-committed sharp null". No p, and the entry says no test is named."""
        ledger = assemble_ledger(
            phase5=None, day_of_week=_day_of_week(), spectral_band=None, reported=_confirmatory()
        )
        entry = _entry(ledger, "day_of_week")
        assert entry.state is EntryState.REPORTED
        assert entry.p_value is None and entry.no_p_value == NO_P_EXPLORATORY_BATTERY
        assert _stats(entry) == {
            "weekday/weekend contrast (MMD² difference)": 0.5,
            "weekday MMD²": 0.75,
            "weekend MMD²": 0.25,
        }

    def test_spectral_band_carries_each_bands_share_difference_and_no_p(self) -> None:
        """§6.9.6: "The reported per-band quantity is the **band share**"; one statistic per band."""
        ledger = assemble_ledger(
            phase5=None, day_of_week=None, spectral_band=_spectral_band(), reported=_confirmatory()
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
                phase5.second_moment, result=replace(phase5.second_moment.result, p_value=1.0)
            ),
        )
        ledger = assemble_ledger(
            phase5=null, day_of_week=None, spectral_band=None, reported=_confirmatory()
        )
        entry = _entry(ledger, "d2")
        assert entry.state is EntryState.REPORTED and entry.p_value == 1.0


class TestEveryEntryIsListed:
    def test_nothing_supplied_still_lists_all_eleven(self) -> None:
        """An entry is "reported whatever their result" and an unbuilt one is owed, not dropped:
        with no producer's result supplied the ledger still lists all eleven and counts them."""
        ledger = assemble_ledger(
            phase5=None, day_of_week=None, spectral_band=None, reported=_confirmatory()
        )
        assert [e.key for e in ledger.entries] == [item.key for item in LEDGER_ITEMS]
        assert ledger.total_entry_count == 11
        states = {e.key: e.state for e in ledger.entries}
        built = {"d2", "inverse_ipr", "day_of_week", "spectral_band"}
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
                phase5=None, day_of_week=None, spectral_band=None, reported=_confirmatory()
            )

    def test_an_unbuilt_entry_stays_owed_whatever_is_supplied(self, phase5: Phase5Result) -> None:
        ledger = assemble_ledger(
            phase5=phase5,
            day_of_week=_day_of_week(),
            spectral_band=_spectral_band(),
            reported=_confirmatory(),
        )
        owed = [e.key for e in ledger.entries if e.state is EntryState.OWED]
        assert owed == [item.key for item in LEDGER_ITEMS if item.producer is None]
        assert len(owed) == 7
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
            phase5=None, day_of_week=None, spectral_band=None, reported=reported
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
        pattern = {
            LockInStanding.CONFIRMATORY: _pattern(1),
            LockInStanding.UNDETERMINED: _pattern(7),
            LockInStanding.NO_NAMED_OUTCOME: replace(_pattern(1), locus=None),
        }[standing]
        reported = assemble_reported_outcome(pattern, _record())
        assert reported.standing is standing
        ledger = assemble_ledger(
            phase5=None, day_of_week=None, spectral_band=None, reported=reported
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
        return assemble_ledger(phase5=None, day_of_week=None, spectral_band=None, reported=reported)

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
            phase5=None, day_of_week=None, spectral_band=None, reported=reported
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
            reported=_confirmatory(),
        )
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

    def test_the_batterys_lock_in_demotions_are_unread(self) -> None:
        ledger = assemble_ledger(
            phase5=None, day_of_week=None, spectral_band=None, reported=_confirmatory()
        )
        assert ledger.unread_sources == (UNREAD_BATTERY_DEMOTIONS,)
        assert ledger.count_is_complete is False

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
            phase5=None, day_of_week=None, spectral_band=None, reported=reported
        )
        assert ledger.total_entry_count == 11
        assert ledger.unread_sources == (UNREAD_BATTERY_DEMOTIONS,)

    def test_an_undetermined_standing_is_unread(self) -> None:
        reported = assemble_reported_outcome(_pattern(7), _record())
        ledger = assemble_ledger(
            phase5=None, day_of_week=None, spectral_band=None, reported=reported
        )
        assert UNREAD_UNDETERMINED_STANDING in ledger.unread_sources

    def test_with_nothing_unread_the_count_is_complete(self) -> None:
        ledger = MultipleComparisonLedger(entries=(), unread_sources=())
        assert ledger.count_is_complete is True and ledger.total_entry_count == 0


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
        with pytest.raises(ValueError):
            self._entry(category=Category.LOCK_IN_DEMOTION, p_value=None, no_p_value="x")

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
