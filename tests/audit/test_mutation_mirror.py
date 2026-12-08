"""The mutation harness's source→test mirror, which decides what a campaign actually runs.

`run_slice.mirror_candidates` is the fallback selection when the coverage map has no entry for a
line, and it is **always added** to a coverage-map selection. Its own docstring states the
trade-off: *"Selecting too many tests costs time; selecting too few invents survivors."* Both
failure directions are real, and neither shows up as a test failure — a campaign with a bad
mirror reports a number, and the number is wrong.

Untested until 2026-09-13, when a campaign hit the "too many" direction:
`"__main__".lstrip("_")` is `"main__"`, so a `__main__.py` matched neither `test___main__.py`
nor `test_main__.py` and fell through to sweeping its whole test package — ~30 minutes per
mutant. **28 of the first 54 results came back `timeout`**, i.e. undecided, at a 900 s budget.

That campaign ran on the second study's code, and the tests that resolve against its files moved
to a private test file on 2026-12-06 (the repository split, step 1). Study 1 has no
``__main__.py``, so the dunder case is checked here on a temporary tree, and the other cases on
Study 1's modules.

A driver script (``scripts/<name>.py``) has its own rule since 2026-12-08, when the campaign took
the drivers over from the retired test-vacuity lens (``run_slice.script_mirror_candidates``). Its
cases are written against the real tree, and name each driver by its stem: a test file that held a
driver's file name as a string literal would itself become one of that driver's mirrors.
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
        # the ordinary case
        ("src/gcpsig/paths/signature.py", "tests/paths/test_signature.py"),
        ("src/gcpsig/acquisition/parse.py", "tests/acquisition/test_parse.py"),
        # a private module whose mirror drops the underscore: the second candidate, not the sweep
        ("src/gcpsig/controls/runners/_verdict.py", "tests/controls/runners/test_verdict.py"),
    ],
)
def test_a_study_one_module_resolves_to_its_real_mirror(source: str, expected: str) -> None:
    """The narrowest existing candidate, not the package sweep."""
    assert _first_existing(source) == expected


def test_a_dunder_module_resolves_to_its_real_mirror(tmp_path: Path) -> None:
    """The case that cost the campaign 28 undecided results, on a tree that has the pair.

    The old rule named ``test_main__.py``, which does not exist, so it fell through to the sweep
    of ``tests/pkg``; the narrowest existing candidate must be ``test_main.py``.
    """
    (tmp_path / "src" / "gcpsig" / "pkg").mkdir(parents=True)
    (tmp_path / "src" / "gcpsig" / "pkg" / "__main__.py").write_text("")
    (tmp_path / "tests" / "pkg").mkdir(parents=True)
    (tmp_path / "tests" / "pkg" / "test_main.py").write_text("")
    candidates = mirror_candidates("src/gcpsig/pkg/__main__.py")
    found = next(c for c in candidates if (tmp_path / c).exists())
    assert found == "tests/pkg/test_main.py"


def test_the_leading_underscore_case_still_works() -> None:
    """`_verdict.py` → `test_verdict.py` is the case the `lstrip` was written for.

    No such pair exists in the tree today, so this asserts the *candidate list* rather than a
    resolved file — otherwise the test would pass by the package fallback and prove nothing.
    """
    candidates = mirror_candidates("src/gcpsig/audit/_verdict.py")
    assert "tests/audit/test_verdict.py" in candidates
    assert "tests/audit/test__verdict.py" in candidates


def test_a_source_path_too_short_to_mirror_returns_nothing() -> None:
    """The guard at the top: fewer than three parts has no `src/gcpsig/` prefix to strip."""
    assert mirror_candidates("setup.py") == []
    assert mirror_candidates("src/gcpsig") == []


def test_a_study_one_module_with_no_mirror_sweeps_its_package() -> None:
    """Narrowing must not remove the fallback: a module with no mirror file still sweeps.

    `mirror_candidates`' docstring is explicit that selecting too few tests *invents survivors*,
    which is the worse direction. The sweep is what stops that. The module is fictional on
    purpose: a real module can always acquire a mirror; a name nothing defines cannot.
    """
    source = "src/gcpsig/paths/_a_module_with_no_mirror.py"
    assert not (REPO / source).exists()
    candidates = mirror_candidates(source)
    assert candidates[-1] == "tests/paths"
    assert _first_existing(source) == "tests/paths"


@pytest.mark.parametrize("source", ["scripts/mutation/run_slice.py", "scripts/a/b/c.py"])
def test_a_study_one_path_outside_the_package_does_not_mirror(source: str) -> None:
    """The rule strips ``src/gcpsig``; on a ``scripts/`` path it mapped to the whole ``tests/`` tree
    or to nothing, neither of them the file's test (invariants lens I8, 2026-09-23). A module
    below ``scripts/`` is not a driver, so the driver rule gives it nothing either: its tests come
    from the coverage map alone."""
    assert mirror_candidates(source) == []
    assert mirror_candidates(source, REPO) == []


def _driver(stem: str) -> str:
    return f"scripts/{stem}.py"


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("study1_phase1_run", "tests/acquisition/test_phase1_run_driver.py"),
        ("study1_battery_run", "tests/alternatives/test_battery_run_driver.py"),
        ("study1_egghosts_lock", "tests/alternatives/test_egghosts_lock_driver.py"),
    ],
)
def test_a_driver_with_a_driver_test_is_mirrored_by_it_alone(stem: str, expected: str) -> None:
    """``test_<name>_driver.py``, the name without ``study1_``, wherever it sits: the narrowest
    candidate, as a module's ``test_<module>.py`` is. Oracle: each file, read on 2026-12-08, drives
    its driver's ``main`` from a path to it, which the second assertion checks in the file itself.
    Without a tree to look in there is nothing to find."""
    assert mirror_candidates(_driver(stem), REPO) == [expected]
    assert f'"{stem}.py"' in (REPO / expected).read_text(encoding="utf-8")
    assert mirror_candidates(_driver(stem)) == []


def test_a_driver_without_a_driver_test_is_mirrored_by_every_test_that_loads_it() -> None:
    """The Phase-3 driver has no ``test_phase3_run_driver.py``. Oracle: the test files that build
    its path, read by hand on 2026-12-08. Three load it with ``importlib``; the fourth,
    ``test_start_state_configs.py``, copies it into a scratch repository and runs it as a program,
    in a ``subprocess`` the coverage map does not see — the test the mirror exists to add."""
    candidates = mirror_candidates(_driver("study1_phase3_run"), REPO)
    loaders = {
        "tests/supervised/phase3/test_phase1_hold.py",
        "tests/supervised/phase3/test_era_hold.py",
        "tests/supervised/phase3/test_registered_config.py",
        "tests/controls/runners/test_start_state_configs.py",
    }
    assert loaders <= set(candidates), sorted(loaders - set(candidates))
    assert all((REPO / c).is_file() for c in candidates)


def test_a_test_that_names_a_driver_only_in_prose_is_not_its_mirror() -> None:
    """Against the real tree (``docs/testing_instructions.md`` §2.8). The Phase-5 driver has no
    ``_driver`` test. ``tests/network/test_phase5_run.py`` builds its path and loads it;
    ``tests/network/test_phase5_not_run.py`` names it only in a docstring. A substring rule would
    take both."""
    stem = "study1_phase5_run"
    prose = REPO / "tests" / "network" / "test_phase5_not_run.py"
    assert f"{stem}.py" in prose.read_text(encoding="utf-8")  # the premise: it does name it
    candidates = mirror_candidates(_driver(stem), REPO)
    assert "tests/network/test_phase5_run.py" in candidates
    assert "tests/network/test_phase5_not_run.py" not in candidates
