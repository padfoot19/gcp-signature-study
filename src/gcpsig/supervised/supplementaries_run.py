r"""§7.8's supplementaries on the main set after lock: A1, A2 and C1 run; C2 and B1 recorded not run.

What this is
------------
§7.8 lists five "**Supplementary analyses (all exploratory; descriptive; do not gate any §7.4
outcome).**" Each is built (:mod:`gcpsig.network.lagged` for A1,
:mod:`gcpsig.supervised.supplementary` for the other four), and each reads more than a run record
holds, so this module rebuilds what each reads from the cleaned archive through production's own
prepare functions, runs the three that can run, and returns the record's body. The driver,
``scripts/study1_supplementaries_run.py``, admits the run and writes the record once; the
main-set outcome composer reads it into §12.1's ledger
(:func:`gcpsig.supervised.main_set_outcome.read_supplementaries_record`).

- **A1, the lagged correlation, on both window sets** (:data:`A1_WINDOWS`):

  - **its central half**, always: Phase 5's central windows and their matched baselines, built as
    Phase 5's primary arm builds them: :func:`gcpsig.network.phase5_run.prepare_phase5` on the
    period blocks Phase 3's prepare built, then :func:`gcpsig.network.inputs.central_windows` on the
    archive;
  - **its period half**, when Phase 5's period reading carried (the Phase-5 record's ``carrier``,
    read from ``--phase5-record`` by :func:`read_phase5_carrier`): Phase 5's period tiles, each
    block's kept positions on the event's schedule and its five shadows, read through the tile
    iteration Phase 5's own period reading reads
    (:func:`gcpsig.network.inputs.block_tile_starts`, :func:`~gcpsig.network.inputs.block_reads`),
    each tile against its own lagged null, then the event schedule's tiles against the shadows'
    (:func:`gcpsig.network.lagged.lagged_period_reading`). It runs over a process pool spawned once
    over blocks (:func:`lagged_period_triples`), holding only triples. Otherwise it is recorded not
    run with the reason: the central reading carried, Phase 5 was not run, or its record names no
    carrier.

  Its null draws come from its own stream (:data:`gcpsig.network.lagged.LAGGED_NULL_STREAM`), K's
  §6.7 count of them, keyed by each window's start, so the draws do not depend on the order or the
  process a window is read in. An egg with zero variance over a window or tile, or over a
  lag-shifted span its matrix reads, is left out of that matrix, and a window or tile left with
  fewer than two eggs is left out of its half; both are counted in the record (amendment
  2026-12-06, eighth entry; :func:`gcpsig.network.lagged.lagged_eggs`).
- **A2, the sub-window scan:** Test A's central windows at the headline T and their matched
  baselines, from :func:`gcpsig.supervised.phase3.driver.prepare_phase3`'s headline matches, each
  window built as Test A's contrast builds it (:data:`A2_WINDOWS`). It draws nothing.
- **C1, the per-event contributions:** the carrying reading (§5.3, item 6;
  :data:`gcpsig.supervised.supplementary.HEADLINE_READING`): the central contrast at the headline T
  and L = 5, or the period rule's blocks and carrying half, both from ``prepare_phase3``, chosen
  by :func:`gcpsig.supervised.supplementary.headline_contrast`. It draws nothing.
- **C2 and B1** are recorded not run, each with its reason (:data:`NOT_RUN`): C2 needs a valence
  coding, B1 §6.9.8's origin coding, and neither exists.

**C1's carrying rule is read from the Phase-3 record, not recomputed.** Recomputing it would rerun
Test A's central permutation test and the period rule's block permutations at B = 10,000 and take
the smaller p (:func:`gcpsig.supervised.period_rule.combined_p`); on another node, or after a
float reduction that differs by an ULP, a near tie could fall the other way, and C1 would decompose
a reading the Phase-3 run did not carry. The record's ``test_a_decision.carrier`` and
``period_rule.carrying_half`` are the run's own decision, so they cannot disagree with it, once
the record is shown to be that run's: the same kind of run, released on the same Phase-1 verdict
(so the same commit), on the same span, registry and registered configuration, with the same
period-rule events as the blocks rebuilt here (:func:`phase3_record_failures`). The record's
sha256 is carried, so the composer ties it to the Phase-3 record it reads.

**A1's period half reads Phase 5's carrier from the Phase-5 record, not recomputed,** for the same
reason: the carrying reading is twice the smaller of two permutation p's
(:func:`gcpsig.network.period.phase5_two_rules`), and a near tie could fall the other way. The
record is read only if it is this run's, checked as the Phase-3 record is
(:func:`phase5_record_failures`), and its events and period-rule events are the ones rebuilt here
(:func:`lagged_correlation`). Its sha256 is carried, so the composer ties it to the Phase-5 record
it reads.

Nothing here carries a p: §7.8 names no test of any supplementary (§12.1, amendment 2026-11-28,
sixth entry).

References
----------
- ``docs/pre_registration.md`` §7.8 (the supplementaries; A1, A2, C1, C2, B1), §5.3 (the carrying
  reading, item 6), §6.1, §6.7, §12.1, the Lock-in clause.
- ``docs/amendments.md`` 2026-10-07 (sixth entry: C1 read descriptively), 2026-10-08 (second
  entry: A1 lags M_b), 2026-11-25 (the period rule), 2026-11-27 (each window's triple against its
  own null), 2026-11-28 (sixth entry: no p where no test is named), 2026-11-29 (eighth entry: the
  Phase-1 hold).
- ``docs/commitment_registry.yaml``: ``s1-section-7-8-supplementaries``.
- ``docs/phase3_diagnostics.md`` 2026-12-04: the run's cost on the main set, measured; 2026-12-05:
  A1 on both window sets, priced.
- ``docs/preregistration_design_notes.md`` 2026-12-05, item 1: A1 on both window sets.
"""

