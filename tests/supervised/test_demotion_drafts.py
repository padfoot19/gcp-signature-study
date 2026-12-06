"""Draft amendment-log entries for the lock-in gate's demotions (``s1-calibration-failure-record``).

Oracles:

- §10's map, for which outcomes a failing control demotes: the end-to-end case runs the real K step
  on the aggregator suite's directory with §6.8.4's verdict deleted, and §10's row reads "§6.8.4 |
  demotes 1, 4, 6, 12".
- The gate's construction of an outcome's reasons (the not-yet-implementable reasons first, then one
  per failing key in the order of its keys), applied by hand to build the files the inversion reads.
- The log's two gates (:mod:`gcpsig.audit.amendments`, :mod:`gcpsig.audit.measurement_cascade`) run
  on the drafts file, with a pre-registration locked before the drafts' date so the Lock-in clause's
  field is required; each is shown to bind by removing the field it reads.
- The log's house form for ordinals: a date's first entry carries none, then "(second entry)".
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import ClassVar

import pytest

from gcpsig.audit import amendments as amendments_gate
from gcpsig.audit import measurement_cascade
from gcpsig.audit.amendments import AMENDMENTS_PATH
from gcpsig.supervised import demotion_drafts as dd
from gcpsig.supervised.lock_in_demotions import (
    LockInDemotionsError,
    PersistedLockInDemotions,
    write_lock_in_demotions,
)
from tests.controls.runners import test_lock_k_driver as _k_suite
from tests.controls.runners.test_aggregator import stand_in_unbuilt_producers
from tests.supervised.test_lock_in_demotions import _record, _Verdict

verdict_dir = _k_suite.verdict_dir
tied = _k_suite.tied

R = "a" * 40
DATE = "2026-12-05"
_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_demotion_drafts.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_demotion_drafts", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _demotions(**changes: object) -> PersistedLockInDemotions:
    """Two failing keys, built by the gate's rule: NYI reasons first, then one per key in order."""
    fields: dict[str, object] = {
        "lock_in_permitted": True,
        "reachable_outcomes": dict.fromkeys((2, 3, 5, 9, 10, 11, 12, 13), True),
        "unreachable_outcomes": {
            1: ["reason a", "reason b"],
            4: ["reason a", "reason b"],
            6: ["reason a"],
            7: ["not yet implementable", "reason b"],
            8: ["reason a"],
        },
        "demoted_by": {1: ("a", "b"), 4: ("a", "b"), 6: ("a",), 7: ("b",), 8: ("a",)},
        "registration_commit": R,
        "lock_record_sha256": "0" * 64,
    }
    fields.update(changes)
    return PersistedLockInDemotions(**fields)  # type: ignore[arg-type]


class TestTheInversion:
    def test_each_failing_control_names_its_reason_and_every_outcome_it_demoted(self) -> None:
        assert dd.failed_controls(_demotions()) == (
            dd.FailedControl("a", "reason a", (1, 4, 6, 8)),
            dd.FailedControl("b", "reason b", (1, 4, 7)),
        )

    def test_no_demotion_gives_no_control(self) -> None:
        assert dd.failed_controls(_demotions(demoted_by={}, unreachable_outcomes={})) == ()

    def test_a_refused_lock_in_has_nothing_to_record(self) -> None:
        with pytest.raises(ValueError):
            dd.failed_controls(_demotions(lock_in_permitted=False))

    def test_a_key_with_two_reasons_is_refused(self) -> None:
        unreachable = dict(_demotions().unreachable_outcomes)
        unreachable[8] = ["reason a, worded otherwise"]
        with pytest.raises(ValueError):
            dd.failed_controls(_demotions(unreachable_outcomes=unreachable))

    def test_an_outcome_short_of_reasons_is_refused(self) -> None:
        """Two failing keys and one reason: no other outcome names either key to cross-check."""
        with pytest.raises(ValueError):
            dd.failed_controls(
                _demotions(demoted_by={1: ("a", "b")}, unreachable_outcomes={1: ["reason b"]})
            )

    def test_another_unit_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(dd, "DRAFT_UNIT", "demoted_outcome")
        with pytest.raises(ValueError):
            dd.failed_controls(_demotions())


class TestTheOrdinal:
    @pytest.mark.parametrize(
        ("log", "expected"),
        [
            ("# Log\n\n## 2026-12-04 — other day\n", 1),
            ("## 2026-12-05 — the first\n", 2),
            ("## 2026-12-05 (second entry) — x\n\n## 2026-12-05 (third entry) — y\n", 4),
            ("## 2026-12-05 — a\n\n## 2026-12-05 (fifth entry) — moved\n", 6),
        ],
        ids=["none", "bare-first", "count-missing-first", "highest-not-count"],
    )
    def test_one_past_the_highest_used(self, tmp_path: Path, log: str, expected: int) -> None:
        path = tmp_path / "amendments.md"
        path.write_text(log, encoding="utf-8")
        assert dd.next_ordinal(DATE, path) == expected

    def test_an_unknown_ordinal_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "amendments.md"
        path.write_text("## 2026-12-05 (zillionth entry) — x\n", encoding="utf-8")
        with pytest.raises(ValueError):
            dd.next_ordinal(DATE, path)


