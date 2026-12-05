r"""§8's out-of-bound and error-list arms of Phase 4: §6.6's test and Outcome 5's Q on the arm's trials.

Why this exists
---------------
§8, "What 'the primary analysis' re-runs" (amendment 2026-11-12, decision 3): the out-of-bound and
error-list arms each re-run "Phase 4's §6.6 enrichment test, with Outcome 5's Box–Pierce Q from the
same scan, reported against its band", "as the headline reads it" (amendment 2026-11-26, second
entry), and "Each arm's results enter the arms table with the rest". The primary run is
:mod:`gcpsig.controls.phase4_run`; an arm is a run of its own beside it, in its own directory, on the
primary's fit and verdict, in the same steps: fit, scan in blocks, compose
(``scripts/study1_phase4_arms.py``). Its verdict is read by
:func:`gcpsig.supervised.main_set_outcome.compose_outcome_report` into §8's counted table beside the
headline, where it decides nothing (§8, amendment 2026-11-10, sixth entry).

What an arm shares with the primary run, and what it recomputes
---------------------------------------------------------------
**Shared, the structure:** the span and grid, the calendar and its three event sets, the holdout
positions (the primary's own draw, :func:`fit_arm`), and which windows are scored. §8: "§4.2's
bar, §4.5's matches and §5.1's complete sub-path are read on the primary analysis's cells"; §6.6's
scored window, a window whose every τ_s* sub-path is complete (item 1, amendment 2026-11-27, second
entry), is read there likewise, so the arm scores, holds out and leaves unscored exactly the
windows the primary run does, and its counts are the primary's (checked at :func:`compose_arm`).

**Recomputed on the arm's trials:** every window's §5.1 feature (:class:`ArmWindowFeatures`); the
variance-norm and kNN fit on the holdout windows' arm features (:data:`ARM_HOLDOUT_FIT`, the fork
below); every score; and from the scores the normal scores, the harmonic de-seasonalisation, §6.6's
two rules and their min-p over the 834 whole-week shifts, and Q. The out-of-bound arm removes each
window's out-of-bound trials (:meth:`gcpsig.paths.window.Window.without_out_of_bound`); the
error-list arm reads its trials from Phase 1's error-list cleaning
(:func:`gcpsig.acquisition.phase1_run.clean_span` with ``arm="error_list"``), checked as Phase 1
checks a cleaned archive (:func:`gcpsig.acquisition.phase1_run.read_clean_record`).

**A scored window the removal leaves short.** §8 refuses the arm's run when the removal leaves a
window "with no complete sub-path". §6.6 scores only a window whose every sub-path is complete, and
the protocol does not say what an arm does with a window the primary scores and the removal leaves
with some complete sub-paths but not all: scored on the sub-paths left (the mean over fewer of
them, the feature §6.6's rule keeps out of the primary run because it is noisier and scores high,
``docs/phase4_diagnostics.md`` 2026-11-27), or refused. :class:`ArmWindowFeatures` refuses it, the
reading that computes no number either reading would dispute: a run that meets such a window stops
and names it, and no such run has been made. **An open reading, for the owner**; nothing else in an
arm turns on it.

**Not re-run: §6.6's own three sensitivity arms** (all events, the headline less Peace-Day events,
the Include-rejected events added). §8 re-runs the tests that place a result in a §7.4 outcome;
those three decide nothing in the primary run and place nothing, so an arm composes the headline
set alone (:func:`compose_arm`), and its verdict carries no sensitivity-arm result to be counted or
left uncounted (:data:`SENSITIVITY_ARMS_NOT_RERUN`).

The fork: the arm's holdout fit
-------------------------------
:data:`ARM_HOLDOUT_FIT`, built at its recommended value and refusing any other
(:func:`require_built_holdout_fit`), and decided at that value by the owner on 2026-12-06
(``docs/preregistration_design_notes.md`` 2026-12-06). See its comment for both options, their
prices and the reason.

Steps
-----
1. :func:`fit_arm` — refusals before any archive is read: an arm that is not §8's; a primary run
   that is not this run's (a real run, fitted at this commit, on the main set and the registered
   calendar the events are); the real run's gates, as the primary's fit applies them (the Phase-1
   hold, :func:`gcpsig.acquisition.phase1_run.require_reproduced`, on the verdict that released the
   primary; the main-set clone built first, :func:`~gcpsig.controls.phase4_run.read_clone_label`, the
   clone the primary waited for); an archive that is not the arm's (the out-of-bound arm reads the
   primary's archive; the error-list arm reads Phase 1's error-list cleaning, at this commit, and
   not the primary's); an archive labelled a pseudorandom clone; and a holdout draw that is not the
   primary's, read from the primary run's own cache and checked against its fit's windows. Then the
   arm's scorer is fitted on that draw and written once with its record.
2. :func:`scan_arm_block` — one block of chunks on the arm's fit, as the primary's
   :func:`~gcpsig.controls.phase4_run.scan_block` scans, through
   :func:`~gcpsig.controls.phase4_scan_run.scan_and_save_chunks` with the arm's features.
3. :func:`compose_arm` — the main-set clone's verdict required as the real run's composition
   requires it (the Lock-in clause); the primary run's verdict read by its own reader
   (:func:`~gcpsig.controls.phase4_run.read_phase4_verdict`), at this commit, on the primary's
   archive, and its sha256 kept; the arm's chunks formed into its field as the primary's are; its
   counts the primary's; then §6.6's test on the headline set and Q (:func:`compose_arm_field`).
   :func:`write_arm_verdict` writes it once under :data:`ARM_CONTROL_ID`.
4. :func:`read_arm_verdict` — the composer's reading, refusing a verdict its audit does not pass
   (:func:`arm_verdict_failures`).

Layout under the arm's directory: ``cache/`` (the primary's draw, copied), ``rep00/arm_fit.pkl``
and ``rep00/arm_fit.json``, ``rep00/chunk_NNN.parquet`` with ``rep00/chunk_NNN.json``,
``rep00/block_II_<stamp>.json``, and the verdict :data:`ARM_VERDICT_FILE`. The fit's files are
named apart from the primary run's (:data:`ARM_FIT_RECORD`), so neither driver steps on the
other's directory: the primary's driver finds no fit in an arm's, and this module none in the
primary's.

What this does not check
------------------------
As the primary run: which archive ran is a path, recorded and compared between steps. The
out-of-bound arm's archive is the primary's by path; the error-list arm's is Phase 1's error-list
cleaning by its record, at this commit, which lists its parquet by sha256.

References
----------
- ``docs/pre_registration.md`` §8 ("Out-of-bound trial sensitivity", "Error-list sensitivity",
  "How the arms are read", "What 'the primary analysis' re-runs"), §6.6 (item 1, the scored
  window), §7.4 Outcome 5, the Lock-in clause.
- ``docs/amendments.md`` 2026-11-10 (sixth entry), 2026-11-11 (fourth entry), 2026-11-12
  (decision 3), 2026-11-14, 2026-11-26 (second entry), 2026-11-27 (second entry).
- ``docs/phase4_diagnostics.md`` 2026-09-26 (third entry: the per-window costs that price an arm,
  ``scripts/hpc/phase4/study1_phase4_arms.pbs``), 2026-11-27 (the partial windows).
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.acquisition.phase1_run import CLEAN_RECORD, read_clean_record, require_reproduced
from gcpsig.anomaly import scan as scan_module
from gcpsig.anomaly._holdout_cache import cache_key, cache_path, read_cache
from gcpsig.anomaly.enrichment import (
    AGGREGATE_P_THRESHOLD,
    STRUCTURE_Q_BAND,
    AggregateEnrichment,
    AggregateScoreField,
    EventWindow,
    aggregate_enrichment,
    aggregate_span_days,
    cross_day_structure,
    empty_days,
)
from gcpsig.anomaly.scan import (
    _SCAN_SIGNATURE_DEPTH,
    HOLDOUT_FRACTION,
    STRIDE_SECONDS,
    WINDOW_SECONDS,
    Unscored,
)
from gcpsig.anomaly.score import K_NEIGHBORS
from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_run import (
    CACHE_DIR,
    END_POSITIONS,
    FIT_PICKLE,
    RUN_REPLICATE,
    VERDICT_FILE,
    Phase4RunPlan,
    _calendar_failures,
    _clone_archive_seen,
    _clone_label_of,
    _commit_failures,
    _count,
    _fit_commit,
    _number,
    _registered_value_failures,
    _require_the_clone_the_fit_saw,
    _run_field,
    _sha256,
    _span_failures,
    plan_from_record,
    plan_record,
    read_fit_record,
    read_phase4_verdict,
    require_clone_verdict,
    run_dir,
)
from gcpsig.controls.phase4_scan_run import (
    FIT_RECORD,
    block_record_name,
    chunk_path,
    load_fit,
    read_record,
    recorded_chunks,
    save_fit,
    scan_and_save_chunks,
    write_exclusive,
)
from gcpsig.controls.runners._verdict import (
    VerdictPayload,
    read_verdict_envelope,
    run_provenance,
    write_verdict,
)
from gcpsig.controls.runners.phase4_anomaly_scan import _build_config_echo, check_phase4_inputs
from gcpsig.controls.runners.phase4_enrichment_control import events_digest
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, complete_subpaths, window_feature
from gcpsig.paths.window import build_window
from gcpsig.supervised.phase3.features import ArmRunRefusedError

#: §8's two arms that re-run Phase 4 (amendment 2026-11-12, decision 3), by the names Phase 3's
#: driver and Phase 5's run give them (``gcpsig.supervised.phase3.driver.ARMS``,
#: ``gcpsig.network.phase5_run.ARMS``; the three are held equal by a test).
SECTION_8_ARMS: Final[tuple[str, ...]] = ("out_of_bound_excluded", "error_list")

#: How an arm's scorer is fitted. A fork, built at its recommended value; any other value is refused
#: (:func:`require_built_holdout_fit`). Recommended ``"refit"``: the arm refits the scan's 10% holdout
#: fit on its own trials, at the primary run's holdout positions (the same draw, read from the
#: primary's cache and checked against its fit), and scans and composes on that fit. Everything
#: derived from trial values is then the arm's: §8 removes the arm's trials "from the windows and
#: their baselines alike", and the holdout corpus is the scan's baseline, the reference every score
#: is a distance from; a corpus that kept the removed trials would score the arm's windows against
#: the primary's data. Only the structure is shared (holdout positions, calendar, admission, grid).
#: Alternative: ``"reuse_primary"``, the primary's fit kept and the arm's windows rescanned and
#: recomposed on it, its corpus holding trials the arm removes. Priced from recorded measurements in
#: ``scripts/hpc/phase4/study1_phase4_arms.pbs``: the refit adds the holdout fit's ≈25 core-hours to
#: the out-of-bound arm and ≈25-50 to the error-list arm, of ≈579 and ≈579-982 an arm in all; both
#: arms ≈1,157-1,561 core-hours refitted against ≈1,107-1,485 reused. DECIDED by the owner on
#: 2026-12-06, "refit", as recommended (``docs/preregistration_design_notes.md`` 2026-12-06); no run
#: has been made.
ARM_HOLDOUT_FIT: Final[str] = "refit"
#: The holdout fits an arm could be built with; only :data:`ARM_HOLDOUT_FIT`'s is.
HOLDOUT_FIT_OPTIONS: Final[tuple[str, ...]] = ("refit", "reuse_primary")

#: An arm's verdict's control id, the primary's and the clone's being their own.
ARM_CONTROL_ID: Final[str] = "phase4_section8_arm"
#: The arm's verdict, under the arm's directory.
ARM_VERDICT_FILE: Final[str] = f"{ARM_CONTROL_ID}.json"
#: The arm's fitted scorer and its record, named apart from the primary run's ``fit.pkl`` and
#: ``fit.json`` so neither run's driver reads the other's directory as its own.
ARM_FIT_PICKLE: Final[str] = "arm_fit.pkl"
ARM_FIT_RECORD: Final[str] = "arm_fit.json"

_SHA256_HEX = re.compile(r"[0-9a-f]{64}")

#: What an arm's verdict says of §6.6's own sensitivity arms.
SENSITIVITY_ARMS_NOT_RERUN: Final[str] = (
    "Not re-run: §6.6's three sensitivity arms (all events, the headline less Peace-Day events, the "
    "Include-rejected events added) decide nothing in the primary run, and §8 re-runs the tests "
    "that place a result in a §7.4 outcome (amendment 2026-11-12, decision 3): §6.6's test on the "
    "headline set, and Q."
)


def _no_check() -> None:
    return None


def require_built_holdout_fit(value: str | None = None) -> None:
    """Refuse an arm's holdout fit other than the one built, :data:`ARM_HOLDOUT_FIT`'s ``"refit"``.

    ``value`` is a record's, checked against the constant; left out, the constant itself is checked.

    Raises
    ------
    ValueError
        If :data:`ARM_HOLDOUT_FIT` is not ``"refit"``, or ``value`` is given and is not it.
    """
    if ARM_HOLDOUT_FIT != "refit":
        raise ValueError(
            f"ARM_HOLDOUT_FIT is {ARM_HOLDOUT_FIT!r}; only the arm's own refit on the primary's "
            f"holdout draw is built (of {HOLDOUT_FIT_OPTIONS})"
        )
    if value is not None and value != ARM_HOLDOUT_FIT:
        raise ValueError(f"the arm was fitted by {value!r}, not by {ARM_HOLDOUT_FIT!r}")


def _require_arm(arm: object) -> str:
    if not isinstance(arm, str) or arm not in SECTION_8_ARMS:
        raise ValueError(f"§8's Phase-4 arms are {SECTION_8_ARMS}, not {arm!r}")
    return arm


@dataclass(frozen=True)
class ArmWindowFeatures:
    """An arm's window features: §6.6's scored window read on the primary's cells, the feature on the arm's.

    Called with a window's start and length (:data:`gcpsig.anomaly.scan.WindowFeatures`):

    1. the primary analysis's window is built from ``primary_archive`` and read for §6.6's scored
       window as the primary run reads it: no complete sub-path, :attr:`Unscored.NO_FEATURE`; some
       and not all, :attr:`Unscored.PARTIAL`;
    2. otherwise the arm's window: the out-of-bound arm's is the primary's with its out-of-bound
       trials removed, the error-list arm's is built from ``arm_archive``, Phase 1's error-list
       cleaning;
    3. a window the removal leaves with a sub-path not complete refuses the arm's run
       (:class:`~gcpsig.supervised.phase3.features.ArmRunRefusedError`); see the module's note on
       the open reading;
    4. otherwise the §5.1 feature of the arm's window, as the primary's is computed (L = 5,
       τ_s* = 3 s).

    Raises
    ------
    ValueError
        At construction, if ``arm`` is not one of :data:`SECTION_8_ARMS`, or the out-of-bound arm's
        archive is not the primary's, or the error-list arm's is.
    """

    arm: str
    primary_archive: Path
    arm_archive: Path

    def __post_init__(self) -> None:
        """Check the arm and its two archives."""
        _require_arm(self.arm)
        same = Path(self.primary_archive).resolve() == Path(self.arm_archive).resolve()
        if (self.arm == "out_of_bound_excluded") is not same:
            raise ValueError(
                "the out-of-bound arm reads the primary's archive and the error-list arm another; "
                f"the {self.arm} arm was given {self.arm_archive} beside the primary's "
                f"{self.primary_archive}"
            )

    def __call__(
        self, t_start: datetime, window_seconds: int
    ) -> npt.NDArray[np.float64] | Unscored:
        """Return the window's arm feature, or why §6.6 leaves it unscored.

        Raises
        ------
        ArmRunRefusedError
            If the primary scores the window and the arm's removal leaves a sub-path of it not
            complete.
        """
        primary = build_window(self.primary_archive, t_start, window_seconds)
        complete = complete_subpaths(primary.reported_seconds(), tau=SUBPATH_TAU_HEADLINE)
        if not complete.any():
            return Unscored.NO_FEATURE
        if not complete.all():
            return Unscored.PARTIAL
        window = (
            primary.without_out_of_bound()
            if self.arm == "out_of_bound_excluded"
            else build_window(self.arm_archive, t_start, window_seconds)
        )
        left = complete_subpaths(window.reported_seconds(), tau=SUBPATH_TAU_HEADLINE)
        if not left.all():
            raise ArmRunRefusedError(
                f"the {self.arm} arm leaves the window at {t_start.isoformat()}, which the primary "
                f"analysis scores, with {int(left.sum())} of {left.size} sub-paths complete: §8 "
                "refuses the arm's run rather than run it without the window"
            )
        return window_feature(window, tau=SUBPATH_TAU_HEADLINE, depth=_SCAN_SIGNATURE_DEPTH)


def _features_of(fit_doc: Mapping[str, Any]) -> ArmWindowFeatures:
    return ArmWindowFeatures(
        arm=_require_arm(fit_doc.get("arm")),
        primary_archive=Path(str(fit_doc.get("primary_archive"))),
        arm_archive=Path(str(fit_doc.get("archive"))),
    )


# ----------------------------------------------------------------------------------- the fit


def read_arm_fit_record(out_dir: Path) -> dict[str, Any]:
    """Return the arm's fit record.

    Raises
    ------
    FileNotFoundError
        If the arm is not fitted: no record, or a record with no fit beside it.
    """
    rep = run_dir(out_dir)
    if not (rep / ARM_FIT_RECORD).exists() or not (rep / ARM_FIT_PICKLE).exists():
        raise FileNotFoundError(f"no §8 arm is fitted in {out_dir}")
    return read_record(rep / ARM_FIT_RECORD)


def _primary_fit_failures(
    primary_doc: Mapping[str, Any],
    plan: Phase4RunPlan,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
) -> list[str]:
    """Why the primary run is not this run's: its kind, its commit, its calendar."""
    failures = []
    if plan.kind != "real":
        failures.append(f"the primary run is a {plan.kind} run; §8's arms are the real run's")
    if _fit_commit(primary_doc) != git_head:
        failures.append(
            f"the primary run was fitted at {_fit_commit(primary_doc)!r}, not at {git_head!r}"
        )
    if (events_digest(events), events_digest(rejected_events)) != (
        primary_doc.get("calendar_sha256"),
        primary_doc.get("rejected_sha256"),
    ):
        failures.append(
            "the events are not the ones the primary run was fitted with: accepted "
            f"{events_digest(events)} and rejected {events_digest(rejected_events)}, against "
            f"{primary_doc.get('calendar_sha256')} and {primary_doc.get('rejected_sha256')}"
        )
    return failures