from __future__ import annotations

import functools
import hashlib
import json
import multiprocessing
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final, cast

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives.stratified import StratumContrast
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.inputs import block_reads, block_tile_starts, central_windows, kept_positions
from gcpsig.network.lagged import (
    LAGGED_NULL_STREAM,
    LaggedCorrelationResult,
    LaggedPeriodResult,
    LaggedTilesLeftOut,
    LaggedWindowLeftShortError,
    lagged_period_reading,
    lagged_triple,
    require_lagged_reading,
    run_lagged_correlation,
)
from gcpsig.network.phase5_run import Phase5Config, PreparedPhase5, prepare_phase5, window_source
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised.period_rule import Half, Rule
from gcpsig.supervised.phase3.driver import PreparedPhase3
from gcpsig.supervised.phase3.period import PeriodBlocks
from gcpsig.supervised.phase3.run import HEADLINE_T, Phase3Config
from gcpsig.supervised.supplementary import (
    SUPPLEMENTARY_DEPTH,
    PerEventContributions,
    PeriodContrast,
    SubWindowScanResult,
    headline_contrast,
    per_event_contributions,
    run_sub_window_scan,
)

#: The record's file name, under the driver's ``--out``.
RECORD_FILE: Final[str] = "supplementaries_record.json"
#: The record's form; a record of another version is not this module's. Version 2 (2026-12-05)
#: adds A1's period half and the Phase-5 record its carrier was read from. Version 3 (2026-12-06)
#: adds A1's eggs, windows and tiles left out for zero variance (amendment 2026-12-06, eighth
#: entry).
SCHEMA_VERSION: Final[int] = 3

#: Which windows A1 reads. A fork; the recommended value was ``"central"``: Phase 5's central
#: windows and their matched baselines, the input
#: :func:`gcpsig.network.lagged.run_lagged_correlation` names, and the reading §6.7's other two
#: exploratory entries, D² and 1/IPR, are read from (the primary arm's central block;
#: :class:`gcpsig.supervised.ledger.Phase5LedgerValues`). Alternatives: ``"carrying"``, Phase 5's
#: period tiles and their shadows where its period reading carries (about 27 times the windows, each
#: tile against its own lagged null); ``"both"``. DECIDED 2026-12-05 by the owner: ``"both"``, the
#: central windows always and Phase 5's period tiles against their shadows when Phase 5's period
#: reading carries (``docs/preregistration_design_notes.md`` 2026-12-05, item 1; priced in
#: ``docs/phase3_diagnostics.md`` 2026-12-05). §7.8 reports A1 "alongside the zero-lag Phase 5
#: result", which since amendment 2026-11-25 has a period reading of its own, so a central-only A1
#: could sit beside a reading that did not decide. Built 2026-12-05: :func:`lagged_correlation`
#: refuses any other value before a window is read.
A1_WINDOWS: Final[str] = "both"

#: Which windows A2 scans. A fork, decided below; recommended ``"central"``: Test A's central windows at the
#: headline T and their matched baselines, the input
#: :func:`gcpsig.supervised.supplementary.run_sub_window_scan` names and §7.8-A2's own frame ("a
#: 60 s burst in a 900 s window is averaged ≈15:1"). The scan's statistic is a sub-window against
#: the rest of its window, not Test A read on the event set, so §5.3's carrying-reading rule does
#: not reach it. Alternative: ``"carrying"``, each event's kept tiles scanned where the period rule
#: carries, its maximum over all of them against each shadow schedule's maximum, which the built
#: function cannot take (it reads one window an event). DECIDED 2026-12-05 by the owner:
#: ``"central"``, as recommended (``docs/preregistration_design_notes.md`` 2026-12-05, item 2).
A2_WINDOWS: Final[str] = "central"

#: Why C2 is not run.
NOT_RUN_PER_CATEGORY_LEVEL1: Final[str] = (
    "Not run: C2's valence split reads a valence coding of every event "
    "(gcpsig.supervised.supplementary.VALENCE_LABELS: coded per event apart from §6.9.3's "
    "categories, by §6.9.3's procedure), which does not exist; its within-category half reads "
    "§6.9.3's locked category coding, which this run is not given."
)
#: Why B1 is not run.
NOT_RUN_ORIGIN_TYPE_STRATIFICATION: Final[str] = (
    "Not run: B1's strata read §6.9.8's origin coding of every event "
    "(gcpsig.supervised.supplementary.ORIGIN_TYPES: localised where a point origin is coded), "
    "which does not exist (s1-battery-local-time-and-distance)."
)
#: The two supplementaries the run records as not run, by ledger key, with the reason.
NOT_RUN: Final[dict[str, str]] = {
    "per_category_level1": NOT_RUN_PER_CATEGORY_LEVEL1,
    "origin_type_stratification": NOT_RUN_ORIGIN_TYPE_STRATIFICATION,
}
#: The three the run runs, by ledger key.
RUN: Final[tuple[str, ...]] = ("lagged_correlation", "sub_window_scan", "per_event_distribution")
#: The streams the run draws from beside the root seed: A1's null draws, its own, for both halves.
STREAMS: Final[dict[str, int]] = {"lagged_null": LAGGED_NULL_STREAM}

