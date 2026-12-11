"""The freeze check reads one amendment entry for each change (amendment 2026-12-11, first entry).

Oracle: the decided text. The Lock-in clause's "The freeze is machine-checked", as amended
2026-12-11 (first entry): "After R, each commit that changes Appendix A, §7's decision rules or
§4.3's splits, and after K each commit that changes ``configs/registered.yaml``, needs its own
amendment entry dated after the lock and naming what it changes, added to the amendment log in that
commit or a later one; so does a change to any of them not yet committed. The check fails until it
is. No entry answers for two changes." And the entry's "How it is read":

- "A part's changes are the commits after R that change its text. The file's are the commits after
  the calibration commit in force that change it. Both are taken in commit order. A difference in
  the working tree, not yet committed, counts as one more change."
- "Each change is matched to the earliest entry not yet used that names the part or the file and
  was added to the log in the change's commit or a later one. The check fails on any change left
  unmatched. Whether an entry was added in a commit is read from git, not from the entry's date."
- "A single entry added after several changes answers for one of them only."
- "Each frozen part and the file keep their own list of changes. An entry naming two parts answers
  one change to each."
- "Under the R′ route ... R′'s own entry is added in R′'s commit, before K′. So it answers no change
  to ``registered.yaml`` after K′."

Every history is a scratch repository built along the route (:mod:`tests.audit.rprime_history`),
and every cell is read through the real entry point, :func:`check_freeze`
(``docs/testing_instructions.md`` §2.5). The matcher's optimality is checked against a maximum
matching computed by exhaustion, not by the matcher (§3). The entry's key and the naming rule are
read against the real amendment log's own entry of 2026-12-11 (second entry), as the log writes it
(§2.8).
"""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest

from gcpsig.audit.amendments import entries_from_text
from gcpsig.audit.post_lock_freeze import (
    REGISTERED_REL,
    WORKING_TREE,
    check_freeze,
    unanswered_changes,
)
from tests.audit.rprime_history import FIX_DATE, LOCKED, History, header

_ROOT = Path(__file__).resolve().parents[2]
PREREG_REL = "docs/pre_registration.md"
LOG_REL = "docs/amendments.md"
#: Entry headings dated after the scratch lock date, ``LOCKED`` (2027-01-10).
E1, E2, E3 = "2027-03-01", "2027-03-01 (second entry)", "2027-03-02"
#: Each frozen part's text in the scratch pre-registration, and the part's name.
RULE, TABLE = "p < 0.005", "| B | 10,000 |"


@pytest.fixture
def history(tmp_path: Path) -> History:
    return History(tmp_path / "repo").register()


def _entry(heading: str, named: str, body: str = "") -> str:
    """An amendment entry whose "Sections affected" field names ``named``."""
    return (
        f"\n## {heading} — a change\n\n**Status of analysis at time of amendment:** post-lock."
        f"{body}\n\n**Sections affected:** {named}. No cascade into `proposal_v2.tex`.\n\n"
        "**Measurements affected:** none.\n"
    )


def _edit(history: History, *replacements: tuple[str, str]) -> dict[str, str]:
    """The pre-registration as the working tree holds it, with each ``(old, new)`` applied."""
    text = history.prereg_text()
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    return {PREREG_REL: text}


def _logged(history: History, *entries: str) -> dict[str, str]:
    """The amendment log as the working tree holds it, with ``entries`` appended."""
    log = (history.root / LOG_REL).read_text(encoding="utf-8")
    return {LOG_REL: log + "".join(entries)}


def _only(history: History) -> str:
    failures = check_freeze(history.root)
    assert len(failures) == 1, failures
    return failures[0]


# ------------------------------------------------------------------ one part, in commit order


