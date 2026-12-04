r"""Study 1's main-set outcome: the real runs' records read, audited, and assembled into the report.

What this is
------------
The post-lock composer the registry re-audit of 2026-12-04 found eight entries waiting on. After K,
each real run writes its record: Phase 1's verdict (§11), Phase 3's record
(``scripts/study1_phase3_run.py``), Phase 4's verdict and the main-set clone's
(``scripts/study1_phase4_run.py``), Phase 5's record (``scripts/study1_phase5_run.py``); and the K
step writes the lock-in gate's demotions (:mod:`gcpsig.supervised.lock_in_demotions`). This module
reads each one, refuses any it cannot vouch for, and assembles what §7.4 reports and what is
reported beside it:

1. the §7.4 outcome with its §10 standing
   (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`): the §7.5 routing and label, the
   base pattern, Outcome 5's criterion carried beside every outcome, Outcomes 8 and 13 satisfied
   together, and the battery overlay owed;
2. Outcome 13's pre-committed reading (amendment 2026-11-28, third entry), when its pattern is
   satisfied: Phase 3's period reading alone at §7.1's zones, and the Phase-4 rule that carried the
   enrichment (:func:`outcome_13_reading`);
3. the §12.1 ledger (:func:`gcpsig.supervised.ledger.assemble_ledger`), every entry listed with why
   it was not run where it was not;
4. §8's arms in one counted table across Phases 3 and 5 (:func:`arms_table`);
5. §7.8-C2's lag reading (:func:`lag_reading`) and §6.8.6's per-axis report (:func:`gate_axes`).

The audits
----------
Every input is read as a real run's on the main set, at one commit, tied to R:

- **one commit**, R or K: Phase 1's and Phase 4's verdicts and the clone's name it, and Phases 3
  and 5 name it through the Phase-1 verdict their hold released them on, whose sha256 must be the
  Phase-1 verdict's given here (:func:`commit_failures`);
- **tied to R**: every input's import manifest is clean and names R's blob for every module it
  imported (:func:`import_tie_failures`), as the lock-in gate ties a calibration verdict;
- **Phase 1 reproduced** (the Phase-1 hold, amendment 2026-11-29, eighth entry):
  :func:`gcpsig.acquisition.phase1_run.phase1_hold_failures` at the runs' commit, refused as a
  :class:`~gcpsig.acquisition.phase1_run.Phase1HoldError`;
- **Phase 3's record** (:func:`phase3_record_failures`): a real run, its span the main set, its
  registry the pinned snapshot, its configuration the registered one, and its verdict §7.2's of its
  own zones;
- **Phase 4's** verdict and the clone's, by their own readers
  (:func:`gcpsig.controls.phase4_run.read_phase4_verdict`, ``read_clone_verdict``);
- **Phase 5's record** (:func:`phase5_record_failures`): a real run, its configuration the
  registered one, its span the main set and its registry the pinned snapshot (as Phase 3's), its
  zone §7.4's of its carrying reading, and its period-rule events Phase 3's. Its D² test and 1/IPR
  means are read from each central block's ``second_moment`` and ``diagnostics``, in the form the
  Phase-5 driver's owner gave on 2026-12-04, and enter the ledger from the primary arm's block
  (:class:`~gcpsig.supervised.ledger.Phase5LedgerValues`). A record carrying neither, in every
  block, has them listed not run with the reason; one carrying them anywhere else, one without the
  other, in some blocks and not others, or in another form, is refused.

What it does not do
-------------------
It recomputes no statistic: every number is the record's. It applies no §6.9 battery overlay, whose
archive runner is not built; ``battery_overlay_applies`` says where one is owed. §7.8's
supplementaries are listed not run: A1, A2 and C1 need contrasts rebuilt from the archive, which no
post-lock step does yet, and C2 and B1 need codings that do not exist.

References
----------
- ``docs/pre_registration.md`` §7.4, §7.5, §7.6, §7.7, §7.8 (C2, the supplementaries), §6.8.6
  ("Reporting. Per axis"), §8 (the arms' table), §10, §11, §12.1, the Lock-in clause.
- ``docs/amendments.md`` 2026-11-13 (third entry: R, K and the verdicts' tie), 2026-11-28 (third
  entry: Outcome 13's reading; sixth and seventh: the ledger and §7.5's demotions), 2026-11-29
  (eighth entry: the Phase-1 hold).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition.phase1_run import (
    REGISTRY_SNAPSHOT_SHA256,
    Phase1HoldError,
    Phase1Reading,
    phase1_hold_failures,
    read_phase1_verdict,
)
from gcpsig.config import MAIN_SET
from gcpsig.controls.genuineness import AxisStatus, GateVerdict
from gcpsig.controls.phase4_run import (
    Phase4CloneReading,
    Phase4Reading,
    read_clone_verdict,
    read_phase4_verdict,
)
from gcpsig.mmd.bootstrap import interval_above_zero
from gcpsig.network.phase5_run import INTERVAL_P, Phase5Config
from gcpsig.registered import RegisteredValues
from gcpsig.supervised.combination import Verdict, Zone, combined_verdict, zone_of
from gcpsig.supervised.lag_structure import (
    LAG_DECAY_THRESHOLD,
    LagStructure,
    classify_lag_readout,
    lag_readout_contrast,
)
from gcpsig.supervised.ledger import (
    EntryState,
    MultipleComparisonLedger,
    Phase5LedgerValues,
    assemble_ledger,
)
from gcpsig.supervised.level_locus import LevelLocus
from gcpsig.supervised.outcome import (
    BaseOutcome,
    GenuinenessGate,
    LockInDemotions,
    OutcomeInputs,
    Phase5Reading,
    Phase5Resolution,
    ReportedOutcome,
    assemble_reported_outcome,
    read_phase5,
)
from gcpsig.supervised.period_rule import N_SHADOWS
from gcpsig.supervised.phase3.reports import ArmRow, ArmsTable, arms_reading
from gcpsig.supervised.phase3.run import TEST_A_REJECTING_ZONES, Phase3Config

#: The report's form; a report of another version is not this module's.
OUTCOME_REPORT_SCHEMA_VERSION: Final[int] = 1
#: The report's file name.
OUTCOME_REPORT_FILE: Final[str] = "study1_main_set_outcome.json"

_COMMIT = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")

#: Why the Phase-5 record's two ledger entries are not run.
NOT_RUN_PHASE5_LEDGER: Final[str] = (
    "Not run: this Phase-5 record (gcpsig.network.phase5_run.phase5_record) carries neither "
    "second_moment (D²) nor diagnostics (1/IPR) in any central block, so neither is read; nothing "
    "is put in their place."
)
#: Why §6.9.5's and §6.9.6's ledger entries are not run.
NOT_RUN_BATTERY_LEDGER: Final[str] = (
    "Not run: the §6.9 battery's archive runner, which would run §6.9.5 and §6.9.6 on the main "
    "set, is not built."
)
#: Why §7.8's five supplementaries are not run.
NOT_RUN_SUPPLEMENTARIES: Final[str] = (
    "Not run: A1, A2 and C1 read contrasts rebuilt from the cleaned archive (Phase 5's central "
    "windows; Test A's central windows and matched baselines; the carrying rule's contrast), which "
    "no post-lock step rebuilds yet, and the Phase-3 record saves none of them. C2 needs a valence "
    "coding and B1 §6.9.8's origin coding, neither of which exists."
)
#: Why Phase 4's §8 arms are not in the table.
NOT_BUILT_PHASE4_ARMS: Final[str] = (
    "Not built: §8's out-of-bound and error-list arms re-run Phase 4's §6.6 enrichment with Q "
    "(amendment 2026-11-12, decision 3), and no Phase-4 arm run exists; the Phase-4 verdict holds "
    "§6.6's own sensitivity arms, which are not §8's."
)


class OutcomeInputError(ValueError):
    """An input the composer cannot vouch for, with every reason found.

    Attributes
    ----------
    source
        Which input: ``"phase3"``, ``"phase4"``, ``"phase4_clone"``, ``"phase5"``,
        ``"lock_in"``, or ``"inputs"`` for a check across them.
    failures
        Every reason, one a string.
    """

    def __init__(self, source: str, failures: Sequence[str]) -> None:
        super().__init__(f"{source}: " + "; ".join(failures))
        self.source = source
        self.failures = tuple(failures)


@dataclass(frozen=True)
class InputDocument:
    """One input as the composer reads it: its parsed JSON and its file's sha256."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    @classmethod
    def read(cls, path: Path) -> InputDocument:
        """Read ``path`` as JSON, keeping the sha256 of its bytes.

        Raises
        ------
        OSError
            If the file cannot be read.
        ValueError
            If it is not a JSON object.
        """
        data = Path(path).read_bytes()
        document = json.loads(data)
        if not isinstance(document, dict):
            raise ValueError(f"{path} is not a JSON object")
        return cls(Path(path), hashlib.sha256(data).hexdigest(), document)