def _seen_sha(doc: Mapping[str, Any], key: str, field: str) -> object:
    seen = doc.get(key)
    return seen.get(field) if isinstance(seen, Mapping) else None


def _arm_archive_failures(
    arm: str, archive: Path, primary_archive: Path, *, git_head: str
) -> tuple[list[str], dict[str, Any] | None]:
    """Why ``archive`` is not the arm's; and the error-list cleaning's record, for that arm."""
    same = archive.resolve() == primary_archive.resolve()
    if arm == "out_of_bound_excluded":
        if not same:
            return [
                f"the out-of-bound arm removes trials from the primary's archive "
                f"{primary_archive}, not from {archive}"
            ], None
        return [], None
    if same:
        return [
            f"the error-list arm reads Phase 1's error-list cleaning, not the primary's archive "
            f"{primary_archive}"
        ], None
    try:
        record = read_clean_record(archive, span="archive", git_head=git_head, arm="error_list")
    except ValueError as exc:
        return [str(exc)], None
    return [], {
        "record_sha256": _sha256(archive / CLEAN_RECORD),
        "arm": record["arm"],
        "git_head": record["git_head"],
    }


def _primary_draw(
    primary_out: Path, primary_doc: Mapping[str, Any], plan: Phase4RunPlan
) -> tuple[str, bytes, tuple[datetime, ...]]:
    """Return the primary run's holdout draw: its cache key, its cache file's bytes and windows.

    The draw is the primary fit's own, read from the cache its fit wrote and checked against the
    windows its pickled fit held out and the count its record names; nothing is drawn here.

    Raises
    ------
    ValueError
        If the record's key is not the address of the run's sampling parameters, the cache holds no
        entry for it, or the entry's windows are not the primary fit's.
    """
    key = cache_key(
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        seed=RNG_SEED,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
        holdout_fraction=HOLDOUT_FRACTION,
    )
    if primary_doc.get("cache_key") != key:
        raise ValueError(
            f"the primary fit's holdout draw is {primary_doc.get('cache_key')!r}, not the main "
            f"set's at the registered seed, geometry and fraction ({key})"
        )
    cache_dir = primary_out / CACHE_DIR
    entry = read_cache(cache_dir, key)
    if entry is None:
        raise ValueError(f"the primary run's holdout draw {key} is not in {cache_dir}")
    held = load_fit(run_dir(primary_out) / FIT_PICKLE).holdout_window_starts
    if entry.holdout_window_starts != held or len(held) != primary_doc.get("n_holdout"):
        raise ValueError(
            f"the cached draw {key} holds {len(entry.holdout_window_starts)} windows that are not "
            f"the {len(held)} the primary fit held out (its record: {primary_doc.get('n_holdout')!r})"
        )
    return key, cache_path(cache_dir, key).read_bytes(), held