class TestOnePartInCommitOrder:
    def test_two_commits_changing_one_part_with_one_entry_fail_naming_the_second(
        self, history: History
    ) -> None:
        """ "No entry answers for two changes": the entry, added with the second change, could
        answer either; the first change takes it, and the second is left."""
        c1 = history.commit("c1", _edit(history, (RULE, "p < 0.004")))
        c2 = history.commit(
            "c2",
            {**_edit(history, ("p < 0.004", "p < 0.003")), **_logged(history, _entry(E1, "§7.1"))},
        )
        failure = _only(history)
        assert failure.startswith("§7.1") and c2[:12] in failure and c1[:12] not in failure

    @pytest.mark.parametrize("both_in_the_second", [False, True], ids=["one-each", "both-later"])
    def test_the_same_with_two_entries_passes(
        self, history: History, both_in_the_second: bool
    ) -> None:
        first = _logged(history) if both_in_the_second else _logged(history, _entry(E1, "§7.1"))
        history.commit("c1", {**_edit(history, (RULE, "p < 0.004")), **first})
        later = (
            (_entry(E1, "§7.1"), _entry(E2, "§7")) if both_in_the_second else (_entry(E2, "§7"),)
        )
        history.commit(
            "c2", {**_edit(history, ("p < 0.004", "p < 0.003")), **_logged(history, *later)}
        )
        assert check_freeze(history.root) == []

    def test_an_entry_added_before_its_change_does_not_answer_it(self, history: History) -> None:
        """Dated after the lock and naming the part, but added to the log before the change:
        "added to the amendment log in that commit or a later one" reads git, not the date."""
        c1 = history.commit("c1: the entry first", _logged(history, _entry(E1, "§7.1")))
        c2 = history.commit("c2: the change after it", _edit(history, (RULE, "p < 0.004")))
        failure = _only(history)
        assert c2[:12] in failure and c1[:12] not in failure
        history.commit("c3: an entry of its own", _logged(history, _entry(E2, "§7.1")))
        assert check_freeze(history.root) == []

    def test_an_entry_added_after_its_change_answers_it_and_the_check_fails_until_then(
        self, history: History
    ) -> None:
        c1 = history.commit("c1", _edit(history, (RULE, "p < 0.004")))
        assert c1[:12] in _only(history)
        history.commit("c2: something else", {"docs/notes.md": "a note\n"})
        assert c1[:12] in _only(history)
        history.commit("c3: the entry", _logged(history, _entry(E1, "§7.1")))
        assert check_freeze(history.root) == []

    def test_an_entry_held_at_r_answers_no_change_after_r(self, tmp_path: Path) -> None:
        """An entry dated after the lock that R's own log already holds was added at R or before
        it, so before every change after R: it is not "added ... in that commit or a later
        one"."""
        history = History(tmp_path / "repo").register(
            {LOG_REL: "# Amendments\n" + _entry(E1, "§7.1")}
        )
        c1 = history.commit("c1", _edit(history, (RULE, "p < 0.004")))
        assert c1[:12] in _only(history)


# ------------------------------------------------------------------ the working tree


class TestTheWorkingTree:
    def test_a_change_not_yet_committed_needs_its_own_entry_and_an_uncommitted_one_answers_it(
        self, history: History
    ) -> None:
        c1 = history.commit(
            "c1", {**_edit(history, (RULE, "p < 0.004")), **_logged(history, _entry(E1, "§7.1"))}
        )
        assert check_freeze(history.root) == []
        history.change(_edit(history, ("p < 0.004", "p < 0.003")))
        failure = _only(history)
        assert WORKING_TREE in failure and c1[:12] not in failure
        history.change(_logged(history, _entry(E2, "§7.1")))
        assert check_freeze(history.root) == []

    def test_an_uncommitted_entry_answers_a_committed_change(self, history: History) -> None:
        """An entry only the working tree's log holds is added after every commit."""
        c1 = history.commit("c1", _edit(history, (RULE, "p < 0.004")))
        assert c1[:12] in _only(history)
        history.change(_logged(history, _entry(E1, "§7.1")))
        assert check_freeze(history.root) == []


