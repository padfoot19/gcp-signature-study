r"""The Phase-3 record, its contrasts on disk, and Test C's label-permutation blocks.

The driver's seventh piece (``docs/preregistration_design_notes.md`` 2026-11-14, step 9 and its
cost section). Test C's label-permutation p at B = 10,000 dominates the run: each permutation is a
nested 5 × 5 CV, about 300–470 core-seconds, so a contrast's permutations are split into blocks a
cluster runs side by side (:func:`run_permutation_block`), and composed only when every index is
present exactly once and every block read the same contrast (:func:`compose_label_permutation`).
The composition gives Test C's p and, from the same permutation AUCs, its §6.3 interval, the
permutation shift (amendment 2026-11-19).

The record is written once, under the verdict envelope's provenance: the import manifest that
ties it to the registration commit R (amendment 2026-11-13, third entry), the seed streams it drew
from, and a clean tree. Test C's permutations are drawn in other processes, so each block carries
its own: the seeds it drew under and its process's import manifest. A block whose seeds are not
the run's, or whose code is not the composing process's own, is refused (round 1, seams S3: until
then the blocks carried neither, and the record's manifest, the one the composer ties to R, did
not cover the processes that drew Test C's p and interval).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.gate import GATE_STREAM
from gcpsig.supervised.phase3.reports import SIGNED_SHIFT_STREAM, STRATA_STREAM
from gcpsig.supervised.phase3.run import (
    BOOTSTRAP_STREAM,
    HEADLINE_DEPTH,
    MATCH_STREAM,
    Phase3Config,
    groups_for_test_c,
)
from gcpsig.supervised.test_c import (
    LABEL_PERMUTATION_STREAM,
    label_permutation_aucs,
    label_permutation_p,
    permutation_shift_interval,
)

#: Permutations per block: 100 blocks at B = 10,000, each about 8–13 core-hours.
TEST_C_BLOCK_SIZE: Final[int] = 100
#: The streams a Phase-3 run draws from beside the root seed, recorded with it: each stream's tag
#: and the ``spawn_key`` it draws under, ``SeedSequence(root_seed, spawn_key=...)``. Two share the
#: tag 7301 and differ in their key's length, so they are distinct entropies. Until round 1 (seams
#: S2) this listed four, leaving out the §8 strata's 7401 and the §6.8.6 gate's ``(7301, k)``.
STREAMS: Final[dict[str, dict[str, object]]] = {
    "test_c_label_permutation": {
        "tag": LABEL_PERMUTATION_STREAM,
        "spawn_key": "(6301, k): permutation k (gcpsig.supervised.test_c)",
    },
    "event_bootstrap": {"tag": BOOTSTRAP_STREAM, "spawn_key": "(7101,)"},
    "matching": {
        "tag": MATCH_STREAM,
        "spawn_key": "(7201, T, tau_s, k): k = 0 the headline contrast, 1 + i Test D's i-th "
        "perturbation",
    },
    "signed_shift": {"tag": SIGNED_SHIFT_STREAM, "spawn_key": "(7301,)"},
    "gate_matching": {
        "tag": GATE_STREAM,
        "spawn_key": "(7301, k): the central gate's k-th leave-out (gcpsig.supervised.phase3.gate)",
    },
    "active_egg_strata": {
        "tag": STRATA_STREAM,
        "spawn_key": "(7401, k): §8's active-egg stratum k (gcpsig.supervised.phase3.reports)",
    },
}
#: The rule the run's other permutation tests draw by, each called with ``seed=None``: Tests A, B
#: and D, the τ_s = 15 rung, the echo and the null stratum by the permutation harness's rule, and
#: the period rule's tests by its own. Named in the record because ``run.py`` says the record names
#: it (round 1, seams S2).
SEED_RULE: Final[str] = (
    "a permutation test called with seed=None draws from SeedSequence([RNG_SEED, n_e, n_b]), its "
    "own event and baseline row counts (gcpsig.mmd.permutation._resolve_rng): Tests A, B and D, "
    "the tau_s = 15 rung, the echo and the null stratum; the period rule's draws from "
    "SeedSequence([RNG_SEED, n_blocks, 6]) (gcpsig.supervised.period_rule)"
)


def contrast_fingerprint(contrast: ContrastFeatures) -> str:
    """Return a SHA-256 of what Test C reads: the arm, T, τ_s, the rows' owners and features."""
    digest = hashlib.sha256()
    digest.update(json.dumps([contrast.arm, contrast.duration_seconds, contrast.tau]).encode())
    digest.update(
        json.dumps([list(contrast.event_ids), list(contrast.baseline_event_ids)]).encode()
    )
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    digest.update(np.ascontiguousarray(events, dtype=np.float64).tobytes())
    digest.update(np.ascontiguousarray(baselines, dtype=np.float64).tobytes())
    return digest.hexdigest()