# ----------------------------------------------------------------------------- shared readings


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _interval(value: object) -> tuple[float, float] | None:
    if not isinstance(value, list) or len(value) != 2:
        return None
    lo, hi = _number(value[0]), _number(value[1])
    return None if lo is None or hi is None else (lo, hi)


def _json_equal(recorded: object, expected: object) -> bool:
    """Whether ``recorded`` is ``expected`` after a JSON round trip, compared exactly by type."""
    want = json.loads(json.dumps(expected))
    return _same(recorded, want)


def _same(a: object, b: object) -> bool:
    if isinstance(b, dict):
        return isinstance(a, dict) and a.keys() == b.keys() and all(_same(a[k], b[k]) for k in b)
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(map(_same, a, b))
    return type(a) is type(b) and a == b


def _released_on(record: Mapping[str, Any], what: str) -> list[str]:
    """Whether a record names the Phase-1 verdict its hold released it on, by commit and sha256."""
    seen = record.get("phase1_verdict")
    if not isinstance(seen, dict):
        return [f"{what} names no Phase-1 verdict it was released on: {seen!r}"]
    failures = []
    if not isinstance(seen.get("git_commit"), str) or not _COMMIT.fullmatch(seen["git_commit"]):
        failures.append(f"{what}'s Phase-1 verdict names no commit: {seen.get('git_commit')!r}")
    if not isinstance(seen.get("sha256"), str) or not _SHA256.fullmatch(seen["sha256"]):
        failures.append(f"{what}'s Phase-1 verdict names no sha256: {seen.get('sha256')!r}")
    return failures


def _real_run_failures(record: Mapping[str, Any], what: str) -> list[str]:
    failures = []
    if record.get("synthetic_stand_in") is not False:
        failures.append(
            f"{what} is not a real run: synthetic_stand_in reads "
            f"{record.get('synthetic_stand_in')!r}"
        )
    failures.extend(_released_on(record, what))
    return failures


def _manifest_of(document: Mapping[str, Any], *, in_provenance: bool) -> object:
    if not in_provenance:
        return document.get("import_manifest")
    provenance = document.get("provenance")
    return provenance.get("import_manifest") if isinstance(provenance, dict) else None


def import_tie_failures(what: str, manifest: object, blobs_at_r: Mapping[str, str]) -> list[str]:
    """Return why ``manifest`` does not tie its run to R; empty when every blob is R's, clean.

    The Lock-in clause (amendment 2026-11-13, third entry), as the lock-in gate reads a calibration
    verdict's: every ``gcpsig`` module the writing process imported, and its driver, at R's blob,
    from a clean tree.
    """
    if not isinstance(manifest, dict):
        return [f"{what} records no import manifest"]
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        return [f"{what} records no import manifest"]
    if manifest.get("clean") is not True:
        return [f"{what} was written from a tree that was not clean"]
    moved = sorted(path for path, blob in files.items() if blobs_at_r.get(path) != blob)
    if moved:
        return [f"{what} ran code other than R's: {moved[:5]}"]
    return []


# --------------------------------------------------------------------------- Phase 3's record


@dataclass(frozen=True)
class PeriodReadingAlone:
    """Phase 3's period reading read alone at §7.1's zones, as Outcome 13's reading reads it.

    Amendment 2026-11-28 (third entry): "The period reading decides, read alone at §7.1's zones
    against its own floor". Its p is the rule's pair p, its statistic and floor the carrying
    half's, its interval the rule's permutation shift. ``zone`` is ``None`` for an event set with
    no period reading.
    """

    events: int
    p: float | None
    statistic: float | None
    floor: float | None
    interval: tuple[float, float] | None
    carrying_half: str | None
    zone: Zone | None


@dataclass(frozen=True, eq=False)
class Phase3RecordReading:
    """What the outcome report reads from the real Phase-3 record, once audited."""

    #: The commit the run named to its Phase-1 hold.
    commit: str
    #: The sha256 of the Phase-1 verdict the hold released the run on.
    phase1_verdict_sha256: str
    verdict: Verdict
    test_a_zone: Zone
    test_b_zone: Zone
    test_c_zone: Zone
    window_robust: bool
    locus: LevelLocus | None
    genuineness_gate: GenuinenessGate
    #: The window rule carrying Test A's decision.
    carrier: str
    period: PeriodReadingAlone
    period_event_ids: tuple[int, ...]
    #: §7.8-C2's readout: the carrying rule's Test B at c = 0.5, its lag excesses by lag and their
    #: covariance.
    lag_rule: str
    lag_excess: dict[int, float]
    lag_covariance: npt.NDArray[np.float64]
    #: §6.8.6's gate block, as recorded: its verdict, ES_full, floor and per-axis report.
    gate: dict[str, Any]
    arms: tuple[ArmRow, ...]
    arms_not_run: dict[str, str]


