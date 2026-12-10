"""Staged driver for the §6.8.7/§9.1/§9.2 event-set calibration run.

Runs the amendment-2026-07-10 calibration in resumable stages, writing
one JSON checkpoint per stage under ``--out-dir`` (default
``results/event_set_calibration/`` — gitignored; the confirmatory
values are transcribed into the docs/S1/S2 fill after review):

1. ``curve``       — pass-1 bracket power curve at c = 1 (Test A +
                     Phase-5 arm → the O1/O8 routing table); ρ*₍c₌₁₎.
2. ``selection``   — §9.1 pass-2 c-selection at ρ*₍c₌₁₎ (+ Type-I at
                     ρ = 0 on the same geometry).
3. ``final-curve`` — the curve at the selected c (skipped by reusing
                     the pass-1 file when the selected c is 1.0).
4. ``threshold``   — §9.2 threshold batch at (final ρ*, selected c)
                     + the §7.6 level-share distributions.
5. ``phase5-floor``— batch at the Phase-5 80%-power crossing ρ*_P5 →
                     the §6.7 joint-RBF floor (median joint MMD²). ρ*_P5 is
                     the final curve's, whether run alone or under ``all``;
                     the pass-1 curve's when the selected c is 1.0, the
                     selection failed, or pass 1 has no ρ*. With a ρ* and no
                     selection yet, the stage refuses. The source curve is
                     recorded in the file, and a floor off another curve is
                     refused on resume and by the writer.
6. ``testc-floor`` — §7.2 Test-C AUC floor at (final ρ*, selected c).
7. ``o8-verdict``  — §6.8(v) Outcome-8 control at set scale on the
                     live verdicts at the selected c (generator (v);
                     Pass-3 finding 9 / review owed item 5).
8. ``write-verdicts`` — assemble the event-set verdict from stages 1–6 and
                     the set-level §6.8(v) verdict from stage 7, and write
                     both envelopes under ``--out-dir/verdicts/`` for the
                     lock-in gate. Every stage records the commit and ``src/``
                     state the process started at, the code it imported, and
                     refuses to write if either changed while it ran; the writer
                     refuses stages from different or dirty commits and stamps
                     the verdict with the stages' commit, not its own (review,
                     chunk 4, K2 and C5: the commit was read at write time, so a
                     commit landing mid-stage stamped code the stage never ran).

``--stage all`` runs 1→5 in order, resuming past any stage whose
checkpoint file already exists (delete a file to recompute it).
Stages 6–8 are always explicit.

Usage (production, backgrounded), four commands in this order::

    uv run python scripts/study1_event_set_calibration.py \
        --stage all --workers 5 --out-dir results/event_set_calibration
    uv run python scripts/study1_event_set_calibration.py \
        --stage testc-floor --out-dir results/event_set_calibration
    uv run python scripts/study1_event_set_calibration.py \
        --stage o8-verdict --workers 5 --out-dir results/event_set_calibration
    uv run python scripts/study1_event_set_calibration.py \
        --stage write-verdicts --out-dir results/event_set_calibration

``write-verdicts`` can be re-run: a verdict already written from the same stages is kept, and one
that differs is refused, so running ``o8-verdict`` after it and writing again adds the §6.8(v)
verdict (review, chunk 4, linear LB3). The Usage block showed ``all`` alone.

Every stage is deterministic given ``--seed`` (default
``gcpsig.config.RNG_SEED``), independent of ``--workers``.
"""

from __future__ import annotations

import os

# Cap BLAS threads before numpy import: the engine parallelises over
# replicates (processes); nested BLAS threading oversubscribes the CPU.
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path
from typing import Any

from gcpsig.atomicio import write_bytes_atomic
from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import (
    GCP_ANCHOR_XI0,
    bracket_grid,
    rho_window_equivalent,
)
from gcpsig.controls.runners._verdict import (
    _json_sanitise,
    driver_repository_mismatch,
    source_state,
)
from gcpsig.controls.runners.event_set_calibration import (
    _ARM_PHASE5_FLOOR,
    CURVE_REPLICATE_FLOOR,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_N_CAL,
    DEFAULT_T_SECONDS,
    OUTCOME8_REPLICATE_FLOOR,
    PHASE5_FLOOR_C_PHI,
    PHASE5_FLOOR_REPLICATE_FLOOR,
    SELECTION_REPLICATE_FLOOR,
    TESTC_FLOOR_REPLICATE_FLOOR,
    THRESHOLD_REPLICATE_FLOOR,
    BracketCurveResult,
    Outcome8VerdictResult,
    SelectionResult,
    TestCFloorResult,
    ThresholdBatchResult,
    assemble_event_set_result,
    rebuild_result,
    run_bracket_curve,
    run_c_selection,
    run_outcome8_verdict_discrimination,
    run_test_c_auc_floor,
    run_threshold_batch,
    stages_commit,
    validate_c_grid,
    write_event_set_verdict,
    write_outcome8_verdict,
)
from gcpsig.controls.runners.power_sweep import DEFAULT_C_GRID
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import FEATURE_FORM_FIELDS


