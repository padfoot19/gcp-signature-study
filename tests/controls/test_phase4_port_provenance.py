"""The §6.8.5 (a-ii) unit and the kNN map seed are the adoption measurement's, read from its source.

§6.8 item 5 registers each single (a-ii) structure at "1× the GCP-scale excess — the per-second
unit the design measurements' structure models are multiples of" (amendment 2026-10-21, third
entry), and amendment 2026-10-21's first entry reuses the kNN feature map because its fitting points
are "the adoption measurement's seed". So the oracle for ``phase4_fields``' and
``phase4_knn_archives``' constants is the design measurement's own source,
``scripts/study1_phase4_targeted_power.py`` and ``study1_phase4_knn_aggregate.py``. They are read
with :mod:`ast`, never imported: only the module-level constant expressions are evaluated, with
production's ``WINDOW_SECONDS``, which the script imports from ``gcpsig.anomaly.scan``.

The `scripts/` round, chunk 2, lens 5 (R1, R2): the existing tests express their expected values in
the module's own units, so ``A_W`` doubled, ``MU_Z`` and ``RHO_T`` swapped or each burst constant
changed passed all of them, and so did ``_MAP_SEED`` re-seeded from ``RNG_SEED``. §6.8 item 5 fixes
the unit at 0.334 rather than at §6.8.7's Z₀ (amendment 2026-10-22, second entry), so
``phase4_fields`` carries its own literal; the last test checks it does not read the anchor, which
equals the literal today and so would pass every other test here.
"""

from __future__ import annotations

import ast
import math
from pathlib import Path
from typing import Any

from gcpsig.anomaly.scan import WINDOW_SECONDS
from gcpsig.controls import phase4_fields as fields
from gcpsig.controls import phase4_knn_archives as archives

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
_TARGETED = _SCRIPTS / "study1_phase4_targeted_power.py"
_KNN = _SCRIPTS / "study1_phase4_knn_aggregate.py"
_NAMES = (
    "Z0",
    "A_W",
    "MU_Z",
    "RHO_T",
    "BURST_RATE_PER_DAY",
    "BURST_MEAN_SECONDS",
    "BURST_EXCESS",
    "SEED_WINDOWS",
)


def _script_constants() -> dict[str, Any]:
    """The design measurement's module-level constants, evaluated from their source expressions."""
    tree = ast.parse(_TARGETED.read_text(encoding="utf-8"))
    env: dict[str, Any] = {"math": math, "WINDOW_SECONDS": WINDOW_SECONDS}
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id in _NAMES
            and node.value is not None
        ):
            code = compile(ast.Expression(node.value), str(_TARGETED), "eval")
            env[node.target.id] = eval(code, {"__builtins__": {}}, env)
    missing = sorted(set(_NAMES) - set(env))
    assert not missing, f"the script no longer defines {missing}"
    return {name: env[name] for name in _NAMES}


def _map_seed_key() -> tuple[Any, ...]:
    """The ``SeedSequence`` key inside ``knn_aggregate.feature_map``, as written."""
    tree = ast.parse(_KNN.read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "feature_map")
    calls = [
        n
        for n in ast.walk(fn)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "SeedSequence"
    ]
    assert len(calls) == 1
    (key,) = calls[0].args
    assert isinstance(key, ast.List)
    return tuple(e.value if isinstance(e, ast.Constant) else ast.unparse(e) for e in key.elts)


def test_the_gcp_scale_unit_is_the_design_measurements() -> None:
    """Oracle: ``study1_phase4_targeted_power.py``'s own expressions, evaluated.

    ``phase4_knn_archives`` imports these from ``phase4_fields``, so one module carries them.
    """
    script = _script_constants()
    assert fields.STRUCTURE_Z0 == script["Z0"]
    assert (fields.A_W, fields.MU_Z, fields.RHO_T) == (
        script["A_W"],
        script["MU_Z"],
        script["RHO_T"],
    )
    assert (fields.BURST_RATE_PER_DAY, fields.BURST_MEAN_SECONDS, fields.BURST_EXCESS) == (
        script["BURST_RATE_PER_DAY"],
        script["BURST_MEAN_SECONDS"],
        script["BURST_EXCESS"],
    )


def test_the_map_seed_is_the_adoption_measurements() -> None:
    """Oracle: ``knn_aggregate.feature_map``'s key, ``[base.SEED_WINDOWS, 999_999]``."""
    head, tail = _map_seed_key()
    assert head == "base.SEED_WINDOWS"
    assert archives._MAP_SEED == (_script_constants()["SEED_WINDOWS"], tail)


def test_the_script_takes_its_window_from_production() -> None:
    """The constants are evaluated with production's ``WINDOW_SECONDS`` and ``math``, so the script
    must import the first from ``gcpsig.anomaly.scan`` and rebind neither: a script-level
    ``WINDOW_SECONDS = 600`` passed the two tests above (the `scripts/` round, chunk 2, lens 7, V9).
    """
    tree = ast.parse(_TARGETED.read_text(encoding="utf-8"))
    imported = {
        (node.module, alias.name)
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    assert ("gcpsig.anomaly.scan", "WINDOW_SECONDS") in imported
    bound = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    }
    assert not bound & {"WINDOW_SECONDS", "math"}


def test_the_unit_does_not_follow_the_anchor() -> None:
    """§6.8 item 5 fixes the unit at 0.334, not at §6.8.7's Z₀ (amendment 2026-10-22, second entry).

    Oracle: ``phase4_fields``' own source. Read from ``gcpsig.controls.anchor``, the unit equals the
    script's while Z₀ is 0.334, so the value tests above cannot see it; an amendment of Z₀ would then
    resize the (a-ii) structures.
    """
    tree = ast.parse(Path(fields.__file__).read_text(encoding="utf-8"))
    imported = {
        f"{node.module}.{alias.name}"
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not {name for name in imported if "anchor" in name}
    named = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    named |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert "GCP_ANCHOR_Z0" not in named
