"""§11's Phase-1 integrity check: the two checks that "reproduced" means.

§11 requires the published Stouffer Z = 7.31 to be reproduced from the cleaned archive, and since
amendment 2026-11-10 (seventh entry) says what that means. Two checks must both pass.

1. **GCP's published record composes to its published total**
   (:func:`check_published_record`). GCP prints each formal event's Z-score to three decimals and
   their total as Stouffer Z = 7.310 over 500 events. Every event the registry's Include column
   does not reject must carry a published value, and the values must number 500 and compose to
   7.310 within 0.002, as ΣZ/√n or as the recipe's χ² composite. The two pages are read through
   a pinned correspondence (:class:`PublishedCorrespondence`) naming the ways they are known to
   differ, and any other difference fails the check. Each table row read as an event must be that
   event by a stated rule on title and date (:func:`same_event_reading`; amendment 2026-12-08,
   fifth entry), which, read number for number on the pinned pages, flags exactly the rows the
   correspondence names. The composition that returns the total is the one the second check uses
   on both sides; if both return it, ΣZ/√n. This check takes the published table, the registry
   and the correspondence and nothing else: it has no archive argument and reads no RNG data.
2. **The pipeline matches the published record on the events it can compute**
   (:func:`check_pipeline_against_published`). Those are "the events of check 1 that the pipeline
   computes as GCP did". An event is left out for one of three reasons, read from labels and
   coverage and never from a value (:class:`LeaveOutReason`; amendment 2026-12-08, third entry):
   its recipe is not implemented, a day of its window is not held, or it has no usable statistic.
   On the compared events the pipeline's composite must lie within 0.05 of the composite of GCP's
   published values for the same events, and at least 95% of the events the first two reasons
   leave, rounded up, must be compared (:func:`pipeline_floor`), 423 of 445 on the pinned
   snapshot. The events left out, each with its reason, and every computed event's difference
   from its published value are in the result whatever it is.

A failure of check 2 traced to the pipeline's code is fixed in a new registration commit R′
(amendment 2026-12-08, sixth entry). That route lives in the Lock-in clause's guards, not here:
nothing in this module reads R. It is built there to amendment 2026-12-10 (seventh entry): the
header's chain and the fix check (:func:`gcpsig.audit.post_lock_freeze.fix_failures`), and the
lock-in gate's carry-over (:func:`gcpsig.controls.runners.aggregator.carry_over_reading`;
``s1-phase1-post-r-code-fix-route``).

:func:`reproduce_published_result` runs both and :attr:`Phase1Reproduction.reproduced` is §11's
verdict, the input :class:`gcpsig.supervised.outcome.OutcomeInputs` names
``phase1_integrity_reproduced``.

Why not a band on 7.31 itself: the published total covers 500 events and the pipeline computes
about 475, so a pipeline with no error lands near 7.14 and fails a band of 0.05 on 7.31 about six
times in seven (``docs/phase1_diagnostics.md`` 2026-11-10).
:func:`gcpsig.acquisition.validate.reproduce_stouffer_z` still makes that comparison. It is kept
for the acquisition spec's 2004 waypoint, and a pass or a fail there is not §11's.

**Recipe #2 under missing data** (amendments 2026-12-04, second entry, and 2026-12-08, fourth
entry). ``recipe.html`` defines Recipe #2's block statistic, ``W = Sum[z]/Sqrt[900]``, for complete
data only. Check 2 computes it both ways on clock-time blocks, each on its own source's degrees of
freedom: the recipe's ``Σz/√900`` with an unmeasured second counted as ``z = 0``, on ``blocks ×
regs``; and Bancel and Nelson 2008's Eq. 4.1, ``Σz/√k`` over the block's ``k`` measured seconds
(called "corrected" here since 2026-12-04), on one df for each block of one egg holding a
measured second (their Eq. 4.2). It uses for every Recipe #2 event the formula GCP's published
values lie closer to, a tie going to Eq. 4.1's (:func:`choose_recipe_2_formula`). Both are
reported (:class:`Recipe2Choice`).

The cuts, 500 events, 0.002, 0.05, the floor's 95%, Recipe #2's tie at 0.0005 an event and the
same-event rule's word length, prefix and day of slack, are module constants and no function
here takes one as an argument, so none can be moved at a call site.

**State of the reader of GCP's table.** :func:`parse_published_results_html` was written from the
table's column headers and two example rows, which a page fetch returned on 2026-11-10. It was
first run on the page on 2026-11-13, at the owner's go-ahead, on the snapshot with sha256
``e13d7abe…`` (``docs/phase1_diagnostics.md`` 2026-11-13). There it read 315 of 513 rows. Event
104's value is printed ``-.064``, and every row from 317 to 513 writes its number with a tilde,
``~317``. Both are read since that run. The page gives no legend for the tilde. Measured against
the registry, it marks numbers that are not always the registry's: three rows (``~344`` to
``~346``) are the registry's 345 to 347, and ``~347`` has no registry row. The reader records
which rows carried it (:attr:`PublishedResults.approximate_numbers`). It does not correct them;
the pinned correspondence does. The reader still refuses rather than guesses when it does not find
exactly one header row naming the event and Z-score columns, or finds an event twice, and it
returns every row it could not read.

**The correspondence** (:class:`PublishedCorrespondence`, ``configs/published_results_correspondence``
``.json``). Both pages are GCP's, both are hand-edited, and on the 2026-11-13 snapshot they differ
in four events and three numbers. The file names each difference, built by hand against the two
pages and GCP's event pages (the diagnostics entry above), and is tied to the snapshot by its
sha256. It renumbers the table's rows where the table's number is not the registry's. It names the
published events with no registry row, which are composed into the 500 because GCP's total is over
them. And it names the accepted events with no published value. A difference it does not name fails
check 1, and so does one it names that is not there; that is the owner's reading of the count
(2026-11-13, lock-in reminder 22).

References
----------
- ``docs/pre_registration.md`` §11 (Phase 1 data integrity check), §7.4 Outcome 2, Appendix A
  ("Phase-1 reproduction, the published record"; "Phase-1 reproduction, the pipeline").
- ``docs/amendments.md`` 2026-11-10 (seventh entry); 2026-12-04 (second entry), Recipe #2;
  2026-12-08 (third entry, check 2's leave-outs and floor; fourth, Recipe #2's dfs and tie;
  fifth, the same-event rule; sixth, the R′ route).
- ``docs/phase1_diagnostics.md`` 2026-11-10 (the model the two bands rest on, and what GCP
  publishes); 2026-12-07 (second entry, check 2's expected count and floor; third entry, the
  same-event rule on the pinned pages).
- Bancel, P. A., & Nelson, R. D. (2008). The GCP event experiment: design, analytical methods,
  results. *Journal of Scientific Exploration*, 22(3), 309–333; p. 9, Eq. 4.1–4.2 (the project's
  copy, sha256 ``ea0df31a…``).
- ``https://global-mind.org/results.html`` (Table 1, the total; Table 2, the per-event values) and
  ``https://global-mind.org/recipe.html`` (steps 6 and 7, the χ² composite).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta, timezone
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from bs4 import BeautifulSoup, Tag
from scipy import stats

from gcpsig.acquisition._gcp_format import BAD_DAYS_REMOVED
from gcpsig.acquisition.days_not_held import DaysNotHeld
from gcpsig.acquisition.registry import (
    EventRecord,
    EventRegistry,
    check_include_status_consistency,
)
from gcpsig.acquisition.validate import (
    COMPOSITE_DF_PER_EVENT,
    PHASE1_REPRODUCTION_TOLERANCE,
    PHASE1_TARGET_Z,
    RecipeKind,
    composite_z,
    evaluate_event,
    route_recipe,
)

#: The page that carries GCP's total (Table 1) and its per-event Z-scores (Table 2).
PUBLISHED_RESULTS_URL: Final[str] = "https://global-mind.org/results.html"

#: The number of events GCP's published total covers (§11, check 1; ``results.html`` Table 1).
PUBLISHED_EVENT_COUNT: Final[int] = 500

#: GCP's published total, printed as 7.310. One number with
#: :data:`gcpsig.acquisition.validate.PHASE1_TARGET_Z`, so it is read from there and not re-typed.
PUBLISHED_TOTAL_Z: Final[float] = PHASE1_TARGET_Z

#: Check 1's band: the published per-event values compose to the published total within this.
#: It is the rounding. Three-decimal inputs move a 500-event composite by a standard deviation of
#: 0.0003, and the total's own rounding adds at most 0.0005; in the model a correct record fell
#: outside 0.001 in 1% of draws and outside 0.002 in none of 4,000
#: (``docs/phase1_diagnostics.md`` 2026-11-10, part 0).
PUBLISHED_RECORD_BAND: Final[float] = 0.002

#: What rounding alone would put check 1's composite within: §11, check 1 (amendment 2026-11-13,
#: fourth entry), "Rounding alone would put them within about 0.001". The figure of the band's own
#: derivation above: a correct record fell outside 0.001 in 1% of the model's draws
#: (``docs/phase1_diagnostics.md`` 2026-11-10, part 0). Reported beside the check
#: (:func:`rounding_excess`); it decides nothing, and the band stays :data:`PUBLISHED_RECORD_BAND`.
PUBLISHED_ROUNDING_ALONE: Final[float] = 0.001

#: Check 2's band: the pipeline's composite against the published composite of the same events.
#: The same constant as :data:`gcpsig.acquisition.validate.PHASE1_REPRODUCTION_TOLERANCE`, which
#: has stood at 0.05 since the acquisition spec of 2026-05-04 and which §11 fixes for this
#: comparison.
PIPELINE_BAND: Final[float] = PHASE1_REPRODUCTION_TOLERANCE

#: Recipe #2's tie (§11, check 2; Appendix A, "Phase-1 reproduction, Recipe #2's formula";
#: amendments 2026-12-04, second entry, and 2026-12-08, fourth entry): the two formulas' sums of
#: absolute differences from the published values are read as equal when they differ by less
#: than this for each event on which the formulas disagree, and the tie goes to Eq. 4.1's. It is
#: the published values' rounding: GCP prints each Z to three decimals, so a printed value lies
#: within 0.0005 of its own.
RECIPE_2_TIE_PER_EVENT: Final[float] = 0.0005

#: Check 2's floor (§11, check 2; Appendix A, "Phase-1 reproduction, the pipeline"; amendment
#: 2026-12-08, third entry): "At least 95% of the events the first two reasons leave, rounded up,
#: must be compared", 423 of 445 on the pinned snapshot. A percentage, so the rounding up is
#: integer arithmetic (:func:`pipeline_floor`).
PIPELINE_FLOOR_PERCENT: Final[int] = 95

#: The block each implemented recipe is computed at, as the registry's Resolution cell writes it
#: (§11, check 2, reason (i): "'1-sec' for Recipe #1 and '15-min' for Recipe #2"). Recipe #1.5
#: is left out by its label before its Resolution is read.
COMPUTED_RESOLUTION: Final[Mapping[RecipeKind, str]] = MappingProxyType(
    {RecipeKind.RECIPE_1: "1-sec", RecipeKind.RECIPE_2: "15-min"}
)

#: Check 2's reason for leaving out a published event check 1 composes and the registry holds no
#: row for (§11: "The events left out, each with its reason ... are reported").
NO_REGISTRY_ROW: Final[str] = "no registry row"

#: The header cell of the event-number column of GCP's per-event table, case-folded. With
#: :data:`_Z_HEADER` it identifies the table: the one row of the page that carries both.
_EVENT_HEADER: Final[str] = "event"
#: The header cell of its Z-score column, case-folded. The summary table's total is headed
#: "Stouffer Z", which this does not match.
_Z_HEADER: Final[str] = "z-score"
#: The header cell of the column holding each row's title, case-folded: one of the two columns
#: check 1's same-event rule reads (amendment 2026-12-08, fifth entry).
_DESCRIPTION_HEADER: Final[str] = "description"
#: The header cell of the column holding each row's timeframe, case-folded: the other column the
#: same-event rule reads, for the row's first and last dates.
_TIMEFRAME_HEADER: Final[str] = "timeframe"
#: A date in a Timeframe cell, ``YYYYMMDD``; the first and the last are the row's days.
_TIMEFRAME_DATE_RE: Final[re.Pattern[str]] = re.compile(r"\d{8}")

#: §11, check 1's same-event rule (amendment 2026-12-08, fifth entry): "a word being a run of three
#: or more letters, with case and apostrophes ignored".
SAME_EVENT_MIN_WORD: Final[int] = 3
#: "or a word of four letters or more begins a longer word of the other".
SAME_EVENT_PREFIX: Final[int] = 4
#: "They agree on date when the table's timeframe and the event's windows, read as UTC days, come
#: within one day of each other."
SAME_EVENT_SLACK_DAYS: Final[int] = 1

#: An event cell: the number, with any trailing asterisks the registry's ``Num`` cell also carries,
#: and the leading tilde the page writes on every number from 317 (2026-11-13 snapshot).
_EVENT_CELL_RE: Final[re.Pattern[str]] = re.compile(r"^(?P<tilde>~)?(?P<id>\d+)(?P<stars>\**)$")
#: A Z-score cell: a signed decimal. Three decimals as a rule; the page prints one with four, and
#: one with no digit before the point (event 104, ``-.064``).
_Z_CELL_RE: Final[re.Pattern[str]] = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")

#: The committed correspondence between GCP's two pages, for the pinned snapshot.
DEFAULT_CORRESPONDENCE_PATH: Final[Path] = (
    Path(__file__).resolve().parents[3] / "configs" / "published_results_correspondence.json"
)
#: The correspondence file's schema version; a file declaring another is refused.
CORRESPONDENCE_SCHEMA_VERSION: Final[int] = 1


class Composition(str, Enum):
    """How per-event Z-scores are combined into one total."""

    #: ΣZ/√n, the name ``results.html`` gives its total.
    STOUFFER = "stouffer"
    #: ``recipe.html`` steps 6 and 7: each Z as the χ² on 600 df of equal p, the χ² summed.
    CHI2_600 = "chi2_600"


@dataclass(frozen=True)
class PublishedRow:
    """One numbered row of GCP's per-event table: the cells check 1's same-event rule reads."""

    number: int
    #: The Description cell, trailing asterisks and spaces removed.
    title: str
    #: The row carries an asterisk, after its number or its description: one of the thirteen
    #: events GCP excludes from its formal set, outside its 500 (§11: "GCP's 500 are the table's
    #: rows without an asterisk"; ``docs/phase1_diagnostics.md`` 2026-11-13).
    starred: bool
    #: The first and the last date its Timeframe cell writes.
    first_day: date
    last_day: date


@dataclass(frozen=True)
class PublishedResults:
    """GCP's published per-event Z-scores, as read from one snapshot of its results table."""

    #: Event number to published Z-score, for every row that carried both.
    z_by_event: Mapping[int, float]
    #: Events whose row carried a number and an empty Z-score cell.
    events_without_z: tuple[int, ...]
    #: Rows of the table that could not be read: ``(row index, the event cell as written, why)``.
    #: The index counts the table's rows after its header, from 1.
    unreadable_rows: tuple[tuple[int, str, str], ...]
    #: sha256 of the snapshot's bytes; ``None`` when the table was parsed from text in memory.
    sha256: str | None = None
    #: The snapshot file, when read from one.
    source: Path | None = None
    #: Event numbers the table writes with a leading tilde, ascending. Reported; the tilde marks
    #: numbers that are not always the registry's, which the correspondence corrects.
    approximate_numbers: tuple[int, ...] = ()
    #: Every numbered row read, by its number, with or without a value: the title, asterisk and
    #: timeframe check 1's same-event rule reads (amendment 2026-12-08, fifth entry). Check 1
    #: refuses a table any of whose values has no row here.
    rows: Mapping[int, PublishedRow] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True)