def _copy_draw(out_dir: Path, key: str, data: bytes) -> None:
    """Put the primary's draw in the arm's cache, or find it there already, byte for byte."""
    target = cache_path(out_dir / CACHE_DIR, key)
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError(f"{target} is not the primary run's holdout draw")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    write_exclusive(target, data)


def fit_arm(
    arm: str,
    archive_dir: Path,
    out_dir: Path,
    primary_out: Path,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
    clone_archive: Path | None = None,
    phase1_verdict: Path | None = None,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Check an arm's inputs, refit the scorer on the primary's holdout draw, write the fit and record.

    Refused before any archive is read, in this order (the primary fit's own order where it has the
    check, :func:`gcpsig.controls.phase4_run.fit_run`):

    1. the holdout fit is the built one (:func:`require_built_holdout_fit`), and ``arm`` is §8's;
    2. the primary run is this run's: fitted (``primary_out``'s record and fit), a real run, at
       ``git_head``, on the events given, which are the main set's registered calendar
       (:func:`~gcpsig.controls.runners.phase4_anomaly_scan.check_phase4_inputs`);
    3. the Phase-1 hold: ``phase1_verdict`` releases a real run at ``git_head``
       (:func:`gcpsig.acquisition.phase1_run.require_reproduced`), and is the verdict that released
       the primary, by sha256;
    4. the holdout draw is the primary's (:func:`_primary_draw`);
    5. the arm's directory is not the primary's, and holds no arm's fit;
    6. the archive is a directory, and the arm's: the primary's for the out-of-bound arm; for the
       error-list arm another, Phase 1's error-list cleaning of the whole span at ``git_head``
       (:func:`gcpsig.acquisition.phase1_run.read_clean_record`); and not labelled a pseudorandom
       clone (:func:`~gcpsig.controls.phase4_run._clone_label_of`, as a real run's fit refuses);
    7. the main-set clone is built (``clone_archive``,
       :func:`~gcpsig.controls.phase4_run.read_clone_label`), and is the clone the primary waited
       for, by its label's sha256.

    The draw is then copied into the arm's cache.
    Then the scorer is fitted as the primary's is, at the production defaults, on the arm's features
    (:class:`ArmWindowFeatures`), and the fit must have read the copied draw (a cache hit, the same
    key and windows) and fitted on as many holdout windows as the primary's, since which are fitted
    is read on the primary's cells. The record is written last, after ``before_record``.

    Raises
    ------
    ValueError
        For any refusal above but the hold; if the fit did not read the primary's draw or fitted on
        another count; and :class:`~gcpsig.supervised.phase3.features.ArmRunRefusedError` (a
        ``ValueError``) if a holdout window the primary fits is left short by the arm's removal.
    TypeError, ValueError
        As :func:`~gcpsig.controls.runners.phase4_anomaly_scan.check_phase4_inputs`.
    Phase1HoldError
        If the Phase-1 verdict is missing or does not release a real run
        (:class:`gcpsig.acquisition.phase1_run.Phase1HoldError`), before the archive is touched.
    FileNotFoundError
        If the primary run is not fitted, or ``archive_dir`` is not a directory.
    FileExistsError
        If the arm is fitted already.
    """
    require_built_holdout_fit()
    _require_arm(arm)
    primary_out = Path(primary_out)
    primary_doc = read_fit_record(primary_out)
    plan = plan_from_record(primary_doc)
    failures = _primary_fit_failures(primary_doc, plan, events, rejected_events, git_head=git_head)
    if failures:
        raise ValueError("the primary run is not this run's: " + "; ".join(failures))
    check_phase4_inputs(
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=False,
    )
    phase1_seen = require_reproduced(phase1_verdict, git_head=git_head)
    if phase1_seen["sha256"] != _seen_sha(primary_doc, "phase1_verdict_seen", "sha256"):
        raise ValueError(
            f"the Phase-1 verdict {phase1_seen['sha256']} is not the one that released the primary "
            f"run ({_seen_sha(primary_doc, 'phase1_verdict_seen', 'sha256')!r})"
        )
    key, draw, held = _primary_draw(primary_out, primary_doc, plan)
    out = Path(out_dir)
    if out.resolve() == primary_out.resolve():
        raise ValueError(f"an arm runs in a directory of its own, not the primary run's {out}")
    rep = run_dir(out)
    if (rep / ARM_FIT_RECORD).exists():
        raise FileExistsError(f"the arm is fitted already: {rep / ARM_FIT_RECORD}")
    archive = Path(archive_dir)
    if not archive.is_dir():
        raise FileNotFoundError(f"archive_dir does not exist: {archive}")
    primary_archive = Path(str(primary_doc.get("archive")))
    failures, cleaning = _arm_archive_failures(arm, archive, primary_archive, git_head=git_head)
    if failures:
        raise ValueError(f"{archive} is not the {arm} arm's archive: " + "; ".join(failures))
    _clone_label_of(archive, plan, git_head=git_head)
    clone_seen = _clone_archive_seen(clone_archive, plan, git_head=git_head)
    primary_clone = _seen_sha(primary_doc, "clone_archive_seen", "label_sha256")
    if clone_seen is None or clone_seen["label_sha256"] != primary_clone:
        raise ValueError(
            f"the main-set clone given is not the one the primary run waited for "
            f"({primary_clone!r})"
        )
    _copy_draw(out, key, draw)
    rep.mkdir(parents=True, exist_ok=True)
    (rep / ARM_FIT_PICKLE).unlink(missing_ok=True)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    fit = scan_module.fit_holdout_scorer(
        archive,
        plan.grid.start,
        plan.grid.end,
        holdout_cache_dir=out / CACHE_DIR,
        seed=RNG_SEED,
        window_seconds=WINDOW_SECONDS,
        stride_seconds=STRIDE_SECONDS,
        holdout_fraction=HOLDOUT_FRACTION,
        k_neighbors=K_NEIGHBORS,
        features=ArmWindowFeatures(arm, primary_archive, archive),
    )
    if not fit.cache_hit or fit.cache_key != key or fit.holdout_window_starts != held:
        raise ValueError(
            f"the arm's fit did not read the primary's holdout draw {key}: cache hit "
            f"{fit.cache_hit}, key {fit.cache_key}"
        )
    if fit.n_holdout_signatures_fit != primary_doc.get("n_holdout_signatures_fit"):
        raise ValueError(
            f"the arm fitted {fit.n_holdout_signatures_fit} holdout windows, the primary "
            f"{primary_doc.get('n_holdout_signatures_fit')!r}: which are fitted is read on the "
            "primary's cells, so the archive the primary read is not the one read now"
        )
    save_fit(fit, rep / ARM_FIT_PICKLE)
    before_record()
    doc = {
        "arm": arm,
        "holdout_fit": ARM_HOLDOUT_FIT,
        "plan": plan_record(plan),
        "archive": str(archive.resolve()),
        "primary_archive": str(primary_archive.resolve()),
        "primary_run": str(primary_out.resolve()),
        "primary_fit_record_sha256": _sha256(run_dir(primary_out) / FIT_RECORD),
        "error_list_cleaning": cleaning,
        "calendar_sha256": events_digest(events),
        "rejected_sha256": events_digest(rejected_events),
        "clone_archive_seen": clone_seen,
        "phase1_verdict_seen": phase1_seen,
        "seed": int(RNG_SEED),
        "holdout_fraction": float(HOLDOUT_FRACTION),
        "k_neighbors": int(fit.scorer.k),
        "n_holdout": len(fit.holdout_window_starts),
        "n_holdout_signatures_fit": int(fit.n_holdout_signatures_fit),
        "cache_key": fit.cache_key,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=1, git_head=git_head
        ),
    }
    write_exclusive(rep / ARM_FIT_RECORD, json.dumps(doc, indent=1, default=str).encode("utf-8"))
    return doc


# ---------------------------------------------------------------------------------- the scan


def scan_arm_block(
    archive_dir: Path,
    out_dir: Path,
    index: int,
    *,
    workers: int,
    git_head: str,
    before_record: Callable[[], None] = _no_check,
) -> dict[str, Any]:
    """Scan one block of the arm's chunks on its one fit, with its features; write the block's record.

    The primary's :func:`~gcpsig.controls.phase4_run.scan_block`, on the arm's fit and with the
    arm's window features (:class:`ArmWindowFeatures`, rebuilt from the fit's record), so each
    chunk is saved with its record as it finishes and a resubmitted block scans only what is
    missing.

    Raises
    ------
    FileNotFoundError
        If the arm is not fitted.
    ValueError
        If ``index`` is not a block of the plan, ``archive_dir`` is not the archive the arm was
        fitted on, or the fit was made at another commit than ``git_head``; and
        :class:`~gcpsig.supervised.phase3.features.ArmRunRefusedError` if a scored window is left
        short by the arm's removal.
    """
    fit_doc = read_arm_fit_record(out_dir)
    require_built_holdout_fit(fit_doc.get("holdout_fit"))
    plan = plan_from_record(fit_doc)
    blocks = plan.blocks()
    if not 0 <= index < len(blocks):
        raise ValueError(f"block {index} is outside the plan's {len(blocks)} blocks")
    if _fit_commit(fit_doc) != git_head:
        raise ValueError(f"the arm was fitted at {_fit_commit(fit_doc)!r}, not at {git_head!r}")
    archive = Path(archive_dir)
    if archive.resolve() != Path(str(fit_doc.get("archive"))).resolve():
        raise ValueError(f"the arm was fitted on {fit_doc.get('archive')!r}, not on {archive}")
    features = _features_of(fit_doc)
    fit = load_fit(run_dir(out_dir) / ARM_FIT_PICKLE)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    skipped = scan_and_save_chunks(
        archive,
        fit,
        plan.grid,
        blocks[index].chunks,
        out_dir,
        RUN_REPLICATE,
        workers=workers,
        git_head=git_head,
        features=features,
    )
    before_record()
    doc = {
        "arm": features.arm,
        "index": index,
        "replicate": RUN_REPLICATE,
        "chunks_scanned": sorted(skipped),
        "windows_skipped": {str(k): v for k, v in sorted(skipped.items())},
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=workers, git_head=git_head
        ),
    }
    stamp = started.strftime("%Y%m%dT%H%M%S%f")
    write_exclusive(
        run_dir(out_dir) / block_record_name(index, stamp),
        json.dumps(doc, indent=1, default=str).encode("utf-8"),
    )
    return doc


# ------------------------------------------------------------------------------ the verdict


@dataclass(frozen=True)
class Phase4ArmResult:
    """One §8 arm's Phase-4 result, as its verdict records it.

    Attributes
    ----------
    arm
        ``"out_of_bound_excluded"`` or ``"error_list"``.
    holdout_fit
        :data:`ARM_HOLDOUT_FIT` at the fit.
    enrichment
        §6.6's test on the arm's field, the headline event set: the two rules and their min-p over
        the whole-week shifts (:func:`~gcpsig.anomaly.enrichment.aggregate_enrichment`).
    structure_q
        Outcome 5's Box–Pierce Q on the arm's field, over day lags 1–7.
    structure_q_band
        The band Q is reported against, 18.42.
    structure_empty_days
        The days with no scored window, which Q leaves out.
    synthetic_stand_in
        ``False``: an arm is the real run's.
    config_echo
        The primary verdict's echo's form, for the arm's run: its archive, span, calendar, counts
        and the registered constants.
    primary
        The primary run's verdict the arm was composed beside: its run directory, the sha256 of its
        bytes and its commit. The composer reads the primary's numbers from that verdict, which it
        ties to this one by the sha256.
    sensitivity_arms
        :data:`SENSITIVITY_ARMS_NOT_RERUN`.
    """

    arm: str
    holdout_fit: str
    enrichment: AggregateEnrichment
    structure_q: float | None
    structure_q_band: float
    structure_empty_days: int
    synthetic_stand_in: bool
    config_echo: dict[str, Any]
    primary: dict[str, Any]
    sensitivity_arms: str


def compose_arm_field(
    score_field: AggregateScoreField,
    *,
    start_date: datetime,
    end_date: datetime,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    archive_dir: str,
    holdout_size: int,
    n_skipped: int,
    n_partial: int,
    holdout_fraction: float,
    k_neighbors: int,
    seed: int,
) -> tuple[AggregateEnrichment, float | None, int, dict[str, Any]]:
    """Run §6.6's test on the headline set and Q on an arm's field, as the primary composes its own.

    The steps of :func:`~gcpsig.controls.runners.phase4_anomaly_scan.compose_phase4_anomaly_scan`
    that §8 re-runs, by the same calls in the same order: the inputs checked as a real run's, the
    field checked to be the span's, the headline's enrichment, Q and its empty days, and the echo.
    The three sensitivity arms are not composed (:data:`SENSITIVITY_ARMS_NOT_RERUN`). A test holds
    this equal to that function's headline, Q, empty days and echo on one field.

    Returns
    -------
    tuple
        The headline's :class:`~gcpsig.anomaly.enrichment.AggregateEnrichment`, Q, its empty days
        and the echo.

    Raises
    ------
    TypeError, ValueError
        As :func:`~gcpsig.controls.runners.phase4_anomaly_scan.check_phase4_inputs` for a real run;
        if the field is not the span's, or the headline has no event with a scored window.
    """
    arms = check_phase4_inputs(
        start_date=start_date,
        end_date=end_date,
        events=events,
        rejected_events=rejected_events,
        synthetic_stand_in=False,
    )
    days = aggregate_span_days(start_date, end_date)
    if score_field.start != pd.Timestamp(start_date).tz_convert("UTC") or (
        score_field.n_days != days
    ):
        raise ValueError(
            f"the score field covers {score_field.n_days} days from {score_field.start}, not the "
            f"span's {days} from {start_date.isoformat()}"
        )
    headline = aggregate_enrichment(score_field, arms.headline)
    structure_q = cross_day_structure(score_field)
    echo = _build_config_echo(
        archive_dir=archive_dir,
        start_date=start_date,
        end_date=end_date,
        synthetic_stand_in=False,
        pseudorandom_clone=False,
        holdout_fraction=holdout_fraction,
        k_neighbors=k_neighbors,
        seed=seed,
        holdout_size=holdout_size,
        n_scored=score_field.n_windows_scored,
        n_skipped=n_skipped,
        n_partial=n_partial,
        calendar_sha256=events_digest(events),
        rejected_sha256=events_digest(rejected_events),
    )
    return headline, structure_q, empty_days(score_field), echo


#: The primary verdict's counts an arm's must equal: §6.6's scored window is read on its cells.
_SHARED_COUNTS: Final[tuple[str, ...]] = ("holdout_size", "n_scored", "n_skipped", "n_partial")


def _primary_verdict_failures(
    envelope: Mapping[str, Any], fit_doc: Mapping[str, Any], *, git_head: str
) -> list[str]:
    """Why the primary run's verdict is not the one this arm is composed beside."""
    try:
        read_phase4_verdict(envelope)
    except ValueError as refused:
        return [str(refused)]
    failures = []
    if envelope.get("git_commit") != git_head:
        failures.append(
            f"the primary verdict was composed at {envelope.get('git_commit')!r}, not at "
            f"{git_head!r}"
        )
    echo = envelope["result"]["config_echo"]
    recorded = echo.get("archive_dir")
    if not isinstance(recorded, str) or (
        Path(recorded).resolve() != Path(str(fit_doc.get("primary_archive"))).resolve()
    ):
        failures.append(
            f"the primary verdict read {recorded!r}, not the archive the arm's primary fit read "
            f"({fit_doc.get('primary_archive')!r})"
        )
    # The calendar is not compared here: the primary's reader holds its echo to the registered
    # calendar, and the arm's fit held its events there (check_phase4_inputs), so the two agree.
    return failures


