"""The main-set outcome composer: its readers, its audits, the report, and its driver.

The inputs are real runs' records, or written by the drivers' own writers
(``tests/supervised/main_set_records.py`` says which, and what the Phase-3 body rests on): Phase 4's
verdicts by its driver on a substituted scan, Phase 5's record by its driver on a pseudo-archive,
Phase 1's verdict in its own form. One scratch repository holds R, so R, K and the import tie are
read by git itself, as the driver reads them.

Oracles, by part:

- **the outcome**: §7.4/§7.7's assembly (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`)
  on inputs typed here from the records' own fields, with the three zones distinct so that a swap
  is seen; and §7.4's text for the named outcomes the cells reach;
- **Outcome 13's reading**: amendment 2026-11-28 (third entry), its mapping quoted where a test
  turns on it, the zones from §7.1's thresholds;
- **the lag reading**: §7.8-C2's two conjuncts, computed here from the readout;
- **the guards**: one change each, every one a single audit's, so a deleted check lets its change
  through; and, through the driver's entry point, the exit status of each kind of refusal with the
  unchanged inputs' report as the mirror.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import gcpsig.supervised.main_set_outcome as mso
from gcpsig.acquisition.phase1_run import Phase1HoldError
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.controls.phase4_run import CLONE_VERDICT_FILE, VERDICT_FILE
from gcpsig.controls.runners.lock_record import (
    CalibrationLockRecord,
    VerdictFileEntry,
    lock_record_text,
)
from gcpsig.controls.synthetic import PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.network import phase5_run as p5
from gcpsig.registered import RegisteredValues, load_registered
from gcpsig.supervised.combination import Verdict, Zone, zone_of
from gcpsig.supervised.ledger import EntryState
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.lock_in_demotions import read_lock_in_demotions, write_lock_in_demotions
from gcpsig.supervised.outcome import (
    BaseOutcome,
    GenuinenessGate,
    LockInStanding,
    OutcomeInputs,
    Phase5Resolution,
    assemble_reported_outcome,
)
from gcpsig.supervised.phase3.driver import admit_archive_run
from gcpsig.supervised.phase3.period import prepare_period_blocks
from gcpsig.supervised.phase3.run import Phase3Config
from tests.acquisition.phase1_days import phase1_envelope
from tests.controls.test_phase4_run_driver import Setup, _run_all, drv, setup  # noqa: F401
from tests.network.test_phase5_run import EVENTS, LAST, _event, _WithExtremes
from tests.network.test_phase5_run import FIRST as P5_FIRST
from tests.supervised import main_set_records as recs
from tests.test_registered import _document, _written

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_outcome.py"


def _load_script() -> Any:
    sys.modules.pop("study1_outcome", None)
    spec = importlib.util.spec_from_file_location("study1_outcome", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_outcome"] = module
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _git(repo: Path, *args: str) -> str:
    ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
    return subprocess.run(
        ["git", *ident, *args], cwd=repo, capture_output=True, text=True, check=True
    ).stdout.strip()


# ------------------------------------------------------------------------------------ fixtures


@dataclass
class Repo:
    """A scratch repository whose one commit is R, and R's blobs for the modules the runs import."""

    path: Path
    registration: str
    blobs: dict[str, str]


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Repo:
    path = tmp_path_factory.mktemp("repo")
    for rel, text in (
        ("src/gcpsig/__init__.py", "a = 1\n"),
        ("src/gcpsig/supervised/outcome.py", "b = 1\n"),
    ):
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    _git(path, "init", "-q")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "R")
    head = _git(path, "rev-parse", "HEAD")
    blobs = {
        rel: _git(path, "rev-parse", f"{head}:{rel}")
        for rel in ("src/gcpsig/__init__.py", "src/gcpsig/supervised/outcome.py")
    }
    return Repo(path, head, blobs)