class PublishedCorrespondence:
    """How GCP's results table and its registry differ, named one difference at a time.

    Every field is keyed by the page that holds the event: ``renumbered`` maps a table number to
    the registry number of the same event, ``published_without_registry_row`` holds table numbers,
    and ``accepted_without_published_value`` holds registry numbers.
    """

    #: The snapshot of the results table this was built against; ``None`` for one that names no
    #: difference, which claims nothing about a snapshot and applies to any.
    snapshot_sha256: str | None
    renumbered: Mapping[int, int]
    published_without_registry_row: frozenset[int]
    accepted_without_published_value: frozenset[int]

    @property
    def names_nothing(self) -> bool:
        """Whether this names no difference: the two pages agree number for number."""
        return not (
            self.renumbered
            or self.published_without_registry_row
            or self.accepted_without_published_value
        )


#: The pages agree number for number: no event renumbered, none on one page alone.
NO_DIFFERENCES: Final[PublishedCorrespondence] = PublishedCorrespondence(
    snapshot_sha256=None,
    renumbered=MappingProxyType({}),
    published_without_registry_row=frozenset(),
    accepted_without_published_value=frozenset(),
)


def _positive_int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{where}: {value!r} is not an event number")
    return value


def load_published_correspondence(path: Path | str) -> PublishedCorrespondence:
    """Read the correspondence between GCP's two pages from its JSON file.

    Raises
    ------
    ValueError
        If the file's schema version is not :data:`CORRESPONDENCE_SCHEMA_VERSION`, it names no
        snapshot while naming a difference, an entry is not an event number, an entry gives no
        rationale, or one number is named twice.
    """
    source = Path(path)
    raw = json.loads(source.read_text(encoding="utf-8"))
    version = raw.get("schema_version")
    if isinstance(version, bool) or version != CORRESPONDENCE_SCHEMA_VERSION:
        raise ValueError(
            f"{source}: schema_version {version!r} is not {CORRESPONDENCE_SCHEMA_VERSION}"
        )

    def entries(key: str) -> list[dict[str, object]]:
        value = raw.get(key, [])
        if not isinstance(value, list) or not all(isinstance(e, dict) for e in value):
            raise ValueError(f"{source}: '{key}' must be a list of objects")
        for entry in value:
            if not str(entry.get("rationale", "")).strip():
                raise ValueError(f"{source}: an entry of '{key}' gives no rationale: {entry!r}")
        return value

    renumbered: dict[int, int] = {}
    for entry in entries("renumbered"):
        table = _positive_int(entry.get("table"), f"{source}: renumbered table")
        if table in renumbered:
            raise ValueError(f"{source}: table number {table} is renumbered twice")
        renumbered[table] = _positive_int(entry.get("registry"), f"{source}: renumbered registry")
    if len(set(renumbered.values())) != len(renumbered):
        raise ValueError(f"{source}: two table numbers are renumbered to one registry number")
    table_only = [
        _positive_int(e.get("table"), f"{source}: published_without_registry_row")
        for e in entries("published_without_registry_row")
    ]
    registry_only = [
        _positive_int(e.get("registry"), f"{source}: accepted_without_published_value")
        for e in entries("accepted_without_published_value")
    ]
    if len(set(table_only)) != len(table_only) or len(set(registry_only)) != len(registry_only):
        raise ValueError(f"{source}: an event is named twice")
    if set(table_only) & set(renumbered):
        raise ValueError(f"{source}: a table number is both renumbered and without a registry row")
    snapshot = raw.get("snapshot_sha256")
    if snapshot is not None and not (
        isinstance(snapshot, str) and re.fullmatch(r"[0-9a-f]{64}", snapshot)
    ):
        raise ValueError(f"{source}: snapshot_sha256 {snapshot!r} is not a lowercase sha256")
    correspondence = PublishedCorrespondence(
        snapshot_sha256=snapshot,
        renumbered=MappingProxyType(renumbered),
        published_without_registry_row=frozenset(table_only),
        accepted_without_published_value=frozenset(registry_only),
    )
    if snapshot is None and not correspondence.names_nothing:
        raise ValueError(f"{source}: names differences but no snapshot they were found in")
    return correspondence


