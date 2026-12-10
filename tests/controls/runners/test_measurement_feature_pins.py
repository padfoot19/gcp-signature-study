"""The dated measurement drivers compute the §5.1 feature through iisignature (s1-measure-pins).

Amendment 2026-12-10 (sixth entry) moved every in-memory synthetic calibration's τ_s* = 3 feature
to its exact polynomial form: each lock-in entry point's ``feature_form`` defaults to its module's
``DEFAULT_FEATURE_FORM``, the polynomial form. Its "Measurements affected" field says every other
dated measurement of these harnesses "was made through iisignature and stands as a measurement of
the same feature". A dated measurement's driver that calls such an entry point without naming a form
would, run again, compute the polynomial form and not the one its record came from. Those drivers
name iisignature; the lock-in drivers, which are meant to compute the polynomial form, are named
here with the reason each is one.

Oracles, by block:

- **The entry points** are read from the source: every function in ``src/gcpsig`` whose
  ``feature_form`` parameter defaults to a ``DEFAULT_FEATURE_FORM``, and every dataclass whose
  ``feature_form`` field does, so one added later is held too. The read is pinned to the fourteen
  the amendment's build made (``740f67b6``), so it cannot come back empty.
- **The static check** reads each script's calls to them, through every import spelling the
  scripts use. Its power is shown on a real script, not a fixture written for it
  (``docs/testing_instructions.md`` §2.8): ``study1_xor_verdict.py``, the §6.8.4 lock-in driver,
  calls ``run_xor_ablation`` without a form by design, and the check finds exactly that call.
- **Through the entry point** (``tests/conftest.py``'s ``iisignature_only``, which makes the
  polynomial form's arithmetic raise): each pinned driver's own call runs at a small geometry with
  the polynomial form refused, so removing a pin fails here (§2.5: the call site, not a validator).
  Each has a control showing that the same entry point at its default is refused.
"""

from __future__ import annotations

import ast
import functools
import importlib.util
import json
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from gcpsig.controls.runners.event_set_calibration import run_bracket_curve
from gcpsig.controls.runners.genuineness_validation import VALIDATION_STREAMS, validation_replicate
from gcpsig.controls.runners.xor_ablation import run_xor_ablation
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE, FEATURE_FORM_POLYNOMIAL
from tests.conftest import PolynomialFormReachedError

pytestmark = pytest.mark.usefixtures("iisignature_only")

_ROOT = Path(__file__).resolve().parents[3]
_SRC = _ROOT / "src"
_SCRIPTS = _ROOT / "scripts"

#: The name every pin passes, from :mod:`gcpsig.paths.polynomial_feature`, never a string.
_PIN = "FEATURE_FORM_IISIGNATURE"
#: Names that select the polynomial form; a dated measurement's driver names neither.
_POLYNOMIAL_NAMES = frozenset({"FEATURE_FORM_POLYNOMIAL", "DEFAULT_FEATURE_FORM"})

#: The entry points the amendment's build (``740f67b6``) gave a polynomial default.
_KNOWN_ENTRY_POINTS = frozenset(
    {
        ("gcpsig.controls.runners.xor_ablation", "run_xor_ablation"),
        ("gcpsig.controls.runners.period_floors", "run_set"),
        ("gcpsig.controls.runners.genuineness_validation", "ValidationPlan"),
        ("gcpsig.controls.runners.genuineness_validation_period", "PeriodValidationPlan"),
        ("gcpsig.controls.runners.generator_routing", "arm_specs"),
        ("gcpsig.controls.runners.period_reading", "ReadingPlan"),
        ("gcpsig.controls.runners.event_set_calibration", "run_bracket_curve"),
        ("gcpsig.controls.runners.event_set_calibration", "run_outcome8_verdict_discrimination"),
        ("gcpsig.controls.runners.event_set_calibration", "run_generator_battery"),
        ("gcpsig.controls.runners.event_set_calibration", "run_c_selection"),
        ("gcpsig.controls.runners.event_set_calibration", "run_threshold_batch"),
        ("gcpsig.controls.runners.event_set_calibration", "run_test_c_auc_floor"),
        ("gcpsig.controls.runners.event_set_calibration", "run_event_set_calibration"),
        ("gcpsig.controls.runners.directional_cells_trigger", "measure_trigger_replicate"),
    }
)

