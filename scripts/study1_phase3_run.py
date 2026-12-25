r"""Run Study 1's Phase 3 on the cleaned archive: prepare, Test C's blocks, then the record.

Why this exists
---------------
The Phase-3 driver's job entry (``docs/preregistration_design_notes.md`` 2026-11-14, step 9 and
its cost section). It runs after K, from a clone pinned at the registration commit R, reading K's
``configs/registered.yaml`` (``--registered``, the repository's own by default) through
:meth:`gcpsig.supervised.phase3.run.Phase3Config.from_registered`. Until 2026-11-29 it read a JSON
of the config's fields, typed by hand, since the file had no schema. A dry run before K reads a
file of the same form under a scratch path, holding the pre-registration's provisional values;
the loader validates it as it validates K's (:func:`gcpsig.registered.load_registered`). Test C's
label permutations, about 850–1,300 core-hours a contrast, run as blocks between two passes.
§5.3's second window rule (amendment 2026-11-25) adds its tiles' features: about 23,000 positions
an event set, six schedules each, built in each pass and again under each of Test D's twelve
perturbations, so about 140,000 tile features a pass and 1.7 million in ``record``. Not yet timed on
the archive; a tile took about 0.05 s on a synthetic one.

The span is the main set's, :data:`gcpsig.config.MAIN_SET` (2000–2015 since amendment 2026-11-15);
``--first`` and ``--last`` override it for a test.

The Phase-1 hold
----------------
``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". ``prepare`` and ``record`` read the
archive, and each states its kind: ``--real``, the cleaned archive after lock-in, or
``--synthetic-stand-in``, a dry run on a synthetic archive. A real run names the Phase-1 verdict
(``--phase1-verdict``) and is refused, before it reads any archive file, unless that verdict reads
``reproduced``, was written at this commit and covers the main set
(:func:`gcpsig.supervised.phase3.driver.admit_archive_run`); the hold's refusal exits 3, any other
refusal 1. Released, its archive (``--processed``) must be Phase 1's primary cleaning of the whole
span at this commit, and the very cleaning the verdict reproduced on, by its record's sha256
(:func:`gcpsig.acquisition.phase1_run.read_released_cleaning`, as the real Phase-4 fit reads its
own); and §8's error-list arm's archive (``--error-list``), where one is given, must be Phase 1's
cleaning of the whole span under the arm's list at this commit, the one the same verdict names for
the arm (2026-12-06). Another cleaning, or none, is refused before either archive is read, exiting
1, and nothing is written. ``prepare`` and ``record`` each read the archives, and each checks them.
A dry run takes no verdict and reads no record. The record names
the run's kind and the verdict it was released on, and the registry file it read by its sha256,
which the post-lock outcome reading checks against §4.1's pinned snapshot
(:mod:`gcpsig.supervised.main_set_outcome`).

The era check
-------------
§7.8-D2 runs its era check after registration and before the first headline run, and if any
epoch fails the era-augmented match is adopted mechanically (§10). A real run therefore also names
the era check's verdict (``--era-verdict``, ``scripts/study1_era_check.py``'s) and is held, exiting
3 before any archive file is read, unless HEAD commits the era freeze
(:data:`gcpsig.controls.era_freeze.FREEZE_REL`), the verdict is the registered check's on that
freeze, composed at this commit, its decision is the one its own p-values give, and the archive is
the one whose index the freeze read (:func:`gcpsig.controls.era_freeze.admit_era_verdict`). When the
verdict adopts it, every §4.5 match of the run (each contrast, Test D's perturbations and §6.8.6's
leave-outs) keeps only candidates in the window's frozen epoch. The record names the verdict, its
decision and the epochs. A dry run takes no era verdict and runs §4.5's match.

Steps
-----
- ``prepare``: build the archive index and every contrast, and save the Test C contrasts (the
  headline and each arm that ran) under ``OUT/contrasts`` with their fingerprints.
- ``test-c-plan``: print each contrast's block count.
- ``test-c-block --contrast NAME --index K``: one block of label permutations, written once.
- ``record``: prepare again (deterministic, so the blocks' fingerprints must match), compose each
  contrast's Test C p and interval (the permutation shift, amendment 2026-11-19), run Tests A to
  D, the zones, the verdict and the reports, and write the record under its provenance. The
  record is written once, so the step refuses, writing nothing, unless the contrasts it prepares
  are the ones ``prepare`` saved (``OUT/contrasts/fingerprints.json``: the same contrasts, and
  the same arms not run and refused) and every one of them has its blocks: the headline's two
  readings and both readings of each of §8's arms that ran (round 1, K1: an arm's Test C row
  left out "until its blocks arrive" could never arrive).

Usage::

    python scripts/study1_phase3_run.py prepare --processed DIR --registry FILE --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json --era-verdict ERA/era_check.json
    python scripts/study1_phase3_run.py test-c-block --contrast primary --index 0 --out OUT
    python scripts/study1_phase3_run.py record --processed DIR --registry FILE --out OUT \
        --real --phase1-verdict P1OUT/phase1_reproduction.json --era-verdict ERA/era_check.json

each reading ``configs/registered.yaml`` unless ``--registered FILE`` names another. ``prepare`` and
``record`` take ``--workers N``, the processes the registered functions are called on
(:mod:`gcpsig.supervised.phase3.many_core`): the files written are the same at any N.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from gcpsig.acquisition.phase1_run import Phase1HoldError, read_released_cleaning
from gcpsig.acquisition.registry import load_event_registry
from gcpsig.config import MAIN_SET
from gcpsig.controls.era_freeze import (
    EraCheckHoldError,
    EraDecision,
    admit_era_verdict,
    committed_freeze,
)
from gcpsig.controls.runners._verdict import start_state
from gcpsig.eventset.index import build_archive_index
from gcpsig.many_core import ManyCore
from gcpsig.registered import DEFAULT_REGISTERED_PATH, RegisteredValuesError, load_registered
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.driver import (
    PreparedPhase3,
    admit_archive_run,
    prepare_phase3,
    run_phase3,
)
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.many_core import (
    index_by_year,
    on_many_cores,
    phase3_pool,
    prepare_on_many_cores,
)
from gcpsig.supervised.phase3.run import (
    HEADLINE_T,
    Phase3Config,
    headline_test_c,
    period_arm_name,
)
from gcpsig.supervised.tests_many_core import fits_ahead

#: The exit status of a step the Phase-1 hold or the era check's hold refuses (the Phase-1
#: driver's for an order refusal).
ORDER_REFUSED = 3
_REPO = Path(__file__).resolve().parents[1]


def _config(path: Path) -> Phase3Config:
    """Phase 3's registered values: K's file, validated, read through the config's constructor."""
    try:
        return Phase3Config.from_registered(load_registered(path))
    except (FileNotFoundError, RegisteredValuesError) as refused:
        sys.exit(f"refused: the registered values: {refused}")