def published_by_registry_number(
    published: PublishedResults, correspondence: PublishedCorrespondence
) -> tuple[dict[int, float], dict[int, float]]:
    """Return the published values keyed by registry number, and those with no registry row.

    The second mapping is keyed by table number.

    Raises
    ------
    ValueError
        If the correspondence was built against another snapshot, names a table number the table
        does not hold, or two table rows land on one registry number. Each means the
        correspondence does not describe this table, and reading it anyway would decide check 1.
    """
    if not correspondence.names_nothing and correspondence.snapshot_sha256 != published.sha256:
        raise ValueError(
            f"the correspondence was built against the snapshot {correspondence.snapshot_sha256}, "
            f"not this one ({published.sha256})"
        )
    named = set(correspondence.renumbered) | correspondence.published_without_registry_row
    absent = sorted(named - set(published.z_by_event))
    if absent:
        raise ValueError(f"the correspondence names table rows {absent} this table does not hold")
    by_registry: dict[int, float] = {}
    table_only: dict[int, float] = {}
    for number, z in published.z_by_event.items():
        if number in correspondence.published_without_registry_row:
            table_only[number] = z
            continue
        registry_number = correspondence.renumbered.get(number, number)
        if registry_number in by_registry:
            raise ValueError(
                f"two table rows land on registry number {registry_number} through the "
                "correspondence"
            )
        by_registry[registry_number] = z
    return by_registry, table_only


def _cell_text(cell: Tag) -> str:
    """Return a cell's text with whitespace collapsed."""
    return " ".join(cell.get_text().split())


def _row_cells(row: Tag) -> list[Tag]:
    """Return the cells of ``row`` itself, not of a table nested inside one of them."""
    return [cell for cell in row.find_all(["th", "td"]) if cell.find_parent("tr") is row]


def parse_published_results_html(html: str | bytes) -> PublishedResults:
    """Read GCP's per-event Z-scores from the HTML of its results page.

    The table is found by its header row, the one row of the document whose cells include
    ``Event`` and ``Z-score`` (any case). Each later row of the same table gives one event: the
    number from the ``Event`` column and the value from the ``Z-score`` column. Since amendment
    2026-12-08 (fifth entry) each numbered row's ``Description`` and ``Timeframe`` are kept too
    (:attr:`PublishedResults.rows`), which check 1's same-event rule reads, with whether the row
    carries an asterisk on its number or after its description.

    Parameters
    ----------
    html
        The page, as text or as the bytes of a snapshot.

    Returns
    -------
    PublishedResults
        With ``sha256`` and ``source`` unset; :func:`load_published_results` sets them.

    Raises
    ------
    ValueError
        If the document does not hold exactly one header row naming both columns, its header
        does not name a ``Description`` and a ``Timeframe`` column once each, or the table gives
        one event number twice. Each means the table is not the one this reader was written
        for, and a guess here would decide §11's first check.

    Notes
    -----
    A row with another number of cells than the header, an event cell that is not a number, a
    Timeframe cell that writes no ``YYYYMMDD`` date, or a Z-score cell that is not a decimal is
    not guessed at: it is returned in ``unreadable_rows``. A row whose cells are all empty is
    skipped. See the module docstring for what this reader has and has not been run on.
    """
    soup = BeautifulSoup(html, "html.parser")
    headers: list[tuple[Tag, int, int, int]] = []
    for row in soup.find_all("tr"):
        names = [_cell_text(cell).casefold() for cell in _row_cells(row)]
        if names.count(_EVENT_HEADER) == 1 and names.count(_Z_HEADER) == 1:
            headers.append((row, names.index(_EVENT_HEADER), names.index(_Z_HEADER), len(names)))
    if len(headers) != 1:
        raise ValueError(
            f"expected exactly one table row with header cells 'Event' and 'Z-score'; found "
            f"{len(headers)}"
        )
    header_row, event_col, z_col, n_cells = headers[0]
    names = [_cell_text(cell).casefold() for cell in _row_cells(header_row)]
    if names.count(_DESCRIPTION_HEADER) != 1 or names.count(_TIMEFRAME_HEADER) != 1:
        raise ValueError(
            "the table's header does not name a 'Description' and a 'Timeframe' column once each, "
            "which check 1's same-event rule reads"
        )
    title_col, timeframe_col = names.index(_DESCRIPTION_HEADER), names.index(_TIMEFRAME_HEADER)
    table = header_row.find_parent("table")
    if not isinstance(table, Tag):
        raise ValueError("the header row naming 'Event' and 'Z-score' is not inside a <table>")

    z_by_event: dict[int, float] = {}
    without_z: list[int] = []
    approximate: list[int] = []
    unreadable: list[tuple[int, str, str]] = []
    published_rows: dict[int, PublishedRow] = {}
    rows = [row for row in table.find_all("tr") if row.find_parent("table") is table]
    for index, row in enumerate(rows[rows.index(header_row) + 1 :], start=1):
        cells = [_cell_text(cell) for cell in _row_cells(row)]
        if not any(cells):
            continue
        if len(cells) != n_cells:
            unreadable.append(
                (index, cells[0] if cells else "", f"expected {n_cells} cells, got {len(cells)}")
            )
            continue
        raw_event = cells[event_col]
        match = _EVENT_CELL_RE.match(raw_event)
        if match is None:
            unreadable.append((index, raw_event, "the event cell is not a number"))
            continue
        event_id = int(match.group("id"))
        if event_id in z_by_event or event_id in without_z:
            raise ValueError(f"event {event_id} appears twice in the published table")
        try:
            days = [
                date(int(d[:4]), int(d[4:6]), int(d[6:]))
                for d in _TIMEFRAME_DATE_RE.findall(cells[timeframe_col])
            ]
        except ValueError:
            days = []
        if not days:
            unreadable.append(
                (index, raw_event, f"the Timeframe cell {cells[timeframe_col]!r} gives no date")
            )
            continue
        title = cells[title_col]
        published_rows[event_id] = PublishedRow(
            number=event_id,
            title=title.rstrip(" *"),
            starred=bool(match.group("stars")) or title.endswith("*"),
            first_day=days[0],
            last_day=days[-1],
        )
        if match.group("tilde"):
            approximate.append(event_id)
        # A typographic minus sign is a minus sign.
        raw_z = cells[z_col].replace("\u2212", "-")
        if not raw_z:
            without_z.append(event_id)
            continue
        if _Z_CELL_RE.match(raw_z) is None:
            del published_rows[event_id]
            unreadable.append((index, raw_event, f"the Z-score cell {raw_z!r} is not a decimal"))
            continue
        z_by_event[event_id] = float(raw_z)
    return PublishedResults(
        z_by_event=MappingProxyType(z_by_event),
        events_without_z=tuple(without_z),
        unreadable_rows=tuple(unreadable),
        approximate_numbers=tuple(sorted(approximate)),
        rows=MappingProxyType(dict(sorted(published_rows.items()))),
    )


def load_published_results(path: Path | str, *, expected_sha256: str | None) -> PublishedResults:
    """Read a snapshot of GCP's results page, pinned by its sha256.

    The first check "reads a snapshot of the table fixed by its sha256" (``docs/amendments.md``
    2026-11-10, seventh entry; §11 now reads "the snapshot of the table it reads is fixed by its
    sha256 in the lock record"). The digest is of the file's bytes as stored.

    Where the pin lives: the committed correspondence's ``snapshot_sha256``
    (``configs/published_results_correspondence.json``), which
    :func:`gcpsig.acquisition.phase1_run.reproduce` passes here and
    :func:`gcpsig.acquisition.phase1_run.phase1_verdict_failures` reads again. The lock record K
    writes holds the registry snapshot's sha256 and not this one (the registry's
    ``s1-phase1-reproduction-tolerance``, open item (c)).

    Parameters
    ----------
    path
        The snapshot, the page's HTML as fetched.
    expected_sha256
        The digest the snapshot is pinned to, as 64 hex characters: the correspondence's
        ``snapshot_sha256``. ``None`` says no digest is recorded yet: the returned
        :attr:`PublishedResults.sha256` is then the one to record. Required, with no default, so
        that reading an unpinned snapshot is something the caller states.

    Returns
    -------
    PublishedResults
        With ``sha256`` and ``source`` set.

    Raises
    ------
    FileNotFoundError
        If ``path`` does not exist.
    ValueError
        If the file's digest is not ``expected_sha256``, or the table cannot be found
        (:func:`parse_published_results_html`).
    """
    source = Path(path)
    content = source.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256.strip().lower():
        raise ValueError(
            f"{source}: sha256 {digest} is not the recorded {expected_sha256}; the snapshot is "
            "not the one §11's first check was pinned to"
        )
    parsed = parse_published_results_html(content)
    return PublishedResults(
        z_by_event=parsed.z_by_event,
        events_without_z=parsed.events_without_z,
        unreadable_rows=parsed.unreadable_rows,
        sha256=digest,
        source=source,
        approximate_numbers=parsed.approximate_numbers,
        rows=parsed.rows,
    )


def _finite(values: Sequence[float]) -> list[float]:
    """Return ``values`` as floats, refusing any that is not finite."""
    out = [float(value) for value in values]
    if not all(math.isfinite(value) for value in out):
        raise ValueError("a Z-score to compose is not finite")
    return out


def stouffer_composite(z_values: Sequence[float]) -> float:
    """Return ΣZ/√n, or ``NaN`` for no events.

    Raises
    ------
    ValueError
        If a value is not finite.
    """
    values = _finite(z_values)
    if not values:
        return float("nan")
    return math.fsum(values) / math.sqrt(len(values))