def _written(tmp_path: Path, verdict: _Verdict, registration: str = R) -> tuple[Path, Path]:
    record = _record(tmp_path, registration)
    path = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        verdict,
        path,
        registration=registration,
        lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
    )
    return path, record


def _locked_prereg(tmp_path: Path, date: str = "2026-12-01") -> Path:
    prereg = tmp_path / "pre_registration.md"
    prereg.write_text(f"# P\n\n**Date:** {date}\n\n---\n\nbody\n", encoding="utf-8")
    return prereg


def _two_failures() -> _Verdict:
    built = _demotions()
    return _Verdict(
        reachable_outcomes=dict(built.reachable_outcomes),
        unreachable_outcomes={o: list(r) for o, r in built.unreachable_outcomes.items()},
        demoted_by=dict(built.demoted_by),
    )


class TestTheDrafts:
    @pytest.fixture
    def drafts(self, tmp_path: Path) -> Path:
        path, record = _written(tmp_path, _two_failures())
        log = tmp_path / "log.md"
        log.write_text("## 2026-12-05 — an entry already there\n", encoding="utf-8")
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE, amendments=log)
        out = tmp_path / "drafts.md"
        dd.write_drafts(text, out)
        return out

    def test_one_entry_a_failing_control_at_the_next_free_ordinals(self, drafts: Path) -> None:
        entries = amendments_gate.load_entries(drafts)
        assert [e.heading.split(" — ")[0] for e in entries] == [
            "2026-12-05 (second entry)",
            "2026-12-05 (third entry)",
        ]
        assert "`a`" in entries[0].heading and "Outcomes 1, 4, 6 and 8" in entries[0].heading
        assert "`b`" in entries[1].heading and "Outcomes 1, 4 and 7" in entries[1].heading
        assert "reason a" in entries[0].body and "reason b" in entries[1].body

    def test_the_drafts_pass_the_logs_two_gates(self, drafts: Path, tmp_path: Path) -> None:
        prereg = _locked_prereg(tmp_path)
        assert amendments_gate.check_all(drafts, prereg) == []
        assert measurement_cascade.check_all(drafts) == []
        assert len(amendments_gate.load_entries(drafts)) == 2

    @pytest.mark.parametrize(
        ("old", "gate"),
        [
            ("**Measurements affected:** none.", "measurements"),
            (
                "- **No cascade into `proposal_v2.tex`:** the registered map is applied and no "
                "protocol text changes.\n- `proposal_study2.tex` is not affected; this is Study 1.",
                "amendments",
            ),
            ("**Status of analysis at time of amendment:**", "amendments"),
            ("**What the unamended protocol would have produced:**", "amendments"),
        ],
    )
    def test_each_gate_binds_on_the_drafts(
        self, drafts: Path, tmp_path: Path, old: str, gate: str
    ) -> None:
        """Without the field a gate reads, the drafts fail it: the gates read these files."""
        text = drafts.read_text(encoding="utf-8")
        assert old in text
        drafts.write_text(text.replace(old, "**Changes:** none."), encoding="utf-8")
        prereg = _locked_prereg(tmp_path)
        failures = (
            measurement_cascade.check_all(drafts)
            if gate == "measurements"
            else amendments_gate.check_all(drafts, prereg)
        )
        assert len(failures) == 2

    def test_no_demotion_drafts_no_entry(self, tmp_path: Path) -> None:
        path, record = _written(tmp_path, _Verdict(demoted_by={}))
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE)
        out = tmp_path / "drafts.md"
        dd.write_drafts(text, out)
        assert amendments_gate.load_entries(out) == []

    def test_a_file_of_another_r_is_refused(self, tmp_path: Path) -> None:
        path, record = _written(tmp_path, _two_failures(), registration="b" * 40)
        with pytest.raises(LockInDemotionsError):
            dd.draft_entries(path, registration=R, lock_record=record, date=DATE)

    def test_another_unit_is_refused_through_the_drafter(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path, record = _written(tmp_path, _two_failures())
        monkeypatch.setattr(dd, "DRAFT_UNIT", "demoted_outcome")
        with pytest.raises(ValueError):
            dd.draft_entries(path, registration=R, lock_record=record, date=DATE)


class TestThePhases:
    """A failing control that is a phase's own Type-I calibration demotes the phase (§10's first
    bullet: the Phase-5 arms of §6.8.1 and §6.8.2 demote Phase 5, §6.8.5(a) Phase 4), and its draft
    states it; every other control's draft states that it demotes none. Oracles: the file's
    ``demoted_phases`` written by hand, §10's bullets, and the log's two gates."""

    PHASES: ClassVar[dict[str, tuple[str, ...]]] = {"Phase 5": ("a",)}
    PHASE_REASONS: ClassVar[dict[str, list[str]]] = {"Phase 5": ["reason a"]}

    def test_a_control_s_phase_is_read_beside_its_outcomes(self) -> None:
        demotions = _demotions(demoted_phases=self.PHASES, demoted_phase_reasons=self.PHASE_REASONS)
        assert dd.failed_controls(demotions) == (
            dd.FailedControl("a", "reason a", (1, 4, 6, 8), ("Phase 5",)),
            dd.FailedControl("b", "reason b", (1, 4, 7), ()),
        )

    @pytest.mark.parametrize(
        ("phases", "reasons"),
        [
            ({"Phase 5": ("a",)}, {"Phase 5": ["reason a, worded otherwise"]}),
            ({"Phase 4": ("c",)}, {"Phase 4": ["reason c"]}),
        ],
        ids=["another-reason", "a-key-demoting-no-outcome"],
    )
    def test_a_phase_the_outcomes_do_not_bear_out_is_refused(
        self, phases: dict[str, tuple[str, ...]], reasons: dict[str, list[str]]
    ) -> None:
        with pytest.raises(ValueError):
            dd.failed_controls(_demotions(demoted_phases=phases, demoted_phase_reasons=reasons))

    def test_through_the_drafter_each_control_states_its_phase(self, tmp_path: Path) -> None:
        verdict = _two_failures()
        verdict.demoted_phases = dict(self.PHASES)
        verdict.demoted_phase_reasons = dict(self.PHASE_REASONS)
        path, record = _written(tmp_path, verdict)
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE)
        drafts = tmp_path / "drafts.md"
        dd.write_drafts(text, drafts)
        a, b = amendments_gate.load_entries(drafts)
        assert a.heading.endswith("and Phase 5 is demoted") and "Phase" not in b.heading
        assert "**Phase demoted:** Phase 5, to exploratory supplementary analysis" in a.body
        assert "its tests are not ledger entries" in a.body and "Phases 3 and 5" not in a.body
        assert "**Phase demoted:** none." in b.body
        assert "whether the failure also demotes a phase" not in text
        assert amendments_gate.check_all(drafts, _locked_prereg(tmp_path)) == []
        assert measurement_cascade.check_all(drafts) == []

    def test_a_phase_4_draft_carries_section_10_s_phase_4_bullet(self, tmp_path: Path) -> None:
        verdict = _two_failures()
        verdict.demoted_phases = {"Phase 4": ("b",)}
        verdict.demoted_phase_reasons = {"Phase 4": ["reason b"]}
        path, record = _written(tmp_path, verdict)
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE)
        drafts = tmp_path / "drafts.md"
        dd.write_drafts(text, drafts)
        a, b = amendments_gate.load_entries(drafts)
        assert b.heading.endswith("and Phase 4 is demoted")
        assert "lock-in proceeds for Phases 3 and 5" in b.body
        assert "**Phase demoted:** none." in a.body