def _jsonable(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return obj


_REPO = Path(__file__).resolve().parents[1]


def _source_state() -> tuple[str, bool | None]:
    """Return the commit the imported code runs at and whether its ``src/`` differs (None if unknown).

    Resolved where ``gcpsig`` was imported from, untracked files counted
    (:func:`gcpsig.controls.runners._verdict.source_state`). It read this script's own repository
    with ``git diff``: with ``gcpsig`` imported from another checkout, a checkpoint named a commit
    and a clean tree while the other checkout's dirty ``src/`` ran, and an untracked module that
    shadowed a tracked one read as clean (review, chunk 4, I6). A driver whose repository is not
    the imported code's is refused outright.
    """
    mismatch = driver_repository_mismatch(_REPO)
    if mismatch is not None:
        sys.exit(f"refused: {mismatch}")
    # This driver assembles and stamps what it records, so an edit to it is dirt too (S6).
    return source_state(also=(Path(__file__),))


def _write(
    path: Path,
    payload: Any,
    *,
    stage: str,
    t0: float,
    args: argparse.Namespace,
    extra: dict[str, Any] | None = None,
) -> None:
    commit, dirty = args.source_state
    now = _source_state()
    if now != args.source_state:
        sys.exit(
            f"[{stage}] refused: HEAD or src/ changed while the stage ran "
            f"({args.source_state} -> {now}); the checkpoint would not name the code that ran"
        )
    doc = {
        "stage": stage,
        "wall_seconds": round(time.time() - t0, 1),
        # The code this stage ran: the verdict writer stamps it on the assembled verdict and
        # refuses stages from different or dirty commits (review, chunk 4, K2).
        "git_commit": commit,
        "git_dirty": dirty,
        "config": {
            "seed": args.seed,
            "workers": args.workers,
            "B": args.b,
            "m_events": args.m_events,
            "n_baseline_per_event": args.n_baseline,
            "n_eggs": args.n_eggs,
            "T_seconds": args.t_seconds,
            "sub_window_tau": args.sub_window_tau,
            "c_grid": list(args.c_grid_values),
            **(extra or {}),
        },
        "result": _jsonable(payload),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic: the resume guards below trust file EXISTENCE (the Phase-5 floor's re-checks its skip
    # and its source curve; review, chunk 4, linear LB4), and the documented
    # production usage is `--stage all` backgrounded with multi-hour stages. A SIGKILL, OOM
    # or walltime kill during a plain `write_text` leaves a truncated JSON that the next run
    # skips as complete, and `_read(...)["result"][...]` then raises JSONDecodeError — losing
    # the resume rather than repairing it (`/code-review max` 2026-08-25).
    write_bytes_atomic(json.dumps(doc, indent=2).encode("utf-8"), path)
    print(f"[{stage}] wrote {path} ({doc['wall_seconds']} s)")


def _read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text()))


def _common(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "m_events": args.m_events,
        "n_baseline_per_event": args.n_baseline,
        "T_seconds": args.t_seconds,
        "n_eggs": args.n_eggs,
        "B": args.b,
        "seed": args.seed,
        "n_workers": args.workers,
        "sub_window_tau": args.sub_window_tau,
    }


def _stage_curve(args: argparse.Namespace, out: Path, *, c_phi: float, name: str) -> Path:
    path = out / f"{name}.json"
    if path.exists():
        print(f"[{name}] checkpoint exists, skipping")
        return path
    t0 = time.time()
    grid = bracket_grid(n_eggs=args.n_eggs, T_w_seconds=float(args.t_seconds))
    result = run_bracket_curve(
        c_phi=c_phi,
        grid=grid,
        n_replicates=args.n_replicates_curve,
        with_phase5=True,
        **_common(args),
    )
    for pt in result.points:
        print(
            f"  rho={pt.rho:.3e}  A-power={pt.test_a_power:.3f} "
            f"CI=({pt.test_a_power_ci[0]:.3f},{pt.test_a_power_ci[1]:.3f})  "
            f"P5-power={pt.phase5_joint_power}  "
            f"routing both/Aonly/P5only/neither="
            f"{pt.n_both_reject}/{pt.n_test_a_only}/{pt.n_phase5_only}/{pt.n_neither}"
        )
    print(f"  rho*={result.rho_star}  (at_floor={result.rho_star_at_grid_floor})")
    print(f"  phase5 rho*={result.phase5_rho_star}  monotonic={result.monotonic}")
    _write(path, result, stage=name, t0=t0, args=args)
    return path


def _selection_failure(sel: Path) -> str | None:
    """Return the recorded §9.1 selection's failure reason, or ``None`` if it selected a c.

    A failed selection is a calibration finding, not a missing stage. Until 2026-09-24 the stages
    after it said "run the selection stage first" for both (seams lens S4). The failure paths
    include the uninformative selection added by the 2026-09-24 amendment.
    """
    result = _read(sel)["result"]
    if result.get("selection_failed") or result.get("selected_c") is None:
        return str(result.get("selection_failure_reason") or "no c was selected")
    return None


def _selected_c(sel: Path, *, stage: str) -> float:
    """Return the recorded selected c, or exit naming why there is none (no checkpoint, or a failure)."""
    if not sel.exists():
        sys.exit(f"{stage} stage needs the §9.1 selection; run the selection stage first")
    reason = _selection_failure(sel)
    if reason is not None:
        sys.exit(f"{stage} stage is undefined: the §9.1 selection failed ({reason})")
    return float(_read(sel)["result"]["selected_c"])


def _stage_selection(args: argparse.Namespace, out: Path, curve_path: Path) -> Path:
    path = out / "selection.json"
    if path.exists():
        print("[selection] checkpoint exists, skipping")
        return path
    rho_sel = _read(curve_path)["result"]["rho_star"]
    if rho_sel is None:
        sys.exit("pass-1 curve has no rho*; selection undefined (report, do not extrapolate)")
    t0 = time.time()
    result = run_c_selection(
        rho_selection=float(rho_sel),
        c_grid=args.c_grid_values,
        n_replicates=args.n_replicates_selection,
        **_common(args),
    )
    print(f"  rho_selection={result.rho_selection:.3e}")
    print(f"  power_by_c={dict(result.power_by_c)}")
    print(f"  type_i_by_c={dict(result.type_i_by_c)}")
    print(f"  selected_c={result.selected_c}  tie_set={result.tie_set}")
    if result.selection_failed:
        print(f"[finding] §9.1 selection FAILED: {result.selection_failure_reason}")
    _write(path, result, stage="selection", t0=t0, args=args)
    return path


def _stage_threshold(args: argparse.Namespace, out: Path, final_curve: Path, sel: Path) -> Path:
    path = out / "threshold.json"
    if path.exists():
        print("[threshold] checkpoint exists, skipping")
        return path
    rho_star = _read(final_curve)["result"]["rho_star"]
    c_sel = _selected_c(sel, stage="threshold")
    if rho_star is None:
        sys.exit("threshold stage needs a final rho*")
    t0 = time.time()
    result = run_threshold_batch(
        rho=float(rho_star),
        c_phi=float(c_sel),
        n_replicates=args.n_replicates_threshold,
        **_common(args),
    )
    print(f"  rho*={result.rho:.3e}  c={result.c_phi}")
    print(f"  §9.2 threshold (median set-level MMD²) = {result.median_mmd:.6e}")
    print(f"  IQR = {result.mmd_iqr}  rejection rate = {result.rejection_rate:.3f}")
    print(f"  level shares (c-scaled)  = {result.median_level_shares_scaled}")
    print(f"  level shares (unscaled)  = {result.median_level_shares_unscaled}")
    _write(path, result, stage="threshold", t0=t0, args=args)
    return path


def _stage_phase5_floor(args: argparse.Namespace, out: Path, final_curve: Path) -> Path:
    path = out / "phase5_floor.json"
    p5_rho = _read(final_curve)["result"]["phase5_rho_star"]
    if path.exists():
        existing = _read(path)
        if existing.get("skipped_because") is None:
            # A floor measured off another curve is not this run's floor: run before the selection,
            # the stage read pass 1, and `all` then kept it once a c other than 1 was selected
            # (review, chunk 4, linear LB4). It recorded its source for exactly this check.
            source = existing.get("config", {}).get("source_curve")
            if source != final_curve.name:
                sys.exit(
                    f"[phase5-floor] the checkpoint was measured off {source!r}, not "
                    f"{final_curve.name!r}; delete it to recompute"
                )
            print("[phase5-floor] checkpoint exists, skipping")
            return path
        # A CONDITIONAL skip: re-evaluate the condition rather than trusting the file's
        # existence. The old sentinel made the skip permanent — an operator who deleted
        # `curve_pass1_c1.json`, re-ran with more replicates and now HAD a crossing would
        # silently never compute the §6.7 joint-RBF floor, and the run would report "done."
        # (`/code-review max` 2026-08-25).
        if p5_rho is None:
            print("[phase5-floor] still no Phase-5 crossing; the recorded skip stands")
            return path
        print("[phase5-floor] the curve now has a crossing; recomputing the skipped stage")
    if p5_rho is None:
        print("[phase5-floor] Phase-5 power never crosses target inside the bracket; skipping")
        # Carries `config` like every real checkpoint — the bare sentinel had none, so any
        # reader touching `["config"]` raised KeyError — and `skipped_because`, which is what
        # makes the skip re-checkable above rather than permanent.
        # Provenance like every real checkpoint, so the verdict writer assembles the skip as a
        # missing floor (which the gate refuses as such) instead of refusing it for "no commit"
        # (review, chunk 4, C8).
        write_bytes_atomic(
            json.dumps(
                {
                    "stage": "phase5-floor",
                    "git_commit": args.source_state[0],
                    "git_dirty": args.source_state[1],
                    "config": {"seed": args.seed, "curve": str(final_curve)},
                    "skipped_because": "phase5_rho_star is None in the final curve",
                    "result": None,
                },
                indent=2,
            ).encode("utf-8"),
            path,
        )
        return path
    t0 = time.time()
    result = run_bracket_curve(
        c_phi=PHASE5_FLOOR_C_PHI,
        grid=[float(p5_rho)],
        n_replicates=args.n_replicates_phase5_floor,
        with_phase5=True,
        arm=_ARM_PHASE5_FLOOR,
        **_common(args),
    )
    pt = result.points[0]
    print(f"  rho*_P5={pt.rho:.3e}  P5 joint power={pt.phase5_joint_power}")
    print(f"  §6.7 floor (median joint-RBF MMD²) = {pt.median_phase5_joint_mmd}")
    # Which curve's ρ*_P5 this is: the recorded floor could not be re-derived by this stage run
    # alone, which read the pass-1 curve (linear lens L1, 2026-09-25).
    _write(
        path,
        result,
        stage="phase5-floor",
        t0=t0,
        args=args,
        extra={"source_curve": final_curve.name, "source_phase5_rho_star": float(p5_rho)},
    )
    return path


def _stage_testc_floor(args: argparse.Namespace, out: Path, final_curve: Path, sel: Path) -> Path:
    path = out / "testc_floor.json"
    if path.exists():
        print("[testc-floor] checkpoint exists, skipping")
        return path
    rho_star = _read(final_curve)["result"]["rho_star"]
    c_sel = _selected_c(sel, stage="testc-floor")
    if rho_star is None:
        sys.exit("testc-floor stage needs a final rho*")
    t0 = time.time()
    result = run_test_c_auc_floor(
        rho=float(rho_star),
        c_phi=float(c_sel),
        n_replicates=args.n_replicates_testc,
        m_events=args.m_events,
        n_baseline_per_event=args.n_baseline,
        T_seconds=args.t_seconds,
        n_eggs=args.n_eggs,
        seed=args.seed,
        sub_window_tau=args.sub_window_tau,
    )
    print(f"  §7.2 Test-C AUC floor (median) = {result.median_auc:.4f}  aucs={result.aucs}")
    _write(path, result, stage="testc-floor", t0=t0, args=args)
    return path


def _stage_o8_verdict(args: argparse.Namespace, out: Path, sel: Path) -> Path:
    """§6.8(v) Outcome-8 control on the live set-level verdicts (owed item 5)."""
    path = out / "o8_verdict.json"
    if path.exists():
        print("[o8-verdict] checkpoint exists, skipping")
        return path
    c_sel = _selected_c(sel, stage="o8-verdict")
    t0 = time.time()
    result = run_outcome8_verdict_discrimination(
        c_phi=float(c_sel),
        n_replicates=args.n_replicates_o8,
        **_common(args),
    )
    for pt in result.curve.points:
        print(
            f"  rho={pt.rho:.3e}  A-power={pt.test_a_power:.3f}  "
            f"P5-power={pt.phase5_joint_power}  "
            f"P5 per-summary={pt.phase5_summary_powers}  "
            f"routing both/Aonly/P5only/neither="
            f"{pt.n_both_reject}/{pt.n_test_a_only}/{pt.n_phase5_only}/{pt.n_neither}"
        )
    print(f"  detection rho (P5 80% crossing) = {result.detection_rho}")
    print(
        f"  deflation rho (live Test-A {result.deflation_visibility} crossing) = {result.deflation_rho}"
    )
    print(f"  clean O8 window exists = {result.clean_window_exists}")
    # (ii)'s routing at rho_w is the §9 final curve's; this printed its 2026-07-13 value, 95/0/5/0,
    # superseded by the 2026-08-24 re-run (review, chunk 4, linear LA4).
    print(
        f"  routing at rho_w = {result.routing_at_rho_w}  (compare the §9 final curve's at rho_w)"
    )
    if result.dual_c1 is not None:
        for pt in result.dual_c1.points:
            print(
                f"  [c=1 dual] rho={pt.rho:.3e}  A-power={pt.test_a_power:.3f}  "
                f"P5-power={pt.phase5_joint_power}"
            )
    _write(path, result, stage="o8-verdict", t0=t0, args=args)
    return path


def _stage_write_verdicts(out: Path, args: argparse.Namespace) -> None:
    """Assemble the event-set and set-level §6.8(v) verdicts from the checkpoints and write them.

    The writer runs at the event-set stages' commit, clean: it assembles the verdict with its own
    code (:func:`assemble_event_set_result`) and stamps the stages' commit on the result, so any
    other code would be vouched for by a commit that did not compute it (review, chunk 4, I5). The
    §6.8(v) result is only rebuilt, key for key (:func:`rebuild_result`), and keeps its own stage's
    commit.

    A failed calibration is written too, as far as it ran: pass 1 alone when it has no ρ*, or pass
    1 and the failed selection, as the orchestrator records it. A failure wrote nothing, and the
    lock-in gate read "verdict missing" in place of the recorded reason (review, chunk 4, S5). A
    Phase-5 floor measured off pass 1 in that branch is not part of the record: the §6.7 floor is
    defined on the final curve.
    """
    sel = out / "selection.json"
    pass1_path = out / "curve_pass1_c1.json"
    if not pass1_path.exists():
        sys.exit("write-verdicts needs the pass-1 curve; run the curve stage first")
    failure: str | None = None
    if _read(pass1_path)["result"]["rho_star"] is None:
        failure = "pass 1 never reached the target, so rho* and the §9.1 selection are undefined"
        names = ["curve_pass1_c1"]
    elif sel.exists() and _selection_failure(sel) is not None:
        failure = f"the §9.1 selection failed ({_selection_failure(sel)})"
        names = ["curve_pass1_c1", "selection"]
    else:
        c_sel = _selected_c(sel, stage="write-verdicts")
        final_name = "curve_pass1_c1" if abs(c_sel - 1.0) <= 1e-12 else "curve_final"
        names = ["curve_pass1_c1", "selection", final_name, "threshold", "phase5_floor"]
        names.append("testc_floor")
    missing = [n for n in names if not (out / f"{n}.json").exists()]
    if missing:
        sys.exit(f"write-verdicts needs every event-set stage; missing: {missing}")
    docs = {n: _read(out / f"{n}.json") for n in dict.fromkeys(names)}
    try:
        commit = stages_commit(docs)
    except ValueError as exc:
        sys.exit(f"write-verdicts refused: {exc}")
    if args.source_state != (commit, False):
        sys.exit(
            f"write-verdicts refused: the stages ran at {commit}, clean, but this writer runs at "
            f"{args.source_state}; run it at the stages' commit"
        )
    floor_doc = docs.get("phase5_floor")
    if failure is None and floor_doc is not None and floor_doc.get("skipped_because") is None:
        # The floor records the curve it was measured off; one off another curve is refused here
        # rather than at the gate (review, chunk 4, linear LB4).
        source = floor_doc.get("config", {}).get("source_curve")
        if source != f"{names[2]}.json":
            sys.exit(
                f"write-verdicts refused: the Phase-5 floor was measured off {source!r}, not "
                f"{names[2]}.json; delete it and re-run the phase5-floor stage"
            )
    pass1_doc = docs["curve_pass1_c1"]
    config = pass1_doc["config"]
    echo = {
        "m_events": config["m_events"],
        "n_baseline_per_event": config["n_baseline_per_event"],
        "T_seconds": config["T_seconds"],
        "n_eggs": config["n_eggs"],
        "depth": pass1_doc["result"]["config_echo"]["depth"],
        "B": config["B"],
        "seed": config["seed"],
        "n_workers": config["workers"],
        "chunk_size": config.get("chunk_size", DEFAULT_CHUNK_SIZE),
        "sub_window_tau": config["sub_window_tau"],
        # The form pass 1's features were computed in and the map's digest, as the orchestrator
        # echoes them (amendment 2026-12-10, sixth entry). Every stage ran at one commit
        # (``stages_commit``) and the driver takes no form, so each computed in the engine's one
        # default, and each stage's own echo states it for the gate. A pass 1 from before the
        # amendment states none, and nor does the verdict, which the gate refuses.
        **{
            key: pass1_doc["result"]["config_echo"][key]
            for key in FEATURE_FORM_FIELDS
            if key in pass1_doc["result"]["config_echo"]
        },
        "grid": pass1_doc["result"]["config_echo"]["grid"],
        # The grid the selection ran on, where there is one: pass 1 never reads --c-grid, and its
        # process's flag was echoed, so a selection on the registered grid was refused for a flag
        # pass 1 ignored (review, chunk 4, linear LB7).
        "c_grid": (
            docs["selection"]["result"]["c_grid"] if "selection" in docs else config["c_grid"]
        ),
    }

    def stage(name: str, cls: type[Any]) -> Any:
        return rebuild_result(cls, docs[name]["result"]) if name in docs else None

    measured = failure is None
    result = assemble_event_set_result(
        pass1=rebuild_result(BracketCurveResult, pass1_doc["result"]),
        selection=stage("selection", SelectionResult),
        final_curve=stage(names[2], BracketCurveResult) if measured else None,
        threshold=stage("threshold", ThresholdBatchResult) if measured else None,
        phase5_floor=stage("phase5_floor", BracketCurveResult) if measured else None,
        testc_floor=stage("testc_floor", TestCFloorResult) if measured else None,
        config_echo=echo,
        target_power=float(pass1_doc["result"]["target_power"]),
    )
    verdicts = out / "verdicts"
    o8 = out / "o8_verdict.json"
    o8_pending: tuple[Any, str] | None = None
    if o8.exists():
        o8_doc = _read(o8)
        try:
            o8_commit = stages_commit({"o8-verdict": o8_doc})
        except ValueError as exc:
            sys.exit(f"write-verdicts refused the §6.8(v) stage: {exc}")
        o8_pending = (rebuild_result(Outcome8VerdictResult, o8_doc["result"]), o8_commit)
    # Both targets are checked before either is written. The event-set verdict was written first
    # and refused on a re-run, so the documented recovery — run o8-verdict, then write-verdicts
    # again — raised before the §6.8(v) verdict, and Outcome 8 was demoted for a missing file
    # (review, chunk 4, linear LB3). A verdict already written from the same result and commit is
    # kept; a different one is refused.
    event_set_new = _needs_writing(verdicts / "event_set.json", result, commit)
    o8_new = o8_pending is not None and _needs_writing(verdicts / "outcome8_set.json", *o8_pending)
    verdicts.mkdir(parents=True, exist_ok=True)
    if event_set_new:
        write_event_set_verdict(result, verdicts / "event_set.json", git_commit=commit)
        print(f"[write-verdicts] event-set verdict at {commit}")
    else:
        print(f"[write-verdicts] event-set verdict at {commit} already written; kept")
    if failure is not None:
        print(f"[write-verdicts] it records a failed calibration: {failure}")
    if o8_pending is None:
        print("[write-verdicts] no o8_verdict.json: the §6.8(v) verdict is not written")
    elif o8_new:
        write_outcome8_verdict(
            o8_pending[0], verdicts / "outcome8_set.json", git_commit=o8_pending[1]
        )
        print(f"[write-verdicts] §6.8(v) verdict at {o8_pending[1]}")
    else:
        print(f"[write-verdicts] §6.8(v) verdict at {o8_pending[1]} already written; kept")


def _needs_writing(path: Path, result: Any, commit: str) -> bool:
    """Whether ``path`` is still to be written; exit if it holds a different verdict.

    A verdict from the same result at the same commit is the one this writer would write, so it is
    kept, timestamp and all. Anything else there is refused, not overwritten: the audit trail keeps
    the first record of a run.
    """
    if not path.exists():
        return True
    existing = json.loads(path.read_text())
    same = existing.get("git_commit") == commit and json.dumps(
        existing.get("result"), sort_keys=True
    ) == json.dumps(_json_sanitise(dataclasses.asdict(result)), sort_keys=True)
    if not same:
        sys.exit(
            f"write-verdicts refused: {path} holds a different verdict; move it aside to "
            "replace it deliberately"
        )
    return False


def _parser() -> argparse.ArgumentParser:
    """Build the command-line parser (separate from :func:`main` so its defaults can be tested)."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        required=True,
        choices=[
            "curve",
            "selection",
            "final-curve",
            "threshold",
            "phase5-floor",
            "testc-floor",
            "o8-verdict",
            "write-verdicts",
            "all",
        ],
    )
    parser.add_argument("--out-dir", type=Path, default=Path("results/event_set_calibration"))
    parser.add_argument("--seed", type=int, default=RNG_SEED)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--b", type=int, default=B_PREREG)
    parser.add_argument("--m-events", type=int, default=DEFAULT_M_EVENTS)
    parser.add_argument("--n-baseline", type=int, default=DEFAULT_N_BASELINE_PER_EVENT)
    parser.add_argument("--n-eggs", type=int, default=DEFAULT_N_CAL)
    parser.add_argument("--t-seconds", type=int, default=DEFAULT_T_SECONDS)
    # The defaults are the resolution rule's floors (amendment 2026-09-25, eighth entry), which the
    # lock-in gate enforces; they were 100 and 200, and the recorded selection's 2,000 came from a
    # flag (review finding I1). The Phase-5 floor and the Outcome-8 verdict borrowed the threshold's
    # and the curve's counts; each now has its own.
    parser.add_argument("--n-replicates-curve", type=int, default=CURVE_REPLICATE_FLOOR)
    parser.add_argument("--n-replicates-selection", type=int, default=SELECTION_REPLICATE_FLOOR)
    parser.add_argument("--n-replicates-threshold", type=int, default=THRESHOLD_REPLICATE_FLOOR)
    parser.add_argument(
        "--n-replicates-phase5-floor", type=int, default=PHASE5_FLOOR_REPLICATE_FLOOR
    )
    parser.add_argument("--n-replicates-o8", type=int, default=OUTCOME8_REPLICATE_FLOOR)
    parser.add_argument("--n-replicates-testc", type=int, default=TESTC_FLOOR_REPLICATE_FLOOR)
    parser.add_argument(
        "--tau",
        type=int,
        default=SUBPATH_TAU_HEADLINE,
        help="§5.1 sub-path scale τ_s in seconds (amendment 2026-07-11); "
        "0 runs the retired whole-window construction (supplementary echo).",
    )
    parser.add_argument(
        "--c-grid",
        type=str,
        default=",".join(str(c) for c in DEFAULT_C_GRID),
        help="§9.1 φ-scaling selection grid, comma-separated.",
    )
    return parser


def main() -> None:
    """Parse arguments and run the requested calibration stage(s)."""
    args = _parser().parse_args()
    # The code this process imported: every stage records it and refuses if it moves (C5).
    args.source_state = _source_state()
    args.sub_window_tau = None if args.tau == 0 else args.tau
    # Checked before any stage: a repeated or non-finite c was refused only after pass 1 had run
    # and been written (review, chunk 4, linear, carried).
    try:
        args.c_grid_values = validate_c_grid([float(c) for c in args.c_grid.split(",")])
    except ValueError as exc:
        sys.exit(f"refused: --c-grid {args.c_grid!r}: {exc}")
    out = args.out_dir

    print(
        f"anchors: xi0={GCP_ANCHOR_XI0:.3e}  "
        f"rho_w({args.n_eggs},{args.t_seconds})="
        f"{rho_window_equivalent(args.n_eggs, float(args.t_seconds)):.3e}"
    )

    if args.stage in ("curve", "all"):
        curve_path = _stage_curve(args, out, c_phi=1.0, name="curve_pass1_c1")
    else:
        curve_path = out / "curve_pass1_c1.json"
    if (
        args.stage in ("selection", "final-curve", "threshold", "phase5-floor", "testc-floor")
        and not curve_path.exists()
    ):
        # It raised a bare FileNotFoundError (review, chunk 4, linear, cut list).
        sys.exit(f"{args.stage} stage needs the pass-1 curve; run the curve stage first")

    # A pass-1 curve that never reaches target power has no ρ*: the §9.1
    # selection, final curve, and §9.2 threshold are undefined — a reported
    # calibration finding (never extrapolated). The Phase-5 floor is still
    # measurable off the pass-1 curve's Phase-5 arm.
    no_rho_star = curve_path.exists() and _read(curve_path)["result"]["rho_star"] is None
    if no_rho_star:
        print(
            "[finding] pass-1 Test-A power never reaches target within the bracket: "
            "rho* undefined → selection/final-curve/threshold stages are skipped "
            "and reported as the §9.2 deliverable-(b) failure (see §10 contingencies)."
        )
        # The stages that need a selected c are undefined, and say so: `selection` printed "done."
        # with exit 0, and the others told the operator to run it (review, chunk 4, linear LB5).
        if args.stage in ("selection", "final-curve", "threshold", "testc-floor", "o8-verdict"):
            sys.exit(
                f"{args.stage} stage is undefined: the pass-1 curve has no rho*, so the §9.1 "
                "selection is undefined"
            )

    if args.stage in ("selection", "all") and not no_rho_star:
        sel_path = _stage_selection(args, out, curve_path)
    else:
        sel_path = out / "selection.json"

    # A failed §9.1 selection is handled like a missing ρ*: a reported calibration finding. The
    # stages that need a c are skipped; the Phase-5 floor, which does not, still runs off the
    # pass-1 curve; and the run exits non-zero at the end (seams lens S4, 2026-09-24). A
    # selection-only run exits non-zero too: it printed "done." with exit 0 (linear lens L6).
    selection_failed = (
        args.stage in ("selection", "all")
        and sel_path.exists()
        and _selection_failure(sel_path) is not None
    )
    if selection_failed and args.stage == "all":
        print(
            f"[finding] §9.1 selection failed ({_selection_failure(sel_path)}): the final-curve "
            "and threshold stages are skipped (see §10 contingencies)."
        )

    final_curve = curve_path
    # L1 (linear lens, 2026-09-25): `--stage phase5-floor` alone read the pass-1 curve's ρ*_P5
    # while `all` read the final curve's, so the recorded floor (2.239e-3 at 2.714e-4, from the
    # final curve) could not be re-derived by the stage's own command, which measured 3.04e-4.
    # It now resolves the curve as `all` does, and falls back to pass-1 only where `all` would.
    # Run before the selection, it read pass 1, and `all` then kept that floor once a c other
    # than 1 was selected; with a ρ* and no selection yet it now refuses, as `threshold` does
    # (review, chunk 4, linear LB4).
    floor_from_final = (
        args.stage == "phase5-floor"
        and not no_rho_star
        and (not sel_path.exists() or _selection_failure(sel_path) is None)
    )
    if (
        args.stage in ("final-curve", "threshold", "testc-floor")
        or (args.stage == "all" and not no_rho_star and not selection_failed)
        or floor_from_final
    ):
        c_sel = _selected_c(sel_path, stage=args.stage)
        if abs(float(c_sel) - 1.0) <= 1e-12:
            final_curve = curve_path
            print("[final-curve] selected c = 1.0 → pass-1 curve is the final curve")
        else:
            final_curve = _stage_curve(args, out, c_phi=float(c_sel), name="curve_final")

    if args.stage == "threshold" or (
        args.stage == "all" and not no_rho_star and not selection_failed
    ):
        _stage_threshold(args, out, final_curve, sel_path)
    if args.stage in ("phase5-floor", "all"):
        _stage_phase5_floor(args, out, final_curve)
    if args.stage == "testc-floor":
        _stage_testc_floor(args, out, final_curve, sel_path)
    if args.stage == "o8-verdict":
        _stage_o8_verdict(args, out, sel_path)
    if args.stage == "write-verdicts":
        _stage_write_verdicts(out, args)

    if selection_failed:
        sys.exit(f"§9.1 selection failed: {_selection_failure(sel_path)}")
    # A missing ρ* is a failed calibration like a failed selection, and exits the same way; it
    # printed "done." with exit 0 (review, chunk 4, I8).
    if no_rho_star and args.stage in ("curve", "all"):
        sys.exit("pass-1 curve has no rho*: the §9.1 selection and §9.2 threshold are undefined")
    print("done.")


if __name__ == "__main__":
    main()
