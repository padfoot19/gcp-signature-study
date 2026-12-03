"""Every module that calls ``permutation_test`` is either behind the B floor or listed here.

The defect this gate exists for has now happened **three times**, and each time the fix was
an enumeration typed from memory rather than a query:

* **2026-07-29** — ``require_prereg_permutations`` written; wired into Study 2 only.
* **2026-08-05** — external review found Study 1 unguarded; wired into ``test_a``, ``test_b``,
  ``test_d``. That enumeration missed §6.7.
* **2026-08-27** — the ``mmd/`` review found ``network.phase5`` (§6.7) and
  ``alternatives.timing_archive`` (§6.9.4) still unguarded. The second was nearly recorded as
  "exploratory, correctly unguarded" **from its directory name**; §6.9 says the opposite —
  §6.9.1–§6.9.4 and §6.9.9 are the five *primary* battery tests, "reported with equal
  prominence to the §6.1–§6.7 headline tests".

An API change was considered instead — enforcing inside ``permutation_test`` so a caller must
opt *out*. It was rejected: the honest default for a statistic-agnostic engine driven by every
calibration and unit test is *not* to enforce, and inverting it would force an
``exploratory_reason`` through hundreds of legitimate sub-floor call sites. The composition
question is better answered by a gate than by a parameter.

**What this gate can and cannot do.** It checks that every ``permutation_test`` caller in
``src/`` is accounted for — guarded, or exempt with a written reason. It cannot decide
*whether* a module produces a pre-registered verdict; that is a judgement about the protocol,
and it is why each exemption below cites the section that makes it one. A new caller fails
until someone writes that sentence down.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from typing import Final

import pytest

from gcpsig.mmd.permutation import B_PREREG

_SRC: Final = Path(__file__).resolve().parents[2] / "src" / "gcpsig"

#: Modules that call ``permutation_test`` without the floor guard, each with the reason it is
#: not a pre-registered verdict layer. Cite the protocol, never the directory name — that is
#: the mistake this gate was written after. The list only shrinks.
EXEMPT: Final[dict[str, str]] = {
    "controls/runners/event_set_calibration.py": (
        "§9 calibration, via its own `fast_*_permutation_test` loops. Sub-floor by design — "
        "it sweeps replicates to SET the thresholds a verdict is later read against, and is "
        "never itself reported as a verdict."
    ),
    "controls/runners/level_locus_verification.py": (
        "§7.6's verification, which checks the locus rule's cuts and is never reported as a "
        "verdict. Its shares read Test B at 100 permutations under a stated reason, and its "
        "directional cells record Test B's p-values for §10's fallback trigger from the fast "
        "level permutation at B_PREREG (amendment 2026-11-14, third entry)."
    ),
    "controls/runners/generator_routing.py": (
        "Lock-in reminder 17's report of the generators' routing at the zones, which gates "
        "nothing (§7.4 Outcome 8's note, amendment 2026-11-12, decision 4). Its tests run at its "
        "controls' B; its locus run reads Test B's shares only, at 100 permutations under a "
        "stated reason (amendment 2026-11-14, third entry)."
    ),
    "controls/runners/era_uniformity.py": (
        "§6.8 uniformity control, via `block_restricted_level_permutation_test`. Produces a "
        "p-value STREAM fed to a K-S test, not a reported per-window verdict."
    ),
    # ---- adjudicated 2026-09-08, moved here from `PENDING` ----
    # All three were exposed when the roster widened to follow the call graph, and all three
    # resolve under the two entries above rather than needing a new principle. The partition
    # the gate draws is: code that REPORTS a verdict is guarded; control and calibration
    # machinery that feeds an aggregate is exempt, with the protocol section that makes it so.
    "controls/genuineness_control.py": (
        "§6.8.6's own two-sided positive control. Runs at `CONTROL_PERMUTATIONS = 50` and the "
        "floor cannot bind: §6.8.6's decision rule is `ES_without_s < the §9.2 floor`, so the "
        "gate reads an EFFECT SIZE and never a permutation p-value — verified in "
        "`controls/genuineness.py`, whose `_verdict_at` compares `es_without` against "
        "`es_floor`. The module states this at its own constant."
    ),
    "controls/runners/uniformity.py": (
        "§6.8.1 / §6.8.2 uniformity controls. Draws `n_simulations` samples from the null "
        "substrate and tests the resulting p-value STREAM against Uniform(0,1) with a "
        "one-sample K-S test — the `era_uniformity` case verbatim, one section over."
    ),
    "controls/runners/power_sweep.py": (
        "The legacy per-small-set forms of §9.1 φ-scaling selection, §9.2 effect-size threshold "
        "and §6.8.3 synthetic-injection control (as amended they live in event_set_calibration), "
        "plus the per-window §6.8(v) Outcome-8 control. It SETS the thresholds a verdict is "
        "later read against — the "
        "`event_set_calibration` case — and §6.8.3's own pass/fail is a power CURVE "
        "aggregated over `n_simulations_per_cell`, not a reported p-value. Its defaults are "
        "pinned by `test_exempt_calibration_runners_still_default_to_the_floor` so exemption "
        "from the guard is not licence to lower B."
    ),
}

#: Modules the widened roster exposed on 2026-09-08, whose status is a protocol judgement.
#:
#: The roster followed *direct* calls until then, so these three were never visible. Each
#: reaches the permutation engine transitively and carries no B-floor guard. Two of them
#: (`power_sweep`, `uniformity`) carry verdict-writer markers, which is precisely why this is
#: not a test-authoring decision: EXEMPT's own rule is to cite the protocol section that makes
#: a module not a verdict, and nobody has done that reading yet.
#:
#: This is a backlog, not an exemption list — :data:`PENDING_CEILING` makes it shrink only.
PENDING: Final[dict[str, str]] = {}


#: Ratchet on :data:`PENDING`. Down only.
PENDING_CEILING: Final[int] = 0

#: Modules that run a pre-registered permutation null **without calling** anything whose name
#: ends in ``permutation_test``, so no AST walk over call names can find them. Each must still
#: guard; that is what this list buys, and it is checked below.
#:
#: The transitive walk added on 2026-09-08 closed §6.4 Test D, which reaches the engine through
#: ``_run_test_a_unchecked_window_size``. It did **not** close §6.2 Test B, and could not:
#: `supervised/test_b.py:174` says outright that it "does not call ``permutation_test``" — it
#: runs its own inline shared-index loop, because the max-statistic FWER null requires the same
#: index split at every level. There is no call name to match, so the module is named here.
#:
#: **The honest residual hole:** a *new* module with an inline loop, no guard and no import of
#: the guard is invisible to every mechanism in this file.
#: ``test_the_inline_loop_list_is_complete`` narrows that to modules that never import
#: ``require_prereg_permutations`` at all — anything that imports it must be in the roster or
#: in this list — but it does not close it. Closing it would need a declared marker on the
#: module, and that is a protocol decision, not a test-authoring one.
INLINE_PERMUTATION_MODULES: Final[dict[str, str]] = {
    "alternatives/mask_family.py": (
        "§6.9.9's magnitude tier (amendment 2026-12-03): each event's family labels permuted "
        "among its own eggs, the same relabelling for its windows and its baselines, every event "
        "at once — a stratified label permutation of pairs the engine's pooled relabelling of "
        "windows cannot express."
    ),
    "supervised/phase3/record.py": (
        "Test C's label-permutation blocks (§6.3): the permutations run in "
        "`test_c.label_permutation_aucs`, a block per cluster task, and the floor is asserted "
        "where the blocks are composed into the p."
    ),
    "supervised/test_b.py": (
        "§6.2 level-by-level decomposition. Its own shared-index loop: the max-statistic FWER "
        "null is joint across levels, so the same permutation must be applied at every level "
        "and the engine's per-call RNG cannot express that."
    ),
    "alternatives/period_battery.py": (
        "§6.9.4 on the period rule's windows (amendment 2026-11-26, second entry): the tiles' "
        "data-handling 3-vectors under §5.3's block permutation, the joint statistic and one a "
        "metric on the same draws, which the engine's pooled relabelling cannot express."
    ),
    "network/period.py": (
        "§6.7's reading of the second window rule (amendment 2026-11-25): Phase 5's joint test on "
        "every tile against its shadows, under the period rule's block permutation, which the "
        "engine's pooled relabelling cannot express."
    ),
    "supervised/period_rule.py": (
        "§5.3's second window rule (amendment 2026-11-25). Its own block permutation: each draw "
        "picks which of a block's six schedules is the event, in every block at once, and the "
        "two sign halves, the whole and Test B's levels are read off the same draws, which the "
        "engine's pooled relabelling cannot express."
    ),
    "study2/gdelt/sweep/phi.py": (
        "The φ-axis readout calls `run_sweep`, whose permutations happen inside the sweep "
        "engine; the B-floor is asserted at the readout, which is where the verdict is formed."
    ),
    "study2/gdelt/sweep/split.py": (
        "The time-split replication verdict, same shape as `phi.py` — permutations inside "
        "`run_sweep`, floor asserted where the verdict is formed."
    ),
    "study2/gdelt/sweep/quality_runs.py": (
        "The data-quality rule's two readings (`sec:data-gcp`, amendment 2026-11-11), same shape "
        "as `split.py` — `run_sweep_under_both_rules` calls `run_sweep` for the headline and the "
        "sensitivity curve and asserts the floor before either; its time-split twin reaches the "
        "floor through `run_time_split`."
    ),
    "study2/gdelt/sweep/contrasts.py": (
        "The contrasts' shared-draw joint null (`sec:families-contrasts`, added 2026-09-16), same "
        "shape again — `contrast_null` draws through the engine's `run_joint_sweep_draws`, whose "
        "one relabelling per draw serves every ordering, and asserts the floor where the "
        "contrast's p-values are formed."
    ),
    "study2/gdelt/sweep/stream_check.py": (
        "The native-versus-translated check (`sec:boundary-translation`, ledger item added "
        "2026-10-11), same shape as `split.py` — `run_feed_sweep` calls `run_sweep` for each "
        "feed's matched and block-crossed readings and asserts the floor before either, and "
        "`run_stream_check` asserts it before any feed is swept."
    ),
    "study2/gdelt/anomaly/enrichment.py": (
        "The unsupervised complement's whole-week shifts of salience within each roster epoch "
        "(`sec:pipeline-unsupervised`, ledger item 8; floor enforced 2026-10-08, amendment tenth "
        "entry; null and statistic amended 2026-10-09). `compute_enrichment_verdict` runs its own "
        "loop for the event-scale primary and the distance-correlation sibling on the same draws, "
        "and asserts the floor before either."
    ),
}

#: The engine's own module — it defines the function rather than calling it as a verdict.
_ENGINE: Final = "mmd/permutation.py"


def _calls_permutation_test(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            # Any *_permutation_test, not just the shared engine. The project implements
            # its own permutation loops (`fast_linear_level_permutation_test`,
            # `block_restricted_level_permutation_test`), which draw permutations and
            # produce p-values exactly as the engine does. A walk matching only the engine's
            # name would have reported a clean roster while three such loops ran outside it.
            if name is not None and name.endswith("permutation_test"):
                return True
    return False


def _guards(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            if name == "require_prereg_permutations":
                return True
    return False


def _engine_reaching_functions() -> dict[str, set[str]]:
    """Map each src module to the top-level function names in it that reach the engine.

    Reaching means *transitively*: a function that calls ``*permutation_test`` directly, or
    that calls a name imported from another module's engine-reaching set. Iterated to a fixed
    point, so a chain of any length is followed.

    Direct calls alone were the roster until 2026-09-08, and two of the five pre-registered
    tests were invisible to it. §6.4 Test D reaches the engine through
    ``_run_test_a_unchecked_window_size``, imported from ``test_a``; §6.2 Test B says outright
    that it "does not call `permutation_test`" and runs its own inline shared-index loop.
    **Deleting Test D's `require_prereg_permutations` call left this gate green** — measured —
    on a CLAUDE.md do-not-list item (`B >= 10,000`) guarding a pre-registered verdict layer.
    """
    reaching: dict[str, set[str]] = {}
    trees: dict[str, ast.AST] = {}
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == _ENGINE:
            continue
        trees[rel] = ast.parse(path.read_text(encoding="utf-8"))

    def called_names(node: ast.AST) -> set[str]:
        out: set[str] = set()
        for sub_node in ast.walk(node):
            if isinstance(sub_node, ast.Call):
                fn = sub_node.func
                name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
                if name:
                    out.add(name)
        return out

    #: For each module, the names it imports and the src-relative module they come from.
    imported_from: dict[str, dict[str, str]] = {}
    for rel, tree in trees.items():
        names: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                source = node.module.removeprefix("gcpsig.").replace(".", "/") + ".py"
                for alias in node.names:
                    names[alias.asname or alias.name] = source
        imported_from[rel] = names

    for rel, tree in trees.items():
        seed = {
            fn.name
            for fn in ast.walk(tree)
            if isinstance(fn, ast.FunctionDef)
            and any(n.endswith("permutation_test") for n in called_names(fn))
        }
        if seed or _calls_permutation_test(tree):
            reaching[rel] = seed
    for _ in range(8):  # fixed point; depth here is 2, the bound is a runaway guard
        grew = False
        for rel, tree in trees.items():
            # Names this module can actually reach: its own engine-reaching functions, plus the
            # ones it IMPORTS from a module that has them. Pooling every name globally — which
            # this did until 2026-09-08, while the docstring above described the import
            # relation — put any function sharing a name with a pooled one into the roster, and
            # the gate then demands it be guarded or given an EXEMPT entry citing "the protocol
            # section that makes it not a verdict", which is unanswerable for a module that runs
            # no permutation. Both lists only shrink, so the noise would be permanent.
            # Demonstrated with a module that merely defines its own `_core`.
            visible = set(reaching.get(rel, set()))
            for name, source in imported_from[rel].items():
                if name in reaching.get(source, set()):
                    visible.add(name)
            hit = {
                fn.name
                for fn in ast.walk(tree)
                if isinstance(fn, ast.FunctionDef) and (called_names(fn) & visible)
            }
            if hit - reaching.get(rel, set()):
                reaching.setdefault(rel, set()).update(hit)
                grew = True
        if not grew:
            break
    return reaching


def _callers() -> dict[str, bool]:
    """Map each src module *reaching* ``permutation_test`` to whether it also guards."""
    reaching = _engine_reaching_functions()
    found: dict[str, bool] = {}
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel == _ENGINE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if rel in reaching or _calls_permutation_test(tree):
            found[rel] = _guards(tree)
    return found


def test_no_module_is_pending_adjudication_without_being_recorded() -> None:
    """`PENDING` is a backlog with a ratchet, in the idiom of `PINNED`/`E1_SURFACE_CEILING`.

    Widening the roster to follow the call graph on 2026-09-08 made three modules visible that
    the direct-call walk had never seen. Two of them carry verdict-writer markers, so whether
    they are EXEMPT is a protocol judgement, not a test-authoring one — and answering it by
    quietly adding EXEMPT entries would be the "exemption list rather than a backlog" failure
    this repository has already had once, in the measurement-cascade pin list.

    So they are recorded, dated, and counted. The ceiling only ever goes down.
    """
    assert len(PENDING) <= PENDING_CEILING, (
        f"{len(PENDING)} modules pending adjudication against a ceiling of {PENDING_CEILING}. "
        "Resolve one — guard it, or EXEMPT it citing the protocol section that makes it not a "
        "verdict — and lower the ceiling. Raising it needs a reason in the diff."
    )
    assert set(PENDING) <= set(_callers()), (
        "a PENDING module is no longer in the roster; drop it from the list"
    )


def test_every_permutation_test_caller_is_guarded_or_exempt() -> None:
    """THE GATE. A new unguarded caller fails until it is guarded, exempt, or recorded."""
    accounted = set(EXEMPT) | set(PENDING)
    unaccounted = [
        rel for rel, guarded in _callers().items() if not guarded and rel not in accounted
    ]
    assert not unaccounted, (
        "these modules call permutation_test with no B-floor guard and no exemption:\n  "
        + "\n  ".join(unaccounted)
        + "\n\nEither call require_prereg_permutations at the verdict entry point, or add an "
        "EXEMPT entry citing the protocol section that makes it not a verdict."
    )


def test_the_walk_finds_the_known_callers() -> None:
    """Power: a walk that silently matched nothing would make the gate vacuous.

    Names the two modules the 2026-08-27 round actually wired, so a refactor that moves or
    renames the call cannot quietly empty the roster — the failure mode this project has
    rediscovered more than any other.
    """
    callers = _callers()
    assert len(callers) >= 5, f"walk found only {len(callers)} callers — is it matching?"
    # The engine's three verdict callers, plus the two modules running their own loops. The
    # first roster of this gate matched only the engine's exact name and found 3, while
    # listing two exemptions for modules it could not see — a roster and an exemption list
    # that disagreed, which is the vacuity this assertion exists to catch.
    for expected in (
        "network/phase5.py",
        "alternatives/timing_archive.py",
        "supervised/test_a.py",
        "controls/runners/event_set_calibration.py",
        "controls/runners/era_uniformity.py",
        # Added 2026-09-08. Every name above is a DIRECT caller, so the whole list survived
        # reverting `_engine_reaching_functions` to direct calls only — losing precisely the
        # module whose loss was the measured defect this file's fixed point was written for.
        # §6.4 Test D reaches the engine through `_run_test_a_unchecked_window_size`.
        "supervised/test_d.py",
    ):
        assert expected in callers, f"{expected} runs permutations and was not found"
    for guarded_module in (
        "network/phase5.py",
        "alternatives/timing_archive.py",
        "supervised/test_d.py",
    ):
        assert callers[guarded_module], f"{guarded_module} lost its B-floor guard"


def test_the_gate_catches_a_constructed_unguarded_caller(tmp_path: Path) -> None:
    """It must kill an instance of the defect it targets, not merely pass today."""
    module = ast.parse("def run():\n    return permutation_test(x, y, f, B=200)\n")
    assert _calls_permutation_test(module)
    assert not _guards(module)


def test_the_gate_accepts_a_constructed_guarded_caller() -> None:
    """The near-miss: guarded code must not trip it."""
    module = ast.parse(
        "def run(B):\n"
        "    require_prereg_permutations(B, context='x')\n"
        "    return permutation_test(x, y, f, B=B)\n"
    )
    assert _calls_permutation_test(module)
    assert _guards(module)


def test_every_exemption_cites_a_protocol_section() -> None:
    """An exemption reasoning from a directory name is the mistake that produced this gate."""
    for rel, reason in EXEMPT.items():
        assert "§" in reason, f"{rel}: exemption cites no protocol section"


def test_exempt_modules_all_still_exist() -> None:
    """A stale exemption is an exemption for nothing. The list only shrinks."""
    stale = [rel for rel in EXEMPT if not (_SRC / rel).is_file()]
    assert not stale, f"exempt modules no longer present: {stale}"
    unseen = [rel for rel in EXEMPT if rel not in _callers()]
    assert not unseen, (
        "these modules are exempted but the walk does not see them running permutations, so "
        f"the exemption protects nothing: {unseen}"
    )


def test_modules_with_their_own_permutation_loop_are_still_guarded() -> None:
    """The half of I1 the transitive walk could not reach.

    §6.2 Test B carries two `require_prereg_permutations` calls today, and deleting both left
    every assertion in this file green — measured 2026-09-08 — because the roster is built from
    call names and Test B calls nothing matching. `B >= 10,000` is a CLAUDE.md do-not-list item
    and Appendix A's locked value; §6.2 is a pre-registered verdict layer.
    """
    for rel, why in INLINE_PERMUTATION_MODULES.items():
        path = _SRC / rel
        assert path.is_file(), f"{rel} is listed here and does not exist: {why}"
        assert _guards(ast.parse(path.read_text(encoding="utf-8"))), (
            f"{rel} lost its B-floor guard. It runs its own permutation loop ({why}), so no "
            "call-name walk in this file can see it — this assertion is the only thing "
            "holding it."
        )


def test_the_inline_loop_list_is_complete() -> None:
    """Every module importing the guard is in the roster or named above.

    Not a proof of completeness — an inline loop that never imports the guard is invisible to
    both, and `INLINE_PERMUTATION_MODULES` says so. What this does close is the silent-drift
    case: a module that reaches for the B-floor and is tracked by neither mechanism.
    """
    roster = set(_callers())
    unaccounted = []
    for path in sorted(_SRC.rglob("*.py")):
        rel = path.relative_to(_SRC).as_posix()
        if rel in (_ENGINE, "mmd/__init__.py"):  # the engine, and its re-export
            continue
        if "require_prereg_permutations" not in path.read_text(encoding="utf-8"):
            continue
        if rel not in roster and rel not in INLINE_PERMUTATION_MODULES:
            unaccounted.append(rel)
    assert not unaccounted, (
        f"{unaccounted} assert the B-floor but are in neither the call-graph roster nor "
        "INLINE_PERMUTATION_MODULES; add them to the latter with what they run"
    )


def test_the_inline_guard_check_catches_a_stripped_guard() -> None:
    """Power: strip Test B's guard calls from its source and the check must fail.

    It must kill an instance of the defect it targets. This mutates a parsed copy, never the
    tree — the source is read, the guard calls removed textually, and the result re-parsed.
    """
    source = (_SRC / "supervised" / "test_b.py").read_text(encoding="utf-8")
    assert _guards(ast.parse(source))  # the premise: it guards today
    stripped = re.sub(r"require_prereg_permutations\(", "_noop_(", source)
    assert not _guards(ast.parse(stripped)), "the check cannot see its own defect"


def test_the_roster_follows_a_transitive_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Power: an unguarded module two hops from the engine must be caught.

    This is the measured I1 defect in miniature. Deleting §6.4 Test D's
    `require_prereg_permutations` call left every assertion in this file green, because
    `test_d` reaches the engine through `_run_test_a_unchecked_window_size` — a name the
    direct-call walk did not match. Re-run against the live tree after the fix, the gate
    reports `unaccounted == ['supervised/test_d.py']`.

    The near-miss is in the same fixture: `guarded.py` sits at the same depth and must pass.
    """
    (tmp_path / "mmd").mkdir()
    (tmp_path / "mmd" / "permutation.py").write_text("def permutation_test(*a, **k): ...\n")
    (tmp_path / "inner.py").write_text(
        "from gcpsig.mmd.permutation import permutation_test\n\n"
        "def _core(x, y, B):\n    return permutation_test(x, y, len, B=B)\n"
    )
    (tmp_path / "outer.py").write_text(
        "from inner import _core\n\ndef run(B):\n    return _core(1, 2, B)\n"
    )
    (tmp_path / "guarded.py").write_text(
        "from inner import _core\n\ndef run(B):\n"
        "    require_prereg_permutations(B, context='x')\n    return _core(1, 2, B)\n"
    )
    monkeypatch.setattr(sys.modules[__name__], "_SRC", tmp_path)
    callers = _callers()
    assert "outer.py" in callers, f"the transitive hop was not followed: {sorted(callers)}"
    assert callers["outer.py"] is False, "an unguarded transitive caller must read as unguarded"
    assert callers.get("guarded.py") is True, "the near-miss must still pass"