#: Why A1's period half is not run: Phase 5's central reading carried.
NOT_RUN_A1_PERIOD_CENTRAL_CARRIED: Final[str] = (
    "Not run: Phase 5's central reading carried (the Phase-5 record's carrier is central), so A1 "
    "reads the central windows alone; its period half reads Phase 5's period tiles only when Phase "
    "5's period reading carries (docs/preregistration_design_notes.md 2026-12-05, item 1)."
)
#: Why A1's period half is not run: no Phase-5 record was given.
NOT_RUN_A1_PERIOD_NO_PHASE5: Final[str] = (
    "Not run: Phase 5 was not run (no Phase-5 record was given), so which of its readings carried "
    "is not known; A1's period half reads Phase 5's period tiles only when Phase 5's period reading "
    "carries (docs/preregistration_design_notes.md 2026-12-05, item 1)."
)
#: Why A1's period half is not run: the Phase-5 record names no carrier.
NOT_RUN_A1_PERIOD_NO_CARRIER: Final[str] = (
    "Not run: the Phase-5 record names no carrier, so which of its readings carried is not known; "
    "A1's period half reads Phase 5's period tiles only when Phase 5's period reading carries "
    "(docs/preregistration_design_notes.md 2026-12-05, item 1)."
)


class Phase3RecordRefused(ValueError):  # noqa: N818 -- a refusal, as the other drivers name theirs
    """The Phase-3 record cannot be read as this run's, with every reason found."""

    def __init__(self, failures: Sequence[str]) -> None:
        super().__init__("; ".join(failures))
        self.failures = tuple(failures)


class Phase5RecordRefused(ValueError):  # noqa: N818 -- a refusal, as the other drivers name theirs
    """The Phase-5 record cannot be read as this run's, with every reason found."""

    def __init__(self, failures: Sequence[str]) -> None:
        super().__init__("; ".join(failures))
        self.failures = tuple(failures)


def _identity_failures(
    doc: Mapping[str, Any],
    what: str,
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
) -> list[str]:
    """Return why ``doc`` is not a record of this run's kind, Phase-1 verdict, span and registry."""
    failures: list[str] = []
    kind = doc.get("synthetic_stand_in")
    if kind is not synthetic_stand_in:
        failures.append(
            f"{what}'s synthetic_stand_in reads {kind!r}, this run's {synthetic_stand_in}"
        )
    seen = doc.get("phase1_verdict")
    if phase1_verdict is None:
        if seen is not None:
            failures.append(f"{what} names a Phase-1 verdict, this dry run none: {seen!r}")
    elif not isinstance(seen, dict) or any(
        seen.get(key) != phase1_verdict.get(key) for key in ("sha256", "git_commit")
    ):
        failures.append(
            f"{what} was released on another Phase-1 verdict or at another commit: "
            f"{seen!r}, this run's {dict(phase1_verdict)!r}"
        )
    if doc.get("span") != dict(span):
        failures.append(f"{what} read the span {doc.get('span')!r}, this run {span}")
    registry = doc.get("registry")
    recorded_sha = registry.get("sha256") if isinstance(registry, dict) else None
    if recorded_sha != registry_sha256:
        failures.append(f"{what} read the registry {recorded_sha!r}, this run {registry_sha256}")
    return failures


def _manifest_failures(
    provenance: Mapping[str, Any], what: str, *, synthetic_stand_in: bool
) -> list[str]:
    """Return why a real run's record was not written from a clean tree; a dry run's passes."""
    manifest = provenance.get("import_manifest")
    if not synthetic_stand_in and not (
        isinstance(manifest, dict) and manifest.get("clean") is True
    ):
        return [f"{what} was written from a tree that was not clean"]
    return []


@dataclass(frozen=True)
class CarryingReading:
    """What C1 reads from the Phase-3 record: the rule that carried Test A, and its record."""

    carrier: Rule
    carrying_half: Half
    #: The period rule's events in block order, as the Phase-3 run built them.
    period_event_ids: tuple[int, ...]
    #: The carrying reading's statistic as the Phase-3 record states it, reported beside C1's sum.
    statistic: float
    path: str
    sha256: str


def phase3_record_failures(
    doc: Mapping[str, Any],
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase3Config,
) -> list[str]:
    """Return every reason ``doc`` is not the Phase-3 record of the run this one rebuilds.

    Each check reads one thing the record holds, against what this run was admitted on:

    - its **kind**: a real run's record for a real run, a dry run's for a dry run;
    - the **Phase-1 verdict** its hold released it on: this run's, by sha256 and commit, so the
      two ran at one commit (a dry run's names none, as this run's does not);
    - its **span** and its **registry** by sha256: this run's;
    - its **configuration**: K's registered values, as this run reads them, compared exactly, and
      its provenance's exploratory reason the configuration's;
    - a real run's **import manifest** is clean;
    - its **carrying rule** and the period rule's **carrying half** name a rule and a half, its
      carrying statistic is a number and the period rule's events are event ids (:func:`_carrying`).

    The period rule's events are checked against the blocks rebuilt here once they are built
    (:func:`per_event_reading`).
    """
    failures = _identity_failures(
        doc,
        "the Phase-3 record",
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
    )
    # The composer's comparison, exact by value and type: imported here, since the composer
    # imports this module.
    from gcpsig.supervised.main_set_outcome import _json_equal

    if not _json_equal(doc.get("config"), asdict(config)):
        failures.append("the Phase-3 record's configuration is not this run's registered values")
    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the Phase-3 record carries no provenance")
    else:
        if provenance.get("exploratory_reason") != config.exploratory_reason:
            failures.append(
                f"the Phase-3 record's exploratory reason is {provenance.get('exploratory_reason')!r}, "
                f"this run's {config.exploratory_reason!r}"
            )
        failures.extend(
            _manifest_failures(
                provenance, "the Phase-3 record", synthetic_stand_in=synthetic_stand_in
            )
        )
    try:
        _carrying(doc, path="", sha256="")
    except (KeyError, TypeError, ValueError) as unreadable:
        failures.append(f"the Phase-3 record's carrying reading cannot be read: {unreadable!r}")
    return failures