#: The dated measurements' drivers the amendment's build listed, and the three pinned among them.
#: Of the other eight, none calls an entry point, directly or through a driver it imports: each
#: draws through the engine's iisignature defaults (``_simulate_group``, ``_ReplicateSpec``,
#: ``stack_window_features``) or computes no §5.1 feature at all (``study1_phase5_period_v`` reads
#: Phase 5's triples).
PINNED = (
    "scripts/study1_gate_third_arms.py",
    "scripts/study1_splice_visibility.py",
    "scripts/study1_xor_edge.py",
)
MEASUREMENT_DRIVERS = (
    *PINNED,
    "scripts/study1_parity_rule.py",
    "scripts/study1_parity_tree.py",
    "scripts/study1_period_rule.py",
    "scripts/study1_period_tree.py",
    "scripts/study1_phase5_coverage.py",
    "scripts/study1_phase5_period_v.py",
    "scripts/study1_robustness_grid.py",
    "scripts/study1_test_c_interval.py",
)

#: The drivers that call an entry point in the polynomial form on purpose: lock-in runs of an
#: in-memory calibration (amendment 2026-12-10, sixth entry), each with why it is one. Three carry
#: a pilot of what the lock-in run costs, left in the lock-in run's form: §6.8.6's and §6.8.7's
#: ``measure-plan`` (``docs/phase6_diagnostics.md`` 2026-12-05) and the routing's
#: ``--measurement-seed`` (2026-12-06). They stay unpinned (orchestrator, 2026-12-11): both
#: measurements are already unmeasured, 2026-12-05 by amendment 2026-12-10, sixth entry and by
#: 2026-12-08, twenty-ninth entry, and 2026-12-06 by the twenty-ninth, whose period and M moves
#: change their geometry as well. So no re-derivation of either is owed, and a new pilot is a new
#: dated measurement in the lock-in run's form.
LOCK_IN_DRIVERS: dict[str, str] = {
    "scripts/study1_event_set_calibration.py": "§9.1 and §9.2's event-set calibration (named)",
    "scripts/study1_genuineness_validation.py": "§6.8.6's central arm (named: its two arms)",
    "scripts/study1_genuineness_validation_period.py": "§6.8.6's period arm (named)",
    "scripts/study1_period_reading.py": "§6.8.7's period reading (named)",
    "scripts/study1_period_floors.py": "§9.2's period floors (named)",
    "scripts/study1_generator_battery.py": "§6.8.3's battery, hpc/lockin/ (the general rule)",
    "scripts/study1_generator_routing.py": "the routing on the controls' draws, hpc/lockin/",
    "scripts/study1_directional_cells_trigger.py": "§10's directional-cells trigger, hpc/lockin/",
    "scripts/study1_xor_verdict.py": (
        "§6.8.4's production verdict: the lock-in gate audits its echo in the polynomial form "
        "(aggregator.PREREGISTERED_DEFAULTS)"
    ),
    "scripts/study1_polynomial_feature_check.py": "[G-2]'s check, which computes both forms",
}


# ------------------------------------------------------------------------------- the static check


def _module_of(path: Path) -> str:
    return ".".join(path.relative_to(_SRC).with_suffix("").parts)


def _defaults_to_the_form(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Name) and node.id == "DEFAULT_FEATURE_FORM"


@functools.cache
def entry_points() -> frozenset[tuple[str, str]]:
    """Every ``(module, name)`` in ``src/gcpsig`` that reaches the polynomial form by default.

    A module-level function whose ``feature_form`` parameter defaults to ``DEFAULT_FEATURE_FORM``,
    a class whose ``feature_form`` field does, and any of them a module imports under its own name.
    """
    found: set[tuple[str, str]] = set()
    imports: list[tuple[str, str, str]] = []  # (importing module, local name, source module.name)
    for path in sorted((_SRC / "gcpsig").rglob("*.py")):
        module = _module_of(path)
        if module.endswith(".__init__"):
            module = module.removesuffix(".__init__")
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                args = node.args
                positional = [*args.posonlyargs, *args.args]
                with_default = positional[len(positional) - len(args.defaults) :]
                pairs: list[tuple[ast.arg, ast.expr | None]] = list(
                    zip(with_default, args.defaults, strict=True)
                )
                pairs += list(zip(args.kwonlyargs, args.kw_defaults, strict=True))
                if any(a.arg == "feature_form" and _defaults_to_the_form(d) for a, d in pairs):
                    found.add((module, node.name))
            elif isinstance(node, ast.ClassDef):
                for field in node.body:
                    if (
                        isinstance(field, ast.AnnAssign)
                        and isinstance(field.target, ast.Name)
                        and field.target.id == "feature_form"
                        and _defaults_to_the_form(field.value)
                    ):
                        found.add((module, node.name))
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                for alias in node.names:
                    imports.append(
                        (module, alias.asname or alias.name, f"{node.module}.{alias.name}")
                    )
    grew = True
    while grew:  # a re-export of a re-export
        grew = False
        for module, local, source in imports:
            src_module, _, name = source.rpartition(".")
            if (src_module, name) in found and (module, local) not in found:
                found.add((module, local))
                grew = True
    return frozenset(found)


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return None if base is None else f"{base}.{node.attr}"
    return None