def _period_alone(rule: Mapping[str, Any], config: Phase3Config) -> PeriodReadingAlone:
    """Parse the record's ``period_rule`` block and zone the reading alone."""
    events = rule["events"]
    if type(events) is not int or events < 0:
        raise ValueError(f"the period rule's event count {events!r} is not a count")
    if events == 0:
        return PeriodReadingAlone(0, None, None, None, None, None, None)
    half = rule["carrying_half"]
    if half not in ("keep", "flip"):
        raise ValueError(f"the period rule's carrying half {half!r} is neither keep nor flip")
    p, statistic = _number(rule["p_pair"]), _number(rule[f"statistic_{half}"])
    interval = _interval(rule["interval"])
    if p is None or statistic is None or interval is None:
        raise ValueError("the period rule's p, statistic or interval is not a number")
    floor = config.period_floor(half)
    zone = zone_of(
        p,
        effect_exceeds_threshold=bool(statistic > floor),
        effect_ci_excludes_null=interval_above_zero(interval),
    )
    return PeriodReadingAlone(events, p, statistic, floor, interval, half, zone)


def _parse_phase3(doc: Mapping[str, Any], config: Phase3Config) -> Phase3RecordReading:
    """Parse the record's fields the report reads; any field missing or malformed raises."""
    zones = doc["zones"]
    test_a, test_b, test_c = Zone(zones["A"]), Zone(zones["B"]), Zone(zones["C"])
    locus_raw = doc["locus"]
    window_robust = doc["window_robust"]
    if type(window_robust) is not bool:
        raise ValueError(f"window_robust {window_robust!r} is not a bool")
    carrying = doc["test_b_carrying_locus"]
    lag_excess = {int(k): float(v) for k, v in carrying["lag_excess"].items()}
    covariance = np.asarray(carrying["lag_excess_covariance"], dtype=np.float64)
    rule = doc["period_rule"]
    event_ids = tuple(int(e) for e in rule["event_ids"])
    if len(event_ids) != rule["events"]:
        raise ValueError(
            f"the period rule names {len(event_ids)} events and counts {rule['events']}"
        )
    gate = dict(doc["gate"])
    arms = doc["arms"]
    rows = tuple(ArmRow(**row) for row in arms["rows"])
    if arms["count"] != len(rows):
        raise ValueError(f"§8's table states {arms['count']} results and holds {len(rows)}")
    # Audited by _released_on, which owns the refusal of a record naming none.
    seen = doc.get("phase1_verdict") or {}
    return Phase3RecordReading(
        commit=str(seen.get("git_commit")),
        phase1_verdict_sha256=str(seen.get("sha256")),
        verdict=Verdict(doc["verdict"]),
        test_a_zone=test_a,
        test_b_zone=test_b,
        test_c_zone=test_c,
        window_robust=window_robust,
        locus=None if locus_raw is None else LevelLocus(locus_raw),
        genuineness_gate=GenuinenessGate(GateVerdict(gate["verdict"]).value),
        carrier=str(doc["test_a_decision"]["carrier"]),
        period=_period_alone(rule, config),
        period_event_ids=event_ids,
        lag_rule=str(carrying["rule"]),
        lag_excess=lag_excess,
        lag_covariance=covariance,
        gate=gate,
        arms=rows,
        arms_not_run={str(k): str(v) for k, v in arms["not_run"].items()},
    )


def _span_failures(record: Mapping[str, Any], what: str) -> list[str]:
    span = record.get("span")
    first, last = MAIN_SET
    expected = {"first_day": first.isoformat(), "last_day": last.isoformat()}
    if span != expected:
        return [f"{what} read the span {span!r}, not the main set {expected}"]
    return []


def _registry_failures(record: Mapping[str, Any], what: str) -> list[str]:
    registry = record.get("registry")
    registry_sha = registry.get("sha256") if isinstance(registry, dict) else None
    if registry_sha != REGISTRY_SNAPSHOT_SHA256:
        return [
            f"{what} read the registry {registry_sha!r}, not the pinned snapshot "
            f"{REGISTRY_SNAPSHOT_SHA256}"
        ]
    return []


