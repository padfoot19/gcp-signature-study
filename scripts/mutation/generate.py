"""Generate mutants for the gcpsig source tree.

Emits one JSON record per mutant to ``mutants.jsonl``. A mutant is a precise
character-span replacement in one source file, so applying it is a splice and
the resulting diff stays readable.

Two operator families:

*Generic* — the standard set (arithmetic, comparison, boolean, constants). These
are deliberately the operators an off-the-shelf tool would use, so the verdict is
not an artefact of operators chosen by the same agent whose tests are on trial.

*Domain-aware* — mutations encoding the specific ways numerical and statistical
code goes wrong: ``ddof`` (the n vs n-1 error), ``axis`` (reducing the wrong
way), mean/median and std/var swaps, dropped ``abs``/``sqrt``, flipped
quantiles, ``keepdims``. On a project whose output is a p-value these are worth
more than a hundred generic sign flips, because they are the errors that yield a
*plausible* wrong number rather than a crash.

Equivalent mutants — semantically identical to the original, hence unkillable by
any test — are not detectable in general. Survivors are therefore adjudicated
downstream and never auto-reported as test gaps.

Usage
-----
    python scripts/mutation/generate.py src/gcpsig . out/mutants.jsonl
    python scripts/mutation/generate.py scripts/study1_phase1_run.py \
        scripts/study1_phase3_run.py . out/mutants.jsonl --since c36e23f9

Each path is a directory, walked for ``*.py``, or one file, so a campaign can name driver
scripts beside the package. ``--since BASE`` keeps a mutant when any line of its span is an
added line of ``git diff -U0 -M BASE`` (the working tree against ``BASE``, the source this
module reads): the scope rule the r1/r8/r11 campaigns applied by hand (2026-12-08,
``scripts/hpc/mutation/campaigns/README.md``). Without it nothing is filtered, and the output
for ``src/gcpsig`` is what it always was.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# ── operator tables ───────────────────────────────────────────────────────────

ARITH: dict[type, list[str]] = {
    ast.Add: ["Sub"],
    ast.Sub: ["Add"],
    ast.Mult: ["Div"],
    ast.Div: ["Mult"],
    ast.FloorDiv: ["Div"],
    ast.Mod: ["Div"],
    ast.Pow: ["Mult"],
}
ARITH_NODE = {"Sub": ast.Sub, "Add": ast.Add, "Div": ast.Div, "Mult": ast.Mult}

CMP: dict[type, list[str]] = {
    ast.Lt: ["LtE", "Gt"],
    ast.LtE: ["Lt", "GtE"],
    ast.Gt: ["GtE", "Lt"],
    ast.GtE: ["Gt", "LtE"],
    ast.Eq: ["NotEq"],
    ast.NotEq: ["Eq"],
    ast.Is: ["IsNot"],
    ast.IsNot: ["Is"],
    ast.In: ["NotIn"],
    ast.NotIn: ["In"],
}
CMP_NODE = {
    "Lt": ast.Lt,
    "LtE": ast.LtE,
    "Gt": ast.Gt,
    "GtE": ast.GtE,
    "Eq": ast.Eq,
    "NotEq": ast.NotEq,
    "Is": ast.Is,
    "IsNot": ast.IsNot,
    "In": ast.In,
    "NotIn": ast.NotIn,
}

#: Statistical functions with the same signature but a different meaning.
STAT_SWAP = {
    "mean": "median",
    "median": "mean",
    "std": "var",
    "var": "std",
    "max": "min",
    "min": "max",
    "argmax": "argmin",
    "argmin": "argmax",
    "nanmean": "nanmedian",
    "nanmedian": "nanmean",
    "cumsum": "cumprod",
    "amax": "amin",
    "amin": "amax",
}

#: Keyword arguments whose value carries statistical meaning.
KW_FLIP: dict[str, dict[object, object]] = {
    "ddof": {0: 1, 1: 0},
    "axis": {0: 1, 1: 0, -1: 0, None: 0},
    "keepdims": {True: False, False: True},
    "reverse": {True: False, False: True},
    "ascending": {True: False, False: True},
    "bias": {True: False, False: True},
    "correction": {0: 1, 1: 0},
}

#: Wrapping calls whose removal is a classic silent defect.
DROPPABLE = {"abs", "sqrt", "fabs", "absolute", "log1p", "expm1"}

SKIP_DIRS = {"__pycache__"}

#: MAD -> sigma consistency constant. Dropping it is a named, meaningful defect.
MAD_SCALE = 1.4826


@dataclass
class Mutant:
    """One character-span replacement in one source file."""

    mid: str
    file: str
    line: int
    end_line: int
    col: int
    end_col: int
    operator: str
    family: str
    original: str
    mutated: str
    context: str


def source_lines(src: str) -> list[str]:
    r"""Split source into the lines ``ast`` numbers, ends kept: on ``\n`` and nothing else.

    ``str.splitlines`` also breaks on ``\x0c``, ``\x0b``, ``\x1c``–``\x1e``, ``\x85``,
    ``\u2028`` and ``\u2029``. One of those inside a string literal put every later node a
    line off, and each of its mutants was dropped as uncompilable, silently (linear lens L8,
    2026-09-24). ``run_slice.apply_mutant`` splits with this function too, so the two sides
    cannot disagree — the byte-column defect of 2026-09-13 was the same rule wired twice.
    """
    parts = src.split("\n")
    lines = [part + "\n" for part in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _offsets(src: str) -> list[int]:
    """Cumulative character offset at the start of each line."""
    offs, total = [0], 0
    for line in source_lines(src):
        total += len(line)
        offs.append(total)
    return offs


def _span(offs: list[int], lineno: int, col: int, end_lineno: int, end_col: int) -> tuple[int, int]:
    """Convert an AST (line, col) span to absolute character offsets."""
    return offs[lineno - 1] + col, offs[end_lineno - 1] + end_col


def _qualname_map(tree: ast.AST) -> dict[int, str]:
    """Map line number to enclosing qualified name, for readable reports."""
    out: dict[int, str] = {}

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                name = f"{prefix}.{child.name}" if prefix else child.name
                for line in range(child.lineno, (child.end_lineno or child.lineno) + 1):
                    out[line] = name
                walk(child, name)
            else:
                walk(child, prefix)

    walk(tree, "")
    return out


def _is_docstring(node: ast.AST) -> bool:
    """Return True for a bare string expression, i.e. a docstring."""
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


class _Collector(ast.NodeVisitor):
    """Walk one module and emit every mutant it admits."""

    def __init__(self, path: Path, src: str) -> None:
        self.path = path
        self.src = src
        self.src_lines = source_lines(src)
        self.offs = _offsets(src)
        self.n_uncompilable = 0
        self.qual = _qualname_map(ast.parse(src))
        self.out: list[Mutant] = []
        self.skip_lines: set[int] = set()
        self._n = 0

    def _char_col(self, lineno: int, byte_col: int) -> int:
        """Turn an AST column — a UTF-8 BYTE offset — into the character offset ``str`` indexes.

        Every consumer of a mutant (``_span`` here, ``run_slice.apply_mutant`` on the node) slices
        a ``str``. Using the byte offset directly is exact on ASCII lines and wrong on any other:
        on ``l2/load.py:173`` at 9e8de70 an em dash (3 bytes, 1 character) before the node made
        the span overshoot by two characters, so the recorded ``original`` swallowed the newline
        and indentation, the ``stmt:drop-call`` mutant spliced ``pass`` onto the next line, and
        the unparseable module was scored ``killed`` (the l2/ chunk-2 close, 2026-09-13). Both
        sides indexed the same wrong way, so ``apply_mutant``'s span check agreed with it.
        """
        return len(self.src_lines[lineno - 1].encode("utf-8")[:byte_col].decode("utf-8"))

    def _emit(self, node: ast.AST, new_src: str, operator: str, family: str) -> None:
        lineno = getattr(node, "lineno", None)
        if lineno is None or lineno in self.skip_lines:
            return
        end_lineno = node.end_lineno or lineno  # type: ignore[attr-defined]
        col = self._char_col(lineno, node.col_offset)  # type: ignore[attr-defined]
        end_col = self._char_col(
            end_lineno,
            node.end_col_offset or node.col_offset,  # type: ignore[attr-defined]
        )
        start, end = _span(self.offs, lineno, col, end_lineno, end_col)
        original = self.src[start:end]
        if original == new_src:
            return
        if "\n" in original and len(original) > 400:
            return
        try:
            compile(self.src[:start] + new_src + self.src[end:], str(self.path), "exec")
        except SyntaxError:
            # Not a mutant of the program — a different, broken file. Scored, it could only
            # ever read `killed` (collection fails), which is the direction that flatters.
            self.n_uncompilable += 1
            return
        self._n += 1
        self.out.append(
            Mutant(
                mid=f"{self.path}:{lineno}:{self._n}",
                file=str(self.path),
                line=lineno,
                end_line=end_lineno,
                col=col,
                end_col=end_col,
                operator=operator,
                family=family,
                original=original,
                mutated=new_src,
                context=self.qual.get(lineno, "<module>"),
            )
        )

    def _unparse_with(self, node: ast.AST, mutate: object) -> str | None:
        """Clone an expression, apply ``mutate`` to the clone, and unparse it."""
        try:
            clone = ast.parse(ast.unparse(node), mode="eval").body
        except (SyntaxError, ValueError):
            return None
        try:
            mutate(clone)  # type: ignore[operator]
            return ast.unparse(clone)
        except (SyntaxError, ValueError, AttributeError, IndexError):
            return None

    def visit_If(self, node: ast.If) -> None:
        """Skip TYPE_CHECKING and __main__ guards; they are not analysis code."""
        try:
            txt = ast.unparse(node.test)
        except (SyntaxError, ValueError):
            txt = ""
        if "TYPE_CHECKING" in txt or "__name__" in txt:
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                self.skip_lines.add(line)
            return
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        """Arithmetic operator replacement."""
        for repl in ARITH.get(type(node.op), []):
            new = self._unparse_with(node, lambda c, r=repl: setattr(c, "op", ARITH_NODE[r]()))
            if new:
                self._emit(node, new, f"arith:{type(node.op).__name__}->{repl}", "generic")
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        """Comparison operator replacement, including boundary flips."""
        if len(node.ops) == 1:
            for repl in CMP.get(type(node.ops[0]), []):
                new = self._unparse_with(
                    node, lambda c, r=repl: c.ops.__setitem__(0, CMP_NODE[r]())
                )
                if new:
                    self._emit(node, new, f"cmp:{type(node.ops[0]).__name__}->{repl}", "generic")
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """Flip a boolean operator: and <-> or."""
        flip = ast.Or if isinstance(node.op, ast.And) else ast.And
        new = self._unparse_with(node, lambda c: setattr(c, "op", flip()))
        if new:
            self._emit(node, new, f"bool:{type(node.op).__name__}->{flip.__name__}", "generic")
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        """Constant perturbation; the MAD scale factor is called out by name."""
        value = node.value
        if isinstance(value, bool):
            self._emit(node, str(not value), "const:bool-flip", "generic")
        elif isinstance(value, int):
            for cand, tag in ((value + 1, "plus1"), (value - 1, "minus1")):
                self._emit(node, repr(cand), f"const:int-{tag}", "generic")
        elif isinstance(value, float):
            if abs(value - MAD_SCALE) < 1e-9:
                self._emit(node, "1.0", "domain:mad-scale-dropped", "domain")
            else:
                self._emit(node, repr(value * 1.1), "const:float-scale", "generic")
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Augmented-assignment operator replacement."""
        for repl in ARITH.get(type(node.op), []):
            try:
                clone = ast.parse(ast.unparse(node)).body[0]
                clone.op = ARITH_NODE[repl]()  # type: ignore[attr-defined]
                new = ast.unparse(clone)
            except (SyntaxError, ValueError, AttributeError):
                continue
            self._emit(node, new, f"augassign:{type(node.op).__name__}->{repl}", "generic")
        self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> None:
        """Delete a statement-level call: ``f(x)`` -> ``pass``.

        The **call-site deletion** operator. Every other operator here mutates an
        expression's *value*; this one removes an invocation whose return value is
        discarded — which is exactly the shape of a guard
        (``_validate_depth(depth)``, ``require_prereg_c(c, ...)``,
        ``check_manifest_complete(...)``).

        Why it exists: ``docs/testing_instructions.md`` §2.5 names this defect class —
        a guard that is tested through the validator rather than through the path that
        calls it, so deleting the *call* leaves the suite green while the validator's own
        tests still pass. That rule was written after the class appeared **twice in a
        single review round**, and again on 2026-08-25. No operator in this generator
        could produce it: the guard's body is untouched, so mutating inside it is caught
        by the validator's own tests, and the call site was invisible.

        Filed under ``generic`` rather than ``domain`` deliberately. Statement deletion is
        a textbook operator, not one chosen to flatter this codebase, which is the
        property the module docstring claims for the generic family.

        ``pass`` rather than an empty string because the call may be the only statement in
        its block, where deletion would be a syntax error rather than a mutant.
        """
        if isinstance(node.value, ast.Call):
            self._emit(node, "pass", "stmt:drop-call", "generic")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        """Domain-aware mutations: keyword flips, stat swaps, dropped wrappers."""
        for i, kw in enumerate(node.keywords):
            if kw.arg in KW_FLIP and isinstance(kw.value, ast.Constant):
                table = KW_FLIP[kw.arg]
                if kw.value.value in table:
                    target = table[kw.value.value]

                    def flip(c: ast.Call, idx: int = i, t: Any = target) -> None:
                        c.keywords[idx].value = ast.Constant(value=t)

                    new = self._unparse_with(node, flip)
                    if new:
                        self._emit(
                            node, new, f"domain:{kw.arg}={kw.value.value!r}->{target}", "domain"
                        )

        fname: str | None = None
        if isinstance(node.func, ast.Attribute):
            fname = node.func.attr
        elif isinstance(node.func, ast.Name):
            fname = node.func.id

        if fname in STAT_SWAP:
            target_name = STAT_SWAP[fname]

            def swap(c: ast.Call, t: str = target_name) -> None:
                if isinstance(c.func, ast.Attribute):
                    c.func.attr = t
                elif isinstance(c.func, ast.Name):
                    c.func.id = t

            new = self._unparse_with(node, swap)
            if new:
                self._emit(node, new, f"domain:stat-{fname}->{target_name}", "domain")

        if fname in DROPPABLE and len(node.args) == 1 and not node.keywords:
            try:
                inner = ast.unparse(node.args[0])
            except (SyntaxError, ValueError):
                inner = ""
            if inner:
                self._emit(node, inner, f"domain:drop-{fname}", "domain")

        quantiles = {"quantile", "nanquantile", "percentile", "nanpercentile"}
        if fname in quantiles and len(node.args) >= 2:
            arg = node.args[1]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, int | float):
                comp = (100 - arg.value) if "percentile" in fname else (1 - arg.value)

                def complement(c: ast.Call, t: Any = comp) -> None:
                    c.args[1] = ast.Constant(value=t)

                new = self._unparse_with(node, complement)
                if new:
                    self._emit(node, new, f"domain:{fname}-complement", "domain")

        self.generic_visit(node)