def compose_arm(
    out_dir: Path,
    events: Sequence[EventWindow],
    rejected_events: Sequence[EventWindow],
    *,
    git_head: str,
    clone_verdict: Mapping[str, Any] | None = None,
) -> Phase4ArmResult:
    """Compose the arm's chunks into §6.6's test and Q, beside the primary run's verdict.

    Refused before a score is read, in this order:

    1. the arm's record names the built holdout fit, and §8's arm;
    2. the main-set clone's verdict admits a real run's composition at ``git_head``, on another
       archive than the arm's, and is the clone the arm's fit waited for (the Lock-in clause; as the
       primary's :func:`~gcpsig.controls.phase4_run.compose_run`);
    3. the primary run's verdict, ``VERDICT_FILE`` in the primary run the arm's fit read, passes its
       own reading (:func:`~gcpsig.controls.phase4_run.read_phase4_verdict`: real, the registered
       constants, the main set, the registered calendar, its counts and zone), names ``git_head``,
       and read the archive the arm's primary fit read; its sha256 is kept, so the composer ties
       the arm to the verdict it reads.

    Then the arm's records and chunks are read as the primary's are
    (:func:`~gcpsig.controls.phase4_run._run_field`: every record at ``git_head``, every chunk's on
    the arm's archive, the events the fit's), its counts must be the primary verdict's (holdout,
    scored, and the two unscored), and :func:`compose_arm_field` runs §6.6's test and Q.

    Raises
    ------
    FileNotFoundError
        If the arm is not fitted, or the primary run has no verdict.
    ValueError
        For any refusal above, a record or chunk :func:`~gcpsig.controls.phase4_run._run_field`
        refuses, or counts that are not the primary's.
    """
    fit_doc = read_arm_fit_record(out_dir)
    require_built_holdout_fit(fit_doc.get("holdout_fit"))
    arm = _require_arm(fit_doc.get("arm"))
    plan = plan_from_record(fit_doc)
    require_clone_verdict(
        clone_verdict, git_head=git_head, real_archive=Path(str(fit_doc.get("archive")))
    )
    _require_the_clone_the_fit_saw(fit_doc, clone_verdict)
    primary_path = Path(str(fit_doc.get("primary_run"))) / VERDICT_FILE
    if not primary_path.is_file():
        raise FileNotFoundError(f"the primary run has no verdict: {primary_path}")
    envelope = read_verdict_envelope(primary_path)
    failures = _primary_verdict_failures(envelope, fit_doc, git_head=git_head)
    if failures:
        raise ValueError(
            "the primary run's verdict is not the one this arm is composed beside: "
            + "; ".join(failures)
        )
    primary_sha = _sha256(primary_path)
    run = _run_field(out_dir, fit_doc, plan, events, rejected_events, git_head=git_head)
    echo = envelope["result"]["config_echo"]
    counts = {
        "holdout_size": fit_doc.get("n_holdout"),
        "n_scored": run.field.n_windows_scored,
        "n_skipped": run.n_skipped,
        "n_partial": run.n_partial,
    }
    if counts != {k: echo.get(k) for k in _SHARED_COUNTS}:
        raise ValueError(
            f"the arm's counts {counts} are not the primary verdict's "
            f"{ {k: echo.get(k) for k in _SHARED_COUNTS} }: §6.6's scored window is read on the "
            "primary's cells"
        )
    headline, structure_q, empty, arm_echo = compose_arm_field(
        run.field,
        start_date=plan.grid.start,
        end_date=plan.grid.end,
        events=events,
        rejected_events=rejected_events,
        archive_dir=str(run.archive.resolve()),
        holdout_size=int(fit_doc["n_holdout"]),
        n_skipped=run.n_skipped,
        n_partial=run.n_partial,
        holdout_fraction=float(fit_doc["holdout_fraction"]),
        k_neighbors=int(fit_doc["k_neighbors"]),
        seed=int(fit_doc["seed"]),
    )
    return Phase4ArmResult(
        arm=arm,
        holdout_fit=str(fit_doc["holdout_fit"]),
        enrichment=headline,
        structure_q=structure_q,
        structure_q_band=float(STRUCTURE_Q_BAND),
        structure_empty_days=empty,
        synthetic_stand_in=False,
        config_echo=arm_echo,
        primary={
            "run": str(primary_path.parent.resolve()),
            "verdict_sha256": primary_sha,
            "git_commit": str(envelope["git_commit"]),
        },
        sensitivity_arms=SENSITIVITY_ARMS_NOT_RERUN,
    )