class TestTheLogIsNotWritten:
    def _sha(self) -> str:
        return hashlib.sha256(AMENDMENTS_PATH.read_bytes()).hexdigest()

    def test_the_log_is_refused_by_its_path_and_through_a_link(self, tmp_path: Path) -> None:
        before = self._sha()
        with pytest.raises(ValueError):
            dd.write_drafts("## 2026-12-05 — x\n", AMENDMENTS_PATH)
        link = tmp_path / "link.md"
        link.symlink_to(AMENDMENTS_PATH)
        with pytest.raises(ValueError):
            dd.write_drafts("## 2026-12-05 — x\n", link)
        assert self._sha() == before

    def test_an_existing_file_is_not_overwritten(self, tmp_path: Path) -> None:
        out = tmp_path / "drafts.md"
        out.write_text("kept\n")
        with pytest.raises(FileExistsError):
            dd.write_drafts("new\n", out)
        assert out.read_text() == "kept\n"

    def test_the_script_refuses_the_log_and_writes_a_new_file(self, tmp_path: Path) -> None:
        path, record = _written(tmp_path, _two_failures())
        argv = ["--demotions", str(path), "--registration", R, "--lock-record", str(record)]
        argv += ["--date", DATE]
        before = self._sha()
        assert script.main([*argv, "--out", str(AMENDMENTS_PATH)]) == 1
        assert self._sha() == before
        out = tmp_path / "drafts.md"
        assert script.main([*argv, "--out", str(out)]) == 0
        assert len(amendments_gate.load_entries(out)) == 2


