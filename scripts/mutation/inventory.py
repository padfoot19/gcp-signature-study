"""Static inventory of the test suite: one record per test function.

Pure AST analysis — imports nothing from the project and executes no test. Emits
JSONL so downstream reviewers consume a precomputed inventory instead of each
re-deriving it.

The question it exists to answer is *oracle provenance*: for every assertion,
where does the expected value come from? A test whose expected value was
produced by the code under test pins current behaviour, not correct behaviour —
it survives mutation testing with a perfect score while validating nothing. That
class is invisible to a mutation score, which is precisely why it needs a
separate instrument.

The flags here are triage, not verdicts. A literal right-hand side can be a
correctly hand-derived value, and a computed one can be a call to the very
function under test. Human or agent judgement resolves each case.

Usage
-----
    python scripts/mutation/inventory.py tests out/inventory.jsonl
"""

from __future__ import annotations

import ast
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

#: Assertion shapes that cannot fail for an interesting reason.
TRIVIAL_CALLS = {"isinstance", "callable", "hasattr", "id", "type", "bool"}

#: Identifier fragments suggesting an oracle derived from outside the implementation.
EXTERNAL_ORACLE_HINTS = (
    "brute",
    "reference",
    "analytic",
    "closed_form",
    "closedform",
    "by_hand",
    "hand",
    "expected_from",
    "theory",
    "theoretical",
    "naive",
    "direct",
    "independent",
    "chen",
    "shuffle",
    "reversal",
    "brownian",
    "levy",
    "textbook",
    "paper",
    "published",
    "literature",
    "formula",
)


@dataclass
class AssertRecord:
    """One assertion inside a test function."""

    lineno: int
    kind: str
    op: str | None
    rhs_kind: str
    rhs_literal: object | None
    tolerance: str | None
    trivial: bool


@dataclass
class TestRecord:
    """One test function and what it constrains."""

    file: str
    cls: str | None
    name: str
    lineno: int
    end_lineno: int
    n_lines: int
    n_asserts: int
    n_trivial_asserts: int
    n_literal_rhs: int
    n_computed_rhs: int
    uses_raises_only: bool
    has_no_assert: bool
    mocks: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    helper_refs: list[str] = field(default_factory=list)
    external_oracle_hint: bool = False
    markers: list[str] = field(default_factory=list)
    asserts: list[AssertRecord] = field(default_factory=list)
    parametrize_cases: int = 0
    docstring: str | None = None


def _tolerance_of(node: ast.Call) -> str | None:
    parts = []
    for kw in node.keywords:
        if kw.arg in {"rel", "abs", "rtol", "atol"}:
            try:
                parts.append(f"{kw.arg}={ast.unparse(kw.value)}")
            except (SyntaxError, ValueError):
                parts.append(f"{kw.arg}=?")
    return ",".join(parts) if parts else None


def _rhs_kind(node: ast.AST | None) -> tuple[str, object | None]:
    if node is None:
        return "none", None
    if isinstance(node, ast.Constant):
        return "literal", node.value
    if isinstance(node, ast.List | ast.Tuple | ast.Set | ast.Dict):
        try:
            return "literal", ast.literal_eval(node)
        except (ValueError, SyntaxError):
            return "complex", None
    if isinstance(node, ast.Name):
        return "name", node.id
    if isinstance(node, ast.Call):
        try:
            return "call", ast.unparse(node.func)
        except (SyntaxError, ValueError):
            return "call", None
    if isinstance(node, ast.Attribute):
        return "attribute", node.attr
    if isinstance(node, ast.UnaryOp):
        return _rhs_kind(node.operand)
    return "complex", None


