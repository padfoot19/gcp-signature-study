"""The Phase-3 record's pieces: Test C's blocks, the contrast on disk, and the writer.

Oracles: the Phipson–Smyth count ``(1 + #{AUC_perm >= AUC_obs}) / (B + 1)`` on the blocks' AUCs in
index order (§6.3); the fingerprint's own inputs (any change to what Test C reads must change it);
and ``write_phase3_record``'s stated refusals.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import Phase3Config

DIM6 = sum(4**n for n in range(1, 7))
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=30,
    exploratory_reason="unit test",
)


def _contrast(seed: int = 0) -> ContrastFeatures:
    rng = np.random.default_rng(seed)
    events, baselines = rng.standard_normal((6, DIM6)), rng.standard_normal((24, DIM6))
    return ContrastFeatures(
        duration_seconds=900,
        tau=3,
        arm="primary",
        event_ids=tuple(range(6)),
        baseline_event_ids=tuple(i // 4 for i in range(24)),
        events=events,
        baselines=baselines,
        echo_event_rows=(0, 1),
        echo_baseline_rows=(0,),
        echo_events=events[:2],
        echo_baselines=baselines[:1],
    )


@cache
def _provenance() -> str:
    """This process's block provenance under :data:`CONFIG`, as JSON (each block reads a copy)."""
    return json.dumps(rec.block_provenance(CONFIG))


def _blocks(contrast: ContrastFeatures, aucs: np.ndarray, size: int = 10) -> list[dict[str, Any]]:
    fp = rec.contrast_fingerprint(contrast)
    return [
        {
            "fingerprint": fp,
            "arm": contrast.arm,
            "start": b.start,
            "stop": b.stop,
            "aucs": aucs[b.start : b.stop].tolist(),
            "provenance": json.loads(_provenance()),
        }
        for b in rec.permutation_blocks(aucs.size, size)
    ]


def test_the_blocks_cover_every_index_once_in_order() -> None:
    blocks = rec.permutation_blocks(10_000)
    assert len(blocks) == 100 and [k for b in blocks for k in b] == list(range(10_000))
    assert [len(b) for b in rec.permutation_blocks(25, 10)] == [10, 10, 5]
    with pytest.raises(ValueError):
        rec.permutation_blocks(0)


class TestComposing:
    def test_the_p_is_the_count_over_the_blocks(self) -> None:
        contrast = _contrast()
        aucs = np.linspace(0.40, 0.70, 30)
        p = rec.compose_label_permutation_p(
            _blocks(contrast, aucs)[::-1], contrast=contrast, observed_auc=0.62, config=CONFIG
        )
        assert p == (1 + int(np.sum(aucs >= 0.62))) / 31

    def test_the_interval_is_the_permutation_shift_of_the_same_aucs(self) -> None:
        """§6.3's interval (amendment 2026-11-19) from the blocks the p reads, in any order.
        Oracle: the amendment's definition, on the 30 AUCs directly."""
        contrast = _contrast()
        aucs = np.linspace(0.40, 0.70, 30)
        read = rec.compose_label_permutation(
            _blocks(contrast, aucs)[::-1], contrast=contrast, observed_auc=0.62, config=CONFIG
        )
        q_lo, q_hi = np.quantile(aucs, [0.025, 0.975])
        assert read.interval == (0.62 - (q_hi - 0.5), 0.62 - (q_lo - 0.5))
        assert read.p == rec.compose_label_permutation_p(
            _blocks(contrast, aucs), contrast=contrast, observed_auc=0.62, config=CONFIG
        )

    def test_another_contrast_a_gap_a_repeat_or_a_short_block_is_refused(self) -> None:
        contrast, aucs = _contrast(), np.linspace(0.4, 0.7, 30)
        blocks = _blocks(contrast, aucs)
        kw: dict[str, Any] = {"contrast": contrast, "observed_auc": 0.5, "config": CONFIG}
        for bad in (
            _blocks(_contrast(seed=1), aucs),
            blocks[:2],
            blocks + blocks[:1],
            [blocks[0], blocks[1], {**blocks[2], "aucs": blocks[2]["aucs"][:-1]}],
        ):
            with pytest.raises(ValueError):
                rec.compose_label_permutation_p(bad, **kw)

    def test_the_count_must_be_the_registered_b(self) -> None:
        contrast = _contrast()
        with pytest.raises(ValueError):
            rec.compose_label_permutation_p(
                _blocks(contrast, np.linspace(0.4, 0.7, 30)),
                contrast=contrast,
                observed_auc=0.5,
                config=replace(CONFIG, B=40),
            )


