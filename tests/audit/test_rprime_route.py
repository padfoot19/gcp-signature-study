"""The R′ route's readers: the header chain, K′'s search, the fix check, the freeze, the lock state.

Oracle: the Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh
entry, clarifying amendment 2026-12-08, sixth entry), item by item:

1. R′ descends from the commit at which check 2 failed, and outside ``docs/`` its tree is R's with
   the fix applied (K's two files and the freeze removed);
2. its entry lists, under "Files the fix changes", every path the fix changes outside ``docs/``,
   and the paths outside ``docs/`` that differ between R and R′ must be exactly those;
3. R′ is recorded in the header after R, in the same form, its entry named beside it; the commit
   recorded last is in force;
4. the calibration commit in force is the first commit after the registration commit in force
   that adds ``configs/registered.yaml``; until K′ is made no step ordered after K runs;
5. a change since the first registration to a frozen region still needs an entry naming it;
7. the route is tested on synthetic repositories before registration.

Each history is built along the route (:mod:`tests.audit.rprime_history`), one commit moved off it
for the cell. With R alone every reader behaves as before: their own suites
(``test_post_lock_freeze.py``, ``test_phase1_run.py``) pass unchanged. Each guard is exercised
through its real entry point (``docs/testing_instructions.md`` §2.5): :func:`check_freeze`,
:func:`read_lock_state` with :func:`contact_failures`, and ``scripts/study1_outcome.py``'s
``main``. The entry-name reader is exercised on the real amendment log and pre-registration (§2.8).
"""

from __future__ import annotations

import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.acquisition.phase1_run import Contact, contact_failures, read_lock_state
from gcpsig.audit.amendments import entries_from_text
from gcpsig.audit.post_lock_freeze import (
    _ENTRY_NAMED,
    CALIBRATION_RECORD_REL,
    REGISTERED_REL,
    _entry_of,
    calibration_commit,
    calibration_in_force,
    check_freeze,
    committed_registration,
    committed_registration_chain,
    declared_fix_files,
    fix_failures,
    registration_chain,
    registration_commit,
)
from tests.audit.rprime_history import (
    CONFIG,
    DRIVER,
    FIX_DATE,
    FIX_ENTRY,
    FIXED,
    PRIME,
    UNTOUCHED,
    History,
    entry,
    header,
    load_script,
)

_ROOT = Path(__file__).resolve().parents[2]
_REAL_PREREG = _ROOT / "docs" / "pre_registration.md"
_REAL_LOG = _ROOT / "docs" / "amendments.md"


@pytest.fixture
def history(tmp_path: Path) -> History:
    return History(tmp_path / "repo")


# --------------------------------------------------------------------------- the header (3)


class TestTheHeaderChain:
    def test_each_registration_commit_is_read_in_order_the_last_in_force(self) -> None:
        text = header(("a" * 40, None), ("b" * 40, FIX_ENTRY), ("c" * 12, "amendment 2027-03-01"))
        assert registration_chain(text) == ("a" * 40, "b" * 40, "c" * 12)
        assert registration_commit(text) == "c" * 12

    def test_r_alone_is_read_as_before(self) -> None:
        text = header(("a" * 40, None))
        assert registration_chain(text) == ("a" * 40,)
        assert registration_commit(text) == "a" * 40

    def test_a_hash_below_the_header_is_not_a_registration(self) -> None:
        text = header(("a" * 40, None)) + f"\nthe registration commit R{PRIME} `" + "b" * 40 + "`\n"
        assert registration_chain(text) == ("a" * 40,)

    def test_a_draft_records_none(self) -> None:
        assert registration_chain(header()) == ()
        assert registration_commit(header()) is None

    def test_the_real_header_s_hashes_are_the_chain(self) -> None:
        """Each commit hash in the real header is a registration commit's: none until R is
        recorded in the commit after it, then R, then each R′."""
        header_text = _REAL_PREREG.read_text(encoding="utf-8").split("\n---", 1)[0]
        assert registration_chain(_REAL_PREREG.read_text(encoding="utf-8")) == tuple(
            re.findall(r"`([0-9a-f]{7,40})`", header_text)
        )

    def test_the_committed_header_is_read(self, history: History) -> None:
        history.route()
        assert committed_registration_chain(history.root) == (history.r, history.r_prime)
        assert committed_registration(history.root) == history.r_prime
        assert committed_registration_chain(history.root, history.h1) == (history.r,)


