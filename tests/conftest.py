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

import contextlib
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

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


class PolynomialFormReachedError(AssertionError):
    """A run that reads trial values from a file reached the polynomial form of the §5.1 feature."""


class PolynomialPin:
    """The file-reading pin, as :func:`iisignature_only` yields it: held, or suspended while a test
    builds a gate input that an in-memory calibration computes (:meth:`suspended`)."""

    def __init__(self) -> None:
        self.held = True

    @contextlib.contextmanager
    def suspended(self) -> Iterator[None]:
        """Let the polynomial form compute inside the block, and hold the pin again after it.

        For a test module whose file-reading run is pinned and which also builds the lock-in
        gate's other inputs, such as ``test_aggregator``'s all-pass directory: those inputs are the
        in-memory calibrations' verdicts, which compute in the polynomial form as they do at the
        lock. Only such a build goes inside; the module's own run stays outside, held.
        """
        self.held = False
        try:
            yield
        finally:
            self.held = True


@pytest.fixture(scope="module")
def iisignature_only() -> Iterator[PolynomialPin]:
    """Refuse the polynomial form of the §5.1 feature for a whole module, its module fixtures too.

    Amendment 2026-12-10 (sixth entry): every run that reads trial values from a file computes the
    feature through iisignature, as the main set's analysis does: the archive, the tuning set's
    files (§6.8.2), §6.8.1's clone, §6.8.5's fidelity scans and scan-recall replicate written to
    files, and §7.8-D2's era check, with the archive's battery beside them. The test modules of
    those runs take this fixture (``pytestmark = pytest.mark.usefixtures("iisignature_only")``), so
    a run of theirs that reached the polynomial form, at any depth of a call, fails every test that
    drives it. The one way into the form's arithmetic is
    :func:`gcpsig.paths.polynomial_feature._monomial_means`, which every route to it calls, and
    which is made to raise here; an ``AssertionError`` so that no ``except ValueError`` on the way
    swallows it. Module-scoped, so a module fixture that runs the whole entry point once is held
    too. It yields the pin, which a module building the gate's in-memory inputs suspends for that
    build alone (:meth:`PolynomialPin.suspended`). ``tests/paths/test_iisignature_only_pin.py``
    shows it has power, and that a suspension ends.
    """
    import gcpsig.paths.polynomial_feature as poly

    pin = PolynomialPin()
    real = poly._monomial_means

    def refused(*args: Any, **kwargs: Any) -> Any:
        if not pin.held:
            return real(*args, **kwargs)
        raise PolynomialFormReachedError(
            "a run that reads trial values from a file reached the polynomial form "
            "(amendment 2026-12-10, sixth entry)"
        )

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(poly, "_monomial_means", refused)
        yield pin


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Absolute path to the committed test-fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def sample_day_csv(fixtures_dir: Path) -> Path:
    """Path to the committed 1998-08-21 GCP daily CSV fixture."""
    return fixtures_dir / "basketdata-1998-08-21.csv"


def header_without_r(text: str) -> str:
    """Return a pre-registration's text with no commit hash in its header, as before R is recorded."""
    header, rule, body = text.partition("\n---")
    return re.sub(r"`[0-9a-f]{7,40}`", "_not recorded_", header) + rule + body


@pytest.fixture
def gate_before_r(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock-in gate reads the real pre-registration with no registration commit R recorded.

    From the commit that records R on, the gate ties every verdict to R by its import manifest, so
    it refuses a verdict a test made up. A test of any other rule of the gate takes this fixture,
    and reads the same before that commit and after it (the rehearsal of 2026-12-16: 215 tests
    failed on a header recording R). The tie has tests of its own, which state their R.
    """
    from gcpsig.controls.runners import aggregator

    draft = tmp_path_factory.mktemp("before_r") / "pre_registration.md"
    draft.write_text(
        header_without_r(aggregator._PREREG_PATH.read_text(encoding="utf-8")), encoding="utf-8"
    )
    monkeypatch.setattr(aggregator, "_PREREG_PATH", draft)