def test_the_roster_resolves_reaching_names_through_imports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A module that merely shares a function NAME must not join the roster.

    `_engine_reaching_functions` pooled every engine-reaching name globally and matched on the
    bare name, while its docstring described an import relation. Any function anywhere in `src/`
    calling a name that collides with a pooled one joined the roster — and the gate then demands
    it be guarded or given an `EXEMPT` entry citing "the protocol section that makes it not a
    verdict", which is unanswerable for a module that runs no permutation. Both lists only
    shrink, so the noise would be permanent. Found by the line-by-line lens, 2026-09-08.
    """
    (tmp_path / "mmd").mkdir()
    (tmp_path / "mmd" / "permutation.py").write_text("def permutation_test(*a, **k): ...\n")
    (tmp_path / "inner.py").write_text(
        "from gcpsig.mmd.permutation import permutation_test\n\n"
        "def _core(x, y, B):\n    return permutation_test(x, y, len, B=B)\n"
    )
    (tmp_path / "importer.py").write_text(
        "from inner import _core\n\ndef run(B):\n    return _core(1, 2, B)\n"
    )
    (tmp_path / "namesake.py").write_text(
        "def _core(a, b):\n"
        '    """Nothing to do with permutations; it just shares a name."""\n'
        "    return a + b\n\n\ndef run():\n    return _core(1, 2)\n"
    )
    monkeypatch.setattr(sys.modules[__name__], "_SRC", tmp_path)
    callers = _callers()
    assert "importer.py" in callers, f"the imported hop was lost: {sorted(callers)}"
    assert "namesake.py" not in callers, (
        f"a module that only shares a name joined the roster: {sorted(callers)}"
    )


def test_every_pending_entry_names_a_symbol_its_module_actually_uses() -> None:
    """`PENDING` states what is owed; an adjudicator greps for the name the note gives.

    The `genuineness_control.py` note named `_run_test_a_unchecked_window_size`, copy-pasted
    from the two entries where it is true. That module reaches the engine through
    `run_test_a_on_features`, so the reachability claim the adjudicator is asked to verify was
    unverifiable as written — work booked against a real place that does not hold the thing.
    """
    for rel, note in PENDING.items():
        source = (_SRC / rel).read_text(encoding="utf-8")
        named = re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", note)
        reaching = [n for n in named if n in source]
        assert reaching, (
            f"{rel}: the note names {named} and none appears in the file; an adjudicator "
            "cannot verify the reachability claim"
        )


#: Exempt modules that nonetheless run AT the floor, and the default they must keep.
#:
#: Exemption says the B-floor *guard* does not belong on the module — not that B may drift.
#: Three of the five exemptions default to `B = 10_000` today and their recorded runs used it
#: (§9.1's calibration is logged at B = 10,000 in `docs/phase6_diagnostics.md`), so nothing but
#: this assertion stops a silent reduction once the guard is declared not to apply.
#:
#: The other two are deliberately sub-floor and are absent here: `era_uniformity` at B = 2,000,
#: and `genuineness_control` at 50, whose gate reads an effect size rather than a p-value.
_EXEMPT_FLOOR_DEFAULTS: Final[dict[str, int]] = {
    "controls/runners/event_set_calibration.py": 10_000,
    "controls/runners/uniformity.py": 10_000,
    "controls/runners/power_sweep.py": 10_000,
}


@pytest.mark.parametrize("rel", sorted(_EXEMPT_FLOOR_DEFAULTS))
def test_exempt_calibration_runners_still_default_to_the_floor(rel: str) -> None:
    """Adjudicated 2026-09-08, when three modules moved from `PENDING` into `EXEMPT`.

    Widening the roster to follow the call graph exposed them; all three resolved under the
    two existing exemptions rather than a new principle. But two of them had been running at
    `B = 10_000` with nothing enforcing it, and declaring the guard inapplicable would have
    left the default free to fall. This is the instrument that fits: not a guard on a verdict,
    a ratchet on a constant.
    """
    expected = _EXEMPT_FLOOR_DEFAULTS[rel]
    assert rel in EXEMPT, f"{rel} is not exempt; this pin belongs with the exemption"
    tree = ast.parse((_SRC / rel).read_text(encoding="utf-8"))
    defaults: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        args = node.args
        positional = zip(
            args.args[len(args.args) - len(args.defaults) :], args.defaults, strict=True
        )
        keyword = zip(args.kwonlyargs, args.kw_defaults, strict=True)
        for arg, default in [*positional, *keyword]:
            if arg.arg != "B":
                continue
            # The registered constant by name (controls/runners chunk 3, reuse R2: the defaults
            # were re-typed literals the gate's B audit read from `B_PREREG`); its value is what
            # the ratchet below checks.
            if isinstance(default, ast.Name) and default.id == "B_PREREG":
                defaults.append(B_PREREG)
            elif (
                isinstance(default, ast.Constant)
                and isinstance(default.value, int)
                and not isinstance(default.value, bool)
            ):
                defaults.append(default.value)
    assert defaults, f"{rel}: no `B` parameter with a literal or B_PREREG default — has it moved?"
    assert set(defaults) == {expected}, (
        f"{rel} defaults B to {sorted(set(defaults))}, not {expected}. Exemption from the "
        "B-floor guard is not licence to lower B; if the change is deliberate, argue it here."
    )