def write_arm_verdict(
    result: Phase4ArmResult, out_dir: Path, *, git_commit: str, notes: str = ""
) -> VerdictPayload:
    """Write the arm's verdict once, under :data:`ARM_CONTROL_ID`, naming ``git_commit``.

    Raises
    ------
    FileExistsError
        If the verdict exists.
    """
    return write_verdict(
        result,
        Path(out_dir) / ARM_VERDICT_FILE,
        control_id=ARM_CONTROL_ID,
        notes=notes,
        allow_overwrite=False,
        git_commit=git_commit,
    )


def arm_status(out_dir: Path) -> dict[str, Any]:
    """Return the arm's progress: its arm, fitted, chunks done of the plan's, verdict written."""
    rep = run_dir(out_dir)
    if not (rep / ARM_FIT_RECORD).exists():
        return {"arm": None, "fitted": False, "chunks_done": 0, "chunks": None, "verdict": False}
    fit_doc = read_record(rep / ARM_FIT_RECORD)
    plan = plan_from_record(fit_doc)
    recorded = recorded_chunks(out_dir, RUN_REPLICATE)
    chunks = plan.chunks()
    done = sum(
        c.index in recorded and chunk_path(out_dir, RUN_REPLICATE, c).exists() for c in chunks
    )
    return {
        "arm": fit_doc.get("arm"),
        "fitted": (rep / ARM_FIT_PICKLE).exists(),
        "chunks_done": done,
        "chunks": len(chunks),
        "blocks": len(plan.blocks()),
        "verdict": (Path(out_dir) / ARM_VERDICT_FILE).exists(),
    }