class TestFromTheRealKStep:
    """The K step on the aggregator suite's directory with §6.8.4's verdict deleted."""

    def test_the_draft_names_section_10s_row_for_the_failing_control(
        self, verdict_dir: Path, tied: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stand_in_unbuilt_producers(monkeypatch)
        _k_suite._demoting_directory(verdict_dir)
        code, out = _k_suite._run(verdict_dir, tmp_path, tied)
        assert code == 0
        demotions = _k_suite.driver.default_demotions_path(verdict_dir)
        text = dd.draft_entries(
            demotions,
            registration=tied,
            lock_record=out / "calibration_lock_record.yaml",
            date=DATE,
        )
        drafts = tmp_path / "drafts.md"
        dd.write_drafts(text, drafts)
        entries = amendments_gate.load_entries(drafts)
        assert len(entries) == 1
        assert "Outcomes 1, 4, 6 and 12" in entries[0].heading
        assert "§6.8.4" in entries[0].heading
        assert amendments_gate.check_all(drafts, _locked_prereg(tmp_path)) == []
        assert measurement_cascade.check_all(drafts) == []


class TestTheTestDrafts:
    """One draft per primary battery test the gate demoted, after the controls' drafts, the
    ordinals running on. Oracles: the file's ``demoted_tests`` written by hand, §10's battery bullets,
    §7.7's rule 4 for §6.9.9 (a base Outcome 8 engages it alone), and the log's two gates."""

    TESTS: ClassVar[dict[str, tuple[str, ...]]] = {
        "§6.9.9": ("§6.9.9 (validation)",),
        "§6.9.2": ("§9.4 battery (lock-in).§6.9.2",),
    }
    REASONS: ClassVar[dict[str, list[str]]] = {
        "§6.9.9": ["validation failed"],
        "§6.9.2": ["§6.9.2 demoted: below 80%"],
    }

    def _written(self, tmp_path: Path, verdict: _Verdict) -> tuple[Path, Path]:
        record = _record(tmp_path, R)
        path = tmp_path / "lock_in_demotions.json"
        write_lock_in_demotions(
            verdict,
            path,
            registration=R,
            lock_record_sha256=hashlib.sha256(record.read_bytes()).hexdigest(),
            demoted_tests=self.TESTS,
            demoted_test_reasons=self.REASONS,
        )
        return path, record

    def test_the_tests_are_read_in_section_order(self) -> None:
        demotions = _demotions(demoted_tests=self.TESTS, demoted_test_reasons=self.REASONS)
        assert dd.demoted_tests(demotions) == (
            dd.DemotedTest("§6.9.2", self.TESTS["§6.9.2"], tuple(self.REASONS["§6.9.2"])),
            dd.DemotedTest("§6.9.9", self.TESTS["§6.9.9"], tuple(self.REASONS["§6.9.9"])),
        )

    def test_a_refused_lock_in_has_no_test_to_record(self) -> None:
        with pytest.raises(ValueError):
            dd.demoted_tests(
                _demotions(
                    lock_in_permitted=False,
                    demoted_tests=self.TESTS,
                    demoted_test_reasons=self.REASONS,
                )
            )

    def test_controls_then_tests_at_the_next_free_ordinals_through_both_gates(
        self, tmp_path: Path
    ) -> None:
        path, record = self._written(tmp_path, _two_failures())
        log = tmp_path / "log.md"
        log.write_text("## 2026-12-05 — an entry already there\n", encoding="utf-8")
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE, amendments=log)
        drafts = tmp_path / "drafts.md"
        dd.write_drafts(text, drafts)
        entries = amendments_gate.load_entries(drafts)
        assert [e.heading.split(" — ")[0] for e in entries] == [
            "2026-12-05 (second entry)",
            "2026-12-05 (third entry)",
            "2026-12-05 (fourth entry)",
            "2026-12-05 (fifth entry)",
        ]
        assert "§6.9.2" in entries[2].heading and "§6.9.9" in entries[3].heading
        assert "§7.5" in entries[3].body and "§7.5" not in entries[2].body
        assert amendments_gate.check_all(drafts, _locked_prereg(tmp_path)) == []
        assert measurement_cascade.check_all(drafts) == []

    def test_tests_alone_are_drafted(self, tmp_path: Path) -> None:
        path, record = self._written(tmp_path, _Verdict(demoted_by={}))
        text = dd.draft_entries(path, registration=R, lock_record=record, date=DATE)
        drafts = tmp_path / "drafts.md"
        dd.write_drafts(text, drafts)
        assert len(amendments_gate.load_entries(drafts)) == 2