def _test_c_contrasts(prepared: PreparedPhase3) -> dict[str, ContrastFeatures]:
    """Every Test C contrast: the headline's two readings and each of §8's arms' two."""
    return {
        "primary": prepared.contrasts[HEADLINE_T],
        "period": prepared.period_test_c,
        **prepared.arms,
        **{period_arm_name(arm): c for arm, c in prepared.period_arm_test_c.items()},
    }


def _cleanings_read(
    args: argparse.Namespace, *, git_head: str, phase1_seen: dict[str, Any]
) -> dict[str, Any]:
    """Read a released run's archives as the cleanings its verdict names; what its record carries.

    By arm: ``--processed`` as the primary analysis's cleaning, the one the verdict reproduced on, and
    ``--error-list``, where given, as §8's error-list arm's cleaning the same verdict names, each
    by :func:`gcpsig.acquisition.phase1_run.read_released_cleaning` under its own arm (2026-12-06).
    An arm given no archive is ``None``: it is recorded not run, and nothing is read for it.

    Raises
    ------
    OSError, ValueError
        As :func:`~gcpsig.acquisition.phase1_run.read_released_cleaning`, for either archive.
    """
    error_list = args.error_list
    return {
        "primary": read_released_cleaning(
            Path(args.processed), git_head=git_head, phase1_seen=phase1_seen
        ),
        "error_list": None
        if error_list is None
        else read_released_cleaning(
            Path(error_list), git_head=git_head, phase1_seen=phase1_seen, arm="error_list"
        ),
    }