# --------------------------------------------------------------- the entry named beside R′ (§2.8)


class TestTheEntryNamedBesideR:
    """The header names R′'s entry as the documents name entries, and the log is read by the same
    heading rule the amendment audit reads. Both forms are read against the real documents."""

    def test_the_real_pre_registration_names_entries_in_the_form_read(self) -> None:
        text = _REAL_PREREG.read_text(encoding="utf-8")
        named = _ENTRY_NAMED.search(text, text.index("amendment 2026-12-08, sixth entry"))
        assert named is not None
        assert (named.group("date"), named.group("word")) == ("2026-12-08", "sixth")

    def test_a_named_ordinal_finds_its_one_real_entry(self) -> None:
        log = _REAL_LOG.read_text(encoding="utf-8")
        found = _entry_of(log, "2026-12-08", "sixth")
        assert [e.heading[:25] for e in found] == ["2026-12-08 (sixth entry) "]

    @pytest.mark.parametrize("word", [None, "first"])
    def test_a_date_s_first_entry_is_named_with_or_without_its_ordinal(
        self, word: str | None
    ) -> None:
        log = _REAL_LOG.read_text(encoding="utf-8")
        found = _entry_of(log, "2026-12-08", word)
        assert len(found) == 1
        assert found[0].heading.startswith("2026-12-08 — §4.1")

    def test_another_ordinal_finds_its_own_real_entry(self) -> None:
        log = _REAL_LOG.read_text(encoding="utf-8")
        assert [e.heading[:28] for e in _entry_of(log, "2026-12-08", "second")] == [
            "2026-12-08 (second entry) — "
        ]


class TestTheDeclaredFiles:
    @pytest.mark.parametrize(
        "field",
        [
            "**Files the fix changes:** `src/x.py`, `scripts/y.py`.",
            "**Files the fix changes**: `src/x.py` and `scripts/y.py`.",
            "**Files the fix changes:**\n- `src/x.py`\n- `scripts/y.py`",
        ],
        ids=["colon-inside", "colon-outside", "bulleted"],
    )
    def test_every_backticked_path_in_the_field_is_declared(self, field: str) -> None:
        (parsed,) = entries_from_text(f"## {FIX_DATE} — x\n\n{field}\n\n`not/this.py`\n")
        assert declared_fix_files(parsed) == ("scripts/y.py", "src/x.py")

    def test_the_field_ends_at_the_next_label(self) -> None:
        text = f"## {FIX_DATE} — x\n\n**Files the fix changes:** `src/x.py`\n**Why:** `src/z.py`\n"
        (parsed,) = entries_from_text(text)
        assert declared_fix_files(parsed) == ("src/x.py",)

    def test_an_entry_without_the_field_declares_none(self) -> None:
        (parsed,) = entries_from_text(entry(FIX_DATE, declared=None))
        assert declared_fix_files(parsed) is None


# ------------------------------------------------------------------ the fix check (1, 2, 3)