def phase3_record_failures(doc: Mapping[str, Any], *, config: Phase3Config) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real Phase-3 run; empty is a pass.

    Each check reads one thing the record holds:

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256;
    - its **provenance** is a clean import manifest and no exploratory reason;
    - its **configuration** is ``config``, K's registered values read through
      :meth:`~gcpsig.supervised.phase3.run.Phase3Config.from_registered`, compared exactly;
    - its **span** is the main set, and its **registry** the pinned snapshot
      (:data:`~gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`);
    - its **verdict** is §7.2's of its own three zones and Test D's robustness, and it holds a
      §7.6 locus exactly when Test A rejects;
    - one **window rule** carries Test A's decision, Test B's locus, the lag readout and the gate.

    A record whose fields the report reads cannot be parsed gives one failure saying so.
    """
    failures = _real_run_failures(doc, "the Phase-3 record")
    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the Phase-3 record carries no provenance")
    elif provenance.get("exploratory_reason") is not None:
        failures.append(f"the Phase-3 run is exploratory: {provenance.get('exploratory_reason')!r}")
    if not _json_equal(doc.get("config"), asdict(config)):
        failures.append("the Phase-3 record's configuration is not K's registered values")
    failures.extend(_span_failures(doc, "the Phase-3 record"))
    failures.extend(_registry_failures(doc, "the Phase-3 run"))
    try:
        reading = _parse_phase3(doc, config)
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [*failures, f"the Phase-3 record cannot be read: {unreadable!r}"]
    expected = combined_verdict(
        reading.test_a_zone,
        reading.test_b_zone,
        reading.test_c_zone,
        window_robust=reading.window_robust,
    )
    if reading.verdict is not expected:
        failures.append(
            f"the record reads {reading.verdict.value}, where §7.2 gives {expected.value} for its "
            "own zones"
        )
    rejects = reading.test_a_zone in TEST_A_REJECTING_ZONES
    if (reading.locus is not None) is not rejects:
        failures.append(
            f"the record's locus is {reading.locus!r} beside Test A in {reading.test_a_zone.value}: "
            "§7.6 is read exactly when Test A rejects"
        )
    rules = {
        "Test A's decision": reading.carrier,
        "Test B's locus": str(doc.get("test_b_locus_rule")),
        "the lag readout": reading.lag_rule,
        "the gate": str(reading.gate.get("rule")),
    }
    if len(set(rules.values())) != 1:
        failures.append(f"the carrying rule is not one rule: {rules}")
    return failures


def read_phase3_record(doc: Mapping[str, Any], *, config: Phase3Config) -> Phase3RecordReading:
    """Read the real Phase-3 record, refusing it unless :func:`phase3_record_failures` is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"phase3"``, listing every failure.
    """
    failures = phase3_record_failures(doc, config=config)
    if failures:
        raise OutcomeInputError("phase3", failures)
    return _parse_phase3(doc, config)


# --------------------------------------------------------------------------- Phase 5's record


@dataclass(frozen=True)
class Phase5ArmReading:
    """One reading of Phase 5's joint test as §8's table reads it: an arm, or the primary."""

    p: float
    statistic: float
    carrier: str
    n_events: int
    n_baselines: int


@dataclass(frozen=True)
class Phase5RecordReading:
    """What the outcome report reads from the real Phase-5 record, once audited."""

    commit: str
    phase1_verdict_sha256: str
    #: §7.4's reading of the carrying reading: its zone, p, MMD², floor and resolution.
    zone: Phase5Reading
    primary: Phase5ArmReading
    arms: dict[str, Phase5ArmReading]
    arms_not_run: dict[str, str]
    period_event_ids: tuple[int, ...]
    #: The primary arm's D² test and 1/IPR means, which §12.1's two entries read; ``None`` when
    #: the record carries neither in any central block.
    ledger_values: Phase5LedgerValues | None
    #: §8's arms' own D² and 1/IPR, reported beside them and outside the ledger, as the arms are.
    arms_exploratory: dict[str, Phase5LedgerValues]


#: The two exploratory blocks a Phase-5 central block carries, and each one's fields exactly
#: (the form the driver's owner gave, 2026-12-04).
_SECOND_MOMENT_FIELDS: Final[frozenset[str]] = frozenset(
    {"p", "statistic", "event_mean", "baseline_mean"}
)
_DIAGNOSTICS_FIELDS: Final[frozenset[str]] = frozenset(
    {"event_inverse_participation", "baseline_inverse_participation"}
)
_EXPLORATORY_KEYS: Final[frozenset[str]] = frozenset({"second_moment", "diagnostics"})


def _keys_anywhere(doc: object, keys: frozenset[str], where: str = "") -> list[str]:
    found: list[str] = []
    if isinstance(doc, dict):
        for key, value in doc.items():
            here = f"{where}.{key}" if where else str(key)
            if key in keys:
                found.append(here)
            found.extend(_keys_anywhere(value, keys, here))
    elif isinstance(doc, list):
        for i, value in enumerate(doc):
            found.extend(_keys_anywhere(value, keys, f"{where}[{i}]"))
    return found


def _central_blocks(doc: Mapping[str, Any]) -> dict[str, Any]:
    """Every central block of the record, by its path: the primary arm's, then each §8 arm's."""
    blocks: dict[str, Any] = {}
    primary = doc.get("primary")
    if isinstance(primary, dict):
        blocks["primary.central"] = primary.get("central")
    arms = doc.get("arms")
    if isinstance(arms, dict):
        for name, arm in arms.items():
            if isinstance(arm, dict):
                blocks[f"arms.{name}.central"] = arm.get("central")
    return blocks


def _exploratory_values(where: str, central: Mapping[str, Any]) -> Phase5LedgerValues:
    """Read one central block's D² and 1/IPR; raise ``ValueError`` naming what is wrong."""
    moment, diagnostics = central["second_moment"], central["diagnostics"]
    if not isinstance(moment, dict) or set(moment) != _SECOND_MOMENT_FIELDS:
        raise ValueError(f"{where}.second_moment is not {sorted(_SECOND_MOMENT_FIELDS)}")
    if not isinstance(diagnostics, dict) or set(diagnostics) != _DIAGNOSTICS_FIELDS:
        raise ValueError(f"{where}.diagnostics is not {sorted(_DIAGNOSTICS_FIELDS)}")
    numbers = {f"second_moment.{k}": _number(v) for k, v in moment.items()}
    numbers.update({f"diagnostics.{k}": _number(v) for k, v in diagnostics.items()})
    missing = sorted(k for k, v in numbers.items() if v is None)
    if missing:
        raise ValueError(f"{where}: {missing} are not finite numbers")
    values = Phase5LedgerValues(
        d2_p=float(moment["p"]),
        d2_statistic=float(moment["statistic"]),
        d2_event_mean=float(moment["event_mean"]),
        d2_baseline_mean=float(moment["baseline_mean"]),
        event_inverse_participation=float(diagnostics["event_inverse_participation"]),
        baseline_inverse_participation=float(diagnostics["baseline_inverse_participation"]),
    )
    if not 0.0 <= values.d2_p <= 1.0:
        raise ValueError(f"{where}.second_moment.p {values.d2_p!r} is not a probability")
    if values.event_inverse_participation <= 0 or values.baseline_inverse_participation <= 0:
        raise ValueError(f"{where}.diagnostics: a mean of 1/IPR is not positive")
    return values


def phase5_exploratory(
    doc: Mapping[str, Any],
) -> tuple[Phase5LedgerValues | None, dict[str, Phase5LedgerValues], list[str]]:
    """Read the record's D² and 1/IPR: the primary arm's, each §8 arm's, and every failure.

    The blocks live in each arm's central block and nowhere else. A block carries both or
    neither; every central block carries them, or none does (one function writes them all); and
    each is in its exact form, with finite numbers, D²'s p a probability and 1/IPR's means
    positive. With no block anywhere the primary's values are ``None`` and the ledger lists the two
    entries not run.
    """
    failures: list[str] = []
    blocks = _central_blocks(doc)
    allowed = {f"{where}.{key}" for where in blocks for key in _EXPLORATORY_KEYS}
    stray = [path for path in _keys_anywhere(doc, _EXPLORATORY_KEYS) if path not in allowed]
    if stray:
        failures.append(f"the Phase-5 record carries D² or 1/IPR outside a central block: {stray}")
    # A block carrying either counts as carrying; one without the other fails its read below.
    carrying = {
        where: isinstance(central, dict) and any(key in central for key in _EXPLORATORY_KEYS)
        for where, central in blocks.items()
    }
    if len(set(carrying.values())) > 1:
        without = sorted(where for where, carries in carrying.items() if not carries)
        failures.append(f"some central blocks carry D² and 1/IPR and these do not: {without}")
        return None, {}, failures
    values: dict[str, Phase5LedgerValues] = {}
    for where, carries in carrying.items():
        if carries:
            try:
                values[where] = _exploratory_values(where, blocks[where])
            except (KeyError, TypeError, ValueError) as unreadable:
                failures.append(f"{where}'s D² and 1/IPR cannot be read: {unreadable!r}")
    arms = {
        where.removeprefix("arms.").removesuffix(".central"): v
        for where, v in values.items()
        if where != "primary.central"
    }
    return values.get("primary.central"), arms, failures


