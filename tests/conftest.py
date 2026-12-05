"""Shared pytest fixtures for the gcpsig test suite, and two collection rules.

**Study 2's tests are opt-in** (the owner's decision of 2026-12-05, Study 2 having been shelved
on 2026-12-03). A plain ``pytest`` leaves ``tests/study2`` out, except the files in
:data:`STUDY2_KEPT`: those test the Study-2 modules that Study 1's own code imports, so they
remain Study 1's tests wherever they sit. ``pytest --study2`` collects all of it, and naming a path
inside ``tests/study2`` opts that run in. ``tests/audit/test_study2_opt_in.py`` checks the kept list
against what Study 1's code imports, and checks this rule through a real collection.

**A file's shared setup runs once under xdist.** A module- or class-scoped fixture is built once
per *worker* that runs one of its tests, and xdist's default schedule spreads a module's tests
across workers. The Vanda measurement of 2026-12-05 (job 1699174, 36 workers) found the Phase-3
driver's module fixture, about 11 minutes, built five times. Each test that uses such a fixture
is put in an ``xdist_group`` named for its module (or its class, for a class-scoped fixture), and
``--dist loadgroup`` (``pyproject.toml``) keeps a group on one worker. Without ``-n`` neither has
any effect. The rule reads fixture scopes, so a heavy file added later is grouped without being
listed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

_TESTS = Path(__file__).resolve().parent
_STUDY2 = _TESTS / "study2"

#: Files under ``tests/study2`` that a plain run still collects, each with the Study-1 code that
#: needs it. Checked against Study 1's imports by ``tests/audit/test_study2_opt_in.py``.
STUDY2_KEPT: dict[str, str] = {
    "gdelt/streaming/test_atomicio.py": (
        "gcpsig.study2.gdelt.streaming.atomicio, imported by scripts/study1_event_set_calibration.py"
    ),
}


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--study2",
        action="store_true",
        default=False,
        help="collect Study 2's tests too (tests/study2); a plain run leaves them out",
    )
    parser.addoption(
        "--network",
        action="store_true",
        default=False,
        help="run the tests marked network, which contact a live external endpoint; a plain run "
        "skips them, and so does any -m that does not name network",
    )


def _network_requested(config: pytest.Config) -> bool:
    """Whether this run asked for the live-endpoint tests: ``--network``, or ``-m network``.

    An ``-m`` expression naming the marker opts in, whatever it says of it: ``-m "not network"``
    deselects those tests anyway, so only an expression that selects them can run them.
    """
    return bool(config.getoption("network")) or "network" in (config.getoption("markexpr") or "")


def _study2_requested(config: pytest.Config) -> bool:
    """Whether this run asked for Study 2: ``--study2``, or a path argument inside it."""
    if config.getoption("study2"):
        return True
    base = Path(config.invocation_params.dir)
    for arg in config.args:
        path = (base / arg.split("::", 1)[0]).resolve()
        if path == _STUDY2 or _STUDY2 in path.parents:
            return True
    return False


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    """Leave ``tests/study2`` out of a plain run, keeping :data:`STUDY2_KEPT` and its parents.

    ``None`` defers to pytest's own rules (``--ignore`` included); ``True`` ignores the path.
    """
    path = collection_path.resolve()
    if path != _STUDY2 and _STUDY2 not in path.parents:
        return None
    if _study2_requested(config):
        return None
    for kept in STUDY2_KEPT:
        target = _STUDY2 / kept
        if path == target or path in target.parents:
            return None
    return True


def _shared_setup_group(item: pytest.Item) -> str | None:
    """The xdist group of a test that uses a module- or class-scoped fixture, else ``None``."""
    info = getattr(item, "_fixtureinfo", None)
    if info is None:
        return None
    scopes = {
        fixturedef.scope
        for name in info.names_closure
        for fixturedef in info.name2fixturedefs.get(name, ())
    }
    module_id = item.nodeid.split("::", 1)[0]
    if "module" in scopes or "package" in scopes:
        return module_id
    if "class" in scopes:
        cls = item.getparent(pytest.Class)
        return cls.nodeid if cls is not None else module_id
    return None


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip the live-endpoint tests unless asked for, and group shared-fixture tests for xdist.

    Each test whose fixtures are shared across a module or class is marked with its group.

    ``tryfirst`` so the mark is in place before xdist's own hook reads it under ``loadgroup``.
    A test already carrying an ``xdist_group`` keeps its own.
    """
    network = _network_requested(config)
    for item in items:
        if not network and item.get_closest_marker("network") is not None:
            item.add_marker(pytest.mark.skip(reason=_NETWORK_SKIP))
        if item.get_closest_marker("xdist_group") is not None:
            continue
        group = _shared_setup_group(item)
        if group is not None:
            item.add_marker(pytest.mark.xdist_group(group))


#: Why a plain run skips a network test. pyproject.toml's marker said "skipped by default" from the
#: start, and nothing made it so: only CI's explicit ``-m "not network"`` did. On 2026-12-06 a build
#: agent's run of tests/acquisition on Vanda, without it, sent a HEAD to GCP's daily route and
#: fetched GCP's two error-list pages (no trial value read).
_NETWORK_SKIP = "contacts a live endpoint: run with --network or an -m that names network"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Absolute path to the committed test-fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def sample_day_csv(fixtures_dir: Path) -> Path:
    """Path to the committed 1998-08-21 GCP daily CSV fixture."""
    return fixtures_dir / "basketdata-1998-08-21.csv"