def _bindings(tree: ast.Module) -> dict[str, str]:
    """Each local name a script binds by import, to the dotted name it stands for."""
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    bound[alias.asname] = alias.name
                else:
                    top = alias.name.split(".")[0]
                    bound[top] = top
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            for alias in node.names:
                bound[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    return bound


def _annotation_nodes(tree: ast.Module) -> set[int]:
    """The ids of every node inside an annotation, where naming a class computes nothing."""
    roots: list[ast.expr] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            roots.append(node.annotation)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns:
            roots.append(node.returns)
        elif isinstance(node, ast.AnnAssign):
            roots.append(node.annotation)
    return {id(n) for root in roots for n in ast.walk(root)}


def _is_pin(node: ast.expr) -> bool:
    return _dotted(node) is not None and str(_dotted(node)).split(".")[-1] == _PIN


def unpinned_calls(path: Path, points: frozenset[tuple[str, str]]) -> list[str]:
    """Each place ``path`` reaches an entry point without passing ``feature_form`` as the pin.

    A call naming no form, or naming it as anything but :data:`_PIN` (a string, a polynomial name,
    a variable), and any reference to an entry point outside a call and an annotation, such as one
    handed to a pool, whose form the script does not state.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bound = _bindings(tree)
    wanted = {f"{module}.{name}" for module, name in points}
    skip = _annotation_nodes(tree)
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    found: list[str] = []
    for node in ast.walk(tree):
        if id(node) in skip or not isinstance(node, (ast.Name, ast.Attribute)):
            continue
        if isinstance(node, ast.Attribute) and id(node.value) in skip:
            continue
        dotted = _dotted(node)
        if dotted is None:
            continue
        head, _, rest = dotted.partition(".")
        if head not in bound:
            continue
        resolved = bound[head] + (f".{rest}" if rest else "")
        if resolved not in wanted:
            continue
        where = f"{path.relative_to(_ROOT).as_posix()}:{node.lineno}"
        if id(node) not in called:
            found.append(f"{where}: {resolved} referenced outside a call")
            continue
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and n.func is node)
        given = {k.arg: k.value for k in call.keywords}
        if "feature_form" not in given or not _is_pin(given["feature_form"]):
            found.append(f"{where}: {resolved} without feature_form={_PIN}")
    return found


def polynomial_names(path: Path) -> list[str]:
    """Each place ``path`` names the polynomial form, or passes a feature form that is not the pin."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    where = path.relative_to(_ROOT).as_posix()
    found: list[str] = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in _POLYNOMIAL_NAMES:
            found.append(f"{where}:{n.lineno}: names {n.id}")
        elif isinstance(n, ast.Attribute) and n.attr in _POLYNOMIAL_NAMES:
            found.append(f"{where}:{n.lineno}: names {n.attr}")
        elif isinstance(n, ast.ImportFrom):
            named = [a.asname or a.name for a in n.names]
            found += [f"{where}:{n.lineno}: imports {x}" for x in named if x in _POLYNOMIAL_NAMES]
        elif isinstance(n, ast.Call):
            found += [
                f"{where}:{k.value.lineno}: feature_form is not {_PIN}"
                for k in n.keywords
                if k.arg == "feature_form" and not _is_pin(k.value)
            ]
    return found


def sibling_drivers(path: Path) -> set[Path]:
    """The drivers ``path`` imports from ``scripts/``, and theirs, by module name."""
    seen: set[Path] = set()
    todo = [path]
    while todo:
        tree = ast.parse(todo.pop().read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module]
                if isinstance(node, ast.ImportFrom) and node.module and node.level == 0
                else []
            )
            for name in names:
                candidate = _SCRIPTS / f"{name}.py"
                if name and candidate.is_file() and candidate not in seen:
                    seen.add(candidate)
                    todo.append(candidate)
    return seen