def z_to_equivalent_chi2_600(z: float) -> float:
    """Return the χ² on 600 df whose upper-tail p is that of the normal score ``z``.

    ``recipe.html`` step 6 in reverse: the step turns an event's χ² into "an equivalent chi^2 on
    600df (p-values are identical)", and GCP publishes the event's Z-score, the same p as a normal
    score. :func:`gcpsig.acquisition.validate.composite_z` on the one value returns ``z``.

    Raises
    ------
    ValueError
        If ``z`` is not finite.
    """
    (value,) = _finite([z])
    if value >= 0.0:
        return float(stats.chi2.isf(stats.norm.sf(value), COMPOSITE_DF_PER_EVENT))
    # The lower tail through the cdf: 1 - sf loses the digits a negative score lives in.
    return float(stats.chi2.ppf(stats.norm.cdf(value), COMPOSITE_DF_PER_EVENT))


def chi2_600_composite(z_values: Sequence[float]) -> float:
    """Return the recipe's composite of per-event Z-scores, or ``NaN`` for no events.

    Each Z becomes the χ² on 600 df of equal p, and the χ² values are summed and read on
    ``600 n`` df (``recipe.html`` steps 6 and 7), by the same
    :func:`gcpsig.acquisition.validate.composite_z` that composes the pipeline's events.

    Raises
    ------
    ValueError
        If a value is not finite.
    """
    return composite_z([z_to_equivalent_chi2_600(z) for z in _finite(z_values)])


def compose(z_values: Sequence[float], composition: Composition) -> float:
    """Combine per-event Z-scores by ``composition``.

    Raises
    ------
    TypeError
        If ``composition`` is not a :class:`Composition`.
    ValueError
        If a value is not finite.
    """
    if not isinstance(composition, Composition):
        raise TypeError(f"composition must be a Composition; got {composition!r}")
    if composition is Composition.STOUFFER:
        return stouffer_composite(z_values)
    return chi2_600_composite(z_values)


def _within(value: float, target: float, band: float) -> bool:
    """Whether ``value`` is within ``band`` of ``target``: strictly, and never for a NaN.

    The strict form is the one the gate has used since the acquisition spec (§2 there) and the
    one the model of 2026-11-10 counted.
    """
    return math.isfinite(value) and abs(value - target) < band


class SameEventFailureKind(str, Enum):
    """How a reading of GCP's two pages fails check 1's same-event rule, one kind for each clause.

    Amendment 2026-12-08, fifth entry.
    """

    #: An unstarred row read as a number no accepted event holds, and not named as having no
    #: registry row: "A difference it does not name fails the check."
    NO_ACCEPTED_EVENT = "no_accepted_event"
    #: A row read as an accepted event with which it agrees on neither title nor date.
    NEITHER = "neither"
    #: A row read as an accepted event with which it agrees on one only, while another accepted
    #: event, read by no row it agrees with on both, agrees with the row on both.
    RIVAL = "rival"
    #: A row named as having no registry row, with which such an unread event agrees on both.
    TABLE_ONLY_RIVAL = "table_only_rival"
    #: An event named as having no published value, with which a row agrees on both.
    NAMED_WITHOUT_VALUE_HAS_ROW = "named_without_value_has_row"
    #: An accepted event read by no row and not named as having no published value.
    UNREAD = "unread"


@dataclass(frozen=True)
class SameEventFailure:
    """One failure of check 1's same-event rule."""

    kind: SameEventFailureKind
    #: The table row's number, where the failure is a row's; ``None`` for an event's.
    row: int | None
    #: The registry number the row is read as, or the event failing; ``None`` where none.
    event: int | None
    #: The events or rows agreeing on both that make it fail, ascending.
    others: tuple[int, ...] = ()


@dataclass(frozen=True)
class SameEventReading:
    """Check 1's same-event rule applied to one reading of the two pages."""

    #: Every failure, rows ascending, then events ascending. Empty when the reading passes.
    failures: tuple[SameEventFailure, ...]
    #: Of the pairs read (an unstarred row read as an accepted event), how many agree on both,
    #: and how many on one only (``docs/phase1_diagnostics.md`` 2026-12-07, third entry: 479
    #: and 19 of 498 on the pinned pages through the committed correspondence).
    pairs_on_both: int
    pairs_on_one: int


def title_words(text: str) -> frozenset[str]:
    """Return a title's words for the same-event rule (amendment 2026-12-08, fifth entry).

    Runs of three or more letters, with case and apostrophes ignored.
    """
    folded = re.sub("['\u2019]", "", text.casefold())
    return frozenset(w for w in re.findall(r"[a-z]+", folded) if len(w) >= SAME_EVENT_MIN_WORD)


def _words_agree(x: str, y: str) -> bool:
    """Equal, or the shorter, of :data:`SAME_EVENT_PREFIX` letters or more, begins the longer."""
    if x == y:
        return True
    short, long_ = sorted((x, y), key=len)
    return len(short) < len(long_) and len(short) >= SAME_EVENT_PREFIX and long_.startswith(short)


def agree_on_title(row: PublishedRow, event: EventRecord) -> bool:
    """Return whether a row and an event agree on title (§11, check 1).

    They agree when a word of one is a word of the other, or a word of four letters or more begins
    a longer word of the other.
    """
    event_words = title_words(event.description)
    return any(_words_agree(x, y) for x in title_words(row.title) for y in event_words)


def agree_on_date(row: PublishedRow, event: EventRecord) -> bool:
    """Return whether a row and an event agree on date (§11, check 1).

    They agree when the row's timeframe and the event's windows, as UTC days, come within one day
    of each other. An event with no window agrees with no date.
    """
    if not event.windows:
        return False
    first = min(start for start, _ in event.windows).astimezone(timezone.utc).date()
    last = max(end for _, end in event.windows).astimezone(timezone.utc).date()
    slack = timedelta(days=SAME_EVENT_SLACK_DAYS)
    return row.first_day <= last + slack and first - slack <= row.last_day


def same_event_reading(
    published: PublishedResults,
    accepted: Mapping[int, EventRecord],
    correspondence: PublishedCorrespondence,
) -> SameEventReading:
    """§11, check 1: apply the same-event rule to the two pages read through ``correspondence``.

    The rule's text (amendment 2026-12-08, fifth entry): "A table row and a registry event agree
    on title when a word of one is a word of the other, or a word of four letters or more begins
    a longer word of the other, a word being a run of three or more letters, with case and
    apostrophes ignored. They agree on date when the table's timeframe and the event's windows,
    read as UTC days, come within one day of each other. Read through the correspondence, a row
    read as an accepted event fails the check when the two agree on neither, or agree on one only
    while another accepted event agrees with the row on both and is not itself read by a row it
    agrees with on both. A row named as having no registry row fails when such an unread event
    agrees with it on both. An event named as having no published value fails when any row agrees
    with it on both. Every accepted event must be read by a row or named."

    The rows are the table's unstarred numbered rows, GCP's 500 (§11), with or without a value;
    a row is read as the registry number the correspondence renumbers it to, or as its own, and
    an unstarred row read as no accepted event fails as a difference not named. This is the
    reading the rule was measured in, ``docs/drafts/study1_phase1_check2_records.py``, part B
    (``docs/phase1_diagnostics.md`` 2026-12-07, third entry), where on the pinned pages it passes
    the committed correspondence and, read number for number, flags rows 344 to 347 and 508.

    Raises
    ------
    ValueError
        If a value of the table, or a row the correspondence names, has no row of
        :attr:`PublishedResults.rows`: the rule cannot read its title and timeframe.

    References
    ----------
    - ``docs/pre_registration.md`` §11, check 1; ``docs/amendments.md`` 2026-12-08 (fifth entry).
    - ``docs/phase1_diagnostics.md`` 2026-12-07 (third entry): what the rule flags on the pinned
      pages, and the simpler rules it was chosen over.
    """
    rows = published.rows
    named = (
        set(published.z_by_event)
        | set(correspondence.renumbered)
        | correspondence.published_without_registry_row
    )
    unread_rows = sorted(named - set(rows))
    if unread_rows:
        raise ValueError(
            f"the table gives no title or timeframe for rows {unread_rows[:10]}, which check 1's "
            "same-event rule reads"
        )
    table = {n: row for n, row in rows.items() if not row.starred}
    table_only = correspondence.published_without_registry_row

    def grade(row: PublishedRow, event: EventRecord) -> int:
        return int(agree_on_title(row, event)) + int(agree_on_date(row, event))

    both = {
        n: frozenset(i for i, event in accepted.items() if grade(row, event) == 2)
        for n, row in table.items()
    }
    pairing = {n: correspondence.renumbered.get(n, n) for n in table if n not in table_only}
    claimed = {r for n, r in pairing.items() if r in accepted and r in both[n]}
    failures: list[SameEventFailure] = []
    on_both = on_one = 0
    for n, r in sorted(pairing.items()):
        if r not in accepted:
            failures.append(SameEventFailure(SameEventFailureKind.NO_ACCEPTED_EVENT, n, r))
            continue
        g = grade(table[n], accepted[r])
        if g == 2:
            on_both += 1
        elif g == 0:
            failures.append(SameEventFailure(SameEventFailureKind.NEITHER, n, r))
        else:
            on_one += 1
            rivals = tuple(sorted(i for i in both[n] if i != r and i not in claimed))
            if rivals:
                failures.append(SameEventFailure(SameEventFailureKind.RIVAL, n, r, rivals))
    for n in sorted(table_only):
        rivals = tuple(sorted(i for i in both.get(n, frozenset()) if i not in claimed))
        if rivals:
            failures.append(
                SameEventFailure(SameEventFailureKind.TABLE_ONLY_RIVAL, n, None, rivals)
            )
    for r in sorted(correspondence.accepted_without_published_value):
        agreeing = tuple(sorted(n for n in table if r in both[n]))
        if agreeing:
            failures.append(
                SameEventFailure(
                    SameEventFailureKind.NAMED_WITHOUT_VALUE_HAS_ROW, None, r, agreeing
                )
            )
    read = set(pairing.values())
    for r in sorted(set(accepted) - read - correspondence.accepted_without_published_value):
        failures.append(SameEventFailure(SameEventFailureKind.UNREAD, None, r))
    return SameEventReading(failures=tuple(failures), pairs_on_both=on_both, pairs_on_one=on_one)