# ------------------------------------------------------------------------------- the reading


@dataclass(frozen=True)
class Phase4ArmReading:
    """What the outcome composer reads from one §8 arm's Phase-4 verdict, once audited.

    Attributes
    ----------
    arm
        ``"out_of_bound_excluded"`` or ``"error_list"``.
    p_value
        §6.6's min-p on the arm, read at §6.6's 0.01 beside the primary's.
    full_p_value, central_p_value, full_statistic, central_statistic, full_n_events, central_n_events
        Each rule's own p, ``T`` and event count ``M``.
    structure_q, structure_q_band, structure_empty_days
        Outcome 5's Q on the arm, the band it is reported against, and the days it leaves out.
    holdout_size, n_scored, n_skipped, n_partial
        The arm's counts, which are the primary's.
    primary_verdict_sha256, primary_git_commit
        The primary verdict the arm was composed beside.
    git_commit
        The commit the arm's verdict names.
    """

    arm: str
    p_value: float
    full_p_value: float
    central_p_value: float
    full_statistic: float
    central_statistic: float
    full_n_events: int
    central_n_events: int
    structure_q: float
    structure_q_band: float
    structure_empty_days: int
    holdout_size: int
    n_scored: int
    n_skipped: int
    n_partial: int
    primary_verdict_sha256: str
    primary_git_commit: str
    git_commit: str