def _all_scripts() -> list[Path]:
    return sorted(p for p in _SCRIPTS.rglob("*.py") if "__pycache__" not in p.parts)


class TestTheEntryPoints:
    def test_the_read_finds_every_entry_point_the_amendment_s_build_made(self) -> None:
        assert _KNOWN_ENTRY_POINTS <= entry_points()


class TestTheStaticCheck:
    def test_it_fires_on_the_xor_lock_in_driver_s_one_call_and_nothing_else(self) -> None:
        """Power on a real script: §6.8.4's lock-in driver calls ``run_xor_ablation`` without a
        form, as the gate wants (its echo is audited in the polynomial form). Were that call pinned
        to iisignature, the lock-in gate would refuse the verdict, and this fails too."""
        found = unpinned_calls(_SCRIPTS / "study1_xor_verdict.py", entry_points())
        assert len(found) == 1
        assert "xor_ablation.run_xor_ablation without feature_form" in found[0]

    def test_it_fires_on_each_spelling_the_lock_in_drivers_use(self) -> None:
        """A module alias handed the plan's form, which is not the pin (``pf.run_set``), a module
        alias called at three sites (``gr.arm_specs``) and an imported name
        (``measure_trigger_replicate``): each is found, on real lines of real scripts."""
        points = entry_points()
        floors = unpinned_calls(_SCRIPTS / "study1_period_floors.py", points)
        assert len(floors) == 1 and "period_floors.run_set without" in floors[0]
        routing = unpinned_calls(_SCRIPTS / "study1_generator_routing.py", points)
        assert len(routing) == 3 and all(
            "generator_routing.arm_specs without" in f for f in routing
        )
        trigger = unpinned_calls(_SCRIPTS / "study1_directional_cells_trigger.py", points)
        assert len(trigger) == 1 and "measure_trigger_replicate without" in trigger[0]

    @pytest.mark.parametrize("driver", MEASUREMENT_DRIVERS)
    def test_a_dated_measurement_s_driver_reaches_no_entry_point_unpinned(
        self, driver: str
    ) -> None:
        """The driver and every driver it imports from ``scripts/``: no entry point reached without
        the pin, and the polynomial form named nowhere."""
        path = _ROOT / driver
        for script in (path, *sorted(sibling_drivers(path))):
            name = script.relative_to(_ROOT).as_posix()
            assert name not in LOCK_IN_DRIVERS, f"{driver} imports the lock-in driver {name}"
            assert unpinned_calls(script, entry_points()) == []
            assert polynomial_names(script) == []

    @pytest.mark.parametrize("driver", PINNED)
    def test_each_pinned_driver_passes_the_pin(self, driver: str) -> None:
        """A pinned driver states a form, and it is the pin; the eight others reach no entry
        point at all."""
        tree = ast.parse((_ROOT / driver).read_text(encoding="utf-8"))
        forms = [
            k.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            for k in n.keywords
            if k.arg == "feature_form"
        ]
        assert forms and all(_is_pin(value) for value in forms)

    def test_the_scripts_reaching_an_entry_point_unpinned_are_the_lock_in_drivers(self) -> None:
        """Every script in ``scripts/``: a new one calling an entry point must pin iisignature or be
        named a lock-in driver, and a lock-in driver named here that no longer reaches one is a
        stale entry."""
        points = entry_points()
        reaching = {
            path.relative_to(_ROOT).as_posix()
            for path in _all_scripts()
            if unpinned_calls(path, points)
        }
        assert reaching == set(LOCK_IN_DRIVERS)


# ------------------------------------------------------------------- through the entry point


def _load(name: str) -> ModuleType:
    """Load ``scripts/<name>.py`` by path, as its own tests do."""
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"{name}_pins", _SCRIPTS / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _forwarding(
    real: Callable[..., Any], small: dict[str, Any], seen: list[dict[str, Any]]
) -> Callable[..., Any]:
    """``real`` as the driver calls it, at ``small``'s geometry: every argument the driver passes
    reaches ``real`` but those ``small`` overrides, and none of those is the form."""
    assert "feature_form" not in small

    def call(**kwargs: Any) -> Any:
        seen.append(kwargs)
        return real(**{**kwargs, **small})

    return call


