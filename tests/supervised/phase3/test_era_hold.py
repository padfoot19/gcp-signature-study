"""The era check's hold in Phase 3's real run, driven through ``scripts/study1_phase3_run.py``'s ``main``.

§7.8-D2 runs the era check after registration and before the first headline run, and §10 adopts
the era-augmented match mechanically if any epoch fails. A real ``prepare`` or ``record`` therefore
names the era check's verdict (``--era-verdict``) and is held, exiting 3 before the archive's first
read, unless the verdict is the registered check's on the freeze HEAD commits, at this commit, at
K's c and E, on the archive the freeze read; and when the verdict adopts the era match, every §4.5
match of the run is given the freeze's merged epochs.

Where a step stopped is read as in ``test_phase1_hold.py`` (``docs/testing_instructions.md`` §2.5):
the archive's first read (``build_archive_index``) raises :class:`_ReachedError`, so a refusal is an
exit before it and a release reaches it; the epochs handed on are read by a spy standing at
``prepare_phase3`` and at ``run_phase3``. The Phase-1 hold is released by a reproduced verdict at
``HEAD``, and the check that the archive is the cleaning that verdict names, which a real run meets
between the two holds, is stood in as passed (it has its own tests, ``test_phase1_hold.py``): the
freeze here reads no parquet, so the archive holds none for a cleaning record to list. Oracles: the hold's conditions as the amendment and §10 give them, one cell each, each
with the faithful verdict as its mirror; the freeze's merged epochs computed by hand.
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from gcpsig.controls import era_freeze as ef
from gcpsig.eventset.epochs import RosterEpochs
from tests.acquisition.phase1_days import HEAD, write_phase1_verdict
from tests.controls import era_records as er
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_phase3_run.py"
HOLD_REFUSED = 3
STEPS = ("prepare", "record")
#: The freeze's merged epochs when the verdict adopts the era match, by hand from er.PLAN.
MERGED = RosterEpochs(
    labels=("e00", er.REST),
    starts=(date(2000, 1, 1), date(2005, 1, 1)),
    last_day=date(2015, 12, 31),
)


def _driver() -> ModuleType:
    sys.modules.pop("study1_phase3_run_era", None)
    spec = importlib.util.spec_from_file_location("study1_phase3_run_era", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase3_run_era"] = module
    spec.loader.exec_module(module)
    return module


drv = _driver()


class _ReachedError(Exception):
    """Raised at the archive's first read: every hold before it let the run through."""


@dataclass
class Run:
    tmp: Path
    registered: Path
    phase1: Path
    freeze: bytes
    seen: dict[str, Any]

    def argv(self, step: str, *extra: str, era: Path | None = None) -> list[str]:
        return [
            step,
            "--processed",
            str(self.tmp / "processed"),
            "--registry",
            str(self.tmp / "registry.html"),
            "--registered",
            str(self.registered),
            "--out",
            str(self.tmp / "out"),
            "--real",
            "--phase1-verdict",
            str(self.phase1),
            *(["--era-verdict", str(era)] if era is not None else []),
            *extra,
        ]

    def verdict(self, name: str = "era_check.json", **kw: Any) -> Path:
        freeze = kw.pop("freeze", self.freeze)
        return er.write_era_verdict(self.tmp / "era" / name, freeze, git_commit=HEAD, **kw)


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    """K's values at E = 10 and c = 0.5, a releasing Phase-1 verdict, the freeze HEAD commits."""
    document = _document()
    document["era_check"] = {"epoch_count": er.EPOCH_COUNT}
    seen: dict[str, Any] = {}
    data = er.freeze_bytes()
    monkeypatch.setattr(drv, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(drv, "committed_freeze", lambda _repo: data)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: SimpleNamespace())
    monkeypatch.setattr(drv, "read_released_cleaning", lambda *_a, **_k: {})

    def reached(*_a: object, **_k: object) -> Any:
        raise _ReachedError

    monkeypatch.setattr(drv, "build_archive_index", reached)
    (tmp_path / "registry.html").write_bytes(b"<html>a registry stand-in</html>")
    return Run(
        tmp=tmp_path,
        registered=_written(document, tmp_path),
        phase1=write_phase1_verdict(tmp_path / "p1" / "phase1_reproduction.json", HEAD),
        freeze=data,
        seen=seen,
    )


def _exit_code(argv: list[str]) -> int:
    with pytest.raises(SystemExit) as stop:
        drv.main(argv)
    return stop.value.code if isinstance(stop.value.code, int) else 1