# ------------------------------------------------------------------ two parts, their own lists


class TestTwoParts:
    def test_one_commit_changing_both_with_one_entry_naming_both_passes(
        self, history: History
    ) -> None:
        """ "one amendment that changes §7's decision rules and Appendix A in one commit needs one
        entry, as today"; the mirror, an entry naming one of them, leaves the other's change."""
        both = _edit(history, (RULE, "p < 0.004"), (TABLE, "| B | 20,000 |"))
        history.commit("c1", {**both, **_logged(history, _entry(E1, "§7.1 and Appendix A"))})
        assert check_freeze(history.root) == []
        history.change(_edit(history, ("p < 0.004", "p < 0.003"), ("20,000", "30,000")))
        history.change(_logged(history, _entry(E2, "§7.1")))
        assert _only(history).startswith("Appendix A")

    def test_the_same_pair_changed_in_two_commits_with_one_entry_naming_both_fails(
        self, history: History
    ) -> None:
        history.commit("c1", _edit(history, (RULE, "p < 0.004"), (TABLE, "| B | 20,000 |")))
        c2 = history.commit(
            "c2",
            {
                **_edit(history, ("p < 0.004", "p < 0.003"), ("20,000", "30,000")),
                **_logged(history, _entry(E1, "§7.1 and Appendix A")),
            },
        )
        failures = check_freeze(history.root)
        assert sorted(f.split(" ", 1)[0] for f in failures) == ["Appendix", "§7.1"]
        assert all(c2[:12] in f for f in failures)


# ------------------------------------------------------------------ first-parent order


class TestFirstParentOrder:
    @pytest.mark.parametrize("on_a_branch", [True, False], ids=["merged", "on-the-line"])
    def test_a_side_branch_s_changes_enter_once_at_its_merge(
        self, history: History, on_a_branch: bool
    ) -> None:
        """Two commits changing §7.1 and one entry. Made on a side branch and merged, they reach
        the line in one commit, the merge, with the entry: one change, answered. Made on the line
        itself they are two changes and the second is left (the mirror)."""
        line = history.git("rev-parse", "--abbrev-ref", "HEAD")
        if on_a_branch:
            history.git("checkout", "-q", "-b", "side")
        history.commit("b1", _edit(history, (RULE, "p < 0.004")))
        history.commit(
            "b2",
            {**_edit(history, ("p < 0.004", "p < 0.003")), **_logged(history, _entry(E1, "§7"))},
        )
        if on_a_branch:
            history.git("checkout", "-q", line)
            history.git("merge", "-q", "--no-ff", "side", "-m", "merge the side branch")
            assert check_freeze(history.root) == []
        else:
            assert _only(history).startswith("§7.1")

    @pytest.mark.parametrize("line_edits", [False, True], ids=["line-unedited", "line-edited"])
    def test_r_merged_from_a_side_branch_is_read_from_the_merge_against_r(
        self, tmp_path: Path, line_edits: bool
    ) -> None:
        """R made on a side branch and merged keeping the line's own text, so R's §7.1 is not
        on the line. The commits after R are those that descend from it, and the first, the
        merge, is read against R: the difference is one change, there, as the check read it before
        2026-12-11 (R against the working tree).

        Without an edit on the line (``line-unedited``), the merge read against its first parent,
        which never held R's text, would change nothing, and the check would pass. With one
        (``line-edited``: m1, before the merge, not after R), the change still enters at the
        merge: m1 does not descend from R and is not read as a change after it."""
        history = History(tmp_path / "repo")
        history.commit("P", {PREREG_REL: header(), LOG_REL: "# Amendments\n"})
        line = history.git("rev-parse", "--abbrev-ref", "HEAD")
        history.git("checkout", "-q", "-b", "registration")
        history.r = history.commit("R", _edit(history, (RULE, "p < 0.004")))
        history.git("checkout", "-q", line)
        held = "p < 0.006" if line_edits else RULE
        m1 = history.commit("m1: the line's own edit", _edit(history, (RULE, held)))
        history.git("merge", "-q", "--no-ff", "-s", "ours", "registration", "-m", "M")
        merge = history.git("rev-parse", "HEAD")
        recorded = header((history.r, None)).replace(RULE, held)
        history.commit("H1: the header records R", {PREREG_REL: recorded})
        failure = _only(history)
        assert failure.startswith("§7.1") and merge[:12] in failure and m1[:12] not in failure

    def test_a_head_that_does_not_descend_from_r_fails(self, history: History) -> None:
        """No commit order runs from R to such a HEAD, though its frozen parts are R's."""
        history.git("checkout", "-q", "--orphan", "elsewhere")
        history.commit("the same tree, off R's history")
        assert "does not descend" in _only(history)


