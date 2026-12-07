"""Phase 3's ``record`` step, driven through ``scripts/study1_phase3_run.py``: what it refuses to write.

The Phase-3 record is written once (:func:`gcpsig.supervised.phase3.record.write_phase3_record` opens
it ``"x"``), so a Test C row the step left out could never be added later. Until round 1 (finding
K1) the step skipped a contrast with no blocks ("its row waits on them"), and an arm of §8 was
written with its Tests A and B and no C. §8 (amendment 2026-11-12, decision 3) has each arm re-run
Tests A, B and C, and amendment 2026-11-26 (second entry) both readings of each. The step now
refuses, writing nothing, unless the contrasts it prepares are the ones ``prepare`` saved
(``OUT/contrasts/fingerprints.json``) and each has its blocks.

Every step runs through the script's ``main``: ``prepare`` saves the contrasts and their
fingerprints, ``test-c-block`` writes each block, ``record`` composes them and writes. The archive and
the run are stood in (``build_archive_index``, ``prepare_phase3`` and ``run_phase3``), and so are
Test C's permutation AUCs (``label_permutation_aucs``), since the guards read which blocks exist and
what wrote them, not the AUCs. A refusal is exit 1 with no record written and ``run_phase3`` never
called; each has a mirror that writes the record (``docs/testing_instructions.md`` §2.5).

Oracles: the contrasts the stood-in ``prepare_phase3`` returns, each of which the protocol has the
record read (the headline's two readings, and both readings of each arm that ran); the
``--error-list`` each step was given; and, for what drew a block (round 1, seams S3), the
configuration and the code the ``record`` step itself runs.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.paths.features import N_CHANNELS
from gcpsig.paths.signature import truncated_signature_dim
from gcpsig.supervised.phase3.driver import NOT_RUN_ERROR_LIST
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import Phase3Config

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_phase3_run.py"
#: B = 20, one block: the guards read which blocks exist, not how many permutations they hold.
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=20,
    exploratory_reason="unit test",
)
WIDTH = truncated_signature_dim(N_CHANNELS, 5)
ARM = "out_of_bound_excluded"
#: The contrasts a run with the out-of-bound arm alone prepares; with the error-list arm too, two
#: more (:data:`WITH_ERROR_LIST`).
CONTRASTS = ("primary", "period", ARM, f"period_{ARM}")
WITH_ERROR_LIST = (*CONTRASTS, "error_list", "period_error_list")


def _driver() -> ModuleType:
    sys.modules.pop("study1_phase3_run_record", None)
    spec = importlib.util.spec_from_file_location("study1_phase3_run_record", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase3_run_record"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


def _contrast(arm: str, seed: int) -> ContrastFeatures:
    """A small contrast of six events and two baselines each; a period one is 900-s tiles."""
    rng = np.random.default_rng(seed)
    empty = np.zeros((0, WIDTH))
    return ContrastFeatures(
        duration_seconds=900,
        tau=3,
        arm=arm,
        event_ids=tuple(range(1, 7)),
        baseline_event_ids=tuple(e for e in range(1, 7) for _ in range(2)),
        events=rng.standard_normal((6, WIDTH)),
        baselines=rng.standard_normal((12, WIDTH)),
        echo_event_rows=(),
        echo_baseline_rows=(),
        echo_events=empty,
        echo_baselines=empty,
    )


def _prepared(error_list: bool) -> SimpleNamespace:
    """What ``prepare_phase3`` returns: the error-list arm run when its archive is given."""
    arms = (ARM, "error_list") if error_list else (ARM,)
    return SimpleNamespace(
        contrasts={900: _contrast("primary", 1)},
        period_test_c=_contrast("period", 2),
        arms={a: _contrast(a, 3 + i) for i, a in enumerate(arms)},
        period_arm_test_c={a: _contrast(f"period_{a}", 13 + i) for i, a in enumerate(arms)},
        not_run_arms={} if error_list else {"error_list": NOT_RUN_ERROR_LIST},
        refused_arms={},
    )


@dataclass
class World:
    tmp: Path
    #: What ``run_phase3`` was handed, each call: its Test C reads' names.
    ran: list[list[str]] = field(default_factory=list)

    @property
    def out(self) -> Path:
        return self.tmp / "out"

    @property
    def record(self) -> Path:
        return self.out / "phase3_record.json"

    def step(self, step: str, *, error_list: bool = False) -> int:
        """Run ``prepare`` or ``record`` as a dry run; return its exit status."""
        argv = [
            step,
            "--processed",
            str(self.tmp / "processed"),
            "--registry",
            str(self.tmp / "registry.html"),
            "--out",
            str(self.out),
            "--synthetic-stand-in",
            *(["--error-list", str(self.tmp / "error_list")] if error_list else []),
        ]
        return _status(argv)

    def blocks(self, *names: str) -> None:
        """Write each named contrast's one block through the script's ``test-c-block`` step."""
        for name in names:
            argv = ["test-c-block", "--contrast", name, "--index", "0", "--out", str(self.out)]
            assert _status(argv) == 0


def _status(argv: list[str]) -> int:
    try:
        code = drv.main(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 1
    return int(code)


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    built = World(tmp_path)
    (tmp_path / "registry.html").write_bytes(b"<html>a registry stand-in</html>")

    def prepare(*_a: object, error_list_dir: object = None, **_k: object) -> SimpleNamespace:
        return _prepared(error_list_dir is not None)

    def run(*_a: object, test_c_reads: dict[str, Any], **_k: object) -> dict[str, Any]:
        built.ran.append(sorted(test_c_reads))
        return {"verdict": "inconclusive"}

    def aucs(*_a: object, permutations: range, **_k: object) -> np.ndarray:
        return np.linspace(0.4, 0.6, len(permutations))

    monkeypatch.setattr(drv, "_config", lambda _path: CONFIG)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: SimpleNamespace())
    monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: SimpleNamespace())
    monkeypatch.setattr(drv, "prepare_phase3", prepare)
    monkeypatch.setattr(
        drv, "headline_test_c", lambda *_a: SimpleNamespace(full_signature_auc=0.55)
    )
    monkeypatch.setattr(drv.rec, "label_permutation_aucs", aucs)
    monkeypatch.setattr(drv, "run_phase3", run)
    return built


class TestEveryContrastIsComposedBeforeTheRecord:
    def test_every_contrast_with_its_blocks_is_composed_and_the_record_written(
        self, world: World
    ) -> None:
        """The mirror: every contrast ``prepare`` saved has its block, and the record is written
        with all four composed."""
        assert world.step("prepare") == 0
        saved = json.loads((world.out / "contrasts" / "fingerprints.json").read_text())
        assert sorted(saved["fingerprints"]) == sorted(CONTRASTS)
        world.blocks(*CONTRASTS)
        assert world.step("record") == 0
        assert world.ran == [sorted(CONTRASTS)]
        assert json.loads(world.record.read_text())["verdict"] == "inconclusive"

    @pytest.mark.parametrize("missing", CONTRASTS)
    def test_a_contrast_with_no_blocks_refuses_the_record(self, world: World, missing: str) -> None:
        """An arm's central or period reading, or either of the headline's, with no block: the
        record is not written and the run is not read. Before round 1 the arm's two were skipped
        and the arm written with Tests A and B alone."""
        assert world.step("prepare") == 0
        world.blocks(*(name for name in CONTRASTS if name != missing))
        assert world.step("record") == 1
        assert not world.record.exists()
        assert world.ran == []


class TestTheRecordPreparesWhatPrepareSaved:
    def test_both_steps_given_the_error_list_write_the_record(self, world: World) -> None:
        """The mirror: both steps given the error-list arm's archive, and its two contrasts
        composed with the rest."""
        assert world.step("prepare", error_list=True) == 0
        world.blocks(*WITH_ERROR_LIST)
        assert world.step("record", error_list=True) == 0
        assert world.ran == [sorted(WITH_ERROR_LIST)]

    def test_a_record_not_given_the_error_list_prepare_was_is_refused(self, world: World) -> None:
        """``prepare`` ran the error-list arm and its blocks were computed; ``record``, not given its
        archive, would record the arm not run beside them. Every contrast it prepares has its
        blocks, so only the comparison with ``prepare``'s list sees it (seams S1's addendum)."""
        assert world.step("prepare", error_list=True) == 0
        world.blocks(*WITH_ERROR_LIST)
        assert world.step("record") == 1
        assert not world.record.exists()
        assert world.ran == []

    def test_a_record_given_the_error_list_prepare_was_not_is_refused(self, world: World) -> None:
        """The other direction: ``record`` runs an arm ``prepare`` recorded not run, whose blocks
        were never computed."""
        assert world.step("prepare") == 0
        world.blocks(*CONTRASTS)
        assert world.step("record", error_list=True) == 1
        assert not world.record.exists()

    def test_a_record_with_no_prepare_is_refused(self, world: World) -> None:
        """No ``fingerprints.json``: nothing says which contrasts the blocks were for."""
        assert world.step("record") == 1
        assert not world.record.exists()


class TestTheRecordComposesOnlyBlocksDrawnUnderItsOwnRunAndCode:
    """Round 1, seams S3: a block left in ``OUT/test_c/`` by an earlier run, or written outside the
    job script, is skipped by ``test-c-block`` as already recorded, and its fingerprint covers what
    Test C reads, not what drew it. The mirror is
    :meth:`TestEveryContrastIsComposedBeforeTheRecord.test_every_contrast_with_its_blocks_is_composed_and_the_record_written`."""

    def test_a_block_written_under_another_config_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """One contrast's block drawn under another Test C seed: the fingerprint matches, so
        until round 1 it composed, and its p and interval moved."""
        assert world.step("prepare") == 0
        world.blocks(*CONTRASTS[:-1])
        monkeypatch.setattr(drv, "_config", lambda _path: replace(CONFIG, test_c_seed=7))
        world.blocks(CONTRASTS[-1])
        monkeypatch.setattr(drv, "_config", lambda _path: CONFIG)
        assert world.step("record") == 1
        assert not world.record.exists()
        assert world.ran == []

    def test_a_block_written_by_another_commits_code_is_refused(self, world: World) -> None:
        """A block whose writer imported Test C at another blob: another commit's code."""
        assert world.step("prepare") == 0
        world.blocks(*CONTRASTS)
        path = world.out / "test_c" / ARM / "block_0000.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        files = doc["provenance"]["import_manifest"]["files"]
        assert files["src/gcpsig/supervised/test_c.py"] != "0" * 40
        files["src/gcpsig/supervised/test_c.py"] = "0" * 40
        path.write_text(json.dumps(doc), encoding="utf-8")
        assert world.step("record") == 1
        assert not world.record.exists()
        assert world.ran == []