@dataclass(frozen=True)
class PublishedRecordCheck:
    """The result of §11's first check, with everything a failure is diagnosed from."""

    #: Every accepted event carries a published value or is named as having none, the
    #: correspondence's named differences are all there, the values number 500, a composition
    #: returns 7.310, and the same-event rule finds no failure.
    passed: bool
    #: The registry's events of check 1, ascending registry numbers: accepted, and carrying a
    #: published value through the correspondence.
    event_ids: tuple[int, ...]
    #: :attr:`count` is :data:`PUBLISHED_EVENT_COUNT`.
    count_matches: bool
    #: The number of values the check composed and compared with :data:`PUBLISHED_EVENT_COUNT`:
    #: ``len(event_ids)`` and the published events with no registry row.
    count: int
    #: Each composition of the published values over ``event_ids`` and the published events with
    #: no registry row.
    composites: Mapping[Composition, float]
    #: Whether each lies within :data:`PUBLISHED_RECORD_BAND` of :data:`PUBLISHED_TOTAL_Z`.
    returns_total: Mapping[Composition, bool]
    #: The composition check 2 uses on both sides: the one that returns the total, ΣZ/√n if both
    #: do, ``None`` if neither does.
    composition: Composition | None
    #: Accepted events the table gives no Z-score for, ascending registry numbers. Check 1 fails
    #: unless these are exactly the correspondence's ``accepted_without_published_value``.
    accepted_without_published_z: tuple[int, ...]
    #: Registry numbers the table gives a Z-score for that the registry rejects or does not hold,
    #: ascending (GCP's own excluded events among them).
    published_not_accepted: tuple[int, ...]
    #: Published events the correspondence names as having no registry row, ascending table
    #: numbers. Composed into the 500, since GCP's total is over them.
    published_without_registry_row: tuple[int, ...]
    #: The correspondence the table was read through.
    correspondence: PublishedCorrespondence
    #: Table numbers written with a tilde, carried from the table.
    approximate_numbers: tuple[int, ...]
    #: Carried from the table and the registry, so a row neither could read is not invisible.
    unreadable_published_rows: tuple[tuple[int, str, str], ...]
    registry_parse_errors: tuple[tuple[int, str, str], ...]
    #: sha256 of the snapshot read, carried into §11's report; ``None`` if the table had no file.
    snapshot_sha256: str | None
    #: The same-event rule on the two pages read through the correspondence (amendment
    #: 2026-12-08, fifth entry); check 1 fails on any of its failures.
    same_event: SameEventReading
    #: The cuts the check was read against, echoed.
    expected_count: int = PUBLISHED_EVENT_COUNT
    total: float = PUBLISHED_TOTAL_Z
    band: float = PUBLISHED_RECORD_BAND


def _accepted_events(registry: EventRegistry) -> dict[int, EventRecord]:
    """Return the events the Include column does not reject, by number.

    Raises
    ------
    ValueError
        If two accepted events share a number, or a record's two include fields disagree
        (:func:`gcpsig.acquisition.registry.check_include_status_consistency`).
    """
    check_include_status_consistency(registry.events)
    accepted: dict[int, EventRecord] = {}
    for event in registry.events:
        if event.include_status == "rejected":
            continue
        if event.id in accepted:
            raise ValueError(f"the registry holds two accepted events numbered {event.id}")
        accepted[event.id] = event
    return accepted


def check_published_record(
    published: PublishedResults,
    registry: EventRegistry,
    correspondence: PublishedCorrespondence,
) -> PublishedRecordCheck:
    """§11, check 1: GCP's published per-event record composes to its published total.

    The table is read through ``correspondence``. Every event the registry's Include column does
    not reject must carry a published value, unless the correspondence names it as having none.
    The published values over those events, with the published events the correspondence names as
    having no registry row, must number 500 and compose to 7.310 within 0.002, as ΣZ/√n or as the
    recipe's χ² composite. The function takes the published table, the registry and the
    correspondence: it has no archive argument, and reads no RNG data.

    Parameters
    ----------
    published
        GCP's per-event Z-scores, from :func:`load_published_results`.
    registry
        The event registry, with its Include column.
    correspondence
        How the two pages differ: :func:`load_published_correspondence` of the committed file
        for the pinned snapshot, or :data:`NO_DIFFERENCES`. Required, with no default, so that
        the reading of the two pages is something the caller states.

    Returns
    -------
    PublishedRecordCheck
        ``passed`` with every condition; ``composition`` is set whenever a composition returns
        the total, also when another condition fails, so that the second check can still be
        computed for the diagnosis.

    Raises
    ------
    ValueError
        If the registry holds an accepted event number twice or an inconsistent record, or the
        correspondence does not describe this table (:func:`published_by_registry_number`).

    Notes
    -----
    The count is the owner's reading (2026-11-13, lock-in reminder 22): an accepted event with no
    published value fails the check unless the correspondence names it. It had been listed and
    not counted, so 500 values beside an accepted event with none passed.
    """
    accepted = _accepted_events(registry)
    by_registry, table_only = published_by_registry_number(published, correspondence)
    event_ids = tuple(sorted(i for i in accepted if i in by_registry))
    values = [by_registry[i] for i in event_ids] + [table_only[n] for n in sorted(table_only)]
    composites = {composition: compose(values, composition) for composition in Composition}
    returns_total = {
        composition: _within(value, PUBLISHED_TOTAL_Z, PUBLISHED_RECORD_BAND)
        for composition, value in composites.items()
    }
    composition: Composition | None = None
    if returns_total[Composition.STOUFFER]:
        composition = Composition.STOUFFER
    elif returns_total[Composition.CHI2_600]:
        composition = Composition.CHI2_600
    count_matches = len(values) == PUBLISHED_EVENT_COUNT
    without = tuple(sorted(i for i in accepted if i not in by_registry))
    # The named differences are exactly the ones found: one not named fails, and so does one
    # named that is not there, since the correspondence then describes another pair of pages.
    named_as_found = set(without) == set(correspondence.accepted_without_published_value)
    # Each row read as an event is that event, by title and date (amendment 2026-12-08, fifth
    # entry): until then a correspondence naming none of the renumberings passed.
    same_event = same_event_reading(published, accepted, correspondence)
    return PublishedRecordCheck(
        passed=(
            count_matches and composition is not None and named_as_found and not same_event.failures
        ),
        event_ids=event_ids,
        count_matches=count_matches,
        count=len(values),
        composites=MappingProxyType(composites),
        returns_total=MappingProxyType(returns_total),
        composition=composition,
        accepted_without_published_z=without,
        published_not_accepted=tuple(sorted(i for i in by_registry if i not in accepted)),
        published_without_registry_row=tuple(sorted(table_only)),
        correspondence=correspondence,
        approximate_numbers=published.approximate_numbers,
        unreadable_published_rows=published.unreadable_rows,
        registry_parse_errors=tuple(
            (err.row_index, err.raw_num, err.message) for err in registry.parse_errors
        ),
        snapshot_sha256=published.sha256,
        same_event=same_event,
    )


class Recipe2Formula(str, Enum):
    """The two ways §11's check 2 computes Recipe #2's block statistic, each on its own df."""

    #: The recipe's own: ``W = Σz/√900``, an unmeasured second counted as ``z = 0``, on
    #: ``blocks × regs`` (``recipe.html`` step 5).
    RECIPE = "recipe"
    #: Bancel and Nelson 2008's Eq. 4.1: ``W = Σz/√k`` over the block's ``k`` measured seconds,
    #: on one df for each (block, egg) cell with ``k ≥ 1`` (their Eq. 4.2). Named "corrected"
    #: since 2026-12-04, before the paper was cited (amendment 2026-12-08, fourth entry); the
    #: value is kept so that records read alike.
    CORRECTED = "corrected"


@dataclass(frozen=True)
class Recipe2Event:
    """One compared Recipe #2 event, by both formulas, beside its published value."""

    event_id: int
    published_z: float
    #: The pipeline's Z by the recipe's formula.
    recipe_z: float
    #: The pipeline's Z by Eq. 4.1's formula.
    corrected_z: float
    #: Seconds dropped from the ends of windows that are not whole blocks.
    dropped_seconds: int
    #: The recipe's df, ``blocks × regs``; ``None`` where not given.
    recipe_df: int | None = None
    #: Eq. 4.1's df, the cells holding a measured second; ``None`` where not given.
    corrected_df: int | None = None


@dataclass(frozen=True)
class Recipe2Choice:
    """Which formula check 2 used for its Recipe #2 events, and everything the choice read."""

    #: The formula used for every compared Recipe #2 event.
    formula: Recipe2Formula
    #: ``Σ |recipe_z − published_z|`` over :attr:`events`.
    recipe_sum: float
    #: ``Σ |corrected_z − published_z|`` over :attr:`events`.
    corrected_sum: float
    #: :data:`RECIPE_2_TIE_PER_EVENT` times the number of events on which the formulas' Z differ.
    tie: float
    #: Every compared Recipe #2 event, ascending by number.
    events: tuple[Recipe2Event, ...]
    #: The events of :attr:`events` on which the two formulas' Z differ, ascending: the events the
    #: choice can move, and the count :attr:`tie` is taken over. A block whose every second is
    #: measured gives both formulas the same value, so an event is here when one of its blocks
    #: holds an absent second or a null trial, whatever its window's coverage by row; and, since
    #: each formula takes its own df, when an egg measured no second in one of its blocks, where
    #: the two χ² agree and the dfs do not (amendment 2026-12-08, fourth entry).
    formulas_differ: tuple[int, ...]