# ------------------------------------------------------------------ an entry's key


class TestTheEntryKey:
    def test_a_later_edit_to_an_entry_s_body_does_not_move_it(self, history: History) -> None:
        """The entry is keyed by its header line: added at c1, before the change at c2, though c2
        rewrites its body."""
        history.commit("c1", _logged(history, _entry(E1, "§7.1")))
        log = (history.root / LOG_REL).read_text(encoding="utf-8")
        edited = log.replace(_entry(E1, "§7.1"), _entry(E1, "§7.1", body=" Reworded."))
        assert edited != log
        c2 = history.commit("c2", {**_edit(history, (RULE, "p < 0.004")), LOG_REL: edited})
        assert c2[:12] in _only(history)

    def test_an_entry_whose_header_line_changes_is_added_again(self, history: History) -> None:
        """The mirror, pinning what the key is: a new header line is a new entry, added at c2."""
        history.commit("c1", _logged(history, _entry(E1, "§7.1")))
        log = (history.root / LOG_REL).read_text(encoding="utf-8")
        renamed = log.replace(f"## {E1} — a change", f"## {E1} — a change, renamed")
        assert renamed != log
        history.commit("c2", {**_edit(history, (RULE, "p < 0.004")), LOG_REL: renamed})
        assert check_freeze(history.root) == []

    def test_the_real_log_s_entry_answers_one_change_to_the_part_it_names(
        self, tmp_path: Path
    ) -> None:
        """§2.8: the entry of 2026-12-11 (second entry), header line and body as the real log
        writes them, names Appendix A in a bulleted "Sections affected" field. With the lock at
        2026-12-10 it answers the change it is added with, and only that one."""
        real = (_ROOT / LOG_REL).read_text(encoding="utf-8")
        start = real.index("\n## 2026-12-11 (second entry) ") + 1
        end = real.find("\n## ", start)
        before, added = real[:start], real[: len(real) if end == -1 else end + 1]
        (entry,) = entries_from_text(added[start:])
        assert "Appendix A" in (entry.sections_field or "")
        history = History(tmp_path / "repo")
        history.register({LOG_REL: before})
        history.commit(
            "the lock date before the entry's",
            {PREREG_REL: header((history.r, None)).replace(LOCKED, "2026-12-10")},
        )
        history.commit("c1", {**_edit(history, (TABLE, "| B | 20,000 |")), LOG_REL: added})
        assert check_freeze(history.root) == []
        c2 = history.commit("c2", _edit(history, ("20,000", "30,000")))
        failure = _only(history)
        assert failure.startswith("Appendix A") and c2[:12] in failure


# ------------------------------------------------------------------ configs/registered.yaml