def _phase5_arm(arm: Mapping[str, Any]) -> Phase5ArmReading:
    reading = arm["reading"]
    carrier = reading["carrier"]
    p, statistic = _number(reading["p"]), _number(reading["statistic"])
    if p is None or statistic is None:
        raise ValueError("the reading's p or statistic is not a number")
    if carrier == "central":
        counts = (arm["central"]["n_events"], arm["central"]["n_baselines"])
    elif carrier == "period":
        blocks = arm["period"]["n_blocks"]
        counts = (blocks, blocks * N_SHADOWS)
    else:
        raise ValueError(f"the carrier {carrier!r} is neither rule")
    return Phase5ArmReading(p, statistic, carrier, int(counts[0]), int(counts[1]))


def _zone_of_arm(arm: Mapping[str, Any]) -> Phase5Reading:
    """Return the recorded zone, checked by its constructor and against §7.4's reading of the arm.

    Raises
    ------
    ValueError
        If the recorded zone is not the one :func:`gcpsig.supervised.outcome.read_phase5` gives
        the carrying reading, its interval read only at ``p ≥ 0.20`` as the driver reads it.
    """
    zone = arm["zone"]
    recorded = Phase5Reading(
        zone=None if zone["zone"] is None else Zone(zone["zone"]),
        p_value=zone["p_value"],
        joint_mmd2=zone["joint_mmd2"],
        effect_floor=zone["effect_floor"],
        resolution=Phase5Resolution(zone["resolution"]),
    )
    reading = arm["reading"]
    p = float(reading["p"])
    interval = reading["interval"]
    excludes = interval_above_zero((interval[0], interval[1])) if p >= INTERVAL_P else False
    again = read_phase5(
        p, reading["statistic"], effect_floor=reading["floor"], effect_ci_excludes_null=excludes
    )
    if again != recorded:
        raise ValueError(f"the recorded zone {recorded!r} is not §7.4's {again!r}")
    return recorded


def phase5_record_failures(doc: Mapping[str, Any], *, config: Phase5Config) -> list[str]:
    """Return every reason the report cannot read ``doc`` as the real Phase-5 run; empty is a pass.

    - it is a **real run**, released by a Phase-1 verdict it names by commit and sha256;
    - its **configuration** is ``config``, K's registered values read through
      :meth:`~gcpsig.network.phase5_run.Phase5Config.from_registered`, compared exactly, with no
      exploratory reason;
    - its **span** is the main set, and its **registry** the pinned snapshot, as Phase 3's;
    - its primary **zone** is §7.4's reading of its carrying reading, against the registered floor
      of the rule that carries;
    - its **D² and 1/IPR**, where it carries them, are as :func:`phase5_exploratory` reads them.
    """
    failures = _real_run_failures(doc, "the Phase-5 record")
    provenance = doc.get("provenance")
    recorded = provenance.get("config") if isinstance(provenance, dict) else None
    if not _json_equal(recorded, asdict(config)):
        failures.append("the Phase-5 record's configuration is not K's registered values")
    failures.extend(_span_failures(doc, "the Phase-5 record"))
    failures.extend(_registry_failures(doc, "the Phase-5 run"))
    failures.extend(phase5_exploratory(doc)[2])
    try:
        primary = doc["primary"]
        _zone_of_arm(primary)
        reading = _phase5_arm(primary)
        floor = primary["reading"]["floor"]
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        return [*failures, f"the Phase-5 record cannot be read: {unreadable!r}"]
    registered_floor = config.effect_floor if reading.carrier == "central" else config.period_floor
    if floor != registered_floor:
        failures.append(
            f"the carrying {reading.carrier} reading is read against {floor!r}, not the registered "
            f"floor {registered_floor!r}"
        )
    return failures


def read_phase5_record(doc: Mapping[str, Any], *, config: Phase5Config) -> Phase5RecordReading:
    """Read the real Phase-5 record, refusing it unless :func:`phase5_record_failures` is empty.

    Raises
    ------
    OutcomeInputError
        With ``source`` ``"phase5"``, listing every failure.
    """
    failures = phase5_record_failures(doc, config=config)
    if failures:
        raise OutcomeInputError("phase5", failures)
    seen = doc["phase1_verdict"]
    ledger_values, arms_exploratory, _ = phase5_exploratory(doc)
    try:
        arms = {str(name): _phase5_arm(arm) for name, arm in doc["arms"].items()}
        for arm in doc["arms"].values():
            _zone_of_arm(arm)
        return Phase5RecordReading(
            commit=str(seen["git_commit"]),
            phase1_verdict_sha256=str(seen["sha256"]),
            zone=_zone_of_arm(doc["primary"]),
            primary=_phase5_arm(doc["primary"]),
            arms=arms,
            arms_not_run={str(k): str(v) for k, v in doc["not_run"].items()},
            period_event_ids=tuple(int(e) for e in doc["period_events"]),
            ledger_values=ledger_values,
            arms_exploratory=arms_exploratory,
        )
    except (KeyError, TypeError, ValueError, AttributeError) as unreadable:
        raise OutcomeInputError(
            "phase5", [f"the Phase-5 record's arms cannot be read: {unreadable!r}"]
        ) from None


# ---------------------------------------------------------------------- across the inputs


@dataclass(frozen=True)
class MainSetInputs:
    """The five run inputs, each read from its file, and what ties them to the lock."""

    phase1: InputDocument
    phase3: InputDocument
    phase4: InputDocument
    phase4_clone: InputDocument
    phase5: InputDocument
    #: The lock-in gate's demotions, read at K
    #: (:func:`gcpsig.supervised.lock_in_demotions.read_lock_in_demotions`).
    lock_in: LockInDemotions
    #: K's ``configs/registered.yaml``, loaded.
    registered: RegisteredValues
    #: R in full, from the pre-registration's header.
    registration: str
    #: K, the calibration commit, or ``None`` before it is committed.
    calibration: str | None
    #: Every file's blob at R (``ls-tree -r R``), for the import tie.
    blobs_at_r: Mapping[str, str] = field(repr=False, default_factory=dict)


def _commits(inputs: MainSetInputs) -> dict[str, object]:
    """Each input's commit: as its verdict names it, or as its hold was released at."""

    def released(doc: Mapping[str, Any]) -> object:
        seen = doc.get("phase1_verdict")
        return seen.get("git_commit") if isinstance(seen, dict) else None

    return {
        "phase1": inputs.phase1.document.get("git_commit"),
        "phase3": released(inputs.phase3.document),
        "phase4": inputs.phase4.document.get("git_commit"),
        "phase4_clone": inputs.phase4_clone.document.get("git_commit"),
        "phase5": released(inputs.phase5.document),
    }


