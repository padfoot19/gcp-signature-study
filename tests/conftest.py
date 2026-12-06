"""Shared pytest fixtures for the gcpsig test suite, and its collection rules.

**A file's shared setup runs once under xdist.** A module- or class-scoped fixture is built once
per *worker* that runs one of its tests, and xdist's default schedule spreads a module's tests
across workers. The Vanda measurement of 2026-12-05 (job 1699174, 36 workers) found the Phase-3
driver's module fixture, about 11 minutes, built five times. Each test that uses such a fixture
is put in an ``xdist_group`` named for its module (or its class, for a class-scoped fixture), and
``--dist loadgroup`` (``pyproject.toml``) keeps a group on one worker. Without ``-n`` neither has
any effect. The rule reads fixture scopes, so a heavy file added later is grouped without being
listed. ``tests/audit/test_xdist_grouping.py`` checks it through a real collection.

**A live-endpoint test runs only when asked for** (``--network``, or an ``-m`` naming
``network``).

**A test package may carry a pytest plugin of its own**, ``tests/<package>/pytest_plugin.py``,
registered here at start-up (:data:`pytest_plugins`). pytest accepts a command-line option only
from a plugin registered before it parses the command line, which a package's own ``conftest.py``
is not: that loads when collection reaches it. No Study 1 package carries one. The private archive
of the project, which holds Study 2, uses it for Study 2's collection opt-in (2026-12-06, the
repository split).
"""

from __future__ import annotations

from pathlib import Path

import pytest

_TESTS = Path(__file__).resolve().parent

#: Each test package's own plugin, found rather than named (see the module docstring).
pytest_plugins = [
    f"tests.{path.parent.name}.pytest_plugin" for path in sorted(_TESTS.glob("*/pytest_plugin.py"))
]


def pytest_addoption(parser: pytest.Parser) -> None:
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