class TestTheRegisteredFile:
    def test_changed_twice_after_k_with_one_entry_fails(self, history: History) -> None:
        history.calibrate()
        history.commit(
            "c1",
            {
                REGISTERED_REL: "schema_version: 1\nc: 1.0\n",
                **_logged(history, _entry(E1, f"`{REGISTERED_REL}`")),
            },
        )
        c2 = history.commit("c2", {REGISTERED_REL: "schema_version: 1\nc: 1.5\n"})
        failure = _only(history)
        assert failure.startswith(REGISTERED_REL) and c2[:12] in failure
        history.commit("c3", _logged(history, _entry(E2, f"`{REGISTERED_REL}`")))
        assert check_freeze(history.root) == []

    def test_its_list_is_its_own(self, history: History) -> None:
        """One entry naming §7.1 and the file answers one change to each, in one commit."""
        history.calibrate()
        history.commit(
            "c1",
            {
                **_edit(history, (RULE, "p < 0.004")),
                REGISTERED_REL: "schema_version: 1\nc: 1.0\n",
                **_logged(history, _entry(E1, f"§7.1; `{REGISTERED_REL}`")),
            },
        )
        assert check_freeze(history.root) == []

    def test_under_the_r_prime_route_r_prime_s_entry_answers_no_change_after_k_prime(
        self, tmp_path: Path
    ) -> None:
        """R′'s entry, dated after the lock, names ``configs/registered.yaml`` (which R′
        removes), and is added at R′, before K′: a change after K′ needs an entry of its own,
        committed or not."""
        history = History(tmp_path / "repo").route()
        named = [
            e
            for e in entries_from_text((history.root / LOG_REL).read_text(encoding="utf-8"))
            if e.heading.startswith(FIX_DATE)
        ]
        assert len(named) == 1 and REGISTERED_REL in (named[0].sections_field or "")
        history.k_prime = history.calibrate()
        assert check_freeze(history.root) == []
        c1 = history.commit("c1", {REGISTERED_REL: "schema_version: 2\n"})
        failure = _only(history)
        assert failure.startswith(REGISTERED_REL) and c1[:12] in failure
        history.commit("c2", _logged(history, _entry(E3, f"`{REGISTERED_REL}`")))
        assert check_freeze(history.root) == []
        history.change({REGISTERED_REL: "schema_version: 3\n"})
        assert WORKING_TREE in _only(history)


# ------------------------------------------------------------------ the matcher


def _most_answered(changes: tuple[int, ...], added: tuple[int, ...]) -> int:
    """The largest number of changes any one-to-one assignment answers, by exhaustion.

    Independent of the matcher: every injection of some changes into the entries is tried, an
    entry answering a change when it was added at the change's position or after it.
    """
    for size in range(min(len(changes), len(added)), 0, -1):
        for chosen in itertools.combinations(range(len(changes)), size):
            for given in itertools.permutations(range(len(added)), size):
                if all(added[e] >= changes[c] for c, e in zip(chosen, given, strict=True)):
                    return size
    return 0


class TestTheMatcher:
    @pytest.mark.parametrize("n_changes", [0, 1, 2, 3, 4])
    def test_greedy_answers_as_many_as_any_assignment(self, n_changes: int) -> None:
        """Every instance with up to four changes at positions 0-3 and up to four entries at -1-3
        (-1: held at R): the count left equals the changes less the most any assignment answers,
        and the changes it answers can all be answered at once."""
        for changes in itertools.combinations_with_replacement(range(4), n_changes):
            for n_added in range(5):
                for added in itertools.product(range(-1, 4), repeat=n_added):
                    left = unanswered_changes(changes, added)
                    assert len(left) == n_changes - _most_answered(changes, added)
                    answered = tuple(c for i, c in enumerate(changes) if i not in left)
                    assert _most_answered(answered, added) == len(answered)

    def test_the_earliest_feasible_entry_is_taken(self) -> None:
        """Changes at 0 and 1, entries added at 1 and 0: the first change must take the entry at
        0, leaving the one at 1 for the second. Taking the later entry first leaves one."""
        assert unanswered_changes([0, 1], [1, 0]) == []
        assert unanswered_changes([1, 0], [0, 1]) == []

    def test_one_entry_answers_one_change(self) -> None:
        assert unanswered_changes([2, 2], [5]) == [1]
        assert unanswered_changes([0, 1], [1]) == [1]