#: A Phase-3 configuration as K registers it: §6.1's B and no exploratory reason.
REGISTERED = replace(CONFIG, B=10_000, exploratory_reason=None)


class TestABlockIsDrawnUnderThisRunAndThisCode:
    """Round 1, seams S3. A block's fingerprint covers what Test C reads, not what drew its
    permutations; each block now carries its seeds and its process's import manifest, and the
    composer refuses one that is not this run's and this process's. Oracle: the composing
    process's own manifest (:func:`gcpsig.supervised.phase3.record.block_provenance`), against
    which each case changes one thing; each has a mirror that composes."""

    def _compose(self, change: Any = None) -> None:
        """Compose three blocks, the second's provenance changed by ``change``."""
        contrast = _contrast()
        blocks = _blocks(contrast, np.linspace(0.4, 0.7, 30))
        if change is not None:
            change(blocks[1]["provenance"])
        rec.compose_label_permutation(blocks, contrast=contrast, observed_auc=0.5, config=CONFIG)

    def test_blocks_with_this_processs_provenance_compose(self) -> None:
        self._compose()

    def test_a_block_drawn_under_other_seeds_is_refused(self) -> None:
        with pytest.raises(ValueError):
            self._compose(lambda p: p["seeds"].update(test_c_seed=CONFIG.test_c_seed + 1))
        with pytest.raises(ValueError):
            self._compose(lambda p: p["seeds"].update(root_seed=CONFIG.root_seed + 1))

    def test_a_block_drawn_by_other_code_is_refused(self) -> None:
        """One module at another blob: the block was drawn at another commit."""

        def moved(p: dict[str, Any]) -> None:
            files = p["import_manifest"]["files"]
            files["src/gcpsig/supervised/test_c.py"] = "0" * 40

        assert (
            "src/gcpsig/supervised/test_c.py"
            in json.loads(_provenance())["import_manifest"]["files"]
        )
        with pytest.raises(ValueError):
            self._compose(moved)

    def test_a_block_with_no_provenance_or_no_manifest_is_refused(self) -> None:
        with pytest.raises(ValueError):
            self._compose(lambda p: p.clear())
        with pytest.raises(ValueError):
            self._compose(lambda p: p["import_manifest"].update(files={}))

    @pytest.mark.parametrize("clean", [True, False])
    def test_a_registered_run_refuses_a_block_from_a_tree_that_was_not_clean(
        self, clean: bool
    ) -> None:
        """As the record itself is refused from such a tree (:func:`write_phase3_record`). An
        exploratory run, like this module's others, accepts it."""

        def mark(p: dict[str, Any]) -> None:
            p["seeds"] = {"test_c_seed": REGISTERED.test_c_seed, "root_seed": REGISTERED.root_seed}
            p["import_manifest"]["clean"] = clean

        contrast = _contrast()
        blocks = _blocks(contrast, np.linspace(0.4, 0.7, 10_000), size=1_000)
        for block in blocks:
            mark(block["provenance"])
        compose = rec.compose_label_permutation
        if clean:
            compose(blocks, contrast=contrast, observed_auc=0.5, config=REGISTERED)
        else:
            with pytest.raises(ValueError):
                compose(blocks, contrast=contrast, observed_auc=0.5, config=REGISTERED)
            # Exploratory: the same blocks compose.
            exploratory = replace(REGISTERED, exploratory_reason="unit test")
            compose(blocks, contrast=contrast, observed_auc=0.5, config=exploratory)


def test_the_record_names_every_stream_the_run_draws_from(tmp_path: Path) -> None:
    """Round 1, seams S2. Oracle: the stream tags ``src/gcpsig/supervised`` defines
    (``<NAME>_STREAM: Final[int] = ...``, read from the source, not typed here), each as often as
    it is defined: 7301 twice, the signed shift's ``(7301,)`` and the gate's ``(7301, k)``. Until
    round 1 the record listed four and left out the strata's 7401 and the gate's family; nor did
    it name the ``seed=None`` rule ``run.py`` said it names."""
    root = Path(rec.__file__).resolve().parents[1]
    pattern = re.compile(r"^[A-Z_]+_STREAM: Final\[int\] = ([0-9_]+)$", re.MULTILINE)
    defined = Counter(
        int(m.group(1).replace("_", ""))
        for path in sorted(root.rglob("*.py"))
        for m in pattern.finditer(path.read_text(encoding="utf-8"))
    )
    assert defined[7_301] == 2 and len(defined) == 5
    doc = rec.write_phase3_record({}, tmp_path / "r.json", config=CONFIG)
    on_disk = json.loads((tmp_path / "r.json").read_text())
    streams = on_disk["provenance"]["streams"]
    assert Counter(int(s["tag"]) for s in streams.values()) == defined
    assert all(str(s["spawn_key"]).startswith(f"({s['tag']},") for s in streams.values())
    assert on_disk["provenance"]["seed_rule"] == rec.SEED_RULE == doc["provenance"]["seed_rule"]
    assert "seed=None" in rec.SEED_RULE and "SeedSequence([RNG_SEED, n_e, n_b])" in rec.SEED_RULE


