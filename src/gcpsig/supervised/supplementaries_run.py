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

- **A1, the lagged correlation:** Phase 5's central windows and their matched baselines, built as
  Phase 5's primary arm builds them: :func:`gcpsig.network.phase5_run.prepare_phase5` on the period
  blocks Phase 3's prepare built, then :func:`gcpsig.network.inputs.central_windows` on the archive
  (:data:`A1_WINDOWS`). Its null draws come from its own stream
  (:data:`gcpsig.network.lagged.LAGGED_NULL_STREAM`), K's §6.7 count of them.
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
- ``docs/phase3_diagnostics.md`` 2026-12-04: the run's cost on the main set, measured.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final, cast

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.alternatives.stratified import StratumContrast
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.network.inputs import central_windows
from gcpsig.network.lagged import (
    LAGGED_NULL_STREAM,
    LaggedCorrelationResult,
    run_lagged_correlation,
)
from gcpsig.network.phase5_run import Phase5Config, prepare_phase5, window_source
from gcpsig.paths.window import Window, build_window
from gcpsig.supervised.period_rule import Half, Rule
from gcpsig.supervised.phase3.driver import PreparedPhase3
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
#: The record's form; a record of another version is not this module's.
SCHEMA_VERSION: Final[int] = 1

#: Which windows A1 reads. A fork, decided below; recommended ``"central"``: Phase 5's central windows and
#: their matched baselines, the input :func:`gcpsig.network.lagged.run_lagged_correlation` names,
#: and the reading §6.7's other two exploratory entries, D² and 1/IPR, are read from (the primary
#: arm's central block; :class:`gcpsig.supervised.ledger.Phase5LedgerValues`). §7.8 reports A1
#: "alongside the zero-lag Phase 5 result", which since amendment 2026-11-25 has a period reading
#: of its own, and §5.3's carrying-reading rule names Test A's readings, not Phase 5's or §7.8's.
#: Alternatives: ``"carrying"``, Phase 5's period tiles and their shadows where its period reading
#: carries (about 27 times the windows, each tile against its own lagged null); ``"both"``.
#: DECIDED 2026-12-05 by the owner: ``"both"``, the central windows always and Phase 5's period
#: tiles against their shadows when Phase 5's period reading carries
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 1; priced in
#: ``docs/phase3_diagnostics.md`` 2026-12-05). Only the central half is built, so the value stays
#: ``"central"`` until the period half is: the post-lock run owes that half before it runs.
A1_WINDOWS: Final[str] = "central"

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
#: The streams the run draws from beside the root seed: A1's null draws, its own.
STREAMS: Final[dict[str, int]] = {"lagged_null": LAGGED_NULL_STREAM}


class Phase3RecordRefused(ValueError):  # noqa: N818 -- a refusal, as the other drivers name theirs
    """The Phase-3 record cannot be read as this run's, with every reason found."""

    def __init__(self, failures: Sequence[str]) -> None:
        super().__init__("; ".join(failures))
        self.failures = tuple(failures)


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
    - its **carrying rule** and the period rule's **carrying half** name a rule and a half.

    The period rule's events are checked against the blocks rebuilt here once they are built
    (:func:`per_event_reading`).
    """
    failures: list[str] = []
    kind = doc.get("synthetic_stand_in")
    if kind is not synthetic_stand_in:
        failures.append(
            f"the Phase-3 record's synthetic_stand_in reads {kind!r}, this run's {synthetic_stand_in}"
        )
    seen = doc.get("phase1_verdict")
    if phase1_verdict is None:
        if seen is not None:
            failures.append(
                f"the Phase-3 record names a Phase-1 verdict, this dry run none: {seen!r}"
            )
    elif not isinstance(seen, dict) or any(
        seen.get(key) != phase1_verdict.get(key) for key in ("sha256", "git_commit")
    ):
        failures.append(
            "the Phase-3 record was released on another Phase-1 verdict or at another commit: "
            f"{seen!r}, this run's {dict(phase1_verdict)!r}"
        )
    if doc.get("span") != dict(span):
        failures.append(f"the Phase-3 record read the span {doc.get('span')!r}, this run {span}")
    registry = doc.get("registry")
    recorded_sha = registry.get("sha256") if isinstance(registry, dict) else None
    if recorded_sha != registry_sha256:
        failures.append(
            f"the Phase-3 record read the registry {recorded_sha!r}, this run {registry_sha256}"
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
        manifest = provenance.get("import_manifest")
        if not synthetic_stand_in and not (
            isinstance(manifest, dict) and manifest.get("clean") is True
        ):
            failures.append("the Phase-3 record was written from a tree that was not clean")
    try:
        _carrying(doc, path="", sha256="")
    except (KeyError, TypeError, ValueError) as unreadable:
        failures.append(f"the Phase-3 record's carrying reading cannot be read: {unreadable!r}")
    return failures


def _carrying(doc: Mapping[str, Any], *, path: str, sha256: str) -> CarryingReading:
    decision, rule = doc["test_a_decision"], doc["period_rule"]
    carrier, half = decision["carrier"], rule["carrying_half"]
    if carrier not in ("central", "period"):
        raise ValueError(f"the carrying rule {carrier!r} is neither central nor period")
    if half not in ("keep", "flip"):
        raise ValueError(f"the carrying half {half!r} is neither keep nor flip")
    statistic = decision["statistic"]
    if isinstance(statistic, bool) or not isinstance(statistic, (int, float)):
        raise TypeError(f"the carrying reading's statistic {statistic!r} is not a number")
    events = [int(e) for e in rule["event_ids"]]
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


@dataclass(frozen=True)
class LaggedReading:
    """A1's result with the Phase-5 events it read, or why it was not run."""

    result: LaggedCorrelationResult | None
    #: Phase 5's matched events, in its order: the composer ties them to the Phase-5 record's.
    event_ids: tuple[int, ...]
    n_baselines: int
    #: Why A1 was not run: a window its construction refuses.
    not_run: str | None