def choose_recipe_2_formula(events: Sequence[Recipe2Event]) -> Recipe2Choice:
    """§11, check 2: the Recipe #2 formula GCP's published values lie closer to.

    The formula whose per-event Z values have the smaller sum of absolute differences from the
    published Z is used, for all the events. Where the two sums differ by less than the published
    values' rounding, :data:`RECIPE_2_TIE_PER_EVENT` for each event on which the two formulas'
    Z differ, Bancel and Nelson 2008's Eq. 4.1 is used (amendment 2026-12-08, fourth entry: "the
    tie goes to Eq. 4.1's formula"). On an event whose eggs each measured every second of every
    block the formulas agree to the bit, so an event set with no missing second has a tie of 0,
    both sums equal, and takes Eq. 4.1's, the same Z.

    Until 2026-12-08 the tie went to the recipe's formula, whose reading of an incomplete block
    has no source (that entry, "Why the tie goes to Eq. 4.1").

    Parameters
    ----------
    events
        The compared Recipe #2 events, by both formulas.

    Returns
    -------
    Recipe2Choice

    References
    ----------
    - ``docs/pre_registration.md`` §11, check 2, and Appendix A ("Phase-1 reproduction, Recipe
      #2's formula"); ``docs/amendments.md`` 2026-12-04 (second entry), 2026-12-08 (fourth
      entry).
    - Bancel, P. A., & Nelson, R. D. (2008). The GCP event experiment: design, analytical
      methods, results. *Journal of Scientific Exploration*, 22(3), 309–333; p. 9, Eq. 4.1–4.2.
    """
    ordered = tuple(sorted(events, key=lambda e: e.event_id))
    recipe_sum = math.fsum(abs(e.recipe_z - e.published_z) for e in ordered)
    corrected_sum = math.fsum(abs(e.corrected_z - e.published_z) for e in ordered)
    differ = tuple(e.event_id for e in ordered if e.recipe_z != e.corrected_z)
    tie = RECIPE_2_TIE_PER_EVENT * len(differ)
    # The recipe's only where it is closer by the tie or more; a tie goes to Eq. 4.1's.
    recipe = recipe_sum < corrected_sum and corrected_sum - recipe_sum >= tie
    return Recipe2Choice(
        formula=Recipe2Formula.RECIPE if recipe else Recipe2Formula.CORRECTED,
        recipe_sum=recipe_sum,
        corrected_sum=corrected_sum,
        tie=tie,
        events=ordered,
        formulas_differ=differ,
    )


@dataclass(frozen=True)
class EventComparison:
    """One computed event beside its published value."""

    event_id: int
    recipe_kind: RecipeKind
    #: GCP's published Z-score.
    published_z: float
    #: The pipeline's: the normal score of the event's χ² p, which is what GCP's is.
    pipeline_z: float
    #: ``pipeline_z - published_z``.
    difference: float


class LeaveOutReason(str, Enum):
    """§11, check 2's three reasons to leave an event out, read in this order, none from a value.

    Amendment 2026-12-08 (third entry): "An event is left out, with its reason, for one of three
    reasons, each read from the registry's labels or the archive's coverage and none from a
    value." The floor is a fraction of the events the first two leave.
    """

    #: (i): an unimplemented recipe, an epoch-averaged one ("Sig Avg"), "Negative Stouffer Z",
    #: or a Resolution other than the block its recipe is computed at.
    RECIPE_NOT_IMPLEMENTED = "recipe_not_implemented"
    #: (ii): a day of its window the cleaned archive does not hold, §4.1 records as not held, or
    #: GCP's procedure removes.
    DAY_NOT_HELD = "day_not_held"
    #: (iii): its windows give the computation nothing to work on.
    NO_USABLE_STATISTIC = "no_usable_statistic"


@dataclass(frozen=True)
class LeftOutEvent:
    """A registry event of check 1 that check 2 did not compare, with its reason."""

    event_id: int
    reason: LeaveOutReason
    #: The reason in words: the label, the days, or the evaluation's own reason.
    why: str