def _admit(
    args: argparse.Namespace, config: Phase3Config
) -> tuple[dict[str, Any] | None, EraDecision | None, dict[str, Any] | None]:
    """Pass the Phase-1 hold and the era check's, before any archive file is read.

    A real run names the commit its record carries (:func:`start_state`, which refuses a tree that
    cannot vouch for a run), must be released by its Phase-1 verdict (:func:`admit_archive_run`),
    must read the cleaning that verdict reproduced on, by its record's sha256, and where it is given
    an error-list archive the arm's cleaning that verdict names
    (:func:`_cleanings_read`; any other exits 1), and then is
    released by the era check's verdict (:func:`gcpsig.controls.era_freeze.admit_era_verdict`),
    fail closed: a missing or invalid one holds the run, exiting 3. A dry run takes neither.

    Returns
    -------
    tuple
        The Phase-1 verdict seen, the era check's decision, and the cleanings read by arm (what
        the record carries of them, ``phase1_cleaning``); ``(None, None, None)`` for a dry run.
    """
    stand_in = bool(args.synthetic_stand_in)
    commit: str | None = None
    if not stand_in:
        try:
            commit = start_state(Path(__file__))
        except RuntimeError as exc:
            raise SystemExit(f"FATAL: {exc}") from None
    verdict = Path(args.phase1_verdict) if args.phase1_verdict else None
    try:
        hold = admit_archive_run(verdict, synthetic_stand_in=stand_in, git_head=commit)
    except Phase1HoldError as held:
        print(f"refused by the Phase-1 hold: {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    except ValueError as refused:
        raise SystemExit(f"refused: {refused}") from None
    if stand_in:
        if args.era_verdict is not None:
            raise SystemExit("refused: a dry run takes no era verdict; it runs §4.5's match")
        return hold, None, None
    assert commit is not None and hold is not None
    # The archive is the cleaning the releasing verdict reproduced on, by its record's sha256, and
    # the error-list arm's, where given, the arm's cleaning the same verdict names.
    try:
        cleaning = _cleanings_read(args, git_head=commit, phase1_seen=hold)
    except (OSError, ValueError) as refused:
        raise SystemExit(f"refused: the archive's cleaning: {refused}") from None
    try:
        era = admit_era_verdict(
            Path(args.era_verdict) if args.era_verdict else None,
            freeze_bytes_committed=committed_freeze(_REPO),
            git_head=commit,
            processed_dir=args.processed,
            c_phi=config.c_phi,
            epoch_count=load_registered(args.registered).era_check.epoch_count,
        )
    except (EraCheckHoldError, FileNotFoundError) as held:
        print(f"refused by the era check's hold (§7.8-D2): {held}", file=sys.stderr)
        raise SystemExit(ORDER_REFUSED) from None
    return hold, era, cleaning


def _registry_seen(path: Path) -> dict[str, str]:
    """Return the registry file the run reads, by its sha256: the calendar checked after lock.

    §4.1 fixes the registry by its snapshot's sha256 (``REGISTRY_SNAPSHOT_SHA256``, which the
    Phase-1 verdict is also read against), and the override table is ``configs/``'s at the run's
    commit (:func:`start_state` refuses a ``configs/`` that is not).
    """
    return {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def _prepare(
    args: argparse.Namespace, config: Phase3Config, held: contextlib.ExitStack[bool | None]
) -> tuple[PreparedPhase3, ManyCore, Any]:
    """Prepare the run on ``--workers`` processes, which stay open until ``held`` closes."""
    hold, era, cleaning = _admit(args, config)
    seen = _registry_seen(args.registry)
    registry = load_event_registry(args.registry)
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    index = (
        build_archive_index(args.processed, first, last)
        if args.workers == 1
        else index_by_year(args.processed, first, last, workers=args.workers)
    )
    pool = held.enter_context(phase3_pool(args.workers, index, registry))
    prepared = prepare_on_many_cores(
        pool,
        lambda: prepare_phase3(
            args.processed,
            registry,
            index=index,
            first_day=first,
            last_day=last,
            config=config,
            error_list_dir=args.error_list,
            era_epochs=None if era is None else era.epochs,
        ),
    )
    return prepared, pool, (registry, index, first, last, hold, seen, era, cleaning)


def _blocks(out: Path, name: str) -> list[dict[str, Any]]:
    return [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted((out / "test_c" / name).glob("block_*.json"))
    ]


def _saved_by_prepare(
    prepared: PreparedPhase3, contrasts: dict[str, ContrastFeatures]
) -> dict[str, Any]:
    """Return what ``prepare`` writes to ``fingerprints.json`` for these contrasts, as JSON reads it."""
    saved = {
        "fingerprints": {name: rec.contrast_fingerprint(c) for name, c in contrasts.items()},
        "not_run": prepared.not_run_arms,
        "refused": prepared.refused_arms,
    }
    read: dict[str, Any] = json.loads(json.dumps(saved))
    return read


def _unlike_prepare(
    out: Path, prepared: PreparedPhase3, contrasts: dict[str, ContrastFeatures]
) -> str | None:
    """Return why ``record``'s contrasts are not the ones ``prepare`` saved, or ``None``.

    ``prepare`` saved the Test C contrasts whose blocks were computed, and the arms it did not run
    or refused, in ``OUT/contrasts/fingerprints.json``. ``record`` prepares again; given another
    ``--error-list`` than ``prepare`` was (seams S1's addendum), it would record an arm not run
    beside blocks computed for it, or an arm run with no blocks. Each contrast's own blocks are
    held to its fingerprint when they are composed; this holds the set.
    """
    path = out / "contrasts" / "fingerprints.json"
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return f"{path} is absent: prepare has not run for this OUT"
    mine = _saved_by_prepare(prepared, contrasts)
    differ = sorted(key for key in mine if saved.get(key) != mine[key])
    if differ:
        return (
            f"this step's {differ} are not prepare's ({path}): it prepared "
            f"{sorted(mine['fingerprints'])}, not run {sorted(mine['not_run'])}, refused "
            f"{sorted(mine['refused'])}; prepare saved {sorted(saved.get('fingerprints', {}))}, "
            f"not run {sorted(saved.get('not_run', {}))}, refused {sorted(saved.get('refused', {}))}"
        )
    return None


def main(argv: list[str] | None = None) -> int:
    """Run one step."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    steps = parser.add_subparsers(dest="step", required=True)
    for name in ("prepare", "record"):
        step = steps.add_parser(name)
        step.add_argument("--processed", type=Path, required=True)
        step.add_argument("--registry", type=Path, required=True)
        step.add_argument("--first", default=MAIN_SET[0].isoformat())
        step.add_argument("--last", default=MAIN_SET[1].isoformat())
        step.add_argument("--error-list", type=Path, default=None)
        step.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
        step.add_argument("--out", type=Path, required=True)
        step.add_argument(
            "--workers",
            type=int,
            default=1,
            help="processes to call the registered functions on; the record is the same at any",
        )
        kind = step.add_mutually_exclusive_group(required=True)
        kind.add_argument("--real", action="store_true", help="the cleaned archive, after K")
        kind.add_argument("--synthetic-stand-in", action="store_true", help="a dry run")
        step.add_argument(
            "--phase1-verdict",
            default=None,
            help="a real run's: the Phase-1 verdict file, which must read reproduced at this commit",
        )
        step.add_argument(
            "--era-verdict",
            default=None,
            help="a real run's: the era check's verdict (§7.8-D2), composed at this commit",
        )
    plan = steps.add_parser("test-c-plan")
    plan.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
    block = steps.add_parser("test-c-block")
    block.add_argument("--contrast", required=True)
    block.add_argument("--index", type=int, required=True)
    block.add_argument("--registered", type=Path, default=DEFAULT_REGISTERED_PATH)
    block.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    config = _config(args.registered)

    if args.step == "test-c-plan":
        print(
            f"{len(rec.permutation_blocks(config.B))} blocks of {rec.TEST_C_BLOCK_SIZE} per contrast"
        )
        return 0
    if args.step == "prepare":
        with contextlib.ExitStack() as held:
            prepared, pool, _ = _prepare(args, config, held)
        print(pool.log())
        target = args.out / "contrasts"
        target.mkdir(parents=True, exist_ok=True)
        contrasts = _test_c_contrasts(prepared)
        for name, contrast in contrasts.items():
            rec.save_contrast(contrast, target / f"{name}.npz")
        saved = _saved_by_prepare(prepared, contrasts)
        with open(target / "fingerprints.json", "x", encoding="utf-8") as handle:
            json.dump(saved, handle, indent=2)
        print(f"prepared {sorted(saved['fingerprints'])} -> {target}")
        return 0
    if args.step == "test-c-block":
        blocks = rec.permutation_blocks(config.B)
        if not 0 <= args.index < len(blocks):
            sys.exit(f"refused: --index {args.index} is outside the {len(blocks)} blocks")
        contrast = rec.load_contrast(args.out / "contrasts" / f"{args.contrast}.npz")
        target = args.out / "test_c" / args.contrast
        target.mkdir(parents=True, exist_ok=True)
        path = target / f"block_{args.index:04d}.json"
        if path.exists():
            print(f"{path.name} is already recorded; skipped")
            return 0
        doc = rec.run_permutation_block(contrast, config, blocks[args.index])
        with open(path, "x", encoding="utf-8") as handle:
            json.dump(doc, handle)
        print(f"wrote {path}")
        return 0
    with contextlib.ExitStack() as held:
        prepared, pool, (registry, index, first, last, hold, seen, era, cleaning) = _prepare(
            args, config, held
        )
        contrasts = _test_c_contrasts(prepared)
        unlike = _unlike_prepare(args.out, prepared, contrasts)
        if unlike is not None:
            sys.exit(f"refused: {unlike}")
        fit = fits_ahead(pool, headline_test_c, [(c, config) for c in contrasts.values()])
        test_c_reads = {}
        for name, contrast in contrasts.items():
            block_docs = _blocks(args.out, name)
            if not block_docs:
                # The record is written once: a row left out here could never be added (round 1, K1).
                sys.exit(
                    f"refused: {name} has no Test C blocks; every contrast prepare saved is composed "
                    "before the record is written"
                )
            observed = fit(contrast, config).full_signature_auc
            try:
                test_c_reads[name] = rec.compose_label_permutation(
                    block_docs, contrast=contrast, observed_auc=observed, config=config
                )
            except ValueError as refused:
                sys.exit(f"refused: {name}: {refused}")
        with on_many_cores(pool, fit=fit):
            body = run_phase3(
                prepared,
                config,
                processed_dir=args.processed,
                index=index,
                registry=registry,
                first_day=first,
                last_day=last,
                test_c_reads=test_c_reads,
                era_epochs=None if era is None else era.epochs,
            )
        print(pool.log())
    body = {
        **body,
        "synthetic_stand_in": bool(args.synthetic_stand_in),
        "phase1_verdict": hold,
        # The cleanings read, by arm, each by its record's sha256: the primary analysis's and the
        # error-list arm's where given (None: not given), as the releasing verdict names them.
        "phase1_cleaning": cleaning,
        "registry": seen,
        "era_check": None if era is None else era.record,
    }
    path = args.out / "phase3_record.json"
    try:
        rec.write_phase3_record(body, path, config=config)
    except (RuntimeError, FileExistsError) as refused:
        sys.exit(f"refused: {refused}")
    print(f"wrote {path}: verdict {body['verdict']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