def lagged_correlation(
    processed_dir: Path | str,
    registry: EventRegistry,
    prepared: PreparedPhase3,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    config: Phase5Config,
) -> LaggedReading:
    """Return A1 on Phase 5's central windows, prepared as Phase 5 prepares them.

    The windows are :func:`gcpsig.network.phase5_run.prepare_phase5`'s matches on Phase 3's period
    blocks (the one helper both phases build them with), each built by Phase 5's primary arm's
    window source. A window :func:`gcpsig.network.lagged.lag_augmented_matrix` refuses (an egg
    with no valid second on a lag-shifted span, whose correlation is undefined) refuses the
    analysis, which is then recorded not run with the refusal rather than ending the run.

    Raises
    ------
    ProtocolViolationError
        If K's null draws are below §6.7's without a reason.
    """
    if A1_WINDOWS != "central":
        raise ValueError(f"A1_WINDOWS is {A1_WINDOWS!r}; only the central windows are built")
    phase5 = prepare_phase5(
        registry,
        prepared.period,
        index=index,
        first_day=first_day,
        last_day=last_day,
        config=config,
    )
    central = central_windows(None, phase5.matched, window_of=window_source(processed_dir))
    try:
        result = run_lagged_correlation(
            central.events,
            central.baselines,
            null_draws=config.null_draws,
            exploratory_reason=config.exploratory_reason,
        )
    except ProtocolViolationError:
        raise
    except ValueError as refused:
        return LaggedReading(
            None,
            central.event_ids,
            len(central.baselines),
            f"Not run: the lag-augmented construction refused a window on the archive: {refused}",
        )
    return LaggedReading(result, central.event_ids, len(central.baselines), None)


@dataclass(frozen=True)
class SupplementariesRun:
    """The three supplementaries run, with what each read."""

    carrying: CarryingReading
    per_event: PerEventContributions
    scan: SubWindowScanResult
    scan_event_ids: tuple[int, ...]
    lagged: LaggedReading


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
) -> SupplementariesRun:
    """Run C1, A2 and A1, in that order, on what ``prepared`` and Phase 5's prepare rebuilt.

    ``prepared`` is :func:`gcpsig.supervised.phase3.driver.prepare_phase3`'s on the archive at
    ``config``; ``carrying`` the Phase-3 record's (:func:`read_carrying_reading`).

    Raises
    ------
    Phase3RecordRefused
        If the period rule's events are not the Phase-3 record's (:func:`per_event_reading`).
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
    )
    return SupplementariesRun(carrying, per_event, scan, scan_ids, lagged)


# ---------------------------------------------------------------------------------- the record


def supplementaries_body(
    run: SupplementariesRun, *, config: Phase3Config, phase5_config: Phase5Config
) -> dict[str, Any]:
    """Return the record's body: each supplementary that ran, each not run with why, what was read.

    Every key of §12.1's five supplementaries is in exactly one of the analyses' blocks and
    ``not_run``.
    """
    not_run = dict(NOT_RUN)
    body: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "windows": {"lagged_correlation": A1_WINDOWS, "sub_window_scan": A2_WINDOWS},
        "config": asdict(config),
        "phase5_config": asdict(phase5_config),
        "phase3_record": asdict(run.carrying),
        "per_event_distribution": {"result": asdict(run.per_event)},
        "sub_window_scan": {"result": asdict(run.scan), "event_ids": list(run.scan_event_ids)},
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
