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
``phase4_fields`` carries its own literal; ``test_the_unit_does_not_follow_the_anchor`` checks it
does not read the anchor, which equals the literal today and so would pass every other test here.

The single structures' shapes are pinned the same way, against the literals the adoption
measurement's builders write inline (``targeted_power.build_structure``,
``seasonal_fixes.extra_multiplier`` and its March model): §6.8 item 5 registers them as built
(amendment 2026-10-30, fourth entry). *(Until then only the unit, the bursts and the map seed were
pinned, and each of six probed shape changes passed every test here: the ``controls/`` round,
chunk 2, lens 1, K1.)*
"""

from __future__ import annotations

import ast
import math
from pathlib import Path
from typing import Any

from gcpsig.anomaly.scan import WINDOW_SECONDS
from gcpsig.controls import phase4_fields as fields
from gcpsig.paths import polynomial_feature as span_map

_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
_TARGETED = _SCRIPTS / "study1_phase4_targeted_power.py"
_KNN = _SCRIPTS / "study1_phase4_knn_aggregate.py"
_SEASONAL = _SCRIPTS / "study1_phase4_seasonal_fixes.py"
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
    """Oracle: ``knn_aggregate.feature_map``'s key, ``[base.SEED_WINDOWS, 999_999]``.

    The seed moved with the fit from ``phase4_knn_archives`` to ``gcpsig.paths.polynomial_feature``
    on 2026-12-10, which the kNN archives import it from.
    """
    head, tail = _map_seed_key()
    assert head == "base.SEED_WINDOWS"
    assert span_map._MAP_SEED == (_script_constants()["SEED_WINDOWS"], tail)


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


def _function(path: Path, name: str) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def _weekly_where(fn: ast.FunctionDef) -> tuple[ast.Compare, ast.Call]:
    """The one ``np.where(<weekday> >= k, weekend, weekday)`` in ``fn``, and its comparison."""
    calls = [
        n
        for n in ast.walk(fn)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "where"
        and isinstance(n.args[0], ast.Compare)
        and "weekday" in ast.unparse(n.args[0])
    ]
    assert len(calls) == 1, ast.unparse(fn)
    compare = calls[0].args[0]
    assert isinstance(compare, ast.Compare) and isinstance(compare.ops[0], ast.GtE)
    return compare, calls[0]


def _cosine_terms(fn: ast.FunctionDef, variable: str) -> set[tuple[str, Any]]:
    """Each ``(<variable> - peak) / year`` inside a cosine, as (peak source, year)."""
    found = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            subs = [
                n
                for n in ast.walk(node.left)
                if isinstance(n, ast.BinOp)
                and isinstance(n.op, ast.Sub)
                and variable in ast.unparse(n.left)
            ]
            if len(subs) == 1:
                found.add((ast.unparse(subs[0].right), ast.literal_eval(node.right)))
    return found


def test_the_weekly_shape_is_the_design_measurements() -> None:
    """Oracle: ``build_structure``'s ``np.where(info["weekday"] >= 5, 1.0, -0.4)``."""
    script_compare, script = _weekly_where(_function(_TARGETED, "build_structure"))
    port_compare, port = _weekly_where(_function(Path(fields.__file__), "realise_structure"))
    threshold = ast.literal_eval(script_compare.comparators[0])
    assert threshold == ast.literal_eval(port_compare.comparators[0]) == 5  # Saturday, Sunday
    assert [ast.unparse(a) for a in port.args[1:]] == ["WEEKEND_VALUE", "WEEKDAY_VALUE"]
    assert (fields.WEEKEND_VALUE, fields.WEEKDAY_VALUE) == tuple(
        ast.literal_eval(a) for a in script.args[1:]
    )


def test_the_seasonal_shapes_are_the_design_measurements() -> None:
    """Oracle: the December cosine in ``build_structure`` and the March model in ``seasonal_fixes``."""
    december = _cosine_terms(_function(_TARGETED, "build_structure"), "doy")
    assert december == {("355", 365.25)}
    assert (fields.DECEMBER_PEAK_DOY, fields.SEASONAL_YEAR_DAYS) == (355, 365.25)
    extra = _cosine_terms(_function(_SEASONAL, "extra_multiplier"), "doy")
    assert ("m.peak_doy", 365.25) in extra
    tree = ast.parse(_SEASONAL.read_text(encoding="utf-8"))
    (march,) = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and n.args
        and isinstance(n.args[0], ast.Constant)
        and n.args[0].value == "seasonal_1_mar"
    ]
    peak = next(k.value for k in march.keywords if k.arg == "peak_doy")
    assert fields.MARCH_PEAK_DOY == ast.literal_eval(peak)


def test_the_new_year_feature_is_the_design_measurements() -> None:
    """Oracle: ``extra_multiplier``'s ``np.where(dist <= 3, ...)``, 29 December – 4 January."""
    fn = _function(_SEASONAL, "extra_multiplier")
    (bound,) = [
        n
        for n in ast.walk(fn)
        if isinstance(n, ast.Compare)
        and ast.unparse(n.left) == "dist"
        and isinstance(n.ops[0], ast.LtE)
    ]
    assert fields.NEW_YEAR_HALF_WIDTH_DAYS == ast.literal_eval(bound.comparators[0])


def test_the_diurnal_and_era_shapes_are_the_design_measurements() -> None:
    """Oracle: ``build_structure``. Its diurnal cosine has no phase offset, so it peaks at 00:00 UTC,
    as the port's does; its era draws index the calendar year. The era half reads the script alone:
    ``test_phase4_fields.py``'s ``TestEra`` pins the port (lens 7's cut list)."""
    fn = _function(_TARGETED, "build_structure")
    port = _function(Path(fields.__file__), "_diurnal_window_mean")
    for source, variable in ((fn, "sod"), (port, "start")):
        cosines = [
            n
            for n in ast.walk(source)
            if isinstance(n, ast.Call)
            and ast.unparse(n.func) == "np.cos"
            and variable in ast.unparse(n.args[0])
        ]
        assert cosines, variable
        for c in cosines:
            assert not any(isinstance(n, ast.Sub) for n in ast.walk(c.args[0])), ast.unparse(c)
    index = {
        ast.unparse(n.slice)
        for n in ast.walk(fn)
        if isinstance(n, ast.Subscript) and ast.unparse(n.value) in {"e_v", "e_mu", "e_rho"}
    }
    assert index == {"years"}
    (years,) = [
        n
        for n in ast.walk(fn)
        if isinstance(n, ast.Assign) and [ast.unparse(t) for t in n.targets] == ["years"]
    ]
    assert ast.unparse(years.value).startswith("info['year']")