def _carrying(doc: Mapping[str, Any], *, path: str, sha256: str) -> CarryingReading:
    """Return C1's carrying reading as the Phase-3 record states it.

    The statistic is a number and each period event an event id, a count
    (:func:`gcpsig.supervised.main_set_outcome._count`), as the composer reads them: ``int()``
    would read ``"101"``, ``True`` and ``101.0`` as event ids.

    Raises
    ------
    KeyError
        If a field is missing.
    TypeError
        If the statistic is not a number.
    ValueError
        If the rule or the half is neither of its two, or a period event is not an event id.
    """
    # The composer's reading, imported here: the composer imports this module.
    from gcpsig.supervised.main_set_outcome import _count

    decision, rule = doc["test_a_decision"], doc["period_rule"]
    carrier, half = decision["carrier"], rule["carrying_half"]
    if carrier not in ("central", "period"):
        raise ValueError(f"the carrying rule {carrier!r} is neither central nor period")
    if half not in ("keep", "flip"):
        raise ValueError(f"the carrying half {half!r} is neither keep nor flip")
    statistic = decision["statistic"]
    if isinstance(statistic, bool) or not isinstance(statistic, (int, float)):
        raise TypeError(f"the carrying reading's statistic {statistic!r} is not a number")
    events = [_count(e) for e in rule["event_ids"]]
    return CarryingReading(
        carrier=cast(Rule, carrier),
        carrying_half=cast(Half, half),
        period_event_ids=tuple(events),
        statistic=float(statistic),
        path=path,
        sha256=sha256,
    )


def read_carrying_reading(
    path: Path,
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase3Config,
) -> CarryingReading:
    """Read the Phase-3 record's carrying reading, refusing a record that is not this run's.

    Raises
    ------
    Phase3RecordRefused
        If the file cannot be read as JSON, or :func:`phase3_record_failures` finds anything.
    """
    try:
        data = Path(path).read_bytes()
        doc = json.loads(data)
    except (OSError, ValueError) as unreadable:
        raise Phase3RecordRefused([f"the Phase-3 record cannot be read: {unreadable}"]) from None
    if not isinstance(doc, dict):
        raise Phase3RecordRefused([f"the Phase-3 record {path} is not a JSON object"])
    failures = phase3_record_failures(
        doc,
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
        config=config,
    )
    if failures:
        raise Phase3RecordRefused(failures)
    return _carrying(doc, path=str(Path(path).resolve()), sha256=hashlib.sha256(data).hexdigest())


@dataclass(frozen=True)
class Phase5Carrier:
    """What A1 reads from the Phase-5 record: the reading that carried Phase 5, and whom it read."""

    #: The primary arm's carrying reading; ``None`` where the record names none.
    carrier: Rule | None
    #: Phase 5's matched events, in its order: A1's central half reads the same matches.
    event_ids: tuple[int, ...]
    #: The period rule's events in block order: A1's period half reads the same blocks.
    period_event_ids: tuple[int, ...]
    path: str
    sha256: str


def phase5_record_failures(
    doc: Mapping[str, Any],
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase5Config,
) -> list[str]:
    """Return every reason ``doc`` is not the Phase-5 record of the run this one rebuilds.

    The Phase-3 record's checks (:func:`phase3_record_failures`), on what the Phase-5 driver
    writes (``scripts/study1_phase5_run.py``):

    - its **kind**, the **Phase-1 verdict** its hold released it on (by sha256 and commit), its
      **span** and its **registry** by sha256: this run's;
    - its **configuration**, which its provenance carries: K's registered values as this run reads
      them (:meth:`gcpsig.network.phase5_run.Phase5Config.from_registered`), compared exactly, the
      exploratory reason among them;
    - a real run's **import manifest** is clean;
    - its primary **carrier** is central, period or none, and its events and period-rule events
      are lists of event ids (:func:`_phase5_carrier`).

    Its events and period-rule events are checked against Phase 5's matches and the blocks
    rebuilt here once they are built (:func:`lagged_correlation`).
    """
    failures = _identity_failures(
        doc,
        "the Phase-5 record",
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
    )
    from gcpsig.supervised.main_set_outcome import _json_equal

    provenance = doc.get("provenance")
    if not isinstance(provenance, dict):
        failures.append("the Phase-5 record carries no provenance")
    else:
        if not _json_equal(provenance.get("config"), asdict(config)):
            failures.append(
                "the Phase-5 record's configuration is not this run's registered values"
            )
        failures.extend(
            _manifest_failures(
                provenance, "the Phase-5 record", synthetic_stand_in=synthetic_stand_in
            )
        )
    try:
        _phase5_carrier(doc, path="", sha256="")
    except (KeyError, TypeError, ValueError) as unreadable:
        failures.append(f"the Phase-5 record's carrier cannot be read: {unreadable!r}")
    return failures


def _phase5_carrier(doc: Mapping[str, Any], *, path: str, sha256: str) -> Phase5Carrier:
    """Return A1's reading of the Phase-5 record: its primary carrier, its events, its period events.

    Each event is an event id, a count (:func:`gcpsig.supervised.main_set_outcome._count`), as the
    composer reads the record's period events: ``int()`` would read ``"101"``, ``True`` and
    ``101.0`` as event ids.

    Raises
    ------
    KeyError
        If a field is missing.
    TypeError
        If the primary reading is not an object.
    ValueError
        If the carrier is neither rule nor none, or an event is not an event id.
    """
    from gcpsig.supervised.main_set_outcome import _count

    reading = doc["primary"]["reading"]
    if not isinstance(reading, dict):
        raise TypeError(f"the primary reading {reading!r} is not an object")
    carrier = reading.get("carrier")
    if carrier not in (None, "central", "period"):
        raise ValueError(f"the carrying reading {carrier!r} is neither central nor period")
    return Phase5Carrier(
        carrier=cast("Rule | None", carrier),
        event_ids=tuple(_count(e) for e in doc["events"]),
        period_event_ids=tuple(_count(e) for e in doc["period_events"]),
        path=path,
        sha256=sha256,
    )