def _rule_failures(enrichment: Mapping[str, Any]) -> list[str]:
    failures = []
    for rule in ("full", "central"):
        entry = enrichment.get(rule)
        entry = entry if isinstance(entry, dict) else {}
        p = _number(entry.get("p_value"))
        if p is None or not 0.0 < p <= 1.0:
            failures.append(f"the {rule} rule reports no p: {entry.get('p_value')!r}")
        if _number(entry.get("statistic")) is None or not _count(entry.get("n_events")):
            failures.append(
                f"the {rule} rule reports no statistic or event count: "
                f"{entry.get('statistic')!r}, {entry.get('n_events')!r}"
            )
    return failures


def arm_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every reason ``envelope`` cannot be read as a §8 arm's Phase-4 verdict; empty is a pass.

    - it is an arm's verdict (:data:`ARM_CONTROL_ID`), at a known commit, of one of §8's arms,
      fitted by the built holdout fit, and real: ``synthetic_stand_in`` and the echo's
      ``pseudorandom_clone`` both ``False``;
    - its registered constants, its span and its calendar are the primary verdict's must be
      (the primary's reader's checks);
    - its counts account for the grid as the primary's must (scored, held out, both unscored and the
      end positions sum to the headline's grid positions, and the headline scored the windows the
      scan did);
    - §6.6's min-p and each rule's p, ``T`` and ``M`` are read, and ``significant`` is the min-p's
      against 0.01; Q is a number, reported against 18.42, with its empty-day count;
    - it names the primary verdict it was composed beside, by sha256, at its own commit, and states
      that §6.6's sensitivity arms were not re-run.
    """
    if envelope.get("control_id") != ARM_CONTROL_ID:
        return [f"control_id {envelope.get('control_id')!r} is not {ARM_CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, dict):
        return ["the verdict has no result"]
    echo = result.get("config_echo")
    if not isinstance(echo, dict):
        return ["the result has no config_echo"]
    failures = _commit_failures(envelope)
    if result.get("arm") not in SECTION_8_ARMS:
        failures.append(f"the arm {result.get('arm')!r} is not one of §8's {SECTION_8_ARMS}")
    if result.get("holdout_fit") != ARM_HOLDOUT_FIT:
        failures.append(
            f"the arm was fitted by {result.get('holdout_fit')!r}, not by {ARM_HOLDOUT_FIT!r}"
        )
    if (
        result.get("synthetic_stand_in") is not False
        or echo.get("synthetic_stand_in") is not False
        or echo.get("pseudorandom_clone") is not False
    ):
        failures.append(
            "the arm is not the real archive's: synthetic_stand_in reads "
            f"{result.get('synthetic_stand_in')!r} and its echo {echo.get('synthetic_stand_in')!r}"
            f", pseudorandom_clone {echo.get('pseudorandom_clone')!r}"
        )
    failures.extend(_registered_value_failures(echo))
    failures.extend(_span_failures(echo))
    failures.extend(_calendar_failures(echo))
    enrichment = result.get("enrichment")
    if not isinstance(enrichment, dict):
        failures.append("the verdict has no §6.6 result")
        return failures
    counts = {k: echo.get(k) for k in _SHARED_COUNTS}
    values = [v for v in counts.values() if _count(v)]
    if len(values) != len(counts):
        failures.append(f"the counts {counts!r} are not all counts")
    elif (
        sum(values) + END_POSITIONS != enrichment.get("n_grid_windows")
        or enrichment.get("n_windows_scored") != counts["n_scored"]
    ):
        failures.append(
            f"the counts {counts!r} and {END_POSITIONS} end positions do not account for the "
            f"{enrichment.get('n_grid_windows')!r} grid positions, of which §6.6 scored "
            f"{enrichment.get('n_windows_scored')!r}"
        )
    failures.extend(_rule_failures(enrichment))
    p = _number(enrichment.get("p_value"))
    if p is None or not 0.0 < p <= 1.0:
        failures.append(f"the min-p {enrichment.get('p_value')!r} is not a probability")
    elif enrichment.get("significant") is not (p < AGGREGATE_P_THRESHOLD):
        failures.append(
            f"p = {p!r} against {AGGREGATE_P_THRESHOLD} is significant: "
            f"{p < AGGREGATE_P_THRESHOLD}; the verdict reads {enrichment.get('significant')!r}"
        )
    if _number(result.get("structure_q")) is None:
        failures.append(f"Q {result.get('structure_q')!r} was not read")
    band = result.get("structure_q_band")
    if type(band) is not float or band != STRUCTURE_Q_BAND:
        failures.append(f"Q is reported against {band!r}, not {STRUCTURE_Q_BAND}")
    if not _count(result.get("structure_empty_days")):
        failures.append(f"the empty-day count {result.get('structure_empty_days')!r} is missing")
    primary = result.get("primary")
    primary = primary if isinstance(primary, dict) else {}
    sha = primary.get("verdict_sha256")
    if not isinstance(sha, str) or _SHA256_HEX.fullmatch(sha) is None:
        failures.append(f"the arm names no primary verdict sha256: {sha!r}")
    if primary.get("git_commit") != envelope.get("git_commit"):
        failures.append(
            f"the arm was composed beside a primary verdict at {primary.get('git_commit')!r}, not "
            f"at its own commit {envelope.get('git_commit')!r}"
        )
    if result.get("sensitivity_arms") != SENSITIVITY_ARMS_NOT_RERUN:
        failures.append("the verdict does not state that §6.6's sensitivity arms were not re-run")
    return failures


def read_arm_verdict(envelope: Mapping[str, Any]) -> Phase4ArmReading:
    """Read one §8 arm's Phase-4 verdict, refusing it unless it passes :func:`arm_verdict_failures`.

    Raises
    ------
    ValueError
        Listing every audit that fails.
    """
    failures = arm_verdict_failures(envelope)
    if failures:
        raise ValueError("the §8 arm's Phase-4 verdict cannot be read: " + "; ".join(failures))
    result = envelope["result"]
    echo = result["config_echo"]
    enrichment = result["enrichment"]
    return Phase4ArmReading(
        arm=str(result["arm"]),
        p_value=float(enrichment["p_value"]),
        full_p_value=float(enrichment["full"]["p_value"]),
        central_p_value=float(enrichment["central"]["p_value"]),
        full_statistic=float(enrichment["full"]["statistic"]),
        central_statistic=float(enrichment["central"]["statistic"]),
        full_n_events=int(enrichment["full"]["n_events"]),
        central_n_events=int(enrichment["central"]["n_events"]),
        structure_q=float(result["structure_q"]),
        structure_q_band=float(result["structure_q_band"]),
        structure_empty_days=int(result["structure_empty_days"]),
        holdout_size=int(echo["holdout_size"]),
        n_scored=int(echo["n_scored"]),
        n_skipped=int(echo["n_skipped"]),
        n_partial=int(echo["n_partial"]),
        primary_verdict_sha256=str(result["primary"]["verdict_sha256"]),
        primary_git_commit=str(result["primary"]["git_commit"]),
        git_commit=str(envelope["git_commit"]),
    )


__all__ = [
    "ARM_CONTROL_ID",
    "ARM_FIT_PICKLE",
    "ARM_FIT_RECORD",
    "ARM_HOLDOUT_FIT",
    "ARM_VERDICT_FILE",
    "HOLDOUT_FIT_OPTIONS",
    "SECTION_8_ARMS",
    "SENSITIVITY_ARMS_NOT_RERUN",
    "ArmWindowFeatures",
    "Phase4ArmReading",
    "Phase4ArmResult",
    "arm_status",
    "arm_verdict_failures",
    "compose_arm",
    "compose_arm_field",
    "fit_arm",
    "read_arm_fit_record",
    "read_arm_verdict",
    "require_built_holdout_fit",
    "scan_arm_block",
    "write_arm_verdict",
]