def permutation_blocks(B: int = B_PREREG, block_size: int = TEST_C_BLOCK_SIZE) -> tuple[range, ...]:
    """Return the blocks of permutation indices ``0 … B − 1``, in order."""
    if B < 1 or block_size < 1:
        raise ValueError(f"B and block_size must be positive; got {B}, {block_size}")
    return tuple(range(start, min(start + block_size, B)) for start in range(0, B, block_size))


def run_permutation_block(
    contrast: ContrastFeatures, config: Phase3Config, block: range
) -> dict[str, Any]:
    """Return one block's label-permutation AUCs, with the contrast they were drawn on.

    The second window rule's contrast permutes within each event's block
    (:func:`gcpsig.supervised.phase3.run.groups_for_test_c`). The block carries what it was drawn
    under (:func:`block_provenance`), which :func:`compose_label_permutation` holds to its own.
    """
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    aucs = label_permutation_aucs(
        events,
        baselines,
        depth=HEADLINE_DEPTH,
        seed=config.test_c_seed,
        permutations=block,
        root_seed=config.root_seed,
        groups=groups_for_test_c(contrast),
    )
    return {
        "fingerprint": contrast_fingerprint(contrast),
        "arm": contrast.arm,
        "start": block.start,
        "stop": block.stop,
        "aucs": [float(a) for a in aucs],
        "provenance": block_provenance(config),
    }


def _seeds(config: Phase3Config) -> dict[str, int]:
    return {"test_c_seed": int(config.test_c_seed), "root_seed": int(config.root_seed)}


def block_provenance(config: Phase3Config) -> dict[str, Any]:
    """Return what a Test C block is drawn under: the run's seeds, and this process's code.

    The code is the process's import manifest (:func:`gcpsig.controls.runners._verdict.
    import_manifest`): the git blob of every ``gcpsig`` module it imported and of its driver, and
    whether the tree was clean. The contrast's fingerprint covers what Test C reads, not what drew
    its permutations (round 1, seams S3).
    """
    from gcpsig.controls.runners._verdict import import_manifest

    return {"seeds": _seeds(config), "import_manifest": import_manifest()}


def block_provenance_failures(
    blocks: Sequence[Mapping[str, Any]], config: Phase3Config
) -> list[str]:
    """Return why ``blocks`` were not drawn under this run's seeds and this process's code.

    Each block's seeds must be ``config``'s; its import manifest must list files, each at the blob
    this process's repository holds for that path (the composing process's own code: a real run's
    record is written from a clean tree, :func:`write_phase3_record`); and, unless the run is
    exploratory, it must have been written from a clean tree. Empty when every block passes.
    """
    from gcpsig.controls.runners._verdict import code_repository, git_blob_sha

    top = code_repository()
    own: dict[str, str | None] = {}

    def blob(path: str) -> str | None:
        if path not in own:
            file = None if top is None else top / path
            own[path] = git_blob_sha(file.read_bytes()) if file and file.is_file() else None
        return own[path]

    failures: list[str] = []
    for block in blocks:
        where = f"the block from permutation {block.get('start')}"
        provenance = block.get("provenance")
        if not isinstance(provenance, Mapping):
            failures.append(f"{where} records no provenance")
            continue
        if provenance.get("seeds") != _seeds(config):
            failures.append(
                f"{where} was drawn under seeds {provenance.get('seeds')}, not the run's"
            )
        manifest = provenance.get("import_manifest")
        files = manifest.get("files") if isinstance(manifest, Mapping) else None
        if not isinstance(manifest, Mapping) or not isinstance(files, Mapping) or not files:
            failures.append(f"{where} records no import manifest")
            continue
        if manifest.get("clean") is not True and config.exploratory_reason is None:
            failures.append(f"{where} was drawn from a tree that was not clean")
        moved = sorted(str(path) for path, sha in files.items() if blob(str(path)) != sha)
        if moved:
            failures.append(f"{where} was drawn by code other than this process's: {moved[:5]}")
    return failures


@dataclass(frozen=True)
class LabelPermutationRead:
    """What Test C reads off one contrast's label permutations: its p and its §6.3 interval.

    Attributes
    ----------
    p
        ``(1 + #{AUC_perm >= AUC_obs}) / (B + 1)``.
    interval
        The permutation-shift interval on the same permutation AUCs (amendment 2026-11-19).
    """

    p: float
    interval: tuple[float, float]