def refuse_other_period_events(phase5: Phase5Carrier, period_event_ids: Sequence[int]) -> None:
    """Refuse a Phase-5 record whose period-rule events are not the ones rebuilt here.

    Checked before Phase 5's matches are drawn on those blocks
    (:func:`gcpsig.network.phase5_run.prepare_phase5`). A1 (:func:`lagged_correlation`) and the
    battery's §6.9.9 (``scripts/study1_battery_run.py``) read the record through it.

    Raises
    ------
    Phase5RecordRefused
        If they differ: the record was not written on this archive, or by this code.
    """
    if tuple(period_event_ids) != phase5.period_event_ids:
        raise Phase5RecordRefused(
            [
                "the period rule's events rebuilt here are not the Phase-5 record's: "
                f"{list(period_event_ids)[:5]}... against "
                f"{list(phase5.period_event_ids)[:5]}..."
            ]
        )


def refuse_other_events(phase5: Phase5Carrier, matches: PreparedPhase5) -> None:
    """Refuse a Phase-5 record whose events are not the matches rebuilt here, in their order.

    Checked once :func:`gcpsig.network.phase5_run.prepare_phase5` has drawn them, before any
    window is read; with :func:`refuse_other_period_events` before it, the two event ties A1 and
    the battery's §6.9.9 share.

    Raises
    ------
    Phase5RecordRefused
        If they differ: the record was not written on this archive, or by this code.
    """
    rebuilt = tuple(planned.event_id for planned, _ in matches.matched)
    if rebuilt != phase5.event_ids:
        raise Phase5RecordRefused(
            [
                "Phase 5's events rebuilt here are not the Phase-5 record's: "
                f"{list(rebuilt)[:5]}... against {list(phase5.event_ids)[:5]}..."
            ]
        )


def read_phase5_carrier(
    path: Path,
    *,
    synthetic_stand_in: bool,
    phase1_verdict: Mapping[str, Any] | None,
    span: Mapping[str, str],
    registry_sha256: str,
    config: Phase5Config,
) -> Phase5Carrier:
    """Read the Phase-5 record's carrier, refusing a record that is not this run's.

    Raises
    ------
    Phase5RecordRefused
        If the file cannot be read as JSON, or :func:`phase5_record_failures` finds anything.
    """
    try:
        data = Path(path).read_bytes()
        doc = json.loads(data)
    except (OSError, ValueError) as unreadable:
        raise Phase5RecordRefused([f"the Phase-5 record cannot be read: {unreadable}"]) from None
    if not isinstance(doc, dict):
        raise Phase5RecordRefused([f"the Phase-5 record {path} is not a JSON object"])
    failures = phase5_record_failures(
        doc,
        synthetic_stand_in=synthetic_stand_in,
        phase1_verdict=phase1_verdict,
        span=span,
        registry_sha256=registry_sha256,
        config=config,
    )
    if failures:
        raise Phase5RecordRefused(failures)
    return _phase5_carrier(
        doc, path=str(Path(path).resolve()), sha256=hashlib.sha256(data).hexdigest()
    )


# ------------------------------------------------------------------------------- the analyses


def central_contrast(prepared: PreparedPhase3) -> StratumContrast:
    """Return Test A's central contrast at the headline T, at :data:`SUPPLEMENTARY_DEPTH`."""
    headline = prepared.contrasts[HEADLINE_T]
    events, baselines = headline.at_depth(SUPPLEMENTARY_DEPTH)
    return StratumContrast(
        name="central",
        event_ids=headline.event_ids,
        baseline_event_ids=headline.baseline_event_ids,
        events=events,
        baselines=baselines,
    )


def per_event_reading(
    prepared: PreparedPhase3, carrying: CarryingReading, *, c_phi: float
) -> PerEventContributions:
    """Return C1 on the reading that carried Test A in the Phase-3 run.

    Raises
    ------
    Phase3RecordRefused
        If the period rule's events rebuilt here are not the Phase-3 record's: the record was not
        written on this archive, or by this code.
    """
    if prepared.period.event_ids != carrying.period_event_ids:
        raise Phase3RecordRefused(
            [
                "the period rule's events rebuilt here are not the Phase-3 record's: "
                f"{list(prepared.period.event_ids)[:5]}... against "
                f"{list(carrying.period_event_ids)[:5]}..."
            ]
        )
    period = PeriodContrast(
        event_ids=prepared.period.event_ids,
        sums=prepared.period.sums,
        carrying_half=carrying.carrying_half,
    )
    contrast = headline_contrast(central_contrast(prepared), period, carrying.carrier)
    return per_event_contributions(contrast, c_phi=c_phi)


@dataclass(frozen=True)
class ScanWindows:
    """A2's windows: Test A's central event windows at the headline T and their baselines."""

    events: tuple[Window, ...]
    baselines: tuple[Window, ...]
    event_ids: tuple[int, ...]
    baseline_event_ids: tuple[int, ...]


def scan_windows(processed_dir: Path | str, prepared: PreparedPhase3) -> ScanWindows:
    """Build A2's windows from the headline matches, as Test A's contrast builds its windows.

    Each window is the primary analysis's: :func:`gcpsig.paths.window.build_window` on the
    cleaned archive, §4.2's excluded eggs read as absent, out-of-bound trials kept, as
    :func:`gcpsig.supervised.phase3.features.contrast_features` builds the primary contrast's.
    """
    if A2_WINDOWS != "central":
        raise ValueError(f"A2_WINDOWS is {A2_WINDOWS!r}; only the central windows are built")
    directory = Path(processed_dir)

    def window(start: Any, seconds: int) -> Window:
        return build_window(directory, start, seconds, excluded_eggs=UNSYNCHRONISED_EGGS)

    events: list[Window] = []
    baselines: list[Window] = []
    owners: list[int] = []
    for planned, match in prepared.headline_matched:
        events.append(window(planned.t_start, planned.duration_seconds))
        for start in match.baselines:
            baselines.append(window(start, match.duration_seconds))
            owners.append(planned.event_id)
    return ScanWindows(
        events=tuple(events),
        baselines=tuple(baselines),
        event_ids=tuple(planned.event_id for planned, _ in prepared.headline_matched),
        baseline_event_ids=tuple(owners),
    )


