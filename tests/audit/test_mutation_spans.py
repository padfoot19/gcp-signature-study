"""The mutation harness's spans: a mutant must replace exactly the node it names, and must parse.

``ast`` reports ``col_offset`` / ``end_col_offset`` as UTF-8 **byte** offsets; ``generate.py``
sliced a ``str`` with them, and so did ``run_slice.apply_mutant``. Exact on an ASCII line, wrong on
any other. The l2/ chunk-2 campaign (303 mutants at 9e8de70) met it once: on ``l2/load.py:173`` an
em dash before a ``logger.info`` call made the span overshoot by two characters, the
``stmt:drop-call`` mutant spliced ``pass`` onto the following line, the module no longer parsed,
test collection failed, pytest exited 1 with a full report — and the harness scored it ``killed``.
Both producers indexed the same wrong way, so the span check between them agreed. Over the whole
of ``src/gcpsig`` at the fixing commit, 25 of 10,440 generated mutants had such a span.

The oracle for a node's text is ``ast.get_source_segment``, which converts the byte offsets itself
and shares no code with the harness.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from scripts.mutation.generate import collect_file
from scripts.mutation.run_slice import apply_mutant

REPO = Path(__file__).resolve().parents[2]

#: A non-ASCII character before the node on the same line is the case that shifted the span.
_SHIFTED = 'label = "load — skipped"; total = count + 1\n'


def _mutants_of(tmp_path: Path, src: str) -> list[dict[str, object]]:
    module = tmp_path / "pkg" / "mod.py"
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(src, encoding="utf-8")
    return [vars(m) for m in collect_file(module, tmp_path)]


def test_a_mutant_after_a_non_ascii_character_names_its_own_node(tmp_path: Path) -> None:
    tree = ast.parse(_SHIFTED)
    binop = next(n for n in ast.walk(tree) if isinstance(n, ast.BinOp))
    expected = ast.get_source_segment(_SHIFTED, binop)
    assert expected == "count + 1"

    arith = [m for m in _mutants_of(tmp_path, _SHIFTED) if str(m["operator"]).startswith("arith:")]
    assert arith, "the fixture must yield the arithmetic mutant it is about"
    for mutant in arith:
        assert mutant["original"] == expected


def test_applying_that_mutant_changes_only_that_node(tmp_path: Path) -> None:
    (mutant,) = [
        m for m in _mutants_of(tmp_path, _SHIFTED) if str(m["operator"]).startswith("arith:")
    ]
    apply_mutant(tmp_path, mutant)
    spliced = (tmp_path / "pkg" / "mod.py").read_text(encoding="utf-8")
    assert spliced == _SHIFTED.replace("count + 1", str(mutant["mutated"]))


def test_every_mutant_of_a_study_one_module_with_non_ascii_lines_parses_and_names_its_text() -> (
    None
):
    """Against a real file, not only the one-line fixture above (testing_instructions §2.8).

    The campaign met the defect in the second study's code, and that case moved to a private test
    file on 2026-12-06 (the repository split, step 1). ``registered.py`` is Study 1's real file
    here, chosen by measurement that day: of its 181 mutants, 4 sit on a non-ASCII line and all 4
    come after the ``§`` of an f-string, where a byte column and a character column differ. With
    the column conversion reverted to the byte offset, all 4 are lost as uncompilable and the
    first assertion fails; ``audit/amendments.py``, with 10 such mutants of which 2 come after the
    character, kept 4 and passed. Every mutant of it must splice into a module that parses,
    and a mutant on a non-ASCII line must record the node's real text — which is checked by
    finding that text at the byte offsets ``ast`` itself would report.
    """
    rel = Path("src/gcpsig/registered.py")
    src = (REPO / rel).read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    mutants = collect_file(REPO / rel, REPO)
    on_non_ascii = [m for m in mutants if not lines[m.line - 1].isascii()]
    assert on_non_ascii, "the real module must still carry a mutant on a non-ASCII line"

    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    for m in mutants:
        start = offsets[m.line - 1] + m.col
        end = offsets[m.end_line - 1] + m.end_col
        assert src[start:end] == m.original
        compile(src[:start] + m.mutated + src[end:], str(rel), "exec")
    for m in on_non_ascii:
        raw = lines[m.line - 1].encode("utf-8")
        byte_start = len(lines[m.line - 1][: m.col].encode("utf-8"))
        assert raw[byte_start:].decode("utf-8").startswith(m.original.split("\n")[0])


def test_a_mutant_whose_splice_does_not_parse_is_refused_not_run(tmp_path: Path) -> None:
    """The applier's own guard, for a shard generated before the generator was fixed.

    A module that does not parse is the generator's defect, not a mutant. Imported by a test module,
    it fails collection, which ``run_tests`` scores ``error`` since 2026-09-23 (before, it scored
    ``killed`` whenever another selected file was collected after it: pytest exits 1 then under
    ``-x``). Imported
    lazily inside a test, it fails that test — a real ``failed`` line, exit 1 — and nothing after
    the run can tell it from a kill. ``apply_mutant`` refuses it before any test runs, with
    ``ValueError``, which the campaign loop records as a per-mutant ``error``, and leaves the file
    untouched.
    """
    # The real shape: a statement dropped with its newline and indentation, so `pass` runs into
    # the keyword on the next line. (A plain assignment would merge into a valid one: `passother`.)
    src = "def f():\n    log()\n    return 1\n"
    module = tmp_path / "pkg" / "mod.py"
    module.parent.mkdir(parents=True)
    module.write_text(src, encoding="utf-8")
    broken = {
        "mid": "pkg/mod.py:2:1",
        "file": "pkg/mod.py",
        "line": 2,
        "end_line": 3,
        "col": 4,
        "end_col": 4,  # through the next line's indentation, as the real overshoot was
        "original": "log()\n    ",
        "mutated": "pass",
    }
    assert "passreturn 1" in src[:13] + "pass" + src[23:]  # the splice the guard must refuse
    # The type, not the message (CLAUDE.md): the span matches, so the one ValueError this splice
    # can meet is the compile guard's — without the guard, apply_mutant writes the file.
    with pytest.raises(ValueError):
        apply_mutant(tmp_path, broken)
    assert module.read_text(encoding="utf-8") == src


def test_a_form_feed_in_a_string_does_not_shift_the_lines(tmp_path: Path) -> None:
    """``str.splitlines`` breaks on ``\\x0c`` and ``ast`` does not (linear lens L8, 2026-09-24).

    Every mutant after such a character was misplaced by a line and dropped as uncompilable,
    silently. Oracle: ``ast.get_source_segment`` on the node the mutant names, and a clean splice.
    """
    root = tmp_path
    module = root / "src" / "gcpsig" / "ff.py"
    module.parent.mkdir(parents=True)
    src = 'PAGE = "a\x0cb"\n\n\ndef f(a, b):\n    return a + b\n'
    module.write_text(src, encoding="utf-8")
    arith = [m for m in collect_file(module, root) if m.operator == "arith:Add->Sub"]
    assert [(m.line, m.original) for m in arith] == [(5, "a + b")]
    (node,) = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.BinOp)]
    assert ast.get_source_segment(src, node) == arith[0].original
    record = {
        k: getattr(arith[0], k)
        for k in ("mid", "file", "line", "end_line", "col", "end_col", "original", "mutated")
    }
    apply_mutant(root, record)
    assert module.read_text(encoding="utf-8") == src.replace("a + b", "a - b")
