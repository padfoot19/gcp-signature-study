"""Apply the GCP cleaning pipeline to raw daily files.

The cleaning module turns a directory of ``basketdata-YYYY-MM-DD.csv`` files
into a parquet-backed copy of the archive, plus per-year sidecar metadata. It
implements the three published GCP cleaning rules — out-of-bound trial flagging
(``trial_sum >= 145`` or ``trial_sum <= 55``, non-strict), rotten-egg masking against
GCP's published error list (``gcpsig.acquisition.rotten_list``), and bad-day handling
(removed days dropped, short days retained at their actual length) — and preserves null
trials as ``NaN``. **No Z-scoring happens here**; that is a Phase 2 concern.

References
----------
- https://global-mind.org/gcpdata.html (data documentation)
- https://global-mind.org/errors.html (the known errors and the error list)
- ``docs/phase1_acquisition_spec.md`` §6 (cleaning rules), §7 (output schema).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.acquisition._gcp_format import (
    BAD_DAYS_REMOVED,
    DAILY_FILENAME_RE,
    OUT_OF_BOUND_HIGH,
    OUT_OF_BOUND_LOW,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
    UNSYNCHRONISED_EGGS,
)
from gcpsig.acquisition.parse import RawDayData, load_raw_day

#: PyArrow schema for the per-year parquet output (Phase 1 spec §7).
PARQUET_SCHEMA: Final[pa.Schema] = pa.schema(
    [
        ("timestamp", pa.timestamp("ns", tz="UTC")),
        ("egg_id", pa.int32()),
        ("trial_sum", pa.float32()),
        ("out_of_bound", pa.bool_()),
        ("rotten", pa.bool_()),
    ]
)

#: The archive filename grammar, from its single home (`_gcp_format.DAILY_FILENAME_RE`).
#: Was a byte-identical second copy of `parse._FILENAME_RE` until 2026-09-09 (finding R3).
_FILENAME_RE: Final[re.Pattern[str]] = DAILY_FILENAME_RE

#: The §4.2 rotten-egg exclusion, GCP's published list as transcribed from its pinned snapshot by
#: `rotten_list` (amendment 2026-11-05). Resolved from this file, like the registry's override table,
#: so the exclusion does not depend on the working directory. A missing file raises, so a checkout
#: without it cannot clean an archive with the exclusion quietly off.
DEFAULT_ROTTEN_EGG_SPEC: Final[Path] = (
    Path(__file__).resolve().parents[3] / "configs" / "rotten_eggs.json"
)


@dataclass(frozen=True)
class RottenEggPeriod:
    """One ``(egg_id, [start_utc, end_utc))`` entry from the rotten-egg JSON spec.

    Parameters
    ----------
    egg_id
        GCP egg identifier the period applies to.
    start_utc
        Inclusive UTC start of the rotten window.
    end_utc
        Exclusive UTC end of the rotten window.
    reason
        Free-text justification preserved for audit; not used by the masker.
    """

    egg_id: int
    start_utc: datetime
    end_utc: datetime
    reason: str = ""


@dataclass(frozen=True)
class YearSummary:
    """Per-year summary recorded alongside ``{YYYY}.parquet``.

    Mirrors the JSON written to ``{YYYY}.metadata.json`` (Phase 1 spec §7).
    """

    year: int
    days_processed: int
    days_removed: int
    days_short: int
    total_seconds: int
    total_egg_seconds: int
    null_trials: int
    #: Out-of-bound trials in the stream as served: every in-support trial sum ``>= 145`` or
    #: ``<= 55``, on a listed egg or not. §4.1's first count (amendment 2026-12-08, second entry),
    #: read for whether the stream was cleaned upstream.
    out_of_bound_trials: int
    #: Out-of-bound trials the cleaned archive retains: those §4.2's error list does not remove
    #: (``out_of_bound`` and not ``rotten``, so still holding their value). §4.1's second count,
    #: read for whether the retention rule and §8's out-of-bound arm had anything to act on
    #: (amendment 2026-12-08, second entry).
    out_of_bound_retained_trials: int
    rotten_egg_seconds: int
    active_eggs: tuple[int, ...]
    #: Trial sums outside the Binomial(200, ½) support 0-200, nulled and counted per §4.2 as
    #: amended 2026-10-08 (sixth entry): ``(day, egg_id, count)`` for each egg-day carrying any.
    #: A value a draw cannot produce is a corrupt byte, not the deviant draw §4.2 retains.
    out_of_support: tuple[tuple[str, int, int], ...]
    #: UTC leap-second records dropped by the parser (§4.1 as amended 2026-10-08, sixth entry).
    leap_seconds_dropped: int
    #: Provenance of the §4.2 rotten-egg exclusion: ``"<filename>:sha256=<16 hex>"`` when a
    #: spec was applied, ``None`` when the rule did not run. Without it the sidecar cannot
    #: distinguish "the pre-registered exclusion was not applied" from "it was applied and
    #: matched nothing" — both leave ``rotten_egg_seconds = 0`` and byte-identical parquet.
    #: The exclusion runs by default since 2026-11-05 (``s1-rotten-egg-exclusion``); ``None``
    #: now records an explicit opt-out.
    rotten_egg_spec: str | None
    #: Provenance of the bad-day removal list, in the same ``"<filename>:sha256=<16 hex>"``
    #: form, or ``None`` when the pre-registered ``BAD_DAYS_REMOVED`` default was used. The
    #: sibling of ``rotten_egg_spec``, and owed for the same reason one step further on: an
    #: override replaces the §4.2 list wholesale, so two runs over one raw directory can
    #: retain **disjoint** sets of days and still write a byte-identical sidecar. Review
    #: finding S7, 2026-09-09; the recorded incident this file already carries (F8,
    #: ``_load_bad_days_removed``) is about exactly this parameter re-admitting the four
    #: known-bad 1998 days "with no pointer to the cause".
    bad_days_spec: str | None
    #: Non-null trials this year from the eggs §4.2 excludes from Phases 3-5, which stay in this
    #: archive. With ``total_egg_seconds - null_trials`` it gives the share the exclusion removes,
    #: which §4.2 reports (amendment 2026-11-05).
    unsynchronised_egg_seconds: int
    parquet_path: Path
    metadata_path: Path

    def to_metadata_dict(self) -> dict[str, object]:
        """Render the summary as the dict serialised to the sidecar JSON file."""
        return {
            "year": self.year,
            "days_processed": self.days_processed,
            "days_removed": self.days_removed,
            "days_short": self.days_short,
            "total_seconds": self.total_seconds,
            "total_egg_seconds": self.total_egg_seconds,
            "null_trials": self.null_trials,
            "out_of_bound_trials": self.out_of_bound_trials,
            "out_of_bound_retained_trials": self.out_of_bound_retained_trials,
            "out_of_support": [list(entry) for entry in self.out_of_support],
            "leap_seconds_dropped": self.leap_seconds_dropped,
            "rotten_egg_seconds": self.rotten_egg_seconds,
            "rotten_egg_spec": self.rotten_egg_spec,
            "bad_days_spec": self.bad_days_spec,
            "unsynchronised_egg_seconds": self.unsynchronised_egg_seconds,
            "active_eggs": list(self.active_eggs),
        }


@dataclass(frozen=True)
class CleanReport:
    """Aggregated result of one ``clean_archive`` invocation."""

    out_dir: Path
    years: tuple[YearSummary, ...]
    days_processed: int
    days_removed: int
    days_short: int
    total_seconds: int
    total_egg_seconds: int
    null_trials: int
    #: §4.1's two counts of out-of-bound trials (:class:`YearSummary`): the stream's as served, and
    #: the cleaned archive's after §4.2's error list.
    out_of_bound_trials: int
    out_of_bound_retained_trials: int
    rotten_egg_seconds: int
    out_of_support_trials: int
    leap_seconds_dropped: int
    unsynchronised_egg_seconds: int


def clean_archive(
    raw_dir: Path | str = Path("data/raw"),
    out_dir: Path | str = Path("data/processed"),
    *,
    rotten_egg_spec: Path | str | None = DEFAULT_ROTTEN_EGG_SPEC,
    bad_days_spec: Path | str | None = None,
) -> CleanReport:
    """Apply the GCP cleaning pipeline to ``raw_dir`` and write parquet to ``out_dir``.

    .. warning::

       **``out_dir`` is per-year incremental, and this is not specified anywhere.** A year
       with no file in ``raw_dir`` is not visited, so a previous run's ``{YYYY}.parquet``
       and sidecar survive untouched — measured: cleaning 2001+2002 and then re-cleaning
       2001 alone leaves ``2002.parquet`` readable while ``CleanReport.years == [2001]``.
       Within a year the output IS a function of the invocation (a year that retains no day
       has its stale output removed — review finding S5), but ACROSS years it is not.

       Whether that is correct depends on whether ``clean_archive`` is meant to be
       incremental or whole-archive, and ``docs/phase1_acquisition_spec.md`` §7 says
       neither. It is disclosed here rather than decided: deleting years absent from the
       current ``raw_dir`` would break a legitimate year-at-a-time workflow, and keeping
       them means a consumer reading ``out_dir`` may see more than this call produced. The
       §11 gate reads the whole directory, so the choice is not cosmetic. Filed as
       ``s1-clean-archive-output-scope`` (review finding R5, 2026-09-09).

    Parameters
    ----------
    raw_dir
        Directory of ``basketdata-YYYY-MM-DD.csv`` files. Subdirectories are
        not searched.
    out_dir
        Destination directory; created if missing. One ``{YYYY}.parquet`` and
        one ``{YYYY}.metadata.json`` is written per year that has at least one
        retained day.
    rotten_egg_spec
        Path to a JSON file listing rotten ``(egg_id, period)`` entries (Phase 1 spec §6.2).
        The default is the §4.2 exclusion, GCP's published error list; §8's sensitivity arm
        passes ``rotten_list.PROSE_ARM_SPEC_PATH``. An explicit ``None`` performs no masking,
        and the sidecar's ``rotten_egg_spec`` records that it did not. Until 2026-11-05 ``None``
        was the default and the exclusion ran nowhere.
    bad_days_spec
        Optional path to a JSON file overriding the default bad-day lists.
        Format: ``{"removed": ["YYYY-MM-DD", ...], "short": ["YYYY-MM-DD",
        ...]}``. The ``short`` list is informational; behavioural detection
        uses ``seconds_of_data < 86400`` regardless. The ``removed`` list, if
        present, replaces ``BAD_DAYS_REMOVED`` for this invocation.

    Returns
    -------
    CleanReport
        Aggregated counters across all written years.

    Notes
    -----
    The cleaning rules implemented here are pre-registered (`docs/pre_registration.md`
    §4.2). Out-of-bound trials are *flagged* in the ``out_of_bound`` column but
    the original trial value is retained in ``trial_sum``; setting them to null
    for downstream computation is a configuration choice (Phase 1 spec §6.1).
    Rotten-egg masking *does* set ``trial_sum`` to ``NaN`` and flips
    ``rotten = True``. Where a trial is both out-of-bound and rotten, the
    rotten mask wins (``trial_sum = NaN``) but ``out_of_bound`` retains its
    boolean computed from the original raw value — this conflict resolution is
    documented in ``docs/phase1_diagnostics.md``.

    A trial sum outside 0-200, which no Binomial(200, ½) draw can produce, is a corrupt byte
    rather than a deviant draw: it is nulled (``trial_sum = NaN``, ``out_of_bound = False``)
    and counted per egg and day in the sidecar's ``out_of_support`` (§4.2 as amended
    2026-10-08, sixth entry). The out-of-bound retention applies to in-range values only.

    See Also
    --------
    gcpsig.acquisition.parse.load_raw_day :
        Format-level parser invoked once per raw daily file.
    """
    raw_path = Path(raw_dir)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    rotten_periods = _load_rotten_egg_spec(rotten_egg_spec)
    rotten_spec_id = _spec_provenance(rotten_egg_spec)
    removed_days = _load_bad_days_removed(bad_days_spec)
    bad_days_spec_id = _spec_provenance(bad_days_spec)

    files_by_year: dict[int, list[tuple[date, Path]]] = {}
    seen_dates: dict[date, Path] = {}
    candidates = sorted(
        list(raw_path.glob("basketdata-*.csv")) + list(raw_path.glob("basketdata-*.csv.gz"))
    )
    for csv_path in candidates:
        match = _FILENAME_RE.match(csv_path.name)
        if match is None:
            continue
        year, month, day = (int(g) for g in match.groups())
        d = date(year, month, day)
        # If both ``.csv`` and ``.csv.gz`` exist for the same day, prefer the
        # ``.csv.gz`` form (the storage policy after ``download_archive``).
        existing = seen_dates.get(d)
        if existing is not None and existing.suffix == ".gz" and csv_path.suffix != ".gz":
            continue
        if existing is not None and existing.suffix != ".gz" and csv_path.suffix == ".gz":
            files_by_year[year] = [pair for pair in files_by_year[year] if pair[0] != d]
        seen_dates[d] = csv_path
        files_by_year.setdefault(year, []).append((d, csv_path))

    year_summaries: list[YearSummary] = []
    for year in sorted(files_by_year):
        days = sorted(files_by_year[year])
        summary = _process_year(
            year=year,
            day_files=days,
            out_dir=out_path,
            rotten_periods=rotten_periods,
            rotten_spec_id=rotten_spec_id,
            bad_days_spec_id=bad_days_spec_id,
            removed_days=removed_days,
        )
        year_summaries.append(summary)

    return _aggregate_report(out_path, year_summaries)


# ---------------------------------------------------------------------------
# Spec loaders
# ---------------------------------------------------------------------------


def _spec_provenance(spec: Path | str | None) -> str | None:
    """Identify an applied exclusion spec as ``"<filename>:sha256=<16 hex>"``.

    Used for both exclusion inputs — the §4.2 rotten-egg spec and the bad-day removal
    list. Digesting the *contents* rather than recording the path is what makes the field
    answer "which rule ran", not "which filename was passed".

    ``None`` when no spec was supplied — which is the point. ``rotten_egg_seconds = 0`` is
    produced both by "the §4.2 exclusion did not run" and by "it ran and matched nothing",
    and before 2026-09-08 the cleaned archive's only provenance record could not tell them
    apart: two runs of the same raw day, one with no spec and one with a spec matching no
    egg, produced byte-identical parquet **and** an identical sidecar.
    """
    if spec is None:
        return None
    path = Path(spec)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    return f"{path.name}:sha256={digest}"


def _load_rotten_egg_spec(spec: Path | str | None) -> list[RottenEggPeriod]:
    """Read the rotten-egg JSON file at ``spec`` and return parsed periods.

    A ``None`` argument yields an empty list: an explicit opt-out, for a caller that means to
    run without the §4.2 exclusion. ``clean_archive``'s default is the published list.
    """
    if spec is None:
        return []
    spec_path = Path(spec)
    raw = json.loads(spec_path.read_text())
    if not isinstance(raw, list):
        raise ValueError(
            f"{spec_path}: rotten-egg spec must be a JSON array, got {type(raw).__name__}"
        )
    periods: list[RottenEggPeriod] = []
    for idx, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ValueError(f"{spec_path}: entry {idx} is not a JSON object")
        try:
            egg_id = int(entry["egg_id"])
            start_utc = _parse_iso_utc(entry["start_utc"])
            end_utc = _parse_iso_utc(entry["end_utc"])
        except KeyError as exc:
            raise ValueError(f"{spec_path}: entry {idx} missing required field {exc}") from exc
        if end_utc <= start_utc:
            raise ValueError(
                f"{spec_path}: entry {idx} has end_utc <= start_utc "
                f"({entry['end_utc']!r} <= {entry['start_utc']!r})"
            )
        reason = str(entry.get("reason", ""))
        periods.append(
            RottenEggPeriod(egg_id=egg_id, start_utc=start_utc, end_utc=end_utc, reason=reason)
        )
    return periods


def _load_bad_days_removed(spec: Path | str | None) -> frozenset[date]:
    """Return the effective set of removed days, honouring an optional override.

    With ``spec=None`` the default ``BAD_DAYS_REMOVED`` is returned. Otherwise
    the JSON file is parsed and its ``"removed"`` list (if present) replaces
    the default; the ``"short"`` list, if present, is accepted but unused —
    short-day detection is data-driven (``seconds_of_data < 86400``).
    """
    if spec is None:
        return BAD_DAYS_REMOVED
    spec_path = Path(spec)
    raw = json.loads(spec_path.read_text())
    if not isinstance(raw, dict):
        raise ValueError(
            f"{spec_path}: bad-days spec must be a JSON object, got {type(raw).__name__}"
        )
    # `raw.get("removed", [])` made an ABSENT key mean "remove nothing" rather than
    # "keep the default", contradicting the docstring above ("its `removed` list, **if
    # present**, replaces the default"). A caller passing a spec only to override the
    # informational `short` list therefore silently re-admitted the four known-bad 1998
    # days into the cleaned parquet, where they flow into the Phase-1 Stouffer-Z gate —
    # which would then fail with no pointer to the cause (review finding F8, 2026-08-25).
    # An explicit empty list still means "remove nothing"; only absence means "default".
    if "removed" not in raw:
        return BAD_DAYS_REMOVED
    removed_raw = raw["removed"]
    if not isinstance(removed_raw, list):
        raise ValueError(f"{spec_path}: 'removed' must be a list of YYYY-MM-DD strings")
    removed: set[date] = set()
    for item in removed_raw:
        if not isinstance(item, str):
            raise ValueError(f"{spec_path}: 'removed' entry {item!r} is not a string")
        removed.add(date.fromisoformat(item))
    return frozenset(removed)


def _parse_iso_utc(value: object) -> datetime:
    """Parse ``value`` as an ISO-8601 timestamp and force UTC.

    Naive timestamps are assumed UTC (the GCP archive is UTC throughout); a
    non-UTC tz-aware timestamp is converted to UTC.
    """
    if not isinstance(value, str):
        raise ValueError(f"expected ISO-8601 string, got {type(value).__name__}")
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Per-year processing
# ---------------------------------------------------------------------------


def _process_year(
    *,
    year: int,
    day_files: list[tuple[date, Path]],
    out_dir: Path,
    rotten_periods: list[RottenEggPeriod],
    rotten_spec_id: str | None,
    bad_days_spec_id: str | None,
    removed_days: frozenset[date],
) -> YearSummary:
    """Stream one year of daily files into a single parquet + sidecar JSON."""
    parquet_path = out_dir / f"{year}.parquet"
    metadata_path = out_dir / f"{year}.metadata.json"
    # Written under a temporary name and renamed only on success. `finally: writer.close()`
    # FINALISES the parquet footer, so a year that raised mid-stream previously left a
    # valid, readable, silently TRUNCATED `{YYYY}.parquet` containing only the days written
    # before the failure — and `build_window` on one of the lost days then took the
    # zero-active-egg path and returned quietly. The only signal was the absence of
    # `{YYYY}.metadata.json` (written after the try/finally, so skipped), which nothing
    # checks. A re-run overwrites the file, but an interrupted run that is never noticed
    # deleted days from the analysed archive with no trace (review finding F12, 2026-08-25).
    partial_path = out_dir / f"{year}.parquet.partial"

    days_processed = 0
    days_removed = 0
    days_short = 0
    total_seconds = 0
    total_egg_seconds = 0
    null_trials = 0
    out_of_bound_trials = 0
    out_of_bound_retained_trials = 0
    rotten_egg_seconds = 0
    leap_seconds_dropped = 0
    unsynchronised_egg_seconds = 0
    out_of_support: list[tuple[str, int, int]] = []
    active_eggs: set[int] = set()

    writer: pq.ParquetWriter | None = None
    try:
        for d, csv_path in day_files:
            if d in removed_days:
                days_removed += 1
                continue

            raw = load_raw_day(csv_path)
            _check_payload_matches_named_day(raw, csv_path)
            if raw.seconds_of_data < SECONDS_PER_DAY:
                days_short += 1
            days_processed += 1
            total_seconds += raw.seconds_of_data

            day_table, day_counts = _build_day_table(raw, rotten_periods)
            total_egg_seconds += day_counts["egg_seconds"]
            null_trials += day_counts["null_trials"]
            out_of_bound_trials += day_counts["out_of_bound"]
            out_of_bound_retained_trials += day_counts["out_of_bound_retained"]
            rotten_egg_seconds += day_counts["rotten"]
            unsynchronised_egg_seconds += day_counts["unsynchronised"]
            leap_seconds_dropped += raw.leap_seconds_dropped
            out_of_support.extend(_out_of_support_by_egg(raw))
            active_eggs.update(raw.egg_ids)

            if writer is None:
                writer = pq.ParquetWriter(partial_path, PARQUET_SCHEMA)
            writer.write_table(day_table)
    except BaseException:
        # BaseException, not Exception: a KeyboardInterrupt mid-year is exactly the
        # "interrupted run that is never noticed" this guards against.
        if writer is not None:
            writer.close()
        partial_path.unlink(missing_ok=True)
        raise
    else:
        if writer is not None:
            writer.close()
    # The rename is the commit point: `{year}.parquet` either does not exist or holds every
    # day the run processed. `Path.replace` is atomic within a filesystem.
    if writer is not None:
        partial_path.replace(parquet_path)
    else:
        # This year retained no day, so this run wrote no parquet. Remove any output a
        # PREVIOUS run left under the same name (review finding S5, 2026-09-09).
        #
        # Without this, `out_dir` is not a function of the invocation: run 1 retains a day
        # and writes `{YYYY}.parquet`; run 2 with a `bad_days_spec` that removes it reports
        # `days_processed = 0` and leaves run 1's parquet AND sidecar in place. Measured: the
        # returned `CleanReport` says nothing was processed while 60 rows stay readable on
        # disk — and every consumer (`validate._load_window_array`, `paths.window`,
        # `study2 ... sweep.provider`) reads the directory, not the report. The stale sidecar
        # also carries the previous run's `rotten_egg_spec`, so the K4 provenance digest
        # would name a spec that did not produce the bytes beside it — the exact confusion
        # K4 was added to foreclose.
        parquet_path.unlink(missing_ok=True)
        metadata_path.unlink(missing_ok=True)

    summary = YearSummary(
        year=year,
        days_processed=days_processed,
        days_removed=days_removed,
        days_short=days_short,
        total_seconds=total_seconds,
        total_egg_seconds=total_egg_seconds,
        null_trials=null_trials,
        out_of_bound_trials=out_of_bound_trials,
        out_of_bound_retained_trials=out_of_bound_retained_trials,
        rotten_egg_seconds=rotten_egg_seconds,
        out_of_support=tuple(out_of_support),
        leap_seconds_dropped=leap_seconds_dropped,
        rotten_egg_spec=rotten_spec_id,
        bad_days_spec=bad_days_spec_id,
        unsynchronised_egg_seconds=unsynchronised_egg_seconds,
        active_eggs=tuple(sorted(active_eggs)),
        parquet_path=parquet_path,
        metadata_path=metadata_path,
    )
    if days_processed > 0:
        metadata_path.write_text(json.dumps(summary.to_metadata_dict(), indent=2) + "\n")
    return summary


def _check_payload_matches_named_day(raw: RawDayData, csv_path: Path) -> None:
    """Reject a daily file whose trial epochs leave the UTC day its filename names.

    The archive's one-file-per-UTC-day rule is the join between the two ways this package
    partitions the same data, and until 2026-09-09 nothing checked it. ``clean_archive``
    files a day under the year in its **filename** (``_FILENAME_RE``); every reader locates
    rows by the year of their **timestamp** (``validate._load_window_array``,
    ``paths.window.build_window``). ``parse.load_raw_day`` verifies the epochs against each
    other — first/last against ``seconds_of_data``, the human-readable field against its own
    epoch — but never against the filename, so the two partitions agreed only by convention.

    A day that violates it does not fail; it *disappears*. Measured (review finding S1): one
    file named ``basketdata-1998-12-31.csv`` whose type-13 epochs start at
    ``1999-01-01T00:00:00Z`` passes every ``load_raw_day`` check, is written to
    ``1998.parquet``, and is counted by ``days_processed``, ``total_seconds`` and
    ``total_egg_seconds`` — while a window query over its real span reads ``1999.parquet``,
    finds nothing, and reports ``"no parquet rows in event window(s)"``. The §11 composite
    loses the event and the sidecar still says the day was processed.

    Raising here rather than repartitioning by timestamp is deliberate: a payload outside its
    named day is a **format** violation, and this package's standing rule is that a format
    violation fails loudly rather than being silently accommodated. Repartitioning would make
    the archive readable while leaving the producer's defect in place.

    Raises
    ------
    ValueError
        If any trial epoch lies outside ``[00:00:00, 24:00:00)`` of ``raw.day`` UTC.
    """
    day_start = int(
        datetime(raw.day.year, raw.day.month, raw.day.day, tzinfo=timezone.utc).timestamp()
    )
    day_end = day_start + SECONDS_PER_DAY - 1
    # `raw.timestamps`, NOT `raw.start_unix`/`raw.end_unix` (review finding I3, 2026-09-09).
    #
    # GUARD-INPUT PROVENANCE, and it defeated this guard on the day it was written. The two
    # are computed at different stages: `start_unix`/`end_unix` are type-11 HEADER metadata —
    # what the file DECLARES its span to be — while the invariant here is over `timestamps`,
    # the type-13 rows `_build_day_table` actually writes. `load_raw_day` bridges the two only
    # at indices 0 and -1, so the other n-2 epochs were unchecked and this guard's operand was
    # a two-element sample of the population it is supposed to bound.
    #
    # Measured: a file named `basketdata-1999-01-01.csv` whose first and last epochs sit inside
    # 1999-01-01 but whose SECOND row carries 2000-02-05 passed, and two rows dated 2000-02-05
    # were written to `1999.parquet` — the exact defect this guard exists to stop, reached
    # around it. Both readers locate rows by timestamp year, so those rows are unreachable
    # from a 2000 query and filtered out of a 1999 one.
    payload_start = int(raw.timestamps.min())
    payload_end = int(raw.timestamps.max())
    if payload_start < day_start or payload_end > day_end:
        raise ValueError(
            f"{csv_path}: trial epochs [{payload_start}, {payload_end}] leave the UTC day "
            f"{raw.day.isoformat()} named by the filename "
            f"([{day_start}, {day_end}]). The archive stores one CSV per UTC day; a payload "
            f"outside its named day would be written to the filename's year and read back "
            f"under the timestamp's year, making it unreachable from both readers."
        )


def _build_day_table(
    raw: RawDayData,
    rotten_periods: list[RottenEggPeriod],
) -> tuple[pa.Table, dict[str, int]]:
    """Materialise one day's rows as a ``pa.Table`` matching ``PARQUET_SCHEMA``.

    The day's egg columns are reordered ascending by ``egg_id`` so that the
    flattened ``(timestamp, egg_id)`` rows are naturally sorted within the day.
    Days are processed in calendar order and ``parse.load_raw_day`` now guarantees each
    day's epochs are **strictly increasing**, so the resulting parquet is sorted
    lexicographically on ``(timestamp, egg_id)`` overall.

    *That second clause was a hope until 2026-09-09 (review finding S3).* The producer
    promised only dtype and shape, and a day whose middle block was reversed made this
    sentence measurably false — it survived only because both readers happen to call
    ``.sort_index()``, which is an invariant satisfied by an unrelated implementation
    detail rather than by anything that promises it.
    """
    timestamps = raw.timestamps
    trial_sums = raw.trial_sums

    n_seconds, n_eggs = trial_sums.shape
    egg_arr = np.asarray(raw.egg_ids, dtype=np.int32)
    order = np.argsort(egg_arr, kind="stable")
    egg_sorted = egg_arr[order]
    sums_sorted = trial_sums[:, order]

    ts_repeat = np.repeat(timestamps, n_eggs).astype(np.int64, copy=False)
    egg_repeat = np.tile(egg_sorted, n_seconds)
    sums_flat = np.ascontiguousarray(sums_sorted).reshape(-1).astype(np.float32, copy=False)

    # §4.2 as amended 2026-10-08 (sixth entry): a value outside 0-200 is not a draw; it is
    # nulled before the out-of-bound flag is computed, so that flag marks retained deviant
    # draws only. The sidecar counts these per egg and day (`_out_of_support_by_egg`).
    sums_flat = sums_flat.copy()
    sums_flat[(sums_flat < 0) | (sums_flat > TRIAL_SIZE)] = np.nan
    finite = ~np.isnan(sums_flat)
    oob = np.zeros_like(sums_flat, dtype=bool)
    oob[finite] = (sums_flat[finite] >= OUT_OF_BOUND_HIGH) | (sums_flat[finite] <= OUT_OF_BOUND_LOW)

    rotten = np.zeros_like(sums_flat, dtype=bool)
    for period in rotten_periods:
        if period.egg_id not in egg_sorted:
            continue
        start_unix = int(period.start_utc.timestamp())
        end_unix = int(period.end_utc.timestamp())
        mask = (egg_repeat == period.egg_id) & (ts_repeat >= start_unix) & (ts_repeat < end_unix)
        rotten |= mask

    masked_sums = sums_flat.copy()
    masked_sums[rotten] = np.nan

    df = pd.DataFrame(
        {
            "timestamp": pd.to_datetime(ts_repeat, unit="s", utc=True),
            "egg_id": egg_repeat.astype(np.int32),
            "trial_sum": masked_sums,
            "out_of_bound": oob,
            "rotten": rotten,
        }
    )
    table = pa.Table.from_pandas(df, schema=PARQUET_SCHEMA, preserve_index=False)

    counts = {
        "egg_seconds": int(sums_flat.size),
        "null_trials": int(np.isnan(masked_sums).sum()),
        # §4.1's two counts (amendment 2026-12-08, second entry): the stream's as served, and the
        # trials the cleaned archive retains once §4.2's error list has removed its own, which
        # still hold their value. Until then only the first was counted, and an out-of-bound
        # trial on a listed egg was reported as one the retention rule and §8's arm could act on.
        "out_of_bound": int(oob.sum()),
        "out_of_bound_retained": int((oob & ~rotten).sum()),
        "rotten": int(rotten.sum()),
        "unsynchronised": int(
            (np.isin(egg_repeat, sorted(UNSYNCHRONISED_EGGS)) & ~np.isnan(masked_sums)).sum()
        ),
    }
    return table, counts


def _aggregate_report(out_dir: Path, years: list[YearSummary]) -> CleanReport:
    return CleanReport(
        out_dir=out_dir,
        years=tuple(years),
        days_processed=sum(y.days_processed for y in years),
        days_removed=sum(y.days_removed for y in years),
        days_short=sum(y.days_short for y in years),
        total_seconds=sum(y.total_seconds for y in years),
        total_egg_seconds=sum(y.total_egg_seconds for y in years),
        null_trials=sum(y.null_trials for y in years),
        out_of_bound_trials=sum(y.out_of_bound_trials for y in years),
        out_of_bound_retained_trials=sum(y.out_of_bound_retained_trials for y in years),
        rotten_egg_seconds=sum(y.rotten_egg_seconds for y in years),
        out_of_support_trials=sum(n for y in years for _, _, n in y.out_of_support),
        leap_seconds_dropped=sum(y.leap_seconds_dropped for y in years),
        unsynchronised_egg_seconds=sum(y.unsynchronised_egg_seconds for y in years),
    )


def _out_of_support_by_egg(raw: RawDayData) -> list[tuple[str, int, int]]:
    """``(day, egg_id, count)`` for each egg whose trial sums leave 0-200 on this day."""
    sums = raw.trial_sums
    bad = ~np.isnan(sums) & ((sums < 0) | (sums > TRIAL_SIZE))
    per_egg = bad.sum(axis=0)
    return [
        (raw.day.isoformat(), int(egg), int(n))
        for egg, n in sorted(zip(raw.egg_ids, per_egg, strict=True))
        if n
    ]