#: Candidate mutants dropped because the spliced module did not compile, across the last run.
UNCOMPILABLE: Counter[str] = Counter()


def collect_file(path: Path, root: Path) -> list[Mutant]:
    """Generate every mutant admitted by one source file (uncompilable splices are counted, not emitted)."""
    src = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    collector = _Collector(path.relative_to(root), src)
    for node in ast.walk(tree):
        if _is_docstring(node):
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):  # type: ignore[attr-defined]
                collector.skip_lines.add(line)
    collector.visit(tree)
    if collector.n_uncompilable:
        UNCOMPILABLE[str(collector.path)] += collector.n_uncompilable
    return collector.out


#: A ``-U0`` hunk header: the new side's first line and, when not 1, its length.
_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def added_lines(repo_root: Path, base: str, files: Sequence[str]) -> dict[str, set[int]]:
    """Return the lines ``git diff -U0 -M <base>`` marks added in each file, in the working tree.

    A file new since ``base`` is added whole, and a renamed one keyed by its new path. The diff is
    of the whole tree, not of ``files``: a pathspec would hide a rename's source, and a file
    moved into scope would read as added whole. A file in ``files`` that git does not track has no
    diff to read, so it is refused rather than scored as having no added line. ``files`` are
    relative to ``repo_root``, as a mutant names them, and ``repo_root`` is the top of its tree.
    """
    if not files:
        return {}
    tracked = set(
        subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "--", *files],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
    )
    untracked = sorted(set(files) - tracked)
    if untracked:
        raise ValueError(f"not tracked by git, so their added lines are unknown: {untracked}")
    diff = subprocess.run(
        [
            "git", "-C", str(repo_root), "diff", "-U0", "-M", "--no-color", "--no-ext-diff",
            "--src-prefix=a/", "--dst-prefix=b/", base,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout  # fmt: skip
    out: dict[str, set[int]] = {f: set() for f in files}
    current: str | None = None
    in_header = False
    for line in diff.splitlines():
        # A file's header runs from its `diff --git` line to its first hunk; only there is a
        # `+++ ` line a path. Inside a hunk it is an added line whose text starts `++ `.
        if line.startswith("diff --git "):
            current, in_header = None, True
        elif in_header and line.startswith("+++ "):
            target = line[4:]
            current = target[2:] if target.startswith("b/") and target[2:] in out else None
        elif line.startswith("@@"):
            in_header = False
            hunk = _HUNK.match(line)
            if hunk is not None and current is not None:
                first, length = int(hunk.group(1)), int(hunk.group(2) or 1)
                out[current].update(range(first, first + length))
    return out


def on_added_line(mutant: Mutant, added: dict[str, set[int]]) -> bool:
    """Whether any line of the mutant's span is an added line of its file."""
    lines = added.get(mutant.file, set())
    return any(n in lines for n in range(mutant.line, mutant.end_line + 1))


def main(
    src_roots: str | Sequence[str], repo_root: str, out_path: str, since: str | None = None
) -> None:
    """Generate all mutants under ``src_roots`` and write them to ``out_path``.

    Each of ``src_roots`` is a directory, walked for ``*.py``, or one ``.py`` file. A path that
    is neither is refused: a mistyped driver would otherwise add no mutant, silently. With
    ``since``, only mutants on lines added since that commit are kept (:func:`added_lines`).
    """
    root = Path(repo_root)
    roots = [src_roots] if isinstance(src_roots, str) else list(src_roots)
    missing = [r for r in roots if not Path(r).is_dir() and not Path(r).is_file()]
    if missing:
        raise SystemExit(f"no such directory or file: {missing}")
    all_mutants: list[Mutant] = []
    for src_root in roots:
        given = Path(src_root)
        sources = [given] if given.is_file() else sorted(given.rglob("*.py"))
        for py in sources:
            if any(part in SKIP_DIRS for part in py.parts):
                continue
            all_mutants.extend(collect_file(py, root))

    if since is not None:
        generated = len(all_mutants)
        added = added_lines(root, since, sorted({m.file for m in all_mutants}))
        all_mutants = [m for m in all_mutants if on_added_line(m, added)]
        print(f"kept on lines added since {since} : {len(all_mutants)} of {generated}")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        for mutant in all_mutants:
            fh.write(json.dumps(asdict(mutant)) + "\n")

    fam = Counter(m.family for m in all_mutants)
    ops = Counter(m.operator.split(":")[0] for m in all_mutants)
    files = Counter(m.file for m in all_mutants)
    print(f"mutants generated : {len(all_mutants)}")
    print(f"  by family       : {dict(fam)}")
    print(f"  by operator     : {dict(ops)}")
    print(f"  files touched   : {len(files)}")
    print(
        f"  dropped (did not compile after splicing) : {sum(UNCOMPILABLE.values())} {dict(UNCOMPILABLE)}"
    )
    print(f"wrote {out_path}")


def _cli(argv: Sequence[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", nargs="+", help="directories or .py files to mutate")
    ap.add_argument("repo_root", help="the repository the mutants' paths are relative to")
    ap.add_argument("out_path", help="the mutants list to write (JSONL)")
    ap.add_argument("--since", default=None, help="keep mutants on lines added since this commit")
    # Intermixed: ``--since`` may sit among the paths, and the positionals still split as
    # ``src [src ...] repo_root out_path``.
    args = ap.parse_intermixed_args(argv)
    main(args.src, args.repo_root, args.out_path, since=args.since)


if __name__ == "__main__":
    _cli(sys.argv[1:])