#: §6.8.6's validation plan at a size a test can draw, its form left to the plan it replaces.
_SMALL_VALIDATION: dict[str, Any] = {
    "es_floor": 1.0,
    "rho": 0.3,
    "carrier_delta_sigma": 6.0,
    "m_events": 24,
    "n_baseline_per_event": 1,
    "T_seconds": 60,
    "n_eggs": 12,
    "n_years": 4,
}

#: The bracket curve at a size a test can run, as ``test_burst_power_driver``'s.
_SMALL_CURVE: dict[str, Any] = {
    "n_replicates": 1,
    "m_events": 4,
    "n_baseline_per_event": 1,
    "T_seconds": 900,
    "n_eggs": 4,
    "depth": 4,
    "B": 20,
    "n_workers": 1,
}

#: §6.8.4 at the smallest legal geometry, as ``test_xor_ablation``'s ``_MINIMAL``.
_SMALL_XOR: dict[str, Any] = {
    "n_simulations": 1,
    "B": 10,
    "depth": 4,
    "T_seconds": 30,
    "n_event_paths": 2,
    "n_baseline_paths": 2,
    "n_eggs_per_window": 3,
}


@pytest.fixture(scope="module")
def gate_third_arms() -> Iterator[ModuleType]:
    names = ("study1_genuineness_sliver", "study1_tree_power")
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    yield _load("study1_gate_third_arms")
    for n in names:
        sys.modules.pop(n, None)
    sys.modules.update(saved)


class TestThroughTheEntryPoint:
    def test_gate_third_arms_validation_rows_compute_through_iisignature(
        self, gate_third_arms: ModuleType
    ) -> None:
        """Part V's rows, from the driver's own plan at a small geometry, compute with the
        polynomial form refused. The plan's form is its own: ``replace`` leaves it as it is."""
        plan = replace(gate_third_arms.PLAN, **_SMALL_VALIDATION)
        assert plan.feature_form == FEATURE_FORM_IISIGNATURE
        rows = gate_third_arms.validation_rows(0, plan=plan)
        assert [row["arm"] for row in rows] == list(VALIDATION_STREAMS)

    def test_control_the_validation_plan_at_its_default_is_refused(
        self, gate_third_arms: ModuleType
    ) -> None:
        plan = replace(
            gate_third_arms.PLAN, **_SMALL_VALIDATION, feature_form=FEATURE_FORM_POLYNOMIAL
        )
        with pytest.raises(PolynomialFormReachedError):
            validation_replicate(plan, "uniform", 0)

    def test_splice_visibility_computes_through_iisignature(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Both of the driver's curves, its own arguments at a small size, with the polynomial form
        refused; and its record is written."""
        driver = _load("study1_splice_visibility")
        seen: list[dict[str, Any]] = []
        monkeypatch.setattr(
            driver, "run_bracket_curve", _forwarding(run_bracket_curve, _SMALL_CURVE, seen)
        )
        monkeypatch.setattr(sys, "argv", ["study1_splice_visibility.py", "--out", str(tmp_path)])
        assert driver.main() == 0
        assert [kw["c_phi"] for kw in seen] == [1.0, 0.5]
        doc = json.loads((tmp_path / "splice_visibility.json").read_text(encoding="utf-8"))
        assert set(doc["points"]) == {"c=1", "c=0.5"}

    def test_control_the_curve_at_its_default_is_refused(self) -> None:
        with pytest.raises(PolynomialFormReachedError):
            run_bracket_curve(c_phi=1.0, grid=(1e-9,), seed=7, **_SMALL_CURVE)

    def test_xor_edge_point_computes_through_iisignature(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """One grid point, the driver's magnitudes, seed and c at the smallest geometry, with the
        polynomial form refused; and its record is written."""
        driver = _load("study1_xor_edge")
        seen: list[dict[str, Any]] = []
        monkeypatch.setattr(
            driver, "run_xor_ablation", _forwarding(run_xor_ablation, _SMALL_XOR, seen)
        )
        (k, p_offset, rho) = driver.grid()[8]
        record = driver._run_point((k, p_offset, rho, driver.edge_seed(), str(tmp_path)))
        assert (record["k"], seen[0]["c_phi"]) == (8, driver.C_PHI)
        assert (tmp_path / "point_k08.json").is_file()

    def test_control_the_xor_ablation_at_its_default_is_refused(self) -> None:
        with pytest.raises(PolynomialFormReachedError):
            run_xor_ablation(c_phi=0.5, **_SMALL_XOR)