class TestAValidVerdictReleases:
    @pytest.mark.parametrize("step", STEPS)
    def test_a_passing_verdict_reaches_the_archive(self, run: Run, step: str) -> None:
        with pytest.raises(_ReachedError):
            drv.main(run.argv(step, era=run.verdict()))

    @pytest.mark.parametrize(
        ("failing", "epochs"), [((), None), (("e00",), MERGED)], ids=["passes", "adopts"]
    )
    def test_prepare_is_handed_the_merged_epochs_only_when_adopted(
        self,
        run: Run,
        monkeypatch: pytest.MonkeyPatch,
        failing: tuple[str, ...],
        epochs: RosterEpochs | None,
    ) -> None:
        handed: list[Any] = []

        def spy(*_a: object, **kw: Any) -> Any:
            handed.append(kw["era_epochs"])
            raise _ReachedError

        monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: SimpleNamespace())
        monkeypatch.setattr(drv, "prepare_phase3", spy)
        with pytest.raises(_ReachedError):
            drv.main(run.argv("prepare", era=run.verdict(failing=failing)))
        assert handed == [epochs]

    def test_record_hands_run_phase3_the_epochs_and_carries_the_verdict(
        self, run: Run, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        handed: dict[str, Any] = {}
        written: list[dict[str, Any]] = []
        monkeypatch.setattr(drv, "build_archive_index", lambda *_a, **_k: SimpleNamespace())

        def prepare(*_a: object, **kw: Any) -> Any:
            handed["prepare"] = kw["era_epochs"]
            return SimpleNamespace()

        def phase3(*_a: object, **kw: Any) -> dict[str, Any]:
            handed["run"] = kw["era_epochs"]
            return {"verdict": "inconclusive"}

        monkeypatch.setattr(drv, "prepare_phase3", prepare)
        monkeypatch.setattr(drv, "_test_c_contrasts", lambda _p: {"primary": SimpleNamespace()})
        monkeypatch.setattr(drv, "_unlike_prepare", lambda *_a: None)
        monkeypatch.setattr(drv, "_blocks", lambda _out, _name: [{}])
        monkeypatch.setattr(
            drv, "headline_test_c", lambda *_a: SimpleNamespace(full_signature_auc=0.5)
        )
        monkeypatch.setattr(drv.rec, "compose_label_permutation", lambda *_a, **_k: object())
        monkeypatch.setattr(drv, "run_phase3", phase3)
        monkeypatch.setattr(
            drv.rec, "write_phase3_record", lambda body, _path, **_k: written.append(body)
        )
        path = run.verdict(failing=("e00",))
        assert drv.main(run.argv("record", era=path)) == 0
        assert handed == {"prepare": MERGED, "run": MERGED}
        (body,) = written
        import hashlib

        assert body["era_check"]["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
        assert body["era_check"]["adopted"] is True
        assert body["era_check"]["freeze_sha256"] == ef.read_freeze(run.freeze).sha256


class TestAnInvalidVerdictHoldsTheRun:
    @pytest.mark.parametrize("step", STEPS)
    @pytest.mark.parametrize(
        "cell",
        [
            "none",
            "absent",
            "other-commit",
            "dry-run",
            "other-freeze",
            "no-committed-freeze",
            "archive",
            "c",
            "E",
            "E-not-ten",
            "decision",
        ],
    )
    def test_each_cell_exits_3_before_the_archive(
        self, run: Run, monkeypatch: pytest.MonkeyPatch, step: str, cell: str
    ) -> None:
        era: Path | None = run.verdict()
        if cell == "none":
            era = None
        elif cell == "absent":
            era = run.tmp / "era" / "nothing.json"
        elif cell == "other-commit":
            era = er.write_era_verdict(
                run.tmp / "era" / "other.json", run.freeze, git_commit="d" * 40
            )
        elif cell == "dry-run":
            era = run.verdict("dry.json", kind=ef.STAND_IN)
        elif cell == "other-freeze":
            era = run.verdict("other.json", freeze=er.freeze_bytes(parquet={"a.parquet": "9" * 64}))
        elif cell == "no-committed-freeze":

            def none(_repo: Path) -> bytes:
                raise FileNotFoundError("HEAD commits no configs/era_freeze.json")

            monkeypatch.setattr(drv, "committed_freeze", none)
        elif cell == "archive":
            (run.tmp / "processed").mkdir()
            (run.tmp / "processed" / "2001.parquet").write_bytes(b"not the frozen archive")
        elif cell == "c":
            era = run.verdict("c.json", c_phi=1.0)
        elif cell == "E":
            document = _document()
            document["era_check"] = {"epoch_count": er.EPOCH_COUNT - 1}
            run.registered = _written(document, run.tmp)
        elif cell == "E-not-ten":
            # The freeze and the run's file agree, at E = 9: E is ten by rule (amendment
            # 2026-12-08, seventh entry; review round 7's E guard).
            nine = er.freeze_bytes(**er.cut_at(9))
            monkeypatch.setattr(drv, "committed_freeze", lambda _repo: nine)
            era = run.verdict("nine.json", freeze=nine)
            document = _document()
            document["era_check"] = {"epoch_count": 9}
            run.registered = _written(document, run.tmp)
        elif cell == "decision":
            import json

            assert era is not None
            doc = json.loads(era.read_text())
            doc["result"]["check"]["adopt_era_augmented_match"] = True
            era.write_text(json.dumps(doc))
        assert _exit_code(run.argv(step, era=era)) == HOLD_REFUSED


class TestADryRun:
    @pytest.mark.parametrize("step", STEPS)
    def test_a_dry_run_takes_no_era_verdict(self, run: Run, step: str) -> None:
        argv = [
            step,
            "--processed",
            str(run.tmp / "processed"),
            "--registry",
            str(run.tmp / "registry.html"),
            "--registered",
            str(run.registered),
            "--out",
            str(run.tmp / "out"),
            "--synthetic-stand-in",
        ]
        with pytest.raises(_ReachedError):
            drv.main(argv)
        assert _exit_code([*argv, "--era-verdict", str(run.verdict())]) == 1
