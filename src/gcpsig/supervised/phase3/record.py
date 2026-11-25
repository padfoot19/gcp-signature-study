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
from, and a clean tree.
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
from gcpsig.supervised.phase3.reports import SIGNED_SHIFT_STREAM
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
#: The streams a Phase-3 run draws from beside the root seed, recorded with it.
STREAMS: Final[dict[str, int]] = {
    "test_c_label_permutation": LABEL_PERMUTATION_STREAM,
    "event_bootstrap": BOOTSTRAP_STREAM,
    "matching": MATCH_STREAM,
    "signed_shift": SIGNED_SHIFT_STREAM,
}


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
    (:func:`gcpsig.supervised.phase3.run.groups_for_test_c`).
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
    }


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
        If a block read another contrast, an index is missing or repeated, or a block's AUC count
        is not its range's.
    gcpsig.mmd.permutation.ProtocolViolationError
        If the blocks hold fewer than §6.1's B without the configuration's stated reason.
    """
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

    The provenance is the import manifest (:func:`gcpsig.controls.runners._verdict.import_manifest`)
    and the streams. A run that is not exploratory refuses a tree the manifest does not call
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
            "streams": dict(STREAMS),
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