def sub_window_scan(
    processed_dir: Path | str, prepared: PreparedPhase3, *, c_phi: float
) -> tuple[SubWindowScanResult, tuple[int, ...]]:
    """Return A2 on Test A's central windows, and the events it was given."""
    windows = scan_windows(processed_dir, prepared)
    result = run_sub_window_scan(
        windows.events,
        windows.baselines,
        event_ids=windows.event_ids,
        baseline_event_ids=windows.baseline_event_ids,
        c_phi=c_phi,
    )
    return result, windows.event_ids


F64 = npt.NDArray[np.float64]
#: One block of A1's period half, as a worker is given it: the archive, the block's schedule, its
#: shadow weeks, its kept positions, and the null draws.
_PeriodTask = tuple[str, tuple[datetime, ...], tuple[int, ...], npt.NDArray[np.bool_], int | None]


@dataclass(frozen=True, eq=False)
class LaggedBlock:
    """One block of A1's period half: its triples, and what was left out of its tiles.

    The triples are ``None`` where the block kept no position; the counts are what the eggs with
    no correlation left out (amendment 2026-12-06, eighth entry).
    """

    triples: F64 | None
    #: The block's tiles that left an egg out, and the eggs they left out in all.
    tiles_with_eggs_left_out: int
    eggs_left_out: int
    #: The tiles left with fewer than two eggs, and the positions they took out.
    tiles_left_out: int
    positions_left_out: int


def _lagged_tile(window: Window, *, null_draws: int | None) -> tuple[F64 | None, int]:
    """Return a tile's lag-augmented triple, ``None`` where it is left too short, and its eggs left out."""
    try:
        read = lagged_triple(window, null_draws=null_draws)
    except LaggedWindowLeftShortError as short:
        return None, len(short.left_out)
    return read.triple, len(read.eggs_left_out)


def _lagged_period_block(task: _PeriodTask) -> LaggedBlock:
    """Return one block's lag-augmented triples and what was left out, read from the archive.

    Each tile is :func:`gcpsig.network.inputs.block_tile_starts`'s, built by Phase 5's primary
    arm's window source and read by :func:`gcpsig.network.lagged.lagged_triple` against its own
    lagged null, seeded from the tile's start, one window held at a time. A tile left with fewer
    than two eggs takes its position out of the block, as Phase 5's period reading does
    (:func:`gcpsig.network.inputs.kept_positions`).
    """
    processed_dir, starts, weeks, keep, null_draws = task
    read = block_reads(
        window_source(processed_dir),
        block_tile_starts(starts, weeks, keep),
        functools.partial(_lagged_tile, null_draws=null_draws),
    )
    triples, tiles, positions = kept_positions([[t for t, _ in row] for row in read])
    counts = [n for row in read for _, n in row]
    return LaggedBlock(
        triples=triples,
        tiles_with_eggs_left_out=sum(1 for n in counts if n),
        eggs_left_out=sum(counts),
        tiles_left_out=tiles,
        positions_left_out=positions,
    )


def lagged_period_triples(
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    *,
    null_draws: int | None,
    workers: int = 1,
) -> list[LaggedBlock]:
    """Return each block's lag-augmented triples and what was left out: A1's period half's tiles.

    The tiles are Phase 5's period tiles, the same seconds :func:`gcpsig.network.inputs.period_triples`
    reads. With ``workers`` above 1 the blocks are read over one process pool, spawned once and
    never recycled (``max_tasks_per_child`` hangs on 3.11 after workers × N tasks), each worker
    returning a block's triples and holding one window at a time; the results come back in block
    order. Each tile's null is seeded from its start (:func:`gcpsig.network.lagged.lagged_null_seed`),
    so the triples do not depend on ``workers``.

    Raises
    ------
    ValueError
        If ``workers`` is below 1, or as the tiles' reading raises; a refusal cancels the blocks
        not yet started.
    """
    if workers < 1:
        raise ValueError(f"workers must be at least 1; got {workers}")
    tasks: list[_PeriodTask] = [
        (str(processed_dir), tuple(starts), tuple(weeks), np.asarray(keep, dtype=bool), null_draws)
        for starts, weeks, keep in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True)
    ]
    if workers == 1 or len(tasks) < 2:
        return [_lagged_period_block(task) for task in tasks]
    pool = ProcessPoolExecutor(
        max_workers=min(workers, len(tasks)), mp_context=multiprocessing.get_context("spawn")
    )
    try:
        futures = [pool.submit(_lagged_period_block, task) for task in tasks]
        return [future.result() for future in futures]
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


@dataclass(frozen=True)
class LaggedPeriodReading:
    """A1's period half: its result, or why it was not run."""

    result: LaggedPeriodResult | None
    #: Why the period half was not run: Phase 5's carrier, or a tile its construction refuses.
    not_run: str | None


@dataclass(frozen=True)
class LaggedReading:
    """A1's two halves with the Phase-5 events the central one read, or why each was not run."""

    result: LaggedCorrelationResult | None
    #: Phase 5's matched events, in its order: the composer ties them to the Phase-5 record's.
    event_ids: tuple[int, ...]
    n_baselines: int
    #: Why the central half was not run: a window its construction refuses.
    not_run: str | None
    #: The period half (:data:`A1_WINDOWS`).
    period: LaggedPeriodReading