class TestTheFixCheck:
    def test_the_route_as_written_passes(self, history: History) -> None:
        history.route()
        assert fix_failures(history.root, history.prereg_text()) == []

    def test_r_alone_needs_no_fix(self, history: History) -> None:
        history.register()
        assert fix_failures(history.root, history.prereg_text()) == []

    def test_a_path_changed_and_not_declared_fails(self, history: History) -> None:
        history.route(fix={FIXED: "B = 2\n", UNTOUCHED: "A = 2\n"})
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert UNTOUCHED in failure and FIXED not in failure

    def test_a_path_declared_and_not_changed_fails(self, history: History) -> None:
        history.route(declared=(FIXED, DRIVER))
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert DRIVER in failure and FIXED not in failure

    def test_a_document_declared_fails_since_the_check_holds_none(self, history: History) -> None:
        history.route(
            fix={FIXED: "B = 2\n", "docs/archive_days_not_held.csv": "day\n"},
            declared=(FIXED, "docs/archive_days_not_held.csv"),
        )
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "docs/archive_days_not_held.csv" in failure

    def test_a_document_changed_and_not_declared_passes(self, history: History) -> None:
        history.route(fix={FIXED: "B = 2\n", "docs/notes.md": "the failure\n"})
        assert fix_failures(history.root, history.prereg_text()) == []

    def test_r_prime_keeping_k_s_files_fails_on_each(self, history: History) -> None:
        """(b2), not chosen: R′ on the line after K keeping K's files and the freeze differs from
        R by them, outside ``docs/`` and undeclared."""
        history.register().to_failure()
        history.make_r_prime(remove=())
        history.record_r_prime()
        (failure,) = fix_failures(history.root, history.prereg_text())
        for rel in ("configs/registered.yaml", "configs/calibration_lock_record.yaml"):
            assert rel in failure
        assert "configs/era_freeze.json" in failure

    def test_a_field_missing_fails(self, history: History) -> None:
        history.route(declared=None)
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "Files the fix changes" in failure

    def test_no_entry_named_beside_r_prime_fails(self, history: History) -> None:
        history.register().to_failure()
        history.make_r_prime()
        history.record_r_prime(named=None)
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "names no amendment entry" in failure

    def test_an_entry_named_and_absent_from_r_prime_s_log_fails(self, history: History) -> None:
        history.register().to_failure()
        history.make_r_prime()
        history.record_r_prime(named="amendment 2027-02-02")
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "holds 0 entries" in failure

    def test_the_entry_is_read_from_r_prime_s_log_not_the_working_tree(
        self, history: History
    ) -> None:
        """An entry added after R′ is not R′'s: the field is read as R′ commits it."""
        history.register().to_failure()
        history.make_r_prime(log="# Amendments\n")
        log = history.root / "docs" / "amendments.md"
        log.write_text(log.read_text(encoding="utf-8") + entry(FIX_DATE, declared=(FIXED,)))
        history.record_r_prime()
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "holds 0 entries" in failure

    def test_an_entry_named_twice_in_the_log_fails(self, history: History) -> None:
        history.register().to_failure()
        twice = "# Amendments\n" + entry(FIX_DATE, declared=(FIXED,)) * 2
        history.make_r_prime(log=twice)
        history.record_r_prime()
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "holds 2 entries" in failure

    def test_the_named_ordinal_is_the_entry_read(self, history: History) -> None:
        """Beside R′, "amendment 2027-02-01, second entry": the second entry's field is read, and
        the first's, which declares another file, is not."""
        history.register().to_failure()
        log = (
            "# Amendments\n"
            + entry(FIX_DATE, declared=(UNTOUCHED,))
            + entry(f"{FIX_DATE} (second entry)", declared=(FIXED,))
        )
        history.make_r_prime(log=log)
        history.record_r_prime(named=f"amendment {FIX_DATE}, second entry")
        assert fix_failures(history.root, history.prereg_text()) == []
        history.record_r_prime(named=f"amendment {FIX_DATE}")
        assert len(fix_failures(history.root, history.prereg_text())) == 2

    def test_r_prime_off_r_s_line_fails(self, history: History) -> None:
        history.register().to_failure()
        line = history.git("rev-parse", "--abbrev-ref", "HEAD")
        history.git("checkout", "-q", "--orphan", "elsewhere")
        side = history.make_r_prime()
        history.git("checkout", "-q", "-f", line)
        history.r_prime = side
        history.record_r_prime()
        failures = fix_failures(history.root, history.prereg_text())
        assert any("does not descend" in f for f in failures)

    def test_an_r_prime_git_cannot_read_fails(self, history: History) -> None:
        history.register().to_failure()
        history.r_prime = "1234567890abcdef1234567890abcdef12345678"
        history.record_r_prime()
        (failure,) = fix_failures(history.root, history.prereg_text())
        assert "not a commit git can read" in failure

    def test_a_second_failure_holds_r_double_prime_to_r_prime(self, history: History) -> None:
        """ "A second such failure needs its own new registration commit, under the same rule,
        with R′ in R's place": R″ is compared with R′, not with R."""
        history.route()
        r_prime = history.r_prime
        history.calibrate()
        history.commit("the second failure")
        second = "2027-02-15"
        r_double = history.make_r_prime(
            fix={UNTOUCHED: "A = 2\n"},
            declared=(UNTOUCHED,),
            heading=second,
            remove=(REGISTERED_REL, CALIBRATION_RECORD_REL),
        )
        history.record((history.r, None), (r_prime, FIX_ENTRY), (r_double, f"amendment {second}"))
        assert fix_failures(history.root, history.prereg_text()) == []


