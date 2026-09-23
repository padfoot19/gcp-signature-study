"""The mutation harness's source→test mirror, which decides what a campaign actually runs.

`run_slice.mirror_candidates` is the fallback selection when the coverage map has no entry for a
line, and it is **always added** to a coverage-map selection. Its own docstring states the
trade-off: *"Selecting too many tests costs time; selecting too few invents survivors."* Both
failure directions are real, and neither shows up as a test failure — a campaign with a bad
mirror reports a number, and the number is wrong.

Untested until 2026-09-13, when the `l2/` chunk-2 campaign hit the "too many" direction:
`"__main__".lstrip("_")` is `"main__"`, so `l2/__main__.py` matched neither `test___main__.py`
nor `test_main__.py` and fell through to sweeping the whole `tests/study2/gdelt/l2` package —
~30 minutes per mutant. **28 of the first 54 results came back `timeout`**, i.e. undecided, at a
900 s budget. `test_main.py` is that module's real mirror and the coverage map lists it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.mutation.run_slice import mirror_candidates

REPO = Path(__file__).resolve().parents[2]


def _first_existing(source: str) -> str | None:
    return next((c for c in mirror_candidates(source) if (REPO / c).exists()), None)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        # the dunder case that cost the chunk-2 campaign 28 undecided results
        ("src/gcpsig/study2/gdelt/l2/__main__.py", "tests/study2/gdelt/l2/test_main.py"),
        # the ordinary case, which must be unchanged
        ("src/gcpsig/study2/gdelt/l2/report.py", "tests/study2/gdelt/l2/test_report.py"),
        ("src/gcpsig/study2/gdelt/l2/load.py", "tests/study2/gdelt/l2/test_load.py"),
    ],
)
def test_a_module_resolves_to_its_real_mirror(source: str, expected: str) -> None:
    """The narrowest existing candidate, not the package sweep."""
    assert _first_existing(source) == expected


def test_the_leading_underscore_case_still_works() -> None:
    """`_verdict.py` → `test_verdict.py` is the case the `lstrip` was written for.

    No such pair exists in the tree today, so this asserts the *candidate list* rather than a
    resolved file — otherwise the test would pass by the package fallback and prove nothing.
    """
    candidates = mirror_candidates("src/gcpsig/audit/_verdict.py")
    assert "tests/audit/test_verdict.py" in candidates
    assert "tests/audit/test__verdict.py" in candidates


def test_the_package_sweep_remains_the_last_resort() -> None:
    """Narrowing must not remove the fallback: a module with no mirror file still sweeps.

    `mirror_candidates`' docstring is explicit that selecting too few tests *invents survivors*,
    which is the worse direction. The sweep is what stops that.

    The module is fictional ON PURPOSE. This used `l2/series.py`, which had no mirror when the
    test was written (`44b8971`) and got one hours later, when the same campaign's first
    adjudication commit (`c99d3fc`) closed a gap in `tests/study2/gdelt/l2/test_series.py` —
    so the test went red and two further commits landed without the whole of `tests/audit/`
    being run. A real module can always acquire a mirror; a name nothing defines cannot.
    """
    source = "src/gcpsig/study2/gdelt/l2/_a_module_with_no_mirror.py"
    assert not (REPO / source).exists()
    candidates = mirror_candidates(source)
    assert candidates[-1] == "tests/study2/gdelt/l2"
    assert _first_existing(source) == "tests/study2/gdelt/l2"


def test_a_source_path_too_short_to_mirror_returns_nothing() -> None:
    """The guard at the top: fewer than three parts has no `src/gcpsig/` prefix to strip."""
    assert mirror_candidates("setup.py") == []
    assert mirror_candidates("src/gcpsig") == []


@pytest.mark.parametrize(
    "source",
    ["scripts/study2_l2_sample_validation.py", "scripts/mutation/run_slice.py", "scripts/a/b/c.py"],
)
def test_a_path_outside_the_package_does_not_mirror(source: str) -> None:
    """The rule strips ``src/gcpsig``; on a ``scripts/`` path it mapped to the whole ``tests/`` tree
    or to nothing, neither of them the file's test (invariants lens I8, 2026-09-23)."""
    assert mirror_candidates(source) == []
