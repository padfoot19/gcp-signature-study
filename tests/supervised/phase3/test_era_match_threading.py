"""The era-augmented match reaches every §4.5 match a Phase-3 run makes, and only when given.

§10 adopts §7.8-D2's era-augmented match for the run, so each of Phase 3's §4.5 matches must take
the frozen epochs: each contrast's (``prepare_phase3``), each of Test D's perturbations
(``run_headline_test_d``) and each of §6.8.6's leave-outs (``central_gate``). Oracles:

- **a spy at the matcher**, for the two whose first match is reached cheaply: the epochs it is
  handed are the calendar given (by identity), and ``None`` when none is;
- **the call sites, enumerated from the source** (``ast``): every call of ``match_contrast`` and
  ``match_window`` under ``src/gcpsig/supervised/phase3/`` passes ``epochs=``, and every call of
  ``run_headline_test_d`` and ``central_gate`` passes ``era_epochs=``. A new call site that drops
  them fails here. The positive control: the enumeration finds the eight call sites the build has.
  Three of them are in ``many_core.py`` (added 2026-12-26), which stands in for
  ``run_headline_test_d`` when a run uses many processes. Each hands on every keyword its own
  caller gave, as ``**options`` and nothing beside it, so the epochs go through with the rest.
"""

from __future__ import annotations

import ast
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.supervised.phase3 import driver as driver_module
from gcpsig.supervised.phase3 import run as run_module
from gcpsig.supervised.phase3.driver import prepare_phase3
from gcpsig.supervised.phase3.run import run_headline_test_d
from gcpsig.supervised.test_d import PERTURBATION_LABELS
from tests.supervised.phase3.test_run_test_d import CONFIG

_SRC = Path(__file__).resolve().parents[3] / "src" / "gcpsig" / "supervised" / "phase3"
CAL = RosterEpochs(labels=("e00",), starts=(date(2000, 1, 1),), last_day=date(2015, 12, 31))


class _StopError(Exception):
    """Raised by the spy at the matcher, once it has read what it was handed."""


@pytest.mark.parametrize("given", [CAL, None], ids=["epochs", "none"])
def test_prepare_hands_each_contrast_s_match_the_epochs(
    monkeypatch: pytest.MonkeyPatch, given: RosterEpochs | None
) -> None:
    handed: list[Any] = []

    def spy(*_a: object, **kw: Any) -> Any:
        handed.append(kw["epochs"])
        raise _StopError

    monkeypatch.setattr(
        driver_module, "admit_windows", lambda *_a, **_k: SimpleNamespace(formal=())
    )
    monkeypatch.setattr(driver_module, "match_contrast", spy)
    with pytest.raises(_StopError):
        prepare_phase3(
            "/nowhere",
            EventRegistry(events=()),
            index=SimpleNamespace(),  # type: ignore[arg-type]
            first_day=date(2000, 1, 1),
            last_day=date(2015, 12, 31),
            config=CONFIG,
            era_epochs=given,
        )
    assert len(handed) == 1 and handed[0] is given


@pytest.mark.parametrize("given", [CAL, None], ids=["epochs", "none"])
def test_test_d_hands_each_perturbation_s_match_the_epochs(
    monkeypatch: pytest.MonkeyPatch, given: RosterEpochs | None
) -> None:
    handed: list[Any] = []

    def spy(*_a: object, **kw: Any) -> Any:
        handed.append(kw["epochs"])
        raise _StopError

    def run_test_d(_windows: object, _x: object, *, baseline_factory_for: Any, **_k: Any) -> Any:
        window = SimpleNamespace(t_start=datetime(2007, 3, 1, 12, tzinfo=UTC), duration_seconds=900)
        return baseline_factory_for(PERTURBATION_LABELS[0])(window)

    monkeypatch.setattr(run_module, "match_window", spy)
    monkeypatch.setattr(run_module, "run_test_d", run_test_d)
    with pytest.raises(_StopError):
        run_headline_test_d(
            "/nowhere",
            [],
            headline=SimpleNamespace(),  # type: ignore[arg-type]
            index=SimpleNamespace(),  # type: ignore[arg-type]
            registry=EventRegistry(events=()),
            first_day=date(2000, 1, 1),
            last_day=date(2015, 12, 31),
            config=CONFIG,
            era_epochs=given,
        )
    assert len(handed) == 1 and handed[0] is given


def _calls() -> list[tuple[str, str, dict[str, str]]]:
    """Each call under phase3/: its file, its callee, and each keyword with the name it passes
    (``""`` where the value is not a plain name, so ``epochs=None`` does not pass). Keywords handed
    on whole, as ``**options``, are under ``"**"``."""
    found = []
    for path in sorted(_SRC.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                keywords = {
                    k.arg or "**": k.value.id if isinstance(k.value, ast.Name) else ""
                    for k in node.keywords
                }
                found.append((path.name, name, keywords))
    return found


#: Each callee, with the keyword that carries the epochs into it.
CARRIERS = {
    "match_contrast": "epochs",
    "match_window": "epochs",
    "run_headline_test_d": "era_epochs",
    "central_gate": "era_epochs",
}


def test_every_call_site_passes_the_epochs() -> None:
    sites = [(f, n, k) for f, n, k in _calls() if n in CARRIERS]
    assert sorted((f, n) for f, n, _ in sites) == [
        ("driver.py", "central_gate"),
        ("driver.py", "match_contrast"),
        ("driver.py", "run_headline_test_d"),
        ("gate.py", "match_contrast"),
        ("many_core.py", "run_headline_test_d"),
        ("many_core.py", "run_headline_test_d"),
        ("many_core.py", "run_headline_test_d"),
        ("run.py", "match_window"),
    ]
    # Each passes the run's epochs by name: a dropped keyword, or one given another value
    # (``epochs=None``), fails. The stand-ins hand on their caller's keywords and add none.
    assert [
        (f, n)
        for f, n, k in sites
        if (k != {"**": "options"} if f == "many_core.py" else k.get(CARRIERS[n]) != "era_epochs")
    ] == []
