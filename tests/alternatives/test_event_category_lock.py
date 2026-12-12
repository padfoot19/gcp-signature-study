"""The parts of §6.9.3's lock that read a committed document, read against that document.

The builder itself is driven end to end through its script in
``tests/alternatives/test_event_category_lock_driver.py``. Here, each pattern that scans a real
document is exercised on the real one (``docs/testing_instructions.md`` §2.8):

- **The procedure file's tables.** Oracle: the four frozen files' SHA-256s as
  ``docs/alternatives_diagnostics.md`` recorded them on 2026-12-10 and 2026-12-12, when each was
  checked against its file by ``sha256sum`` apart from this parser.
- **The prompt section.** Oracle: the text between the prompt's heading and the next level-2
  heading, ``## Sealed codes``, found here by ``str.index``.
- **The rules.** Oracle: the rubric's §4, whose numbered rules each assign one category.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives import event_category_lock as lock

REPO = Path(__file__).resolve().parents[2]
PROCEDURE = REPO / lock.PROCEDURE_REL
RUBRIC = REPO / lock.RUBRIC_REL
DIAGNOSTICS = REPO / "docs" / "alternatives_diagnostics.md"

#: The four files the lock reads, as the procedure file's tables commit them.
FROZEN: dict[tuple[lock.Rater, lock.Stage, int], str] = {
    ("A", "tuning", 2): "c739046825b3fd26d79a77f02457099afabb07b3b84b39b9b6cac76e08d52b23",
    ("A", "main", 1): "bf14607ccabfa39631c48e6c1469a9e4fb0a91c61a4ec3a5518b52fbbd5b42b3",
    ("B", "tuning", 2): "7fc11dc54176ab1520c3a82cf19c7612625aeb94dc887c450db9564fa0bfedc8",
    ("B", "main", 1): "c4858fa3657b4d548df6e77cb553ae6b4f1ae63779475aa9b7b22f6e3a8c573a",
}


class TestTheRealProcedureFile:
    def test_its_tables_give_each_frozen_file_the_hash_the_diagnostics_recorded(self) -> None:
        rows = lock.parse_procedure_tables(PROCEDURE.read_text(encoding="utf-8"))
        diagnostics = DIAGNOSTICS.read_text(encoding="utf-8")
        for key, sha in FROZEN.items():
            assert rows[key].sha256 == sha
            assert sha in diagnostics
            rater, stage, round_ = key
            assert rows[key].file.name == f"rater_{rater.lower()}_{stage}_round{round_}.json"
            assert rows[key].events == {"tuning": 42, "main": 468}[stage]
        # Each rater's tuning round 1 is in the tables too, and is not among the files read.
        assert set(rows) == {*FROZEN, ("A", "tuning", 1), ("B", "tuning", 1)}
        assert {s: n for (_, s, n) in FROZEN} == lock.ROUNDS

    def test_rater_a_s_rows_give_the_submission_times_in_utc(self) -> None:
        """Oracle: the 2026-12-10 and 2026-12-12 entries' submission times."""
        rows = lock.parse_procedure_tables(PROCEDURE.read_text(encoding="utf-8"))
        assert rows[("A", "tuning", 2)].note == "2026-12-10 14:34:11"
        assert rows[("A", "main", 1)].note == "2026-12-12 07:04:16"

    def test_the_prompt_section_runs_from_its_heading_to_the_sealed_codes_heading(self) -> None:
        text = PROCEDURE.read_text(encoding="utf-8")
        section = lock.prompt_section(text)
        assert section == text[text.index("## The prompt") : text.index("## Sealed codes")]
        assert "> You are rater B" in section
        assert section.rstrip().endswith("This keeps rater A blind to your codes.")

    @pytest.mark.parametrize(
        "header",
        [
            "| stage | round | file | SHA-256 | events | sealed (commit) |",
            "| stage | round | file | SHA-256 | events | submitted (UTC) |",
        ],
    )
    def test_a_table_left_out_or_given_twice_is_refused(self, header: str) -> None:
        text = PROCEDURE.read_text(encoding="utf-8")
        assert text.count(header) == 1
        with pytest.raises(lock.ProcedureTableError):
            lock.parse_procedure_tables(text.replace(header, "| something | else |"))
        table = text[text.index(header) :].split("\n\n")[0]
        with pytest.raises(lock.ProcedureTableError):
            lock.parse_procedure_tables(f"{text}\n{table}\n")

    def test_two_rows_for_one_round_are_refused(self) -> None:
        text = PROCEDURE.read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if "rater_b_main_round1.json" in line)
        with pytest.raises(lock.ProcedureTableError):
            lock.parse_procedure_tables(text.replace(row, f"{row}\n{row}"))

    @pytest.mark.parametrize(
        ("cell", "broken"),
        [
            ("c4858fa3657b4d548df6e77cb553ae6b4f1ae63779475aa9b7b22f6e3a8c573a", "c4858fa3…"),
            ("| 468 |", "| many |"),
            ("| main | 1 |", "| mains | 1 |"),
            ("| main | 1 |", "| main | one |"),
        ],
    )
    def test_a_row_that_is_not_a_stage_round_file_hash_and_count_is_refused(
        self, cell: str, broken: str
    ) -> None:
        text = PROCEDURE.read_text(encoding="utf-8")
        row = next(line for line in text.splitlines() if "rater_b_main_round1.json" in line)
        assert cell in row
        with pytest.raises(lock.ProcedureTableError):
            lock.parse_procedure_tables(text.replace(row, row.replace(cell, broken)))


def test_a_prompt_section_found_twice_or_not_at_all_is_refused_and_one_at_the_end_runs_to_it() -> (
    None
):
    with pytest.raises(lock.PromptError):
        lock.prompt_section("# Doc\n\n## The raters\n\ntext\n")
    with pytest.raises(lock.PromptError):
        lock.prompt_section("## The prompt\n\n> a\n\n## The prompt, again\n\n> b\n")
    assert (
        lock.prompt_section("# Doc\n\n## The prompt (x)\n\n> a\n") == "## The prompt (x)\n\n> a\n"
    )


def test_the_rules_are_the_rubric_s_section_4_in_order() -> None:
    text = RUBRIC.read_text(encoding="utf-8")
    section = text[text.index("## 4. Decision rules") : text.index("## 5. ")]
    rules = {int(n): c for n, c in re.findall(r"^(\d)\. \*\*`(\w+)`\*\*", section, re.MULTILINE)}
    assert rules == lock.RULE_CATEGORY
    assert set(rules.values()) == {*ec.CATEGORIES, ec.UNCLASSIFIABLE}


def test_the_procedure_names_the_model_section_6_9_3_does() -> None:
    """The procedure's rater B line, read as the rater list writes it."""
    text = PROCEDURE.read_text(encoding="utf-8")
    assert f"**Rater B:** Claude, model `{ec.SECOND_RATER_MODEL}`." in text