def commit_failures(inputs: MainSetInputs) -> list[str]:
    """Return why the inputs are not one run's at R or K, tied to R; empty when they are.

    - every input names **one commit**, and it is R, or K where K exists (K differs from R in its
      two files alone, which the freeze check holds);
    - Phases 3 and 5 were released on **the Phase-1 verdict given here**, by its sha256;
    - every input's **import manifest** is clean and R's (:func:`import_tie_failures`).
    """
    failures: list[str] = []
    commits = _commits(inputs)
    if len(set(map(str, commits.values()))) != 1:
        failures.append(f"the inputs do not name one commit: {commits}")
    else:
        commit = next(iter(commits.values()))
        allowed = {inputs.registration, *([inputs.calibration] if inputs.calibration else [])}
        if commit not in allowed:
            failures.append(
                f"the inputs ran at {commit!r}, which is neither R {inputs.registration} nor K "
                f"{inputs.calibration}"
            )
    for name in ("phase3", "phase5"):
        doc = getattr(inputs, name).document
        seen = doc.get("phase1_verdict")
        sha = seen.get("sha256") if isinstance(seen, dict) else None
        if sha != inputs.phase1.sha256:
            failures.append(
                f"{name} was released on the Phase-1 verdict {sha!r}, not the one given "
                f"({inputs.phase1.sha256})"
            )
    manifests = {
        "phase1": _manifest_of(inputs.phase1.document, in_provenance=False),
        "phase3": _manifest_of(inputs.phase3.document, in_provenance=True),
        "phase4": _manifest_of(inputs.phase4.document, in_provenance=False),
        "phase4_clone": _manifest_of(inputs.phase4_clone.document, in_provenance=False),
        "phase5": _manifest_of(inputs.phase5.document, in_provenance=True),
    }
    for name, manifest in manifests.items():
        failures.extend(import_tie_failures(name, manifest, inputs.blobs_at_r))
    return failures


# --------------------------------------------------------------------- the readings reported


def phase4_carrying_rule(phase4: Phase4Reading) -> str:
    """Which of §6.6's two rules carried the enrichment: the one with the smaller own p.

    §6.6's min-p reads, at the calendar, the smaller of the two rules' p, so the rule giving it
    carries. Where the two are equal neither carries alone, and this says so.
    """
    if phase4.full_p_value < phase4.central_p_value:
        return "full"
    if phase4.central_p_value < phase4.full_p_value:
        return "central"
    return "both: the two rules' p are equal"


#: Outcome 13's two causes and the third reading (amendment 2026-11-28, third entry).
OUTCOME_13_ARCHIVE_STRUCTURE: Final[str] = (
    "(a) archive structure the matching removes and the §6.6 null does not: roster composition or "
    "seasonal period"
)
OUTCOME_13_SPREAD_EFFECT: Final[str] = (
    "(b) an event-linked effect spread over the registered period, which §6.6's full rule sums "
    "while Phase 3's central window holds a fraction of it"
)
OUTCOME_13_CANNOT_TELL: Final[str] = "the design cannot tell (a) from (b)"


def outcome_13_reading(period: PeriodReadingAlone, phase4: Phase4Reading) -> dict[str, Any]:
    """Return Outcome 13's pre-committed reading: which cause, and the Phase-4 rule that carried.

    Amendment 2026-11-28 (third entry): Phase 3's period reading, read alone at §7.1's zones
    against its own floor, decides: marginal reads (b), clean null reads (a), and indeterminate,
    the tension cell or no period reading reads that the design cannot tell. The report states in
    every case which Phase-4 rule carried the enrichment.

    Raises
    ------
    ValueError
        If the period reading alone is a clean rejection, which Outcome 13's Test A cannot sit
        beside: with Test A's p at least 0.05, the period reading's is at least 0.025.
    """
    if period.zone is Zone.CLEAN_REJECTION:
        raise ValueError(
            "the period reading alone is a clean rejection, which Outcome 13's conditions exclude"
        )
    if period.zone is Zone.MARGINAL:
        cause = OUTCOME_13_SPREAD_EFFECT
    elif period.zone is Zone.CLEAN_NULL:
        cause = OUTCOME_13_ARCHIVE_STRUCTURE
    else:
        cause = OUTCOME_13_CANNOT_TELL
    return {
        "reported": True,
        "reading": cause,
        "period_reading": {
            "zone": None if period.zone is None else period.zone.value,
            "events": period.events,
            "p": period.p,
            "statistic": period.statistic,
            "floor": period.floor,
            "carrying_half": period.carrying_half,
            "interval": None if period.interval is None else list(period.interval),
        },
        "phase4_carrying_rule": phase4_carrying_rule(phase4),
        "phase4_rule_p": {"full": phase4.full_p_value, "central": phase4.central_p_value},
    }