# ---------------------------------------------------------------------- K′'s search (4)


class TestTheCalibrationCommitInForce:
    def test_before_k_prime_there_is_none(self, history: History) -> None:
        history.route()
        chain = registration_chain(history.prereg_text())
        assert calibration_in_force(history.root, chain) is None
        assert calibration_commit(history.root) == history.k

    def test_k_prime_is_the_first_commit_after_r_prime_that_adds_the_file(
        self, history: History
    ) -> None:
        history.route()
        history.k_prime = history.calibrate()
        history.commit("a delete", {REGISTERED_REL: None})
        history.commit("and a re-add", {REGISTERED_REL: "schema_version: 1\n"})
        chain = registration_chain(history.prereg_text())
        assert calibration_in_force(history.root, chain) == history.k_prime
        assert calibration_commit(history.root, history.r_prime) == history.k_prime

    def test_with_r_alone_k_is_read_as_before(self, history: History) -> None:
        history.register()
        k = history.calibrate()
        assert (
            calibration_in_force(history.root, (history.r,))
            == k
            == calibration_commit(history.root)
        )


# ------------------------------------------------------------ the freeze check (2, 4, 5)


class TestTheFreezeCheck:
    def test_the_route_passes_at_h2_and_at_k_prime(self, history: History) -> None:
        history.route()
        assert check_freeze(history.root) == []
        history.calibrate()
        assert check_freeze(history.root) == []

    def test_a_fix_beyond_its_declaration_is_a_freeze_failure(self, history: History) -> None:
        history.route(fix={FIXED: "B = 2\n", UNTOUCHED: "A = 2\n"})
        history.calibrate()
        failures = check_freeze(history.root)
        assert len(failures) == 1 and UNTOUCHED in failures[0]

    def test_code_moved_between_r_prime_and_k_prime_fails(self, history: History) -> None:
        history.route()
        history.commit("code after R-prime", {UNTOUCHED: "A = 3\n"})
        history.calibrate()
        (failure,) = check_freeze(history.root)
        assert UNTOUCHED in failure and history.r_prime[:12] in failure

    def test_a_frozen_region_changed_at_r_prime_is_read_against_the_first_r(
        self, history: History
    ) -> None:
        """Item 5: R′ may carry protocol text its entry changes, and a frozen region it changes
        without an entry naming it fails, read against R, not R′."""
        history.register().to_failure()
        relaxed = history.prereg_text().replace("p < 0.005", "p < 0.01")
        history.make_r_prime(fix={FIXED: "B = 2\n", "docs/pre_registration.md": relaxed})
        recorded = header((history.r, None), (history.r_prime, FIX_ENTRY))
        history.commit(
            "H2", {"docs/pre_registration.md": recorded.replace("p < 0.005", "p < 0.01")}
        )
        (failure,) = check_freeze(history.root)
        assert "§7.1" in failure and history.r[:12] in failure

    def test_an_r_prime_git_cannot_read_raises(self, history: History) -> None:
        history.register().to_failure()
        history.r_prime = "1234567890abcdef1234567890abcdef12345678"
        history.record_r_prime()
        with pytest.raises(RuntimeError):
            check_freeze(history.root)