def test_the_fingerprint_follows_what_test_c_reads() -> None:
    base = _contrast()
    fp = rec.contrast_fingerprint(base)
    changed = [
        replace(base, events=base.events + 1e-12),
        replace(base, arm="out_of_bound_excluded"),
        replace(base, baseline_event_ids=tuple(reversed(base.baseline_event_ids))),
        replace(base, tau=15),
    ]
    assert all(rec.contrast_fingerprint(c) != fp for c in changed)
    # The echo rows are not what Test C reads, so they leave it alone.
    assert rec.contrast_fingerprint(replace(base, echo_event_rows=(0,))) == fp


def test_a_contrast_round_trips_and_is_written_once(tmp_path: Path) -> None:
    contrast = _contrast(seed=3)
    rec.save_contrast(contrast, tmp_path / "c.npz")
    back = rec.load_contrast(tmp_path / "c.npz")
    assert rec.contrast_fingerprint(back) == rec.contrast_fingerprint(contrast)
    assert (back.echo_event_rows, back.echo_baseline_rows) == (
        contrast.echo_event_rows,
        contrast.echo_baseline_rows,
    )
    with pytest.raises(FileExistsError):
        rec.save_contrast(contrast, tmp_path / "c.npz")


class TestTheWriter:
    def test_it_writes_its_provenance_once(self, tmp_path: Path) -> None:
        path = tmp_path / "r.json"
        doc = rec.write_phase3_record({"verdict": "inconclusive"}, path, config=CONFIG)
        on_disk = json.loads(path.read_text())
        assert on_disk["verdict"] == "inconclusive"
        assert on_disk["provenance"]["streams"] == rec.STREAMS == doc["provenance"]["streams"]
        assert on_disk["provenance"]["exploratory_reason"] == "unit test"
        with pytest.raises(FileExistsError):
            rec.write_phase3_record({}, path, config=CONFIG)

    def test_a_registered_run_refuses_a_tree_that_is_not_clean(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.controls.runners import _verdict

        monkeypatch.setattr(_verdict, "import_manifest", lambda: {"clean": False, "files": {}})
        registered = Phase3Config(
            c_phi=0.5,
            effect_threshold=1e-3,
            auc_floor=0.54,
            period_floor_keep=4.528e-6,
            period_floor_flip=7.403e-6,
            period_auc_floor=0.5241,
        )
        with pytest.raises(RuntimeError):
            rec.write_phase3_record({}, tmp_path / "r.json", config=registered)
        assert not (tmp_path / "r.json").exists()


def test_a_period_contrasts_blocks_permute_within_each_event() -> None:
    """Oracle: Test C's own grouped label permutation on the same rows."""
    from gcpsig.supervised.test_c import label_permutation_aucs

    rng = np.random.default_rng(31)
    dim = sum(4**n for n in range(1, 7))
    events, baselines = rng.standard_normal((12, dim)), rng.standard_normal((60, dim))
    contrast = ContrastFeatures(
        duration_seconds=900,
        tau=3,
        arm="period",
        event_ids=tuple(range(12)),
        baseline_event_ids=tuple(e for e in range(12) for _ in range(5)),
        events=events,
        baselines=baselines,
        echo_event_rows=(),
        echo_baseline_rows=(),
        echo_events=np.zeros((0, dim)),
        echo_baselines=np.zeros((0, dim)),
    )
    block = rec.run_permutation_block(contrast, CONFIG, range(0, 3))
    want = label_permutation_aucs(
        events[:, :1364],
        baselines[:, :1364],
        depth=5,
        seed=CONFIG.test_c_seed,
        permutations=range(0, 3),
        root_seed=CONFIG.root_seed,
        groups=(contrast.event_ids, contrast.baseline_event_ids),
    )
    assert block["aucs"] == [float(a) for a in want]
    assert block["arm"] == "period"