def lag_reading(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §7.8-C2's lag reading on the carrying rule's Test B, read after a Test-A rejection.

    The reading (:func:`gcpsig.supervised.lag_structure.classify_lag_readout`) with what §7.8-C2
    reports beside it: the lag-0 excess, γ̂₁ with its z (a γ̂₁ resolved below zero reads
    UNRESOLVED and is reported with its z), and the contrast d with its SE.
    """
    if phase3.test_a_zone not in TEST_A_REJECTING_ZONES:
        return {
            "read": False,
            "why": (
                f"Test A is in the {phase3.test_a_zone.value} zone: the lag reading, like §7.6's "
                "locus, is read only after a Test-A rejection"
            ),
        }
    structure: LagStructure = classify_lag_readout(phase3.lag_excess, phase3.lag_covariance)
    contrast, contrast_se = lag_readout_contrast(phase3.lag_excess, phase3.lag_covariance)
    gamma1 = phase3.lag_excess[1]
    se1 = math.sqrt(max(float(phase3.lag_covariance[1, 1]), 0.0))
    return {
        "read": True,
        "rule": phase3.lag_rule,
        "reading": structure.value,
        "lag_excess": {str(k): v for k, v in sorted(phase3.lag_excess.items())},
        "gamma1_se": se1,
        "gamma1_z": gamma1 / se1 if se1 > 0.0 else None,
        "contrast": contrast,
        "contrast_threshold": LAG_DECAY_THRESHOLD,
        "contrast_se": contrast_se,
        "contrast_z": contrast / contrast_se if contrast_se > 0.0 else None,
    }


def gate_axes(phase3: Phase3RecordReading) -> dict[str, Any]:
    """Return §6.8.6's per-axis report as the record carries it, each axis's reading stated.

    An axis with no admissible subset is named non-triggering by construction, not survived; a
    gate with no admissible subset on any axis has no verdict (§6.8.6, "Reporting. Per axis").

    Raises
    ------
    ValueError
        If the record's gate block carries no per-axis report, or an axis's status is not one of
        §6.8.6's.
    """
    axes = phase3.gate.get("axes")
    if not isinstance(axes, list) or not axes:
        raise ValueError("the Phase-3 record's gate carries no per-axis report")
    reported = []
    for axis in axes:
        status = AxisStatus(axis["status"])
        reads = (
            "non-triggering by construction: no subset of this axis is admissible, so it is not "
            "reported as having survived"
            if status is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION
            else status.value
        )
        reported.append({**axis, "reads": reads})
    none_admissible = all(
        AxisStatus(a["status"]) is AxisStatus.NON_TRIGGERING_BY_CONSTRUCTION for a in axes
    )
    return {
        "verdict": phase3.gate["verdict"],
        "rule": phase3.gate.get("rule"),
        "es_full": phase3.gate.get("es_full"),
        "es_floor": phase3.gate.get("es_floor"),
        "axes": reported,
        "no_admissible_subset_on_any_axis": none_admissible,
    }


def arms_table(phase3: Phase3RecordReading, phase5: Phase5RecordReading) -> dict[str, Any]:
    """Return §8's arms in one counted table: Phase 3's rows, then Phase 5's joint test's.

    Appendix A's "§8 arms" row: "every arm result in one counted table, outside the §12.1 ledger".
    Phase 5's arm rows are read as Phase 3's are
    (:func:`gcpsig.supervised.phase3.reports.arms_reading`), beside the primary's decision p.
    Phase 4's arms are listed not built (:data:`NOT_BUILT_PHASE4_ARMS`).
    """
    rows = list(phase3.arms)
    headline_p = phase5.primary.p
    for name, arm in sorted(phase5.arms.items()):
        rows.append(
            ArmRow(
                arm=name,
                test="Phase 5 joint",
                statistic=arm.statistic,
                p_value=arm.p,
                n_events=arm.n_events,
                n_baselines=arm.n_baselines,
                headline_p=headline_p,
                reading=arms_reading(arm.p, headline_p),
                carrier=arm.carrier,
            )
        )
    table = ArmsTable(tuple(rows))
    return {
        "count": table.count,
        "rows": [asdict(row) for row in table.rows],
        "not_run": {
            "phase3": dict(sorted(phase3.arms_not_run.items())),
            "phase5": dict(sorted(phase5.arms_not_run.items())),
            "phase4": NOT_BUILT_PHASE4_ARMS,
        },
        "outside_the_ledger": True,
    }


#: Why each ledger entry the composer leaves unrun was not run.
_NOT_RUN_REASONS: Final[dict[str, str]] = {
    "d2": NOT_RUN_PHASE5_LEDGER,
    "inverse_ipr": NOT_RUN_PHASE5_LEDGER,
    "day_of_week": NOT_RUN_BATTERY_LEDGER,
    "spectral_band": NOT_RUN_BATTERY_LEDGER,
    "lagged_correlation": NOT_RUN_SUPPLEMENTARIES,
    "sub_window_scan": NOT_RUN_SUPPLEMENTARIES,
    "per_category_level1": NOT_RUN_SUPPLEMENTARIES,
    "per_event_distribution": NOT_RUN_SUPPLEMENTARIES,
    "origin_type_stratification": NOT_RUN_SUPPLEMENTARIES,
}


def ledger_report(ledger: MultipleComparisonLedger) -> dict[str, Any]:
    """Return the ledger as the report states it: every entry, its count, and why each is not run.

    Raises
    ------
    ValueError
        If an entry is not run and no reason for it is known here: a new producer the composer
        does not feed would otherwise be listed with no account of why.
    """
    entries = []
    for entry in ledger.entries:
        row = _plain(asdict(entry))
        if entry.state is EntryState.NOT_RUN:
            if entry.key not in _NOT_RUN_REASONS:
                raise ValueError(f"ledger entry {entry.key} is not run, and no reason is known")
            row["why_not_run"] = _NOT_RUN_REASONS[entry.key]
        entries.append(row)
    return {
        "entries": entries,
        "total_entry_count": ledger.total_entry_count,
        "count_is_complete": ledger.count_is_complete,
        "unread_sources": list(ledger.unread_sources),
    }


def _plain(value: object) -> Any:
    """``value`` as JSON's types: enums by value, tuples as lists, mappings' keys as strings."""
    if isinstance(value, Enum):
        return _plain(value.value)
    if isinstance(value, dict):
        return {str(_plain(k)): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def reported_outcome_report(reported: ReportedOutcome) -> dict[str, Any]:
    """Return the outcome and its standing as the report states them.

    Beside the outcome, what §7.4, §7.5 and §7.7 have stated with it, each named: a §7.5 routing's
    reason and label (mixed or unanticipated patterns) and its base pattern; the named outcomes a
    §7.5 pattern satisfies together (Outcomes 8 and 13); Outcome 5's criterion, carried beside
    every outcome (amendment 2026-11-13, second entry); whether Phase 4 corroborated a rejection;
    and whether the §6.9 battery overlay is owed on it, which is not applied here. The assembly's
    whole result is under ``base``.
    """
    base = reported.base
    return {
        "outcome": None if base.outcome is None else int(base.outcome),
        "outcome_name": None if base.outcome is None else base.outcome.name,
        "undetermined": base.undetermined,
        "section_7_5": base.section_7_5,
        "section_7_5_label": base.section_7_5_label,
        "base_pattern": None if base.base_pattern is None else int(base.base_pattern),
        "satisfied_outcomes": [int(o) for o in base.satisfied_outcomes],
        "outcome_5_criterion_q_above_band": base.phase4_q_above_band,
        "phase4_corroborated": base.phase4_corroborated,
        "battery_overlay_applies": base.battery_overlay_applies,
        "standing": reported.standing.value,
        "demoted_by": list(reported.demoted_by),
        "unreachable_reasons": list(reported.unreachable_reasons),
        "standing_undetermined": reported.undetermined,
        "failed_controls": list(reported.failed_controls),
        "section_7_5_readings": _plain([asdict(r) for r in reported.section_7_5_readings]),
        "base": _plain(asdict(base)),
    }


def _satisfies_outcome_13(reported: ReportedOutcome) -> bool:
    base = reported.base
    return (
        base.outcome is BaseOutcome.LABEL_FREE_ENRICHMENT
        or BaseOutcome.LABEL_FREE_ENRICHMENT in base.satisfied_outcomes
    )


# --------------------------------------------------------------------------------- the report


def compose_outcome_report(inputs: MainSetInputs) -> dict[str, Any]:
    """Read every input, audit it, and return the §7.4 outcome report.

    The order: the registered values' R; the inputs' commits and their tie to R
    (:func:`commit_failures`); the Phase-1 hold at that commit; Phases 3 and 5 against K's
    registered values; Phase 4's two verdicts by their own readers; Phase 5's period events against
    Phase 3's; then the assembly (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`) with
    the gate's demotions, and the readings reported beside it.

    Raises
    ------
    OutcomeInputError
        If an input cannot be vouched for (``source`` names which), or the registered values are
        not tied to R.
    Phase1HoldError
        If the Phase-1 verdict does not release the runs: not reproduced, written at another commit,
        or not covering the main set (§11; the Phase-1 hold, amendment 2026-11-29, eighth entry).
    ValueError
        From the assembly, if the gate's record is not one the gate writes or does not permit
        lock-in (:func:`gcpsig.supervised.outcome.assemble_reported_outcome`).
    """
    if inputs.registered.registration_commit != inputs.registration:
        raise OutcomeInputError(
            "lock_in",
            [
                f"registered.yaml is tied to R {inputs.registered.registration_commit}, not "
                f"{inputs.registration}"
            ],
        )
    tied = commit_failures(inputs)
    if tied:
        raise OutcomeInputError("inputs", tied)
    commit = str(inputs.phase1.document["git_commit"])
    held = phase1_hold_failures(inputs.phase1.document, git_head=commit)
    if held:
        raise Phase1HoldError("the Phase-1 hold: " + "; ".join(held))
    phase1: Phase1Reading = read_phase1_verdict(inputs.phase1.document)
    phase3 = read_phase3_record(
        inputs.phase3.document, config=Phase3Config.from_registered(inputs.registered)
    )
    phase5 = read_phase5_record(
        inputs.phase5.document, config=Phase5Config.from_registered(inputs.registered)
    )
    try:
        phase4: Phase4Reading = read_phase4_verdict(inputs.phase4.document)
    except ValueError as refused:
        raise OutcomeInputError("phase4", [str(refused)]) from None
    # Its commit is the runs' (commit_failures); the rest of its identity, its label and its
    # reading are read_clone_verdict's audit (clone_verdict_failures).
    try:
        clone: Phase4CloneReading = read_clone_verdict(inputs.phase4_clone.document)
    except ValueError as refused:
        raise OutcomeInputError("phase4_clone", [str(refused)]) from None
    if phase5.period_event_ids != phase3.period_event_ids:
        raise OutcomeInputError(
            "phase5",
            [
                "its period-rule events are not Phase 3's: the two build the rule's blocks through "
                "one helper from one span and registry, so one of them read another"
            ],
        )

    reported = assemble_reported_outcome(
        OutcomeInputs(
            verdict=phase3.verdict,
            test_a_zone=phase3.test_a_zone,
            test_b_zone=phase3.test_b_zone,
            test_c_zone=phase3.test_c_zone,
            locus=phase3.locus,
            phase4_enrichment=phase4.enrichment,
            phase4_event_independent_anomalies=phase4.event_independent_anomalies,
            phase5=phase5.zone.resolution,
            genuineness_gate=phase3.genuineness_gate,
            phase1_integrity_reproduced=phase1.reproduced,
        ),
        inputs.lock_in,
    )
    ledger = assemble_ledger(
        phase5=phase5.ledger_values,
        day_of_week=None,
        spectral_band=None,
        lagged_correlation=None,
        sub_window_scan=None,
        per_category_level1=None,
        per_event_distribution=None,
        origin_type_stratification=None,
        reported=reported,
    )
    outcome_13 = (
        outcome_13_reading(phase3.period, phase4)
        if _satisfies_outcome_13(reported)
        else {"reported": False, "why": "Outcome 13's pattern is not satisfied"}
    )
    return {
        "schema_version": OUTCOME_REPORT_SCHEMA_VERSION,
        "registration_commit": inputs.registration,
        "calibration_commit": inputs.calibration,
        "run_commit": commit,
        "inputs": {
            name: {"path": str(doc.path), "sha256": doc.sha256}
            for name, doc in (
                ("phase1", inputs.phase1),
                ("phase3", inputs.phase3),
                ("phase4", inputs.phase4),
                ("phase4_clone", inputs.phase4_clone),
                ("phase5", inputs.phase5),
            )
        },
        "outcome": reported_outcome_report(reported),
        "outcome_13_reading": outcome_13,
        "phase1": _plain(asdict(phase1)),
        "phase3": {
            "verdict": phase3.verdict.value,
            "zones": {
                "A": phase3.test_a_zone.value,
                "B": phase3.test_b_zone.value,
                "C": phase3.test_c_zone.value,
            },
            "window_robust": phase3.window_robust,
            "locus": None if phase3.locus is None else phase3.locus.value,
            "carrier": phase3.carrier,
        },
        "phase4": _plain(asdict(phase4)),
        # §6.8 item 5 (a-iv) and (c): the main-set clone's scan, reported beside Outcome 5.
        "phase4_clone": _plain(asdict(clone)),
        # §7.4's preamble: Phase 5's zone, p and joint-RBF MMD², whichever zone it is.
        "phase5": {
            **_plain(asdict(phase5.zone)),
            "carrier": phase5.primary.carrier,
            **(
                {"not_in_record": ["second_moment (D²)", "diagnostics (1/IPR)"]}
                if phase5.ledger_values is None
                else {
                    # The primary arm's are the ledger's two entries; §8's arms' are reported
                    # beside them and, as the arms are, outside the §12.1 ledger.
                    "second_moment_and_diagnostics": _plain(asdict(phase5.ledger_values)),
                    "arms_second_moment_and_diagnostics": {
                        name: _plain(asdict(v)) for name, v in phase5.arms_exploratory.items()
                    },
                }
            ),
        },
        "lag_reading": lag_reading(phase3),
        "genuineness_gate": gate_axes(phase3),
        "arms": arms_table(phase3, phase5),
        "ledger": ledger_report(ledger),
    }


def write_outcome_report(report: Mapping[str, Any], path: Path) -> dict[str, Any]:
    """Write the report once and read it back; return what was read.

    Raises
    ------
    FileExistsError
        If ``path`` exists: the report is written once.
    RuntimeError
        If the file read back is not the report written.
    """
    text = json.dumps(_plain(dict(report)), indent=2, sort_keys=True) + "\n"
    with Path(path).open("x", encoding="utf-8") as handle:
        handle.write(text)
    back: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    if back != json.loads(text):
        raise RuntimeError(f"{path} does not read back as the report written")
    return back