class _TestVisitor(ast.NodeVisitor):
    """Collect one record per ``test_*`` function."""

    def __init__(self, path: Path, src: str) -> None:
        self.path = path
        self.src = src
        self.records: list[TestRecord] = []
        self.helpers: set[str] = set()
        self._cls: str | None = None

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Track the enclosing Test* class."""
        prev = self._cls
        if node.name.startswith("Test"):
            self._cls = node.name
        self.generic_visit(node)
        self._cls = prev

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """Record test functions; recurse through helpers."""
        if not node.name.startswith("test_"):
            self.helpers.add(node.name)
            self.generic_visit(node)
            return
        self.records.append(self._analyse(node))

    # ast.NodeVisitor dispatches on the exact node class name, so this alias
    # cannot be renamed to satisfy N815.
    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]  # noqa: N815

    def _analyse(self, node: ast.FunctionDef) -> TestRecord:
        asserts: list[AssertRecord] = []
        mocks: list[str] = []
        calls: list[str] = []
        markers: list[str] = []
        n_param = 0

        for dec in node.decorator_list:
            try:
                txt = ast.unparse(dec)
            except (SyntaxError, ValueError):
                continue
            if "mark." in txt:
                markers.append(txt)
            if "parametrize" in txt and isinstance(dec, ast.Call) and len(dec.args) >= 2:
                arg = dec.args[1]
                if isinstance(arg, ast.List | ast.Tuple):
                    n_param += len(arg.elts)

        raises_ctx = 0
        for sub in ast.walk(node):
            if isinstance(sub, ast.Assert):
                asserts.append(self._assert_record(sub))
            elif isinstance(sub, ast.Call):
                try:
                    fname = ast.unparse(sub.func)
                except (SyntaxError, ValueError):
                    continue
                calls.append(fname)
                if any(k in fname for k in ("monkeypatch", "mock", "patch", "MagicMock")):
                    mocks.append(fname)
                if "pytest.raises" in fname or "pytest.warns" in fname:
                    raises_ctx += 1
                if "assert_" in fname:
                    second = sub.args[1] if len(sub.args) > 1 else None
                    kind, lit = _rhs_kind(second)
                    asserts.append(
                        AssertRecord(
                            lineno=sub.lineno,
                            kind="allclose" if "allclose" in fname else "call",
                            op=None,
                            rhs_kind=kind,
                            rhs_literal=lit
                            if isinstance(lit, int | float | str | bool | None)
                            else None,
                            tolerance=_tolerance_of(sub),
                            trivial=False,
                        )
                    )

        body = ast.get_source_segment(self.src, node) or ""
        doc = ast.get_docstring(node)

        return TestRecord(
            file=str(self.path),
            cls=self._cls,
            name=node.name,
            lineno=node.lineno,
            end_lineno=node.end_lineno or node.lineno,
            n_lines=(node.end_lineno or node.lineno) - node.lineno + 1,
            n_asserts=len(asserts),
            n_trivial_asserts=sum(1 for a in asserts if a.trivial),
            n_literal_rhs=sum(1 for a in asserts if a.rhs_kind == "literal"),
            n_computed_rhs=sum(1 for a in asserts if a.rhs_kind in {"call", "name", "attribute"}),
            uses_raises_only=(raises_ctx > 0 and not asserts),
            has_no_assert=(not asserts and raises_ctx == 0),
            mocks=sorted(set(mocks)),
            calls=sorted(set(calls))[:40],
            helper_refs=sorted({h for h in self.helpers if h in body}),
            external_oracle_hint=any(h in body.lower() for h in EXTERNAL_ORACLE_HINTS),
            markers=markers,
            asserts=asserts,
            parametrize_cases=n_param,
            docstring=(doc.strip().splitlines()[0] if doc else None),
        )

    def _assert_record(self, node: ast.Assert) -> AssertRecord:
        test = node.test
        tol: str | None = None
        trivial = False
        op: str | None = None
        rhs_kind, rhs_lit = "complex", None
        kind = "bare"

        if isinstance(test, ast.Compare):
            kind = "compare"
            op = type(test.ops[0]).__name__
            rhs = test.comparators[0]
            rhs_kind, rhs_lit = _rhs_kind(rhs)
            if isinstance(rhs, ast.Call):
                try:
                    if "approx" in ast.unparse(rhs.func):
                        kind = "approx"
                        tol = _tolerance_of(rhs)
                        if rhs.args:
                            rhs_kind, rhs_lit = _rhs_kind(rhs.args[0])
                except (SyntaxError, ValueError):
                    pass
            if op in {"Is", "IsNot"} and rhs_lit is None and rhs_kind == "literal":
                trivial = True
            if op in {"Gt", "GtE"} and rhs_lit == 0:
                try:
                    if ast.unparse(test.left).startswith("len("):
                        trivial = True
                except (SyntaxError, ValueError):
                    pass
        elif isinstance(test, ast.Call):
            kind = "call"
            try:
                fn = ast.unparse(test.func)
            except (SyntaxError, ValueError):
                fn = ""
            trivial = fn in TRIVIAL_CALLS
            tol = _tolerance_of(test)
            rhs_kind, rhs_lit = _rhs_kind(test.args[1] if len(test.args) > 1 else None)

        return AssertRecord(
            lineno=node.lineno,
            kind=kind,
            op=op,
            rhs_kind=rhs_kind,
            rhs_literal=rhs_lit if isinstance(rhs_lit, int | float | str | bool | None) else None,
            tolerance=tol,
            trivial=trivial,
        )


def main(test_root: str, out_path: str) -> None:
    """Analyse every test function under ``test_root``."""
    records: list[TestRecord] = []
    for py in sorted(Path(test_root).rglob("test_*.py")):
        src = py.read_text(encoding="utf-8")
        tree = ast.parse(src)
        visitor = _TestVisitor(py, src)
        for node in ast.walk(tree):
            if isinstance(
                node, ast.FunctionDef | ast.AsyncFunctionDef
            ) and not node.name.startswith("test_"):
                visitor.helpers.add(node.name)
        visitor.visit(tree)
        records.extend(visitor.records)

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(asdict(rec)) + "\n")

    counts = Counter()
    for r in records:
        if r.has_no_assert:
            counts["no assertion at all"] += 1
        if r.uses_raises_only:
            counts["pytest.raises only"] += 1
        if r.n_asserts and r.n_trivial_asserts == r.n_asserts:
            counts["all assertions trivial"] += 1
        if r.n_asserts and not r.n_computed_rhs and r.n_literal_rhs:
            counts["literal-only oracle"] += 1
        if r.external_oracle_hint:
            counts["external-oracle hint"] += 1

    print(f"tests analysed          : {len(records)}")
    for label, n in counts.most_common():
        print(f"{label:24s}: {n}")
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