# --------------------------------------------------------------- the lock state (3, 4)


class TestTheLockState:
    def _state(self, history: History) -> Any:
        return read_lock_state(history.root, driver=history.root / DRIVER)

    def test_at_h2_r_prime_holds_the_code_and_the_main_set_waits_for_k_prime(
        self, history: History
    ) -> None:
        history.route()
        state = self._state(history)
        assert state.registration_commit == history.r_prime
        assert state.code_at_r and state.head_contains_r
        assert state.calibration_commit is None and state.fix_failures == ()
        assert contact_failures(state, Contact.TUNING) == []
        assert contact_failures(state, Contact.MAIN)

    def test_at_k_prime_the_main_set_opens(self, history: History) -> None:
        history.route()
        k_prime = history.calibrate()
        state = self._state(history)
        assert state.calibration_commit == k_prime and state.k_descends_from_r
        assert contact_failures(state, Contact.MAIN) == []

    def test_a_bad_fix_closes_both(self, history: History) -> None:
        history.route(fix={FIXED: "B = 2\n", UNTOUCHED: "A = 2\n"})
        history.calibrate()
        state = self._state(history)
        assert len(state.fix_failures) == 1
        for contact in Contact:
            (failure,) = contact_failures(state, contact)
            assert "not the fix alone" in failure and UNTOUCHED in failure

    def test_configs_held_to_k_prime(self, history: History) -> None:
        history.route()
        history.calibrate()
        history.commit("after K-prime", {CONFIG: "edited\n"})
        state = self._state(history)
        assert state.configs_moved_since_k == (CONFIG,)
        assert contact_failures(state, Contact.TUNING)


# ------------------------------------------------------- the outcome composer reads K′ (4)


@pytest.fixture(scope="module")
def outcome() -> ModuleType:
    return load_script("scripts/study1_outcome.py", "study1_outcome_rprime")


class TestTheOutcomeComposerReadsKPrime:
    """``scripts/study1_outcome.py``'s ``main``: R and K as it reads them, captured where it hands
    them to the composer's commit check, which then refuses so nothing else is read."""

    def _read(
        self, outcome: ModuleType, history: History, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> tuple[str, str | None]:
        seen: dict[str, Any] = {}

        def capture(
            composer: str, *, registration: str, calibration: str | None, repo: Path
        ) -> list[str]:
            seen.update(registration=registration, calibration=calibration)
            return ["stopped here"]

        monkeypatch.setattr(
            outcome, "start_state", lambda _driver: history.git("rev-parse", "HEAD")
        )
        monkeypatch.setattr(outcome, "run_commit_failures", capture)
        argv = [
            *(
                f"--{name}={tmp_path / name}"
                for name in (
                    "phase1-verdict",
                    "phase3-record",
                    "phase4-verdict",
                    "phase4-clone-verdict",
                    "phase5-record",
                    "demotions",
                )
            ),
            f"--out={tmp_path / 'out'}",
            f"--repo={history.root}",
        ]
        assert outcome.main(argv) == 2
        return seen["registration"], seen["calibration"]

    def test_k_prime_at_k_prime(
        self, outcome: ModuleType, history: History, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        history.route()
        k_prime = history.calibrate()
        assert self._read(outcome, history, monkeypatch, tmp_path) == (history.r_prime, k_prime)

    def test_none_before_k_prime(
        self, outcome: ModuleType, history: History, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        history.route()
        assert self._read(outcome, history, monkeypatch, tmp_path) == (history.r_prime, None)

    def test_k_with_r_alone(
        self, outcome: ModuleType, history: History, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        history.register()
        k = history.calibrate()
        assert self._read(outcome, history, monkeypatch, tmp_path) == (history.r, k)