def _lagged_central(
    processed_dir: Path | str, matches: PreparedPhase5, config: Phase5Config
) -> tuple[LaggedCorrelationResult | None, tuple[int, ...], int, str | None]:
    """A1's central half; its windows are dropped when it returns, before the period half."""
    central = central_windows(None, matches.matched, window_of=window_source(processed_dir))
    try:
        result = run_lagged_correlation(
            central.events,
            central.baselines,
            null_draws=config.null_draws,
            exploratory_reason=config.exploratory_reason,
            baseline_events=central.baseline_events,
        )
    except ProtocolViolationError:
        raise
    except ValueError as refused:
        return (
            None,
            central.event_ids,
            len(central.baselines),
            f"Not run: the lag-augmented construction refused a window on the archive: {refused}",
        )
    return result, central.event_ids, len(central.baselines), None


def period_half_not_run(phase5: Phase5Carrier | None) -> str | None:
    """Return why A1's period half is not run under ``phase5``'s carrier, or ``None`` if it runs.

    It runs only when the Phase-5 record's carrier is the period reading
    (``docs/preregistration_design_notes.md`` 2026-12-05, item 1). Otherwise the reason is that
    the central reading carried (:data:`NOT_RUN_A1_PERIOD_CENTRAL_CARRIED`), that no Phase-5 record
    was given (:data:`NOT_RUN_A1_PERIOD_NO_PHASE5`), or that it names no carrier
    (:data:`NOT_RUN_A1_PERIOD_NO_CARRIER`).
    """
    if phase5 is None:
        return NOT_RUN_A1_PERIOD_NO_PHASE5
    if phase5.carrier is None:
        return NOT_RUN_A1_PERIOD_NO_CARRIER
    if phase5.carrier == "central":
        return NOT_RUN_A1_PERIOD_CENTRAL_CARRIED
    return None


def lagged_period(
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    *,
    phase5: Phase5Carrier | None,
    config: Phase5Config,
    workers: int = 1,
) -> LaggedPeriodReading:
    """Return A1's period half where Phase 5's period reading carried, or why it was not run.

    It runs only when the Phase-5 record's carrier is the period reading; otherwise it is recorded
    not run with :func:`period_half_not_run`'s reason. A tile left with fewer than two eggs takes
    its position out of its block, and a block with none left leaves the half, each counted on the
    result (amendment 2026-12-06, eighth entry). A tile the construction still refuses records the
    half not run with the refusal, as a central window does.

    Raises
    ------
    ProtocolViolationError
        If K's null draws are below §6.7's without a reason.
    """
    why = period_half_not_run(phase5)
    if why is not None:
        return LaggedPeriodReading(None, why)
    require_lagged_reading(
        config.null_draws,
        context="§7.8 lagged-correlation supplementary, its period half",
        exploratory_reason=config.exploratory_reason,
    )
    try:
        read = lagged_period_triples(
            processed_dir, blocks, null_draws=config.null_draws, workers=workers
        )
        kept = [
            (b.triples, int(e))
            for b, e in zip(read, blocks.event_ids, strict=True)
            if b.triples is not None
        ]
        result = lagged_period_reading(
            [t for t, _ in kept],
            event_ids=[e for _, e in kept],
            null_draws=config.null_draws,
            left_out=LaggedTilesLeftOut(
                tiles_with_eggs_left_out=sum(b.tiles_with_eggs_left_out for b in read),
                eggs_left_out=sum(b.eggs_left_out for b in read),
                tiles_left_out=sum(b.tiles_left_out for b in read),
                positions_left_out=sum(b.positions_left_out for b in read),
                blocks_left_out=tuple(
                    int(e) for b, e in zip(read, blocks.event_ids, strict=True) if b.triples is None
                ),
            ),
        )
    except ProtocolViolationError:
        raise
    except ValueError as refused:
        return LaggedPeriodReading(
            None,
            f"Not run: the lag-augmented construction refused a period tile on the archive: "
            f"{refused}",
        )
    return LaggedPeriodReading(result, None)


def lagged_correlation(
    processed_dir: Path | str,
    registry: EventRegistry,
    prepared: PreparedPhase3,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    config: Phase5Config,
    phase5: Phase5Carrier | None,
    workers: int = 1,
    era_epochs: RosterEpochs | None = None,
) -> LaggedReading:
    """Return A1 on Phase 5's central windows, and on its period tiles where its period reading carried.

    The central windows are :func:`gcpsig.network.phase5_run.prepare_phase5`'s matches on Phase 3's
    period blocks (the one helper both phases build them with), each built by Phase 5's primary
    arm's window source; the period tiles are those blocks' (:func:`lagged_period`). Its match is
    Phase 5's, so it takes §7.8-D2's era match where the era check adopted it: ``era_epochs`` are
    the freeze's merged epochs then (:attr:`gcpsig.controls.era_freeze.EraDecision.epochs`), and
    ``None`` otherwise, as Phase 5's run passes them (amendment 2026-12-06, fourth entry). A window
    :func:`gcpsig.network.lagged.lag_augmented_matrix` refuses (an egg with no valid second on a
    lag-shifted span, whose correlation is undefined) refuses its half, which is then recorded not
    run with the refusal rather than ending the run.

    ``phase5`` is the Phase-5 record's (:func:`read_phase5_carrier`), or ``None`` where none was
    given. Its events and period-rule events must be the ones rebuilt here, before either half
    reads a window.

    Raises
    ------
    ValueError
        If :data:`A1_WINDOWS` is not ``"both"``, before Phase 5's matches are drawn.
    Phase5RecordRefused
        If the Phase-5 record's events or period-rule events are not the ones rebuilt here: the
        record was not written on this archive, or by this code.
    ProtocolViolationError
        If K's null draws are below §6.7's without a reason.
    """
    if A1_WINDOWS != "both":
        raise ValueError(f"A1_WINDOWS is {A1_WINDOWS!r}; only 'both' is built")
    if phase5 is not None:
        refuse_other_period_events(phase5, prepared.period.event_ids)
    matches = prepare_phase5(
        registry,
        prepared.period,
        index=index,
        first_day=first_day,
        last_day=last_day,
        config=config,
        era_epochs=era_epochs,
    )
    if phase5 is not None:
        refuse_other_events(phase5, matches)
    result, event_ids, n_baselines, not_run = _lagged_central(processed_dir, matches, config)
    period = lagged_period(
        processed_dir, matches.period, phase5=phase5, config=config, workers=workers
    )
    return LaggedReading(result, event_ids, n_baselines, not_run, period)