def pipeline_floor(n_eligible: int) -> int:
    """§11, check 2's floor: :data:`PIPELINE_FLOOR_PERCENT` of ``n_eligible``, rounded up.

    ``n_eligible`` is the count of the events the first two reasons leave. On the pinned snapshot
    445 gives 423 (⌈422.75⌉).
    """
    if n_eligible < 0:
        raise ValueError(f"{n_eligible} events cannot be counted")
    return -(-PIPELINE_FLOOR_PERCENT * n_eligible // 100)


def recipe_not_implemented(event: EventRecord) -> str | None:
    """Return why ``event`` is left out as "recipe not implemented" (§11, check 2, (i)), or ``None``.

    Read from the registry's Recipe and Resolution cells alone, in the order the count of the
    amendment was read in (``docs/drafts/study1_phase1_check2_records.py``, part A): a recipe the
    pipeline does not route; an epoch-averaged one, whose Recipe cell contains "Sig Avg" (any
    case, as routing reads it); "Negative Stouffer Z", the one label routed to Recipe #1.5; a
    Resolution that is not :data:`COMPUTED_RESOLUTION`'s block for its recipe.

    References
    ----------
    - ``docs/pre_registration.md`` §11, check 2, reason (i); ``docs/amendments.md`` 2026-12-08
      (third entry). On the pinned snapshot it leaves out 50 events: 21, 22, 1 and 6.
    """
    kind = route_recipe(event.recipe)
    if kind is RecipeKind.UNSUPPORTED:
        return f"recipe not implemented: {event.recipe!r}"
    if "sig avg" in event.recipe.casefold():
        return f"recipe not implemented: {event.recipe!r} is epoch-averaged ('Sig Avg')"
    if kind is RecipeKind.RECIPE_1_5:
        return (
            f"recipe not implemented: {event.recipe!r}, whose sign in GCP's signed total the "
            "record does not fix"
        )
    block = COMPUTED_RESOLUTION[kind]
    if event.resolution.strip() != block:
        return (
            f"recipe not implemented: Resolution {event.resolution!r}, not the {block!r} block "
            f"{kind.value} is computed at"
        )
    return None


@dataclass(frozen=True)
class PipelineCheck:
    """The result of §11's second check: the composites, every event's difference, every omission."""

    #: The two composites lie within :data:`PIPELINE_BAND` of each other, and at least
    #: :attr:`floor` events were compared.
    passed: bool
    #: The composition check 1 identified, used on both sides.
    composition: Composition
    #: The pipeline's composite over ``compared``; ``NaN`` if no event was compared.
    pipeline_composite: float
    #: The composite of GCP's published values over the same events.
    published_composite: float
    #: ``pipeline_composite - published_composite``.
    difference: float
    #: Every compared event, ascending by number.
    compared: tuple[EventComparison, ...]
    #: Every registry event of check 1 that was not compared, with its reason, ascending.
    left_out: tuple[LeftOutEvent, ...]
    #: Check 1's published events with no registry row, which it composes into the 500 and this
    #: check cannot compute, having no recipe or window for them: ``(table number, reason)``,
    #: ascending, the reason :data:`NO_REGISTRY_ROW`. Kept apart from :attr:`left_out` because a
    #: table number can be another event's registry number (the committed correspondence's table
    #: 347 has no registry row; the registry's 347 is the table's 346).
    left_out_without_registry_row: tuple[tuple[int, str], ...]
    #: The composites lie within :data:`PIPELINE_BAND`.
    within_band: bool
    #: The events the first two reasons leave: the compared ones and those left out for (iii).
    n_eligible: int
    #: :func:`pipeline_floor` of :attr:`n_eligible`; the check needs at least this many compared.
    floor: int
    #: sha256 of §4.1's record of the days not held, read when the check ran (reason (ii)).
    days_not_held_sha256: str
    #: The cut, echoed.
    band: float = PIPELINE_BAND
    #: The Recipe #2 formula used and what chose it; ``None`` if no Recipe #2 event was compared.
    recipe_2: Recipe2Choice | None = None
    #: The floor's percentage, echoed.
    floor_percent: int = PIPELINE_FLOOR_PERCENT


def event_days(event: EventRecord) -> frozenset[date]:
    """Return the UTC days an event's windows touch, both ends of each window included."""
    days: set[date] = set()
    for start, end in event.windows:
        first = start.astimezone(timezone.utc).date()
        last = end.astimezone(timezone.utc).date()
        days.update(first + timedelta(days=k) for k in range((last - first).days + 1))
    return frozenset(days)


def archive_days_held(processed_dir: Path | str, years: Sequence[int]) -> frozenset[date]:
    """Return the UTC days of ``years`` on which the cleaned archive holds at least one row.

    A day the cleaning removed, a day the archive never served and a year with no file all hold
    none. A day whose rows are all null is held: whether its values are usable is the event
    evaluation's question, with its own reason.

    Only the ``timestamp`` column is read, a row group at a time.

    Parameters
    ----------
    processed_dir
        Directory of ``{YYYY}.parquet`` files written by
        :func:`gcpsig.acquisition.clean_archive`.
    years
        The calendar years to read.
    """
    held: set[date] = set()
    epoch = date(1970, 1, 1).toordinal()
    for year in sorted(set(years)):
        path = Path(processed_dir) / f"{year}.parquet"
        if not path.exists():
            continue
        parquet = pq.ParquetFile(path)
        for group in range(parquet.num_row_groups):
            column = parquet.read_row_group(group, columns=["timestamp"]).column("timestamp")
            # To whole seconds since the epoch whatever unit the file stores; the zone label,
            # if any, is kept so the cast is a change of unit and not of instant.
            seconds = column.cast(pa.timestamp("s", tz=column.type.tz), safe=False).cast(pa.int64())
            day_numbers = np.unique(np.asarray(seconds) // 86_400)
            held.update(date.fromordinal(epoch + int(number)) for number in day_numbers)
    return frozenset(held)


def check_pipeline_against_published(
    processed_dir: Path | str,
    registry: EventRegistry,
    published: PublishedResults,
    record: PublishedRecordCheck,
    *,
    days_not_held: DaysNotHeld,
) -> PipelineCheck:
    """§11, check 2: the pipeline matches the published record on the events it can compute.

    The compared events are "the events of check 1 that the pipeline computes as GCP did". An
    event is left out, with its reason, for one of three reasons, read in this order, each from
    the registry's labels or the archive's coverage and none from a value
    (:class:`LeaveOutReason`; amendment 2026-12-08, third entry):

    (i) **recipe not implemented** (:func:`recipe_not_implemented`): an unrouted recipe, an
        epoch-averaged one ("Sig Avg"), "Negative Stouffer Z", or a Resolution other than the
        block its recipe is computed at;
    (ii) **a day not held**: a day of its window the cleaned archive does not hold, one §4.1's
        record lists (``days_not_held``, read when the check runs), or one of the four days
        GCP's procedure removes (:data:`~gcpsig.acquisition._gcp_format.BAD_DAYS_REMOVED`);
    (iii) **no usable statistic** (:func:`gcpsig.acquisition.validate.evaluate_event`'s
        reason): no window, no row in its windows, every trial value in them removed, or, for
        Recipe #2, no window as long as one block.

    On the compared events the pipeline's composite, by the composition check 1 identified, must
    lie within 0.05 of the composite of GCP's published values for the same events, and at least
    95% of the events the first two reasons leave, rounded up (:func:`pipeline_floor`), must be
    compared, "so that the third cannot hollow out the check". Check 1's published events with no
    registry row are left out too, by their table numbers, for that reason
    (:data:`NO_REGISTRY_ROW`), outside the floor's count, so the compared and left-out events
    together are the events check 1 counted
    (:attr:`PipelineCheck.left_out_without_registry_row`).

    The reproduction follows GCP's own procedure, so out-of-bound trials are removed here, where
    the analysis retains them (§4.2), and the seven unsynchronised eggs are kept.

    A Recipe #2 event is computed on clock-time blocks by both of §11's formulas, each on its
    own source's df, and every one takes the formula :func:`choose_recipe_2_formula` picks from
    the published values (amendments 2026-12-04, second entry, and 2026-12-08, fourth entry);
    :attr:`PipelineCheck.recipe_2` reports both.

    Parameters
    ----------
    processed_dir
        Directory of ``{YYYY}.parquet`` files written by
        :func:`gcpsig.acquisition.clean_archive`.
    registry
        The registry check 1 read.
    published
        The published table check 1 read.
    record
        Check 1's result on the two.
    days_not_held
        §4.1's record of the days the cleaned archive does not hold
        (:func:`gcpsig.acquisition.days_not_held.load_days_not_held`), read when the check runs:
        "The count is taken when check 2 runs, from §4.1's record of the days not held".
        Required, with no default, so that which record the count was taken from is stated.

    Returns
    -------
    PipelineCheck

    Raises
    ------
    ValueError
        If check 1 identified no composition, so there is nothing to compare by, or ``record``
        names an event the registry does not accept or the table gives no value for: it was then
        not computed from these two.

    References
    ----------
    - ``docs/pre_registration.md`` §11, check 2, and Appendix A ("Phase-1 reproduction, the
      pipeline"); ``docs/amendments.md`` 2026-12-08 (third entry).
    - ``docs/phase1_diagnostics.md`` 2026-12-07 (second entry): 445 expected, 423 at the floor.
    """
    if record.composition is None:
        raise ValueError(
            "check 1 identified no composition: neither ΣZ/√n nor the χ² composite of the "
            "published values returns the published total, so check 2 has nothing to compare by"
        )
    accepted = _accepted_events(registry)
    # The table is read through the correspondence check 1 used, so a renumbered event's
    # published value is the one its own row gives.
    by_registry, _ = published_by_registry_number(published, record.correspondence)
    foreign = [i for i in record.event_ids if i not in accepted or i not in by_registry]
    if foreign:
        raise ValueError(
            f"check 1's events {foreign} are not accepted by this registry or carry no published "
            "value in this table; the record was not computed from them"
        )
    events = [accepted[i] for i in record.event_ids]
    years = sorted({day.year for event in events for day in event_days(event)})
    held = archive_days_held(processed_dir, years)
    listed = days_not_held.listed()

    left_out: list[LeftOutEvent] = []
    # (event, kind, published Z, χ²₆₀₀ by the recipe's formula, by Eq. 4.1's or None, dropped,
    # the recipe's df, Eq. 4.1's df)
    evaluated: list[
        tuple[EventRecord, RecipeKind, float, float, float | None, int, int | None, int | None]
    ] = []
    for event in events:
        why = recipe_not_implemented(event)
        if why is not None:
            left_out.append(LeftOutEvent(event.id, LeaveOutReason.RECIPE_NOT_IMPLEMENTED, why))
            continue
        days = event_days(event)
        not_held = {
            "the cleaned archive does not hold": sorted(days - held),
            "§4.1's record lists as not held": sorted(days & listed),
            "GCP's procedure removes": sorted(days & BAD_DAYS_REMOVED),
        }
        if any(not_held.values()):
            why = "a day not held: " + "; ".join(
                f"{what} {', '.join(day.isoformat() for day in found)}"
                for what, found in not_held.items()
                if found
            )
            left_out.append(LeftOutEvent(event.id, LeaveOutReason.DAY_NOT_HELD, why))
            continue
        kind = route_recipe(event.recipe)
        evaluation = evaluate_event(event, processed_dir, exclude_out_of_bound=True)
        if evaluation.excluded_reason is not None or evaluation.chi2_600_equivalent is None:
            left_out.append(
                LeftOutEvent(
                    event.id,
                    LeaveOutReason.NO_USABLE_STATISTIC,
                    evaluation.excluded_reason or "no usable statistic",
                )
            )
            continue
        if kind is RecipeKind.RECIPE_2 and evaluation.recipe_2_corrected_chi2_600 is None:
            raise AssertionError(
                f"event {event.id}: Recipe #2 evaluated without its second formula"
            )
        evaluated.append(
            (
                event,
                kind,
                by_registry[event.id],
                evaluation.chi2_600_equivalent,
                evaluation.recipe_2_corrected_chi2_600,
                evaluation.dropped_seconds,
                evaluation.df_raw,
                evaluation.recipe_2_corrected_df,
            )
        )

    # One event's composite is the normal score of its own p, the quantity GCP prints.
    recipe_2_events = [
        Recipe2Event(
            event_id=event.id,
            published_z=published_z,
            recipe_z=composite_z([recipe_chi2]),
            corrected_z=composite_z([corrected_chi2]),
            dropped_seconds=dropped,
            recipe_df=recipe_df,
            corrected_df=corrected_df,
        )
        for event, kind, published_z, recipe_chi2, corrected_chi2, dropped, recipe_df, corrected_df in evaluated
        if kind is RecipeKind.RECIPE_2 and corrected_chi2 is not None
    ]
    choice = choose_recipe_2_formula(recipe_2_events) if recipe_2_events else None
    use_corrected = choice is not None and choice.formula is Recipe2Formula.CORRECTED

    compared: list[EventComparison] = []
    chi2_600_values: list[float] = []
    for event, kind, published_z, recipe_chi2, corrected_chi2, *_ in evaluated:
        chi2_600 = recipe_chi2
        if kind is RecipeKind.RECIPE_2 and use_corrected and corrected_chi2 is not None:
            chi2_600 = corrected_chi2
        pipeline_z = composite_z([chi2_600])
        chi2_600_values.append(chi2_600)
        compared.append(
            EventComparison(
                event_id=event.id,
                recipe_kind=kind,
                published_z=published_z,
                pipeline_z=pipeline_z,
                difference=pipeline_z - published_z,
            )
        )

    published_composite = compose([c.published_z for c in compared], record.composition)
    if record.composition is Composition.STOUFFER:
        pipeline_composite = stouffer_composite([c.pipeline_z for c in compared])
    else:
        pipeline_composite = composite_z(chi2_600_values)
    within_band = _within(pipeline_composite, published_composite, PIPELINE_BAND)
    # The events the first two reasons leave: those compared, and those the third left out.
    n_eligible = len(compared) + sum(
        e.reason is LeaveOutReason.NO_USABLE_STATISTIC for e in left_out
    )
    floor = pipeline_floor(n_eligible)
    return PipelineCheck(
        passed=bool(compared) and within_band and len(compared) >= floor,
        composition=record.composition,
        pipeline_composite=pipeline_composite,
        published_composite=published_composite,
        difference=pipeline_composite - published_composite,
        compared=tuple(compared),
        left_out=tuple(left_out),
        left_out_without_registry_row=tuple(
            (number, NO_REGISTRY_ROW) for number in record.published_without_registry_row
        ),
        within_band=within_band,
        n_eligible=n_eligible,
        floor=floor,
        days_not_held_sha256=days_not_held.sha256,
        recipe_2=choice,
    )


@dataclass(frozen=True)
class Phase1Reproduction:
    """§11's two checks on one registry, one published table and one cleaned archive."""

    published_record: PublishedRecordCheck
    #: ``None`` when check 1 identified no composition, so check 2 could not be computed.
    pipeline: PipelineCheck | None

    @property
    def reproduced(self) -> bool:
        """§11: reproduced means that two checks both pass."""
        return self.published_record.passed and self.pipeline is not None and self.pipeline.passed


def reproduce_published_result(
    processed_dir: Path | str,
    registry: EventRegistry,
    published: PublishedResults,
    correspondence: PublishedCorrespondence,
    *,
    days_not_held: DaysNotHeld,
) -> Phase1Reproduction:
    """Run §11's two checks and return both results.

    Check 2 is computed whenever check 1 identified a composition, also when check 1 failed on
    its count, since §11 has a failure diagnosed event by event before anything is changed.
    :attr:`Phase1Reproduction.reproduced` is true only when both pass.

    Parameters
    ----------
    processed_dir
        Directory of ``{YYYY}.parquet`` files written by
        :func:`gcpsig.acquisition.clean_archive`.
    registry
        The event registry, with its Include column.
    published
        GCP's per-event Z-scores, from :func:`load_published_results`.
    correspondence
        How the two pages differ (:func:`check_published_record`).
    days_not_held
        §4.1's record of the days not held, read when check 2 runs
        (:func:`check_pipeline_against_published`).

    Returns
    -------
    Phase1Reproduction
    """
    record = check_published_record(published, registry, correspondence)
    pipeline = (
        None
        if record.composition is None
        else check_pipeline_against_published(
            processed_dir, registry, published, record, days_not_held=days_not_held
        )
    )
    return Phase1Reproduction(published_record=record, pipeline=pipeline)


@dataclass(frozen=True)
class RoundingExcess:
    """How far check 1's composite lies from GCP's total, beside what rounding alone gives.

    §11, check 1 (amendment 2026-11-13, fourth entry): "The 500 values compose to 7.3119 as
    ΣZ/√n, within the band by 0.0019. Rounding alone would put them within about 0.001, so a
    value, or the set the total was computed on, differs from the table's; this is reported beside
    the check." Review round 11 (K7 = C4, the owner's approval of 2026-12-07) found it in no record
    the pipeline writes: the Phase-1 verdict carries it as a disclosure of its own
    (``s1-phase1-check1-rounding-excess-disclosure``), and its reader reads it back. It decides
    nothing.
    """

    #: The composition check 1 found returning the total, ``None`` if none did.
    composition: Composition | None
    #: Its composite of the published values; ``None`` with no composition.
    composite: float | None
    #: GCP's published total, :data:`PUBLISHED_TOTAL_Z`.
    total: float
    #: ``composite - total``, signed; ``None`` with no composition.
    departure: float | None
    #: :data:`PUBLISHED_ROUNDING_ALONE`.
    rounding_alone: float
    #: Whether ``|departure|`` exceeds rounding alone; ``None`` with no composition.
    beyond_rounding: bool | None

    def as_record(self) -> dict[str, object]:
        """Return it as the verdict's disclosure holds it."""
        return {
            "composition": None if self.composition is None else self.composition.value,
            "composite": self.composite,
            "total": self.total,
            "departure": self.departure,
            "rounding_alone": self.rounding_alone,
            "beyond_rounding": self.beyond_rounding,
        }


def rounding_excess(composition: Composition | None, composite: float | None) -> RoundingExcess:
    """Return check 1's departure from GCP's total beside rounding alone (:class:`RoundingExcess`).

    ``composite`` is ``composition``'s composite of the published values, as check 1 computed it.
    The departure is ``composite - PUBLISHED_TOTAL_Z`` and is beyond rounding when its magnitude
    exceeds :data:`PUBLISHED_ROUNDING_ALONE`. With no composition, or no finite composite, nothing
    is computed.

    References
    ----------
    - ``docs/pre_registration.md`` §11, check 1; ``docs/amendments.md`` 2026-11-13 (fourth entry).
    - ``docs/phase1_diagnostics.md`` 2026-11-13: the snapshot's 7.3119 as ΣZ/√n.
    """
    if composition is None or composite is None or not math.isfinite(composite):
        return RoundingExcess(
            composition=None,
            composite=None,
            total=PUBLISHED_TOTAL_Z,
            departure=None,
            rounding_alone=PUBLISHED_ROUNDING_ALONE,
            beyond_rounding=None,
        )
    departure = composite - PUBLISHED_TOTAL_Z
    return RoundingExcess(
        composition=composition,
        composite=composite,
        total=PUBLISHED_TOTAL_Z,
        departure=departure,
        rounding_alone=PUBLISHED_ROUNDING_ALONE,
        beyond_rounding=abs(departure) > PUBLISHED_ROUNDING_ALONE,
    )


def _number(value: float) -> float | None:
    """Return a composite or a Z as a report holds it: ``None`` where it could not be computed."""
    return value if math.isfinite(value) else None


def published_record_report(record: PublishedRecordCheck) -> dict[str, object]:
    """Return §11's check 1 as plain data: the ``published_record`` block of the report.

    :func:`reproduction_report` carries it unchanged, and so does the record of check 1's own
    step, run before registration (:func:`gcpsig.acquisition.phase1_run.check_published`). Every
    value is a ``str``, ``int``, ``float``, ``bool``, ``None``, list or dict; a composite that
    could not be computed is ``None``.
    """
    return {
        "passed": record.passed,
        "snapshot_sha256": record.snapshot_sha256,
        "expected_count": record.expected_count,
        # The count compared with expected_count, and the two kinds of value it is made of.
        "count": record.count,
        "count_registry_events": len(record.event_ids),
        "count_without_registry_row": len(record.published_without_registry_row),
        "count_matches": record.count_matches,
        "total": record.total,
        "band": record.band,
        "composites": {c.value: _number(v) for c, v in record.composites.items()},
        "returns_total": {c.value: v for c, v in record.returns_total.items()},
        "composition": None if record.composition is None else record.composition.value,
        "event_ids": list(record.event_ids),
        "accepted_without_published_z": list(record.accepted_without_published_z),
        "published_not_accepted": list(record.published_not_accepted),
        "published_without_registry_row": list(record.published_without_registry_row),
        "correspondence": {
            "snapshot_sha256": record.correspondence.snapshot_sha256,
            "renumbered": {
                str(table): registry_number
                for table, registry_number in sorted(record.correspondence.renumbered.items())
            },
            "published_without_registry_row": sorted(
                record.correspondence.published_without_registry_row
            ),
            "accepted_without_published_value": sorted(
                record.correspondence.accepted_without_published_value
            ),
        },
        "same_event": {
            "rule": {
                "min_word": SAME_EVENT_MIN_WORD,
                "prefix": SAME_EVENT_PREFIX,
                "slack_days": SAME_EVENT_SLACK_DAYS,
            },
            "pairs_on_both": record.same_event.pairs_on_both,
            "pairs_on_one": record.same_event.pairs_on_one,
            "failures": [
                {"kind": f.kind.value, "row": f.row, "event": f.event, "others": list(f.others)}
                for f in record.same_event.failures
            ],
        },
        "approximate_numbers": list(record.approximate_numbers),
        "unreadable_published_rows": [list(row) for row in record.unreadable_published_rows],
        "registry_parse_errors": [list(row) for row in record.registry_parse_errors],
    }


def reproduction_report(reproduction: Phase1Reproduction) -> dict[str, object]:
    """Return the two checks as plain data, for the lock record and the write-up.

    §11 has the events left out, each with its reason, and every computed event's difference from
    its published value reported whatever the result; this is that report, and it is the same for
    a pass and a fail. Every value is a ``str``, ``int``, ``float``, ``bool``, ``None``, list or
    dict, so ``json.dumps`` takes it. A composite that could not be computed is ``None``. Check 1's
    block is :func:`published_record_report`.
    """
    number = _number
    pipeline = reproduction.pipeline
    report: dict[str, object] = {
        "reproduced": reproduction.reproduced,
        "published_record": published_record_report(reproduction.published_record),
        "pipeline": None,
    }
    if pipeline is not None:
        pipeline_report: dict[str, object] = {
            "passed": pipeline.passed,
            "composition": pipeline.composition.value,
            "band": pipeline.band,
            "pipeline_composite": number(pipeline.pipeline_composite),
            "published_composite": number(pipeline.published_composite),
            "difference": number(pipeline.difference),
            "within_band": pipeline.within_band,
            # The floor (amendment 2026-12-08, third entry): the events the first two reasons
            # leave, the compared ones and those left out for no usable statistic, and how many
            # of them must be compared.
            "n_eligible": pipeline.n_eligible,
            "floor_percent": pipeline.floor_percent,
            "floor": pipeline.floor,
            "days_not_held_sha256": pipeline.days_not_held_sha256,
            "n_compared": len(pipeline.compared),
            "compared": [
                {
                    "event_id": c.event_id,
                    "recipe_kind": c.recipe_kind.value,
                    "published_z": c.published_z,
                    "pipeline_z": number(c.pipeline_z),
                    "difference": number(c.difference),
                }
                for c in pipeline.compared
            ],
            # Registry events by their registry number; then check 1's published events with no
            # registry row, by their table number and with no registry number, so the two cannot
            # be read as one (a table number can be another event's registry number).
            # Check 1's table-only events carry no reason class: no registry row, so none of
            # the three reasons, and outside the floor's count.
            "left_out": [
                {"event_id": e.event_id, "reason_class": e.reason.value, "reason": e.why}
                for e in pipeline.left_out
            ]
            + [
                {"event_id": None, "table_number": n, "reason_class": None, "reason": reason}
                for n, reason in pipeline.left_out_without_registry_row
            ],
            "recipe_2": None,
        }
        choice = pipeline.recipe_2
        if choice is not None:
            pipeline_report["recipe_2"] = {
                "formula": choice.formula.value,
                "rule": (
                    "the formula whose per-event Z lie closer to the published Z, by the smaller "
                    "sum of absolute differences; Bancel and Nelson 2008's Eq. 4.1 ('corrected') "
                    "where the sums differ by less than the tie; each formula on its own df, the "
                    "recipe's blocks x regs and Eq. 4.1's cells holding a measured second "
                    "(amendments 2026-12-04, second entry, and 2026-12-08, fourth entry)"
                ),
                "recipe_sum": number(choice.recipe_sum),
                "corrected_sum": number(choice.corrected_sum),
                "tie": choice.tie,
                "formulas_differ": list(choice.formulas_differ),
                "events": [
                    {
                        "event_id": e.event_id,
                        "published_z": e.published_z,
                        "recipe_z": number(e.recipe_z),
                        "corrected_z": number(e.corrected_z),
                        "recipe_df": e.recipe_df,
                        "corrected_df": e.corrected_df,
                        "dropped_seconds": e.dropped_seconds,
                    }
                    for e in choice.events
                ],
            }
        report["pipeline"] = pipeline_report
    return report