def compose_label_permutation(
    blocks: Sequence[Mapping[str, Any]],
    *,
    contrast: ContrastFeatures,
    observed_auc: float,
    config: Phase3Config,
) -> LabelPermutationRead:
    """Return Test C's p and interval from a contrast's blocks, both from the same B AUCs.

    Raises
    ------
    ValueError
        If a block read another contrast, was drawn under other seeds or other code than this
        process's (:func:`block_provenance_failures`), an index is missing or repeated, or a
        block's AUC count is not its range's.
    gcpsig.mmd.permutation.ProtocolViolationError
        If the blocks hold fewer than §6.1's B without the configuration's stated reason.
    """
    unlike = block_provenance_failures(blocks, config)
    if unlike:
        raise ValueError(
            "; ".join(unlike[:3]) + (f" and {len(unlike) - 3} more" if len(unlike) > 3 else "")
        )
    fingerprint = contrast_fingerprint(contrast)
    seen: dict[int, float] = {}
    for block in blocks:
        if block["fingerprint"] != fingerprint:
            raise ValueError(f"a block read another contrast (start {block['start']})")
        indices = range(int(block["start"]), int(block["stop"]))
        if len(block["aucs"]) != len(indices):
            raise ValueError(f"block {indices} holds {len(block['aucs'])} AUCs")
        for k, auc in zip(indices, block["aucs"], strict=True):
            if k in seen:
                raise ValueError(f"permutation {k} appears twice")
            seen[k] = float(auc)
    if sorted(seen) != list(range(len(seen))):
        missing = sorted(set(range(max(seen, default=-1) + 1)) - set(seen))
        raise ValueError(f"permutations missing: {missing[:10]}")
    if len(seen) != config.B:
        raise ValueError(
            f"the blocks hold {len(seen)} permutations; the run registers B = {config.B}"
        )
    require_prereg_permutations(
        len(seen),
        context="Test C's label permutation",
        exploratory_reason=config.exploratory_reason,
    )
    aucs = np.asarray([seen[k] for k in range(len(seen))])
    return LabelPermutationRead(
        p=label_permutation_p(observed_auc, aucs),
        interval=permutation_shift_interval(observed_auc, aucs),
    )


def compose_label_permutation_p(
    blocks: Sequence[Mapping[str, Any]],
    *,
    contrast: ContrastFeatures,
    observed_auc: float,
    config: Phase3Config,
) -> float:
    """Return Test C's label-permutation p from a contrast's blocks (:func:`compose_label_permutation`)."""
    return compose_label_permutation(
        blocks, contrast=contrast, observed_auc=observed_auc, config=config
    ).p


def save_contrast(contrast: ContrastFeatures, path: Path) -> None:
    """Write a contrast's features and owners to ``path`` (``.npz``, no pickle), refusing to overwrite."""
    if path.exists():
        raise FileExistsError(path)
    with open(path, "xb") as handle:
        np.savez(
            handle,
            meta=np.asarray(json.dumps([contrast.duration_seconds, contrast.tau, contrast.arm])),
            event_ids=np.asarray(contrast.event_ids, dtype=np.int64),
            baseline_event_ids=np.asarray(contrast.baseline_event_ids, dtype=np.int64),
            events=contrast.events,
            baselines=contrast.baselines,
            echo_event_rows=np.asarray(contrast.echo_event_rows, dtype=np.int64),
            echo_baseline_rows=np.asarray(contrast.echo_baseline_rows, dtype=np.int64),
            echo_events=contrast.echo_events,
            echo_baselines=contrast.echo_baselines,
        )


def load_contrast(path: Path) -> ContrastFeatures:
    """Read a contrast :func:`save_contrast` wrote."""
    with np.load(path, allow_pickle=False) as data:
        duration, tau, arm = json.loads(str(data["meta"]))
        return ContrastFeatures(
            duration_seconds=int(duration),
            tau=int(tau),
            arm=str(arm),
            event_ids=tuple(int(i) for i in data["event_ids"]),
            baseline_event_ids=tuple(int(i) for i in data["baseline_event_ids"]),
            events=np.asarray(data["events"]),
            baselines=np.asarray(data["baselines"]),
            echo_event_rows=tuple(int(i) for i in data["echo_event_rows"]),
            echo_baseline_rows=tuple(int(i) for i in data["echo_baseline_rows"]),
            echo_events=np.asarray(data["echo_events"]),
            echo_baselines=np.asarray(data["echo_baselines"]),
        )


def write_phase3_record(
    record: Mapping[str, Any], path: Path, *, config: Phase3Config
) -> dict[str, Any]:
    """Write the Phase-3 record once, under its provenance; return what was written.

    The provenance is the import manifest (:func:`gcpsig.controls.runners._verdict.import_manifest`),
    the streams (:data:`STREAMS`) and the seed rule (:data:`SEED_RULE`). A run that is not exploratory refuses a tree the manifest does not call
    clean, since such a record could not be tied to R.

    Raises
    ------
    RuntimeError
        If the tree is not clean and the run is not exploratory.
    FileExistsError
        If ``path`` exists.
    """
    from gcpsig.controls.runners._verdict import import_manifest

    manifest = import_manifest()
    if not manifest.get("clean") and config.exploratory_reason is None:
        raise RuntimeError("the code tree is not clean, so the record cannot be tied to R")
    doc = {
        **record,
        "provenance": {
            "import_manifest": manifest,
            "root_seed": config.root_seed,
            "streams": {name: dict(stream) for name, stream in STREAMS.items()},
            "seed_rule": SEED_RULE,
            "exploratory_reason": config.exploratory_reason,
        },
    }
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2, sort_keys=True, default=_jsonable)
    return doc


def _jsonable(value: object) -> object:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if hasattr(value, "value"):
        return value.value
    raise TypeError(f"cannot record {type(value).__name__}")