@dataclass(frozen=True)
class SupplementariesRun:
    """The three supplementaries run, with what each read."""

    carrying: CarryingReading
    per_event: PerEventContributions
    scan: SubWindowScanResult
    scan_event_ids: tuple[int, ...]
    lagged: LaggedReading
    #: The Phase-5 record A1's period half read its carrier from; ``None`` where none was given.
    phase5: Phase5Carrier | None


def run_supplementaries(
    processed_dir: Path | str,
    registry: EventRegistry,
    prepared: PreparedPhase3,
    carrying: CarryingReading,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    config: Phase3Config,
    phase5_config: Phase5Config,
    phase5: Phase5Carrier | None,
    workers: int = 1,
    era_epochs: RosterEpochs | None = None,
) -> SupplementariesRun:
    """Run C1, A2 and A1, in that order, on what ``prepared`` and Phase 5's prepare rebuilt.

    ``prepared`` is :func:`gcpsig.supervised.phase3.driver.prepare_phase3`'s on the archive at
    ``config``, made under the era decision the run was released on; ``carrying`` the Phase-3
    record's (:func:`read_carrying_reading`); ``phase5`` the Phase-5 record's
    (:func:`read_phase5_carrier`), or ``None``. ``workers`` reads A1's period half over that many
    processes (:func:`lagged_period_triples`). ``era_epochs`` are the freeze's merged epochs where
    the era check adopted the era match, ``None`` otherwise: A1's rebuild of Phase 5's match takes
    them (:func:`lagged_correlation`; amendment 2026-12-06, fourth entry).

    Raises
    ------
    Phase3RecordRefused
        If the period rule's events are not the Phase-3 record's (:func:`per_event_reading`).
    Phase5RecordRefused
        If Phase 5's events or the period rule's are not the Phase-5 record's
        (:func:`lagged_correlation`).
    ProtocolViolationError
        If K's null draws are below §6.7's without a reason (A1).
    """
    per_event = per_event_reading(prepared, carrying, c_phi=config.c_phi)
    scan, scan_ids = sub_window_scan(processed_dir, prepared, c_phi=config.c_phi)
    lagged = lagged_correlation(
        processed_dir,
        registry,
        prepared,
        index=index,
        first_day=first_day,
        last_day=last_day,
        config=phase5_config,
        phase5=phase5,
        workers=workers,
        era_epochs=era_epochs,
    )
    return SupplementariesRun(carrying, per_event, scan, scan_ids, lagged, phase5)


# ---------------------------------------------------------------------------------- the record


def supplementaries_body(
    run: SupplementariesRun, *, config: Phase3Config, phase5_config: Phase5Config
) -> dict[str, Any]:
    """Return the record's body: each supplementary that ran, each not run with why, what was read.

    Every key of §12.1's five supplementaries is in exactly one of the analyses' blocks and
    ``not_run``. A1's period half is its own block, ``lagged_correlation_period``: its result, or
    why it was not run, exactly one of the two; ``phase5_record`` is the Phase-5 record its carrier
    was read from, or ``None``.
    """
    not_run = dict(NOT_RUN)
    period = run.lagged.period
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "windows": {"lagged_correlation": A1_WINDOWS, "sub_window_scan": A2_WINDOWS},
        "config": asdict(config),
        "phase5_config": asdict(phase5_config),
        "phase3_record": asdict(run.carrying),
        "phase5_record": None if run.phase5 is None else asdict(run.phase5),
        "per_event_distribution": {"result": asdict(run.per_event)},
        "sub_window_scan": {"result": asdict(run.scan), "event_ids": list(run.scan_event_ids)},
        "lagged_correlation_period": {
            "result": None if period.result is None else asdict(period.result),
            "not_run": period.not_run,
        },
    }
    lagged = run.lagged
    if lagged.result is None:
        not_run["lagged_correlation"] = str(lagged.not_run)
    else:
        body["lagged_correlation"] = {
            "result": asdict(lagged.result),
            "event_ids": list(lagged.event_ids),
            "n_baselines": lagged.n_baselines,
        }
    body["not_run"] = not_run
    return body


def write_supplementaries_record(
    record: Mapping[str, Any], path: Path, *, config: Phase3Config, phase5_config: Phase5Config
) -> dict[str, Any]:
    """Write the record once, under the provenance Phase 3's record carries; return what was written.

    The provenance is the import manifest
    (:func:`gcpsig.controls.runners._verdict.import_manifest`), the root seed, the streams drawn
    from and the run's exploratory reason. A run that is not exploratory refuses a tree the
    manifest does not call clean, since such a record could not be tied to R.

    Raises
    ------
    RuntimeError
        If the tree is not clean and the run is not exploratory.
    FileExistsError
        If ``path`` exists.
    """
    from gcpsig.controls.runners._verdict import import_manifest

    reason = config.exploratory_reason or phase5_config.exploratory_reason
    manifest = import_manifest()
    if not manifest.get("clean") and reason is None:
        raise RuntimeError("the code tree is not clean, so the record cannot be tied to R")
    doc = {
        **record,
        "provenance": {
            "import_manifest": manifest,
            "root_seed": config.root_seed,
            "streams": dict(STREAMS),
            "exploratory_reason": reason,
        },
    }
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=2, sort_keys=True)
    return doc