@pytest.fixture(scope="module")
def phase5_dry(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The real Phase-5 driver's record on the pseudo-archive of ``tests/network/test_phase5_run.py``:
    a dry run, at that suite's exploratory configuration."""
    archive = tmp_path_factory.mktemp("processed")
    offline = np.ones((86_400, 4), dtype=bool)
    offline[3_600:18_000] = False
    offline[:, 3] = False
    PseudoArchiveEmitter(out_dir=archive, egg_ids=(1, 2, 3, 4), offline=offline).emit(
        P5_FIRST, LAST, _WithExtremes(), seed=11
    )
    registry = EventRegistry(events=tuple(_event(*e) for e in EVENTS))
    index = build_archive_index(archive, P5_FIRST, LAST)
    config = p5.Phase5Config(
        effect_floor=1e-3,
        period_floor=1.437e-3,
        B=99,
        bootstrap_resamples=99,
        null_draws=30,
        exploratory_reason="a composer fixture",
    )
    blocks = prepare_period_blocks(
        archive,
        registry,
        [i + 1 for i, _, _ in EVENTS],
        index=index,
        first_day=P5_FIRST,
        last_day=LAST,
        tau=3,
    )
    prepared = p5.prepare_phase5(
        registry, blocks, index=index, first_day=P5_FIRST, last_day=LAST, config=config
    )
    result = p5.run_phase5_on_archive(prepared, config, archive, error_list_dir=archive)
    path = tmp_path_factory.mktemp("p5") / "phase5_record.json"
    body = {
        **p5.phase5_record(result, prepared),
        "synthetic_stand_in": True,
        "phase1_verdict": None,
    }
    p5.write_phase5_record(body, path, config=config)
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return recs.with_phase5_exploratory(doc, result)


@dataclass
class Gate:
    """A LockInDemotions as the gate writes one: 7, 9 and 10 unreachable, and what is demoted."""

    lock_in_permitted: bool = True
    demoted: Mapping[int, tuple[str, ...]] = field(default_factory=dict)

    @property
    def reachable_outcomes(self) -> dict[int, bool]:
        return {o: True for o in range(1, 14) if o not in self.unreachable_outcomes}

    @property
    def unreachable_outcomes(self) -> dict[int, list[str]]:
        held = {o: ["not yet implementable at the gate"] for o in (7, 9, 10)}
        held.update({o: [f"{', '.join(keys)} failed"] for o, keys in self.demoted.items()})
        return held

    @property
    def demoted_by(self) -> dict[int, tuple[str, ...]]:
        return dict(self.demoted)


@dataclass
class World:
    """Every input of one composition, on disk, and how to change one."""

    repo: Repo
    tmp: Path
    registered_path: Path
    registered: RegisteredValues
    lock_record: Path
    demotions: Path
    prereg: Path
    phase1: Path
    phase3: Path
    phase4: Path
    phase4_clone: Path
    phase5: Path
    phase4_setup: Setup
    out: Path

    def edit(self, name: str, change: Callable[[dict[str, Any]], Any]) -> None:
        """Change one input on disk. Phase 1's verdict is named by Phases 3 and 5 by its sha256,
        so an edit to it re-points theirs, and only the change made is a change."""
        path: Path = getattr(self, name)
        doc = json.loads(path.read_text(encoding="utf-8"))
        change(doc)
        path.write_text(json.dumps(doc, indent=2, sort_keys=True))
        if name == "phase1":
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            for run in ("phase3", "phase5"):
                self.edit(run, lambda d: d["phase1_verdict"].update(sha256=sha))

    def inputs(self, *, gate: Gate | None = None) -> mso.MainSetInputs:
        lock_in = (
            read_lock_in_demotions(
                self.demotions, registration=self.repo.registration, lock_record=self.lock_record
            )
            if gate is None
            else gate
        )
        return mso.MainSetInputs(
            phase1=mso.InputDocument.read(self.phase1),
            phase3=mso.InputDocument.read(self.phase3),
            phase4=mso.InputDocument.read(self.phase4),
            phase4_clone=mso.InputDocument.read(self.phase4_clone),
            phase5=mso.InputDocument.read(self.phase5),
            lock_in=lock_in,
            registered=self.registered,
            registration=self.repo.registration,
            calibration=None,
            blobs_at_r=self.repo.blobs,
        )

    def argv(self) -> list[str]:
        return [
            "--phase1-verdict", str(self.phase1),
            "--phase3-record", str(self.phase3),
            "--phase4-verdict", str(self.phase4),
            "--phase4-clone-verdict", str(self.phase4_clone),
            "--phase5-record", str(self.phase5),
            "--demotions", str(self.demotions),
            "--out", str(self.out),
            "--repo", str(self.repo.path),
            "--prereg", str(self.prereg),
            "--registered", str(self.registered_path),
            "--lock-record", str(self.lock_record),
        ]  # fmt: skip

    def rewrite_phase3(self, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
        """Replace the Phase-3 record with one whose body is :func:`recs.phase3_body`'s at ``body``."""
        self.phase3.unlink()
        _phase3(self, monkeypatch, **body)

    def write_gate(self, gate: Gate) -> None:
        self.demotions.unlink()
        write_lock_in_demotions(
            gate,
            self.demotions,
            registration=self.repo.registration,
            lock_record_sha256=hashlib.sha256(self.lock_record.read_bytes()).hexdigest(),
        )


def _phase1_seen(world: World) -> dict[str, Any]:
    seen = admit_archive_run(
        world.phase1, synthetic_stand_in=False, git_head=world.repo.registration
    )
    assert seen is not None
    return seen


def _phase3(world: World, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
    config = Phase3Config.from_registered(world.registered)
    period_events = tuple(json.loads(world.phase5.read_text())["period_events"])
    defaults: dict[str, Any] = {"period_events": period_events}
    recs.write_phase3_record(
        recs.phase3_body(config=config, **{**defaults, **body}),
        world.phase3,
        config=config,
        commit=world.repo.registration,
        phase1_seen=_phase1_seen(world),
        manifest=recs.tie_manifest(world.repo.blobs),
        monkeypatch=monkeypatch,
    )


@pytest.fixture
def world(
    repo: Repo,
    phase5_dry: dict[str, Any],
    setup: Setup,  # noqa: F811 -- Phase 4's real driver, its pins on its own fixture span
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> World:
    r = repo.registration
    manifest = recs.tie_manifest(repo.blobs)
    # K's registered values, tied to R, its Phase-5 floor the fixture run's (1e-3) and its period
    # floor the document's 1.437e-3, the run's too.
    document = _document()
    document["registration_commit"] = r
    document["floors"]["phase5_joint_rbf"] = 1e-3
    registered_path = _written(document, tmp_path)
    registered = load_registered(registered_path)
    lock_record = tmp_path / "k" / "calibration_lock_record.yaml"
    lock_record.parent.mkdir()
    lock_record.write_text(
        lock_record_text(
            CalibrationLockRecord(r, (VerdictFileEntry("v.json", "control", "0" * 64, 1, r),))
        )
    )
    demotions = tmp_path / "lock_in_demotions.json"
    write_lock_in_demotions(
        Gate(),
        demotions,
        registration=r,
        lock_record_sha256=hashlib.sha256(lock_record.read_bytes()).hexdigest(),
    )
    prereg = tmp_path / "pre_registration.md"
    prereg.write_text(f"# P\n\n**Companion code:** the registration commit R `{r}`\n\n---\n")
    # Phase 1's verdict at R, with the manifest every verdict carries.
    phase1 = recs.write_json(
        tmp_path / "p1" / "phase1_reproduction.json",
        {**phase1_envelope(r), "import_manifest": manifest},
    )
    # Phase 4's real driver at R, released on that verdict.
    monkeypatch.setattr(drv, "start_state", lambda _driver: r)
    setup.phase1_verdict.write_bytes(phase1.read_bytes())
    _run_all(setup)
    for path in (setup.out / VERDICT_FILE, setup.clone_out / CLONE_VERDICT_FILE):
        doc = json.loads(path.read_text())
        doc["import_manifest"] = manifest
        path.write_text(json.dumps(doc))
    w = World(
        repo=repo,
        tmp=tmp_path,
        registered_path=registered_path,
        registered=registered,
        lock_record=lock_record,
        demotions=demotions,
        prereg=prereg,
        phase1=phase1,
        phase3=tmp_path / "p3" / "phase3_record.json",
        phase4=setup.out / VERDICT_FILE,
        phase4_clone=setup.clone_out / CLONE_VERDICT_FILE,
        phase5=tmp_path / "p5" / "phase5_record.json",
        phase4_setup=setup,
        out=tmp_path / "report",
    )
    w.phase3.parent.mkdir()
    recs.write_json(
        w.phase5,
        recs.realised_phase5(
            phase5_dry,
            config=asdict(p5.Phase5Config.from_registered(registered)),
            commit=r,
            phase1_seen=_phase1_seen(w),
            manifest=manifest,
        ),
    )
    _phase3(w, monkeypatch)
    monkeypatch.setattr(script, "start_state", lambda _driver: r)
    monkeypatch.setattr(script, "unmoved", lambda _commit, _driver: None)
    return w


# ------------------------------------------------------------------------------ the assembly


def _typed_inputs(world: World) -> OutcomeInputs:
    """The assembly's inputs typed here from the records' own fields, read by hand."""
    p3 = json.loads(world.phase3.read_text())
    p4 = json.loads(world.phase4.read_text())
    p5doc = json.loads(world.phase5.read_text())
    p = p4["result"]["aggregate"]["headline"]["p_value"]
    q = p4["result"]["structure_q"]
    return OutcomeInputs(
        verdict=Verdict(p3["verdict"]),
        test_a_zone=Zone(p3["zones"]["A"]),
        test_b_zone=Zone(p3["zones"]["B"]),
        test_c_zone=Zone(p3["zones"]["C"]),
        locus=None if p3["locus"] is None else LevelLocus(p3["locus"]),
        phase4_enrichment=p < 0.01,
        phase4_event_independent_anomalies=p >= 0.01 and q > 18.42,
        phase5=Phase5Resolution(p5doc["primary"]["zone"]["resolution"]),
        genuineness_gate=GenuinenessGate(p3["gate"]["verdict"]),
        phase1_integrity_reproduced=True,
    )


class TestTheOutcome:
    @pytest.mark.parametrize(
        ("zones", "verdict", "robust", "locus", "gate"),
        [
            (("indeterminate", "clean_null", "marginal"), "inconclusive", False, None, "survived"),
            (
                ("clean_rejection", "marginal", "indeterminate"),
                "suggestive_confirmation",
                True,
                "correlation",
                "survived",
            ),
            (
                ("clean_rejection", "clean_rejection", "clean_null"),
                "strong_rejection",
                True,
                "directional",
                "triggered",
            ),
        ],
    )
    def test_the_report_assembles_the_outcome_from_the_records_own_fields(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        zones: tuple[str, str, str],
        verdict: str,
        robust: bool,
        locus: str | None,
        gate: str,
    ) -> None:
        """Each cell's verdict is §7.2's of its zones; the report's outcome is the assembly's on the
        records' fields, and its zones the record's, in their places."""
        world.rewrite_phase3(
            monkeypatch,
            zones=zones,
            verdict=verdict,
            window_robust=robust,
            locus=locus,
            gate=gate,
        )
        report = mso.compose_outcome_report(world.inputs())
        expected = assemble_reported_outcome(_typed_inputs(world), Gate())
        assert report["outcome"] == mso.reported_outcome_report(expected)
        assert report["phase3"]["zones"] == dict(zip("ABC", zones, strict=True))
        assert report["phase3"]["locus"] == locus

    def test_a_triggered_gate_on_a_rejection_reads_outcome_7(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§7.7: the §6.8.6 gate runs first on a rejection surviving Test D and, when it triggers,
        gives Outcome 7; the gate holds 7 unreachable with no control named, so its standing is
        undetermined (§10 reads only a demotion)."""
        world.rewrite_phase3(
            monkeypatch,
            zones=("clean_rejection", "clean_rejection", "clean_null"),
            verdict="strong_rejection",
            window_robust=True,
            locus="correlation",
            gate="triggered",
        )
        outcome = mso.compose_outcome_report(world.inputs())["outcome"]
        assert outcome["outcome"] == BaseOutcome.INSTRUMENTAL_CONFOUNDS.value
        assert outcome["standing"] == LockInStanding.UNDETERMINED.value

    def test_a_full_null_reads_outcome_2_confirmatory(self, world: World) -> None:
        """§7.4 Outcome 2: all three tests clean null, Phase 4 not enriched, and Q under its band
        (the substituted scan's Q is 7.18), Phase 1 reproduced; Phase 5 at B = 99 cannot reach a
        clean rejection (its smallest p is 0.01)."""
        typed = _typed_inputs(world)
        assert (typed.test_a_zone, typed.test_b_zone, typed.test_c_zone) == (Zone.CLEAN_NULL,) * 3
        assert typed.phase4_enrichment is False
        assert typed.phase4_event_independent_anomalies is False
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["outcome"] == BaseOutcome.FULL_NULL.value
        assert outcome["standing"] == LockInStanding.CONFIRMATORY.value
        assert report["outcome_13_reading"]["reported"] is False

    def test_a_demoted_outcome_is_exploratory_and_a_ledger_entry(self, world: World) -> None:
        """§10's first bullet: the outcome is reported as exploratory, naming the failed control,
        and §12.1 counts it (amendment 2026-11-28, sixth entry)."""
        base = mso.compose_outcome_report(world.inputs())["outcome"]["outcome"]
        gate = Gate(demoted={base: ("phase4_anomaly_scan",)})
        world.write_gate(gate)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == base  # the routing is unchanged
        assert report["outcome"]["standing"] == LockInStanding.EXPLORATORY.value
        assert report["outcome"]["demoted_by"] == ["phase4_anomaly_scan"]
        demoted = [e for e in report["ledger"]["entries"] if e["key"] == f"outcome_{base}"]
        assert len(demoted) == 1 and demoted[0]["demoted_by"] == ["phase4_anomaly_scan"]

    def test_the_gate_s_demotions_are_read_from_the_k_step_s_file(self, world: World) -> None:
        """Through the file, not the object: a demotion written there reaches the report."""
        base = mso.compose_outcome_report(world.inputs())["outcome"]["outcome"]
        world.write_gate(Gate(demoted={base: ("xor_ablation",)}))
        assert script.main(world.argv()) == 0
        written = json.loads((world.out / mso.OUTCOME_REPORT_FILE).read_text())
        assert written["outcome"]["demoted_by"] == ["xor_ablation"]


def _phase5_relational(world: World) -> None:
    """Phase 5's carrying reading in the clean-rejection zone, its zone written to match: p under
    0.005 and the statistic over its floor (§7.1)."""

    def change(d: dict[str, Any]) -> None:
        reading, zone = d["primary"]["reading"], d["primary"]["zone"]
        reading.update(p=0.001, statistic=1.0)
        zone.update(
            zone="clean_rejection",
            p_value=0.001,
            joint_mmd2=1.0,
            effect_floor=reading["floor"],
            resolution="relational",
        )

    world.edit("phase5", change)


class TestASection75Pattern:
    def test_outcomes_8_and_13_together_are_a_mixed_pattern_with_both_readings(
        self, world: World
    ) -> None:
        """§7.4's preamble and Outcome 13 as amended 2026-11-13 (second entry): a pattern
        satisfying both Outcome 8 (Test A null, Phase 5 relational) and Outcome 13 (Phase 4
        enriched) is reported under §7.5 as a mixed pattern with both readings stated; a control
        demoting 8 is stated beside it and counted in the ledger (amendment 2026-11-28, seventh
        entry), and Outcome 13's reading is reported."""
        _phase5_relational(world)
        _enriched(world)
        world.write_gate(Gate(demoted={8: ("generator_iv",)}))
        report = mso.compose_outcome_report(world.inputs())
        outcome = report["outcome"]
        assert outcome["outcome"] is None
        assert outcome["section_7_5_label"] == "mixed patterns"
        assert outcome["satisfied_outcomes"] == [8, 13]
        assert outcome["standing"] == LockInStanding.NO_NAMED_OUTCOME.value
        readings = {r["outcome"]: r for r in outcome["section_7_5_readings"]}
        assert readings[8]["demoted_by"] == ["generator_iv"] and readings[13]["demoted_by"] == []
        assert report["outcome_13_reading"]["reported"] is True
        keys = {e["key"] for e in report["ledger"]["entries"]}
        assert "outcome_8" in keys and "outcome_13" not in keys
        assert report["phase5"]["resolution"] == "relational"


# --------------------------------------------------------------------------- Outcome 13's reading


def _enriched(world: World) -> None:
    """Phase 4 enriched: the headline's p below 0.01, the zone, the flag and Outcome 5 to match,
    and the two rules' p with ``full`` the smaller."""

    def change(d: dict[str, Any]) -> None:
        headline = d["result"]["aggregate"]["headline"]
        headline.update(p_value=0.001, significant=True)
        headline["full"]["p_value"] = 0.0006
        headline["central"]["p_value"] = 0.02
        d["result"].update(verdict_zone="enriched", event_independent_anomalies=False)

    world.edit("phase4", change)


class TestOutcome13sReading:
    """Amendment 2026-11-28 (third entry): "marginal reads (b); clean null reads (a);
    indeterminate, or the tension cell, reads that the design cannot tell. An event set with no
    period reading reads that the design cannot tell." The report states which Phase-4 rule carried."""

    @pytest.mark.parametrize(
        ("p", "interval", "zone", "reading"),
        [
            (0.03, (1e-6, 3e-6), Zone.MARGINAL, mso.OUTCOME_13_SPREAD_EFFECT),
            (0.6, (-2e-6, 1e-6), Zone.CLEAN_NULL, mso.OUTCOME_13_ARCHIVE_STRUCTURE),
            (0.1, (-2e-6, 1e-6), Zone.INDETERMINATE, mso.OUTCOME_13_CANNOT_TELL),
            (0.6, (1e-7, 1e-6), Zone.POWER_ESTIMATION_TENSION, mso.OUTCOME_13_CANNOT_TELL),
        ],
    )
    def test_the_period_reading_alone_decides(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        p: float,
        interval: tuple[float, float],
        zone: Zone,
        reading: str,
    ) -> None:
        world.rewrite_phase3(monkeypatch, period_p=p, period_interval=interval)
        _enriched(world)
        report = mso.compose_outcome_report(world.inputs())
        assert report["outcome"]["outcome"] == BaseOutcome.LABEL_FREE_ENRICHMENT.value
        o13 = report["outcome_13_reading"]
        assert o13["reading"] == reading
        assert o13["period_reading"]["zone"] == zone.value
        assert o13["phase4_carrying_rule"] == "full"
        # §7.1 read here: the period reading alone, against the carrying half's own floor.
        floor = world.registered.floors.period_keep
        assert o13["period_reading"]["floor"] == floor
        assert (
            zone_of(
                p,
                effect_exceeds_threshold=-1e-6 > floor,
                effect_ci_excludes_null=interval[0] > 0.0,
            )
            is zone
        )

    def test_the_carrying_half_s_floor_is_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A sign-flipping half carrying is read against its own floor (§9.2's period_flip)."""
        world.rewrite_phase3(monkeypatch, period_half="flip", period_p=0.6)
        _enriched(world)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["period_reading"]["floor"] == world.registered.floors.period_flip
        assert o13["period_reading"]["carrying_half"] == "flip"

    def test_an_event_set_with_no_period_reading_cannot_tell(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No period events in Phase 3 or Phase 5: the design cannot tell."""
        world.edit("phase5", lambda d: d.update(period_events=[]))
        world.rewrite_phase3(monkeypatch, period_events=())
        _enriched(world)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["reading"] == mso.OUTCOME_13_CANNOT_TELL
        assert o13["period_reading"]["zone"] is None

    @pytest.mark.parametrize(
        ("full", "central", "rule"), [(0.02, 0.0006, "central"), (0.004, 0.004, "both")]
    )
    def test_the_phase4_rule_that_carried_is_the_smaller_p(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        full: float,
        central: float,
        rule: str,
    ) -> None:
        """§6.6's min-p reads the smaller of the two rules' p at the calendar."""
        world.rewrite_phase3(monkeypatch, period_p=0.6)
        _enriched(world)

        def rules(d: dict[str, Any]) -> None:
            headline = d["result"]["aggregate"]["headline"]
            headline["full"]["p_value"] = full
            headline["central"]["p_value"] = central

        world.edit("phase4", rules)
        o13 = mso.compose_outcome_report(world.inputs())["outcome_13_reading"]
        assert o13["phase4_carrying_rule"].startswith(rule)
        assert o13["phase4_rule_p"] == {"full": full, "central": central}


# ------------------------------------------------------------------------------- the lag reading


def _rejecting(world: World, monkeypatch: pytest.MonkeyPatch, **body: Any) -> None:
    """Test A and B clean rejections, Test C clean null, robust: §7.2's strong rejection, with the
    gate's verdict and §7.6's locus."""
    world.rewrite_phase3(
        monkeypatch,
        zones=("clean_rejection", "clean_rejection", "clean_null"),
        verdict="strong_rejection",
        window_robust=True,
        locus="correlation",
        gate="survived",
        **body,
    )


class TestTheLagReading:
    """§7.8-C2: FLAT if γ̂₁ > 1.96 SE(γ̂₁) and d > 1.96 SE(d); DECAYING if γ̂₁ is so resolved and
    d < −1.96 SE(d); UNRESOLVED otherwise, with d = γ̂₂ − γ̂₁/2."""

    @pytest.mark.parametrize(
        ("gammas", "reading"),
        [
            ((0.0, 1.0, 1.0), "flat"),  # d = 0.5, SE(d) = sqrt(0.01 + 0.0025) ≈ 0.112
            ((0.0, 1.0, 0.0), "decaying"),  # d = -0.5
            ((0.0, 1.0, 0.5), "unresolved"),  # d = 0
            ((0.0, 0.1, 1.0), "unresolved"),  # γ̂₁ = 0.1 is under 1.96 · 0.1
        ],
    )
    def test_the_reading_is_the_carrying_rules_readout(
        self,
        world: World,
        monkeypatch: pytest.MonkeyPatch,
        gammas: tuple[float, float, float],
        reading: str,
    ) -> None:
        covariance = [[0.01, 0.0, 0.0], [0.0, 0.01, 0.0], [0.0, 0.0, 0.01]]
        _rejecting(
            world,
            monkeypatch,
            lag_excess=dict(enumerate(gammas)),
            lag_covariance=covariance,
        )
        lag = mso.compose_outcome_report(world.inputs())["lag_reading"]
        assert lag["read"] is True and lag["reading"] == reading and lag["rule"] == "central"
        assert lag["gamma1_z"] == pytest.approx(gammas[1] / 0.1)
        assert lag["contrast"] == pytest.approx(gammas[2] - gammas[1] / 2)
        assert lag["lag_excess"]["0"] == gammas[0]

    def test_it_is_not_read_without_a_test_a_rejection(self, world: World) -> None:
        lag = mso.compose_outcome_report(world.inputs())["lag_reading"]
        assert lag["read"] is False


# ------------------------------------------------------------------- the gate, the arms, the ledger


class TestBesideTheOutcome:
    def test_each_axis_is_reported_with_its_reading(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.8.6: per axis, every subset's R_s and flag, the minima; an axis with no admissible
        subset reads non-triggering by construction, not survived."""
        _rejecting(world, monkeypatch)
        recorded = json.loads(world.phase3.read_text())["gate"]["axes"]
        gate = mso.compose_outcome_report(world.inputs())["genuineness_gate"]
        assert [{k: v for k, v in a.items() if k != "reads"} for a in gate["axes"]] == recorded
        by_axis = {a["axis"]: a for a in gate["axes"]}
        assert set(by_axis) == {"network_composition", "egg_identity", "temporal", "instrumental"}
        # The count tertiles are a third each: no subset of the composition axis is admissible.
        composition = by_axis["network_composition"]
        assert composition["status"] == "non_triggering_by_construction"
        assert composition["reads"].startswith("non-triggering by construction")
        assert by_axis["egg_identity"]["reads"] == "survived"
        assert gate["no_admissible_subset_on_any_axis"] is False

    def test_the_arms_are_one_counted_table_across_phases_3_and_5(self, world: World) -> None:
        """Appendix A's §8 row: every arm result in one table that states its count, outside the
        ledger. Phase 5's rows are read beside its primary's decision p."""
        p3 = json.loads(world.phase3.read_text())
        p5doc = json.loads(world.phase5.read_text())
        arms = mso.compose_outcome_report(world.inputs())["arms"]
        phase5_rows = [r for r in arms["rows"] if r["test"] == "Phase 5 joint"]
        assert arms["count"] == len(p3["arms"]["rows"]) + len(p5doc["arms"]) == len(arms["rows"])
        assert {r["arm"] for r in phase5_rows} == set(p5doc["arms"])
        headline = p5doc["primary"]["reading"]["p"]
        for row in phase5_rows:
            arm = p5doc["arms"][row["arm"]]["reading"]
            assert (row["p_value"], row["statistic"]) == (arm["p"], arm["statistic"])
            assert row["headline_p"] == headline
            agrees = (arm["p"] < 0.05) is (headline < 0.05)
            assert ("agrees" in row["reading"]) is agrees
        assert arms["not_run"]["phase4"] == mso.NOT_BUILT_PHASE4_ARMS
        assert arms["outside_the_ledger"] is True

    def test_the_report_states_phase_5_s_d2_and_1_over_ipr_per_arm(self, world: World) -> None:
        """The primary arm's D² and 1/IPR are the ledger's; §8's arms' are stated beside them,
        each its own record block's, outside the ledger as the arms are. The fixture's error-list
        arm reads the primary's archive, so one arm's p is moved first: the report must follow
        each arm's own block, not the primary's."""
        world.edit(
            "phase5",
            lambda d: d["arms"]["error_list"]["central"]["second_moment"].update(p=0.125),
        )
        doc = json.loads(world.phase5.read_text())
        block = mso.compose_outcome_report(world.inputs())["phase5"]
        assert "not_in_record" not in block

        def stated(central: dict[str, Any]) -> dict[str, float]:
            m, d = central["second_moment"], central["diagnostics"]
            return {
                "d2_p": m["p"],
                "d2_statistic": m["statistic"],
                "d2_event_mean": m["event_mean"],
                "d2_baseline_mean": m["baseline_mean"],
                "event_inverse_participation": d["event_inverse_participation"],
                "baseline_inverse_participation": d["baseline_inverse_participation"],
            }

        assert block["second_moment_and_diagnostics"] == stated(doc["primary"]["central"])
        arms = block["arms_second_moment_and_diagnostics"]
        assert set(arms) == set(doc["arms"]) == {"out_of_bound_excluded", "error_list"}
        for name, arm in doc["arms"].items():
            assert arms[name] == stated(arm["central"])
        assert arms["error_list"]["d2_p"] == 0.125 != block["second_moment_and_diagnostics"]["d2_p"]

    def test_a_record_without_d2_and_1_over_ipr_lists_both_not_run_with_the_reason(
        self, world: World
    ) -> None:
        def strip(d: dict[str, Any]) -> None:
            for where in [d["primary"], *d["arms"].values()]:
                for key in ("second_moment", "diagnostics"):
                    where["central"].pop(key)

        world.edit("phase5", strip)
        report = mso.compose_outcome_report(world.inputs())
        by_key = {e["key"]: e for e in report["ledger"]["entries"]}
        for key in ("d2", "inverse_ipr"):
            assert by_key[key]["state"] == EntryState.NOT_RUN.value
            assert by_key[key]["why_not_run"] == mso.NOT_RUN_PHASE5_LEDGER
        assert report["phase5"]["not_in_record"] == ["second_moment (D²)", "diagnostics (1/IPR)"]
        assert "second_moment_and_diagnostics" not in report["phase5"]

    def test_the_ledger_lists_every_entry_and_why_each_unrun_one_was_not_run(
        self, world: World
    ) -> None:
        ledger = mso.compose_outcome_report(world.inputs())["ledger"]
        by_key = {e["key"]: e for e in ledger["entries"]}
        assert ledger["total_entry_count"] == len(ledger["entries"]) == 11
        central = json.loads(world.phase5.read_text())["primary"]["central"]
        moment, diagnostics = central["second_moment"], central["diagnostics"]
        assert by_key["d2"]["state"] == by_key["inverse_ipr"]["state"] == "reported"
        assert by_key["d2"]["p_value"] == moment["p"]
        assert {s["name"]: s["value"] for s in by_key["d2"]["statistics"]} == {
            "MMD² (D² off-diagonal mean)": moment["statistic"],
            "event mean of the D² off-diagonal mean": moment["event_mean"],
            "baseline mean of the D² off-diagonal mean": moment["baseline_mean"],
        }
        assert by_key["inverse_ipr"]["p_value"] is None
        assert {s["name"]: s["value"] for s in by_key["inverse_ipr"]["statistics"]} == {
            "event mean of 1/IPR": diagnostics["event_inverse_participation"],
            "baseline mean of 1/IPR": diagnostics["baseline_inverse_participation"],
        }
        for key in ("day_of_week", "spectral_band"):
            assert by_key[key]["why_not_run"] == mso.NOT_RUN_BATTERY_LEDGER
        for key in ("local_time", "distance_decay"):
            assert by_key[key]["state"] == EntryState.OWED.value
            assert "why_not_run" not in by_key[key]
        assert ledger["count_is_complete"] is False

    def test_the_phase5_zone_is_reported_whichever_it_is(self, world: World) -> None:
        """§7.4's preamble: Phase 5's zone, p and joint-RBF MMD², whichever zone it is."""
        zone = json.loads(world.phase5.read_text())["primary"]["zone"]
        reported = mso.compose_outcome_report(world.inputs())["phase5"]
        assert {k: reported[k] for k in zone} == zone

    def test_the_clone_is_reported_beside_outcome_5(self, world: World) -> None:
        clone = json.loads(world.phase4_clone.read_text())
        reported = mso.compose_outcome_report(world.inputs())["phase4_clone"]
        assert reported["structure_q"] == clone["result"]["scan"]["structure_q"]
        assert reported["git_commit"] == world.repo.registration


# ------------------------------------------------------------------------------------ the guards


def _phase3_doc(world: World) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(world.phase3.read_text())
    return doc


#: One change each to the Phase-3 record, every one a single audit's.
_PHASE3_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_dry_run": lambda d: d.update(synthetic_stand_in=True),
    "the_string_False": lambda d: d.update(synthetic_stand_in="False"),
    "no_phase1_verdict": lambda d: d.update(phase1_verdict=None),
    "an_exploratory_run": lambda d: d["provenance"].update(exploratory_reason="a test"),
    "another_c": lambda d: d["config"].update(c_phi=1.0),
    "another_b": lambda d: d["config"].update(B=9_999),
    "a_float_b": lambda d: d["config"].update(B=10_000.0),
    "a_day_late": lambda d: d["span"].update(first_day="2000-01-02"),
    "a_day_short": lambda d: d["span"].update(last_day="2015-12-30"),
    "another_registry": lambda d: d["registry"].update(sha256="0" * 64),
    "a_verdict_off_its_zones": lambda d: d.update(verdict="inconclusive"),
    "a_locus_without_a_rejection": lambda d: d.update(locus="correlation"),
    "the_gate_on_another_rule": lambda d: d["gate"].update(rule="period"),
    "no_axes_parse": lambda d: d.update(zones={"A": "clean_null", "B": "clean_null"}),
}


class TestThePhase3Guards:
    def test_the_unchanged_record_reads(self, world: World) -> None:
        config = Phase3Config.from_registered(world.registered)
        assert mso.phase3_record_failures(_phase3_doc(world), config=config) == []

    @pytest.mark.parametrize("name", sorted(_PHASE3_ONE_CHANGE))
    def test_one_change_is_refused(self, world: World, name: str) -> None:
        doc = copy.deepcopy(_phase3_doc(world))
        _PHASE3_ONE_CHANGE[name](doc)
        config = Phase3Config.from_registered(world.registered)
        failures = mso.phase3_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase3_record(doc, config=config)

    def test_a_dry_run_record_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase3", lambda d: d.update(synthetic_stand_in=True))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


#: One change each to the Phase-5 record, every one a single audit's.
_PHASE5_ONE_CHANGE: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_dry_run": lambda d: d.update(synthetic_stand_in=True),
    "no_phase1_verdict": lambda d: d.update(phase1_verdict=None),
    "an_exploratory_run": lambda d: d["provenance"]["config"].update(exploratory_reason="x"),
    "another_b": lambda d: d["provenance"]["config"].update(B=99),
    "no_span": lambda d: d.pop("span"),
    "another_span": lambda d: d["span"].update(last_day="2014-12-31"),
    "no_registry": lambda d: d.pop("registry"),
    "another_registry": lambda d: d["registry"].update(sha256="0" * 64),
    "a_d2_block_outside_a_central_block": lambda d: d.update(
        second_moment=d["primary"]["central"]["second_moment"]
    ),
    "d2_without_1_over_ipr": lambda d: d["primary"]["central"].pop("diagnostics"),
    "an_arm_without_its_d2_and_1_over_ipr": lambda d: [
        d["arms"]["error_list"]["central"].pop(k) for k in ("second_moment", "diagnostics")
    ],
    # An extra field: only the exact-form check sees it, where a missing one also fails the read.
    "a_d2_block_of_another_form": lambda d: d["primary"]["central"]["second_moment"].update(
        n_events=3
    ),
    "a_d2_p_not_a_probability": lambda d: d["primary"]["central"]["second_moment"].update(p=1.5),
    # NaN, which JSON carries and float() accepts: only the finite check sees it.
    "a_1_over_ipr_not_a_number": lambda d: d["arms"]["out_of_bound_excluded"]["central"][
        "diagnostics"
    ].update(event_inverse_participation=float("nan")),
    "a_1_over_ipr_not_positive": lambda d: d["primary"]["central"]["diagnostics"].update(
        baseline_inverse_participation=0.0
    ),
    "a_zone_off_its_reading": lambda d: d["primary"]["reading"].update(
        p=0.001 if d["primary"]["reading"]["p"] >= 0.005 else 0.5
    ),
    # The carrying reading's floor and its zone's moved together off the registered floor, by an
    # amount that moves no zone: only the registered-floor check sees it.
    "another_floor": lambda d: (
        d["primary"]["reading"].update(floor=d["primary"]["reading"]["floor"] + 2**-30),
        d["primary"]["zone"].update(effect_floor=d["primary"]["reading"]["floor"]),
    ),
}


class TestThePhase5Guards:
    def test_the_unchanged_record_reads(self, world: World) -> None:
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        assert mso.phase5_record_failures(doc, config=config) == []
        reading = mso.read_phase5_record(doc, config=config)
        assert reading.zone.resolution.value == doc["primary"]["zone"]["resolution"]

    @pytest.mark.parametrize("name", sorted(_PHASE5_ONE_CHANGE))
    def test_one_change_is_refused(self, world: World, name: str) -> None:
        doc = json.loads(world.phase5.read_text())
        _PHASE5_ONE_CHANGE[name](doc)
        config = p5.Phase5Config.from_registered(world.registered)
        failures = mso.phase5_record_failures(doc, config=config)
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase5_record(doc, config=config)

    def test_period_events_not_phase_3_s_are_refused(self, world: World) -> None:
        world.edit("phase5", lambda d: d.update(period_events=d["period_events"][:-1]))
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase5"

    def test_a_d2_block_of_another_form_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase5", lambda d: d["primary"]["central"].update(second_moment={}))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_another_span_is_refused_through_the_driver(self, world: World) -> None:
        world.edit("phase5", lambda d: d["span"].update(first_day="2001-01-01"))
        assert script.main(world.argv()) == 1
        assert not world.out.exists()

    def test_d2_without_1_over_ipr_in_every_block_is_refused_not_read_as_not_run(
        self, world: World
    ) -> None:
        """Every central block carrying one of the two and not the other agrees across blocks, so
        only each block's own read sees it: it is refused, never read as not run."""
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        for where in [doc["primary"], *doc["arms"].values()]:
            where["central"].pop("diagnostics")
        assert len(mso.phase5_record_failures(doc, config=config)) == 1 + len(doc["arms"])
        with pytest.raises(mso.OutcomeInputError):
            mso.read_phase5_record(doc, config=config)

    def test_a_record_without_d2_and_1_over_ipr_anywhere_reads_them_as_not_run(
        self, world: World
    ) -> None:
        """The mirror of the refusals: a record whose driver writes neither block, in any central
        block (today's driver), is read, and the two are not run rather than refused."""
        config = p5.Phase5Config.from_registered(world.registered)
        doc = json.loads(world.phase5.read_text())
        for where in [doc["primary"], *doc["arms"].values()]:
            for key in ("second_moment", "diagnostics"):
                where["central"].pop(key)
        assert mso.phase5_record_failures(doc, config=config) == []
        reading = mso.read_phase5_record(doc, config=config)
        assert reading.ledger_values is None
        assert reading.arms_exploratory == {}


def _set_commit(world: World, name: str, commit: str) -> None:
    if name in ("phase3", "phase5"):
        world.edit(name, lambda d: d["phase1_verdict"].update(git_commit=commit))
    else:
        world.edit(name, lambda d: d.update(git_commit=commit))


class TestTheCommitAndTheTie:
    def test_the_inputs_name_one_commit_r(self, world: World) -> None:
        assert mso.commit_failures(world.inputs()) == []
        report = mso.compose_outcome_report(world.inputs())
        assert report["run_commit"] == report["registration_commit"] == world.repo.registration

    @pytest.mark.parametrize("name", ["phase1", "phase3", "phase4", "phase4_clone", "phase5"])
    def test_an_input_at_another_commit_is_refused(self, world: World, name: str) -> None:
        _set_commit(world, name, "d" * 40)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "inputs"

    def test_every_input_at_one_commit_that_is_not_r_is_refused(self, world: World) -> None:
        for name in ("phase1", "phase3", "phase4", "phase4_clone", "phase5"):
            _set_commit(world, name, "d" * 40)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures

    def test_k_is_allowed_where_it_exists(self, world: World) -> None:
        """The mirror of the above: one commit that is K, given K."""
        for name in ("phase1", "phase3", "phase4", "phase4_clone", "phase5"):
            _set_commit(world, name, "d" * 40)
        inputs = world.inputs()
        assert (
            mso.commit_failures(mso.MainSetInputs(**{**inputs.__dict__, "calibration": "d" * 40}))
            == []
        )

    @pytest.mark.parametrize("name", ["phase3", "phase5"])
    def test_a_run_released_on_another_phase1_verdict_is_refused(
        self, world: World, name: str
    ) -> None:
        world.edit(name, lambda d: d["phase1_verdict"].update(sha256="e" * 64))
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures

    @pytest.mark.parametrize("change", ["dirty", "moved", "missing"])
    @pytest.mark.parametrize("name", ["phase1", "phase3", "phase4", "phase4_clone", "phase5"])
    def test_a_manifest_not_tied_to_r_is_refused(
        self, world: World, name: str, change: str
    ) -> None:
        def edit(d: dict[str, Any]) -> None:
            manifest = (
                d["provenance"]["import_manifest"]
                if name in ("phase3", "phase5")
                else d["import_manifest"]
            )
            if change == "dirty":
                manifest["clean"] = False
            elif change == "moved":
                manifest["files"]["src/gcpsig/__init__.py"] = "f" * 40
            else:
                manifest["files"] = {}

        world.edit(name, edit)
        failures = mso.commit_failures(world.inputs())
        assert len(failures) == 1, failures

    def test_an_input_off_r_is_refused_through_the_driver(self, world: World) -> None:
        _set_commit(world, "phase4", "d" * 40)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()


class TestThePhase1Hold:
    def test_a_verdict_that_does_not_read_reproduced_holds_the_report(self, world: World) -> None:
        """The hold's refusal exits 3; every other refusal 1 (§2.6: told apart by status). The runs
        name the changed verdict, so only the hold refuses."""

        def not_reproduced(d: dict[str, Any]) -> None:
            d["result"]["reproduction"]["reproduced"] = False
            d["result"]["reproduction"]["pipeline"]["passed"] = False

        world.edit("phase1", not_reproduced)
        with pytest.raises(Phase1HoldError):
            mso.compose_outcome_report(world.inputs())
        assert script.main(world.argv()) == 3
        assert not world.out.exists()

    def test_a_reproduced_verdict_writes_the_report(self, world: World) -> None:
        """The mirror: the unchanged inputs give the report, written once and read back."""
        assert script.main(world.argv()) == 0
        path = world.out / mso.OUTCOME_REPORT_FILE
        written = json.loads(path.read_text())
        assert written["composer_commit"] == world.repo.registration
        assert (
            written["inputs"]["phase1"]["sha256"]
            == hashlib.sha256(world.phase1.read_bytes()).hexdigest()
        )
        assert script.main(world.argv()) == 2  # written once
        assert json.loads(path.read_text()) == written


class TestTheLock:
    def test_demotions_for_another_r_are_refused(self, world: World) -> None:
        doc = json.loads(world.demotions.read_text())
        doc["registration_commit"] = "c" * 40
        world.demotions.write_text(json.dumps(doc))
        assert script.main(world.argv()) == 1

    def test_demotions_for_another_lock_record_are_refused(self, world: World) -> None:
        world.lock_record.write_text(world.lock_record.read_text() + "# moved\n")
        assert script.main(world.argv()) == 1

    def test_registered_values_tied_to_another_r_are_refused(self, world: World) -> None:
        other = mso.MainSetInputs(**{**world.inputs().__dict__, "registration": "c" * 40})
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(other)
        assert refused.value.source == "lock_in"

    def test_a_draft_pre_registration_is_refused(self, world: World) -> None:
        world.prereg.write_text("# P\n\n**Companion code:** _R to be recorded_\n\n---\n")
        assert script.main(world.argv()) == 2

    def test_a_composer_at_neither_r_nor_k_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(script, "start_state", lambda _driver: "d" * 40)
        assert script.main(world.argv()) == 2
        assert not world.out.exists()

    def test_a_composer_whose_tree_is_not_clean_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def dirty(_driver: Path) -> str:
            raise RuntimeError("dirty")

        monkeypatch.setattr(script, "start_state", dirty)
        assert script.main(world.argv()) == 2


class TestThePhase4Inputs:
    def test_a_rule_p_that_is_not_a_probability_is_refused(self, world: World) -> None:
        """Outcome 13's reading reads the two rules' own p: a verdict without one is refused."""
        world.edit(
            "phase4", lambda d: d["result"]["aggregate"]["headline"]["full"].update(p_value=2.0)
        )
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4"

    def test_the_real_verdict_given_as_the_clone_s_is_refused(self, world: World) -> None:
        """The clone's input is read by the clone's reader: the real scan's verdict, at the same
        commit, is not the clone's."""
        world.phase4_clone.write_bytes(world.phase4.read_bytes())
        with pytest.raises(mso.OutcomeInputError) as refused:
            mso.compose_outcome_report(world.inputs())
        assert refused.value.source == "phase4_clone"


class TestTheReadingsRefuseWhatTheyCannotState:
    def test_a_period_reading_that_rejects_cleanly_beside_outcome_13_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-11-28 (third entry): within Outcome 13 the period reading alone "reads
        marginal, indeterminate or null at §7.1's zones, never a clean rejection". A record whose
        period reading does is inconsistent, and is not read as one of the three. Mirror: the
        marginal cell of ``TestOutcome13sReading``."""
        world.rewrite_phase3(
            monkeypatch, period_p=0.001, period_statistic=1.0, period_interval=(0.5, 1.5)
        )
        _enriched(world)
        with pytest.raises(ValueError):
            mso.compose_outcome_report(world.inputs())

    def test_an_unrun_ledger_entry_with_no_known_reason_is_refused(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reasons = {k: v for k, v in mso._NOT_RUN_REASONS.items() if k != "day_of_week"}
        monkeypatch.setattr(mso, "_NOT_RUN_REASONS", reasons)
        with pytest.raises(ValueError):
            mso.compose_outcome_report(world.inputs())


class TestTheDriverWritesOnce:
    def test_an_existing_report_is_refused_before_anything_is_read(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        assert script.main(world.argv()) == 0

        def nothing(_driver: Path) -> str:
            raise AssertionError("the composer read its state after the report was found")

        monkeypatch.setattr(script, "start_state", nothing)
        assert script.main(world.argv()) == 2

    def test_code_that_moved_while_composing_writes_no_report(
        self, world: World, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("moved")

        monkeypatch.setattr(script, "unmoved", moved)
        assert script.main(world.argv()) == 1
        assert not world.out.exists()
