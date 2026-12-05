"""Parse the GCP Hypothesis Registry from the live HTML page.

The canonical source is the HTML table at
``https://global-mind.org/pred_formal.html`` (8 columns:
``Num | Description | Begin | End | Resolution | Recipe | Statistic | Include``).
``parse_registry_html`` is the primary entry point. The pipe-delimited
parser (``parse_registry_text``) remains as a documented fallback in case
the CGI endpoint at ``cgi-bin/pred_HTML_to_text-CGI.pl`` (currently HTTP 404
as of 2026-05-05) is ever restored — both produce the same in-memory schema.

Multi-window events are resolved by splitting the Begin/End cells into
sub-tokens (``<br>`` boundaries in HTML, ``;`` in pipe-delimited text). The
first sub-token must be an absolute ``YYYY-MM-DD HH:MM:SS`` anchor;
subsequent sub-tokens may be:

- another absolute datetime,
- a date-only ``YYYY-MM-DD`` token (which inherits the anchor's time
  component),
- a wall-clock time-of-day ``HH:MM:SS`` or ``+HH:MM:SS`` token (the
  leading ``+`` is a visual continuation marker only).

The anchor is the **most recent** token carrying a date (the first sub-token, or any later
absolute or date-only one), and a time-of-day token takes its date; one earlier than the token
before it has crossed midnight and rolls forward to the first day on which it is not earlier
(§5.2 as amended 2026-10-08, seventh entry). Until then every bare time took the first token's
date, which put three of #96's five windows five days early.

Begin and End cells must produce the same number of resolved tokens; the
windows are then ``zip``-ed. Example — event #48 "World Earth Healing Day"
has three 20-minute epochs at 04:00, 12:00, and 19:00 UTC on 2000-05-04,
rendered as ``2000-05-04 04:00:00<br/>+12:00:00<br/>+19:00:00`` in the
Begin cell of the HTML table.

Recipe, Statistic, and Resolution are stored verbatim. Recipe-vocabulary
enumeration is Phase 1 spec §11 #4; the resolution-to-seconds mapping has no §11
item — it is deferred to the validation phase and to a conventions document that
does not yet exist. Both deferrals are documented in ``docs/phase1_diagnostics.md``
(§6). *Citation split 2026-09-09 (review finding C8): this folded the two into one
§11 #4 reference, and §11 #4 is "Analysis-recipe vocabulary" alone — no §11 item
mentions Resolution.*

References
----------
- ``docs/phase1_acquisition_spec.md`` §5 (public API), §11 #1 #4 (open items).
- ``docs/phase1_diagnostics.md`` (recipe vocabulary, source-of-truth notes).
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Final, Literal, cast, get_args

from bs4 import BeautifulSoup, Tag

logger = logging.getLogger(__name__)

#: Field separator in the legacy pipe-delimited CGI dump (one event per line,
#: eight pipe-delimited cells).
FIELD_SEPARATOR: Final[str] = "|"

#: Within-cell separator used by the pipe-delimited fallback parser. The
#: HTML table uses ``<br/>`` between sub-tokens; that path runs through
#: ``parse_registry_html`` and ignores this constant.
DEFAULT_WITHIN_CELL_SEPARATOR: Final[str] = ";"

#: URL of the live HTML page — the primary source of truth.
REGISTRY_HTML_URL: Final[str] = "https://global-mind.org/pred_formal.html"

#: URL of the CGI endpoint that produces the pipe-delimited dump.
#: As of 2026-05-05 this returns HTTP 404; kept here so the fallback path
#: can be exercised once it is restored.
REGISTRY_CGI_URL: Final[str] = "https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl"

#: Schema version this module reads and writes. §5.2 calls the override table
#: "schema-versioned"; until 2026-09-09 the field was written and read by nothing on BOTH
#: sides (review finding K4) — `load_window_overrides` never looked at it, and
#: `_registry_from_json` accepted `schema_version: 999` or the key's absence, while
#: `registry_to_json` wrote 2. Write-only on both sides in one file.
#:
#: The identical defect was found, argued and CLOSED one package over:
#: `study2/gdelt/projection/gcam.py` refuses a config whose version disagrees, and its
#: test's docstring reads "`schema_version`, `n_dimensions` and `column_order` were written
#: and never read." It was left standing here.
#:
#: *Placement corrected 2026-09-09 (review finding C1).* Inserting this block between the
#: ``#: URL of the live HTML page`` line and ``REGISTRY_HTML_URL`` reassigned that sentence
#: to this frozenset and left two constants undocumented — the fifth instance of the
#: detachment `tests/acquisition/test__gcp_format.py` was built to catch, in the one module
#: that check did not open.
REGISTRY_SCHEMA_VERSION: Final[int] = 2

#: Schema version of the manual override table (`configs/event_window_overrides.json`).
#:
#: *Split from a shared frozenset 2026-09-09 (review finding R3).* One
#: `SUPPORTED_SCHEMA_VERSIONS = {1, 2}` gated BOTH documents, so it was the union of two
#: independently-incremented namespaces and each document accepted the other's number:
#: measured, `load_window_overrides` accepted a table declaring version 2 and
#: `_registry_from_json` accepted a sidecar declaring version 1 — a version the module's own
#: comment establishes has never existed. The override table's schema is the one that
#: actually moves (it gained required-field semantics four times on 2026-09-09), and its
#: next number is 2, already in the set — so the bump would have needed no edit to the
#: constant whose whole purpose is to record which versions are read.
#:
#: The sibling precedent this module cites twice, `study2/gdelt/projection/gcam.py:361`,
#: checks EQUALITY. The chunk had imported the precedent's existence and not its comparison.
#:
#: **3 since 2026-10-08** (amendment 2026-10-08, sixth entry): entries may now carry
#: ``replaces_parsed_windows`` and rewrite a cleanly parsed row whose own text registers different
#: windows. A version-1 reader would have skipped those entries with a warning, leaving the 42-day
#: and 6-day windows in place, so the format change is a version change. It skips 2 because 2 is
#: :data:`REGISTRY_SCHEMA_VERSION`, and each document must refuse the other's version.
OVERRIDES_SCHEMA_VERSION: Final[int] = 3

IncludeStatus = Literal["accepted", "rejected", "accepted_with_note"]

#: The `IncludeStatus` members as a runtime set, DERIVED rather than re-typed (review
#: finding R5, 2026-09-09). Both JSON constructors launder their input through
#: `cast(IncludeStatus, ...)`, which is exactly what makes this set load-bearing and exactly
#: what stops `mypy --strict` from checking it against the alias. Measured with the two
#: hand-typed declarations: adding a fourth member to `IncludeStatus` left ruff, mypy and
#: all 397 acquisition tests green, and then `_registry_from_json` refused the file
#: `registry_to_json` had just written. A fourth member is a live filed option —
#: `s1-hedged-include-verdict` asks whether `Yes?` routes to a status of its own.
_INCLUDE_VALUES: Final[frozenset[str]] = frozenset(get_args(IncludeStatus))


@dataclass(frozen=True)
class EventRecord:
    """One event from the GCP Hypothesis Registry.

    Parameters
    ----------
    id
        Numeric event identifier from the ``Num`` column. Asterisks are
        stripped and captured in ``asterisk``.
    asterisk
        ``True`` iff the source row carried a trailing ``*`` on the ``Num``
        cell *or* the ``Description`` cell. The semantics of this marker
        vary in GCP literature (commonly "informally specified" or
        "post-hoc") and are deliberately not interpreted here — see Phase 1
        diagnostics.
    description
        Free-text event description with any trailing ``*`` removed.
    windows
        ``(start_utc, end_utc)`` windows, both timezone-aware UTC.
        Multi-window events (e.g. #48 World Earth Healing Day) carry several.
        **Not guaranteed non-empty** — corrected 2026-09-09, review finding C3.
        Both parsers do yield at least one window (a Begin/End count mismatch is
        a parse error, not a zero-window event), but ``_event_from_json`` accepts
        ``"windows": []`` where its sibling ``_window_override_from_json`` refuses
        it, so a sidecar can carry one and round-trips unchanged. That acceptance
        is deliberate: ``validate.py`` treats a windowless event as a diagnosable
        input rather than an impossible one (``_no_statistic_reason``, and the
        comments in ``validate._no_statistic_reason`` and in ``reproduce_stouffer_z``'s
        event-selection block). The guarantee this line
        asserted was the part that was not true.
    resolution
        Verbatim ``Resolution`` cell (e.g. ``"1-sec"``, ``"15-min"``).
        Parsing into a numeric resolution-in-seconds is deferred — see
        Phase 1 diagnostics.
    recipe
        Verbatim ``Recipe`` cell (e.g. ``"Stouffer Z Meanshift"``). The
        recipe-to-computation mapping is deferred to the validation phase.
    statistic
        Verbatim ``Statistic`` cell (e.g. ``"Chisquare 600 df weight"``).
    include_status
        Derived from the ``Include`` cell: ``"accepted"`` for a bare
        ``Yes``, ``"rejected"`` for any ``No``-prefixed value, and
        ``"accepted_with_note"`` for a ``Yes`` carrying a trailing comment and for every
        hedged ``Yes?`` (§4.2, amendment 2026-12-05).
    include_note
        The trailing free-text annotation if present (e.g.
        ``"Bad data period"``, ``"Indp Part"``, ``"Noted as post hoc"``).
        A hedged ``Yes?`` with no comment takes the source's own token, ``"Yes?"``, as its
        note (§4.2, amendment 2026-12-05), so the note holds only what the registry says.
        ``None`` when the *parser* derives ``"accepted"`` from a bare ``Yes`` —
        a fact about the parser, not an invariant of this type (corrected
        2026-09-09, review finding C5). The JSON path carries whatever the file
        says, subject only to ``_check_status_note_consistency``: a status of
        ``"accepted_with_note"`` must carry a note, but a note on an
        ``"accepted"`` record is accepted as-is.
    include_hedged
        ``True`` iff the source verdict token was ``Yes?`` rather than ``Yes``.

        Recorded from 2026-09-10 because the parser used to discard it: a bare ``Yes?``
        produced ``include_status="accepted"``, ``include_note=None`` — byte-identical to a
        bare ``Yes``, so a hedged acceptance was unrecoverable from the record. ``Yes?`` is
        a real registry value (``tests/fixtures/registry_sample.html`` carries
        ``Yes? Post Facto Analysis``, scraped 2026-05-05).

        A hedged acceptance is an acceptance with a note (§4.2, amendment 2026-12-05, the
        owner's decision on ``s1-hedged-include-verdict``): it is admitted as ``Yes`` is, and
        ``include_status`` carries the routing. This flag keeps the hedge itself, which Phase
        1's report lists by event id. On the 2026-09-26 snapshot the one hedged row is #17,
        ``Yes? Post Facto Analysis``.
    is_excluded
        Convenience boolean, derived as ``include_status == "rejected"`` by both
        constructors that build a record from source cells or an override.
        **Not an invariant of this type** — corrected 2026-09-09, review finding
        C5. ``_event_from_json`` reads it straight from the file, so a sidecar can
        carry a record where the two disagree. Chunk 1's finding S4 closed that
        downstream rather than here: ``validate.py`` raises on the disagreement
        instead of silently trusting either field. Consumers should branch on
        ``include_status``, which is the authoritative one.
    """

    id: int
    asterisk: bool
    description: str
    windows: tuple[tuple[datetime, datetime], ...]
    resolution: str
    recipe: str
    statistic: str
    include_status: IncludeStatus
    include_note: str | None
    include_hedged: bool
    is_excluded: bool


@dataclass(frozen=True)
class ParseError:
    """A registry row that could not be parsed.

    Attributes
    ----------
    row_index
        1-based row index in the source table (HTML ``<tbody><tr>`` order
        or pipe-delimited line number).
    raw_num
        The raw ``Num`` cell text, used as a stable identifier even when
        parsing fails on a different cell. Empty string if the Num cell
        itself was unreadable.
    message
        Human-readable description of why parsing failed.
    """

    row_index: int
    raw_num: str
    message: str


@dataclass(frozen=True)
class EventRegistry:
    """A parsed GCP Hypothesis Registry.

    Parameters
    ----------
    events
        Successfully parsed records.
    source
        Path the registry was loaded from, when known.
    parse_errors
        Rows that were skipped because parsing failed. Populated by
        ``parse_registry_html`` and — since 2026-09-09 — by
        ``parse_registry_text`` in its lenient mode, and read back from a
        sidecar by ``_registry_from_json``; all three are producers. The Phase 1
        diagnostics file enumerates the live-HTML rows that hit this path.

        *Corrected 2026-09-10 (review finding L6).* This read "Empty for the
        synthetic-fixture path", the consequential form of the claim finding C7
        removed from ``parse_registry_text``'s own ``Raises`` block — that the
        pipe-delimited path is synthetic-fixture territory. C7 rebutted it there
        and left this twin, 140 lines above, in the docstring of the type that
        carries the field.
    """

    events: tuple[EventRecord, ...]
    source: Path | None = None
    parse_errors: tuple[ParseError, ...] = field(default_factory=tuple)

    def __iter__(self) -> Iterator[EventRecord]:
        """Iterate over events in the order this registry holds them.

        That is source order from either parser, and **id-ascending** after
        :func:`apply_window_overrides`, which canonicalises so an injected event has a
        defined position. The two differ, and which one a consumer sees is decided by
        whether an overrides file was present at load time — measured, a registry read in
        source order ``[351, 25, 48]`` came back ``[25, 48, 351]`` even when the single
        override was SKIPPED (review finding S8, 2026-09-09; this line said "source order"
        unconditionally). Nothing reads position today: a sweep of `src/` and `scripts/`
        found 12 uses, all iteration or comprehension, and no positional consumer.
        """
        return iter(self.events)

    def __len__(self) -> int:
        """Return the number of parsed events."""
        return len(self.events)

    def by_id(self, event_id: int) -> EventRecord | None:
        """Return the first record matching ``event_id``, or ``None``."""
        for event in self.events:
            if event.id == event_id:
                return event
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_registry_html(html: str, *, strict: bool = False) -> EventRegistry:
    """Parse the live HTML page (primary source) into an ``EventRegistry``.

    The page must contain a ``<table id="registry">`` with a ``<tbody>``
    of eight-column rows. Within Begin/End cells, ``<br>`` tags separate
    multi-window sub-tokens; for all other cells, ``<br>`` becomes a space
    and surrounding whitespace is collapsed.

    Parameters
    ----------
    html
        Full HTML document text.
    strict
        If ``True``, the first row that fails to parse raises ``ValueError``.
        If ``False`` (default — the production path), failed rows are
        skipped and surfaced via ``EventRegistry.parse_errors``. Bespoke
        per-event Begin/End annotations (e.g. ``"to 23:00:59"``,
        ``"10-min begins"``, ``"(DST)"``) trigger the lenient path; see
        ``docs/phase1_diagnostics.md`` for the enumerated set.

    Raises
    ------
    ValueError
        If the HTML does not contain the expected ``<table id="registry">``
        and ``<tbody>``, or — only in ``strict=True`` — if any single row
        cannot be parsed.
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", id="registry")
    if not isinstance(table, Tag):
        raise ValueError("HTML does not contain <table id='registry'>")
    body = table.find("tbody")
    if not isinstance(body, Tag):
        raise ValueError("registry <table> has no <tbody>")

    events: list[EventRecord] = []
    errors: list[ParseError] = []
    for row_idx, tr in enumerate(body.find_all("tr"), start=1):
        cells: list[Tag] = list(tr.find_all("td"))
        raw_num = _flatten_cell_text(cells[0]) if cells else ""
        if len(cells) != 8:
            err = ParseError(
                row_index=row_idx,
                raw_num=raw_num,
                message=f"expected 8 <td> cells, got {len(cells)}",
            )
            if strict:
                raise ValueError(f"row {row_idx}: {err.message}")
            errors.append(err)
            continue
        try:
            event = _parse_event_from_parts(
                num_text=_flatten_cell_text(cells[0]),
                description_text=_flatten_cell_text(cells[1]),
                begin_tokens=_cell_subtokens(cells[2]),
                end_tokens=_cell_subtokens(cells[3]),
                resolution_text=_flatten_cell_text(cells[4]),
                recipe_text=_flatten_cell_text(cells[5]),
                statistic_text=_flatten_cell_text(cells[6]),
                include_text=_flatten_cell_text(cells[7]),
                line_no=row_idx,
            )
        except ValueError as exc:
            if strict:
                raise
            errors.append(ParseError(row_index=row_idx, raw_num=raw_num, message=str(exc)))
            continue
        events.append(event)
    return EventRegistry(events=tuple(events), parse_errors=tuple(errors))


def parse_registry_text(
    text: str,
    *,
    within_cell_separator: str = DEFAULT_WITHIN_CELL_SEPARATOR,
    strict: bool = False,
) -> EventRegistry:
    """Parse the legacy pipe-delimited CGI dump into an ``EventRegistry``.

    This path is **secondary** — the canonical source is HTML, parsed via
    :func:`parse_registry_html`. The pipe-delimited fallback exists in case
    the GCP CGI endpoint at ``cgi-bin/pred_HTML_to_text-CGI.pl`` (HTTP 404
    as of 2026-05-05) is restored. Both parsers produce the identical
    in-memory schema.

    Parameters
    ----------
    text
        Full file contents. Comment lines (starting with ``#``) and blank
        lines are ignored; every other line must contain exactly eight
        pipe-separated cells.
    within_cell_separator
        Sub-token separator for multi-window cells. Defaults to ``";"``.
    strict
        If ``True``, the first line that fails to parse raises ``ValueError``.
        If ``False`` (default), failed lines are skipped and surfaced via
        ``EventRegistry.parse_errors``, exactly as in
        :func:`parse_registry_html`. ``ParseError.row_index`` is the physical
        line number here, against the ``<tbody>`` row ordinal there.

        *Added 2026-09-09 (review finding C7).* This parser used to abort on the
        first bad line, justified as "no lenient mode — pipe-delimited input is
        synthetic-fixture territory". It is not: this module documents the
        pipe-delimited path as the restore route for the same ~512 real rows if
        the CGI endpoint returns, and :func:`load_event_registry` dispatches any
        ``.txt`` to it. Five of those rows carry bespoke Begin/End annotations
        (``docs/phase1_diagnostics.md``, rows 19/20/25/72/351), so on the real
        registry the two parsers did not "produce the identical in-memory schema"
        as this module claims — the HTML path yielded 507 events and one line of
        the same input aborted this one at 0.

    Raises
    ------
    ValueError
        If a line has the wrong field count, if a Num cell cannot be parsed, if
        Begin/End sub-tokens cannot be resolved, or if Begin/End yield different
        window counts — only when ``strict=True``.
    """
    events: list[EventRecord] = []
    errors: list[ParseError] = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip("\r")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cells = [cell.strip() for cell in line.split(FIELD_SEPARATOR)]
        if len(cells) != 8:
            message = f"expected 8 pipe-separated fields, got {len(cells)}"
            if strict:
                raise ValueError(f"line {line_no}: {message}")
            errors.append(ParseError(row_index=line_no, raw_num=cells[0], message=message))
            continue
        try:
            event = _parse_event_from_parts(
                num_text=cells[0],
                description_text=cells[1],
                begin_tokens=_split_cell_tokens(cells[2], within_cell_separator),
                end_tokens=_split_cell_tokens(cells[3], within_cell_separator),
                resolution_text=cells[4],
                recipe_text=cells[5],
                statistic_text=cells[6],
                include_text=cells[7],
                line_no=line_no,
            )
        except ValueError as exc:
            if strict:
                raise
            errors.append(ParseError(row_index=line_no, raw_num=cells[0], message=str(exc)))
            continue
        events.append(event)
    return EventRegistry(events=tuple(events), parse_errors=tuple(errors))


#: Default location of the manual per-event window-override file.
#: Repo-anchored, NOT relative to the process working directory (review finding K5,
#: 2026-09-09). This was `Path("configs/event_window_overrides.json")`, and
#: `load_window_overrides` returns `{}` for a missing file while `load_event_registry`
#: treats that as "no overrides — not an error". So the §5.2 repair simply did not happen
#: outside the repo root: measured on identical input, `cwd=<repo>` gave 2 events and 0
#: parse errors, `cwd=/` gave 0 events and 1 parse error, with no warning. Event 25 is a
#: 31-day window and 351 carries eleven; an event set that changes with the launch
#: directory is an input to the §11 gate, which reads a fixed 7.31 target.
#:
#: The tests already resolved it this way (`Path(__file__).resolve().parents[2] / ...`), so
#: they were cwd-independent while production was not — which is why they could not see it.
DEFAULT_WINDOW_OVERRIDES_PATH: Final[Path] = (
    Path(__file__).resolve().parents[3] / "configs" / "event_window_overrides.json"
)


def load_event_registry(
    path: Path | str = Path("data/raw/registry.json"),
    *,
    overrides_path: Path | str | None = DEFAULT_WINDOW_OVERRIDES_PATH,
) -> EventRegistry:
    """Load a parsed ``EventRegistry`` from JSON, HTML, or pipe-delimited text.

    Dispatch is by file extension:

    - ``.json`` reads the structured sidecar written by
      :func:`download_event_registry`.
    - ``.html`` / ``.htm`` reads the live HTML page and parses on the fly
      via :func:`parse_registry_html` (lenient mode).
    - ``.txt`` reads the legacy pipe-delimited dump via
      :func:`parse_registry_text`.

    Parameters
    ----------
    path
        Source file. Extension-dispatched as described above.
    overrides_path
        Path to a manual window-override JSON file. The file lists per-event
        replacements for events whose Begin/End cells use bespoke
        annotations the parser cannot resolve from the registry alone (see
        ``configs/event_window_overrides.json`` and Phase 1 diagnostics).
        Defaults to :data:`DEFAULT_WINDOW_OVERRIDES_PATH`. A missing file is
        treated as "no overrides" — *not* an error. Pass ``None`` to opt
        out of overrides entirely.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".json":
        registry = _registry_from_json(json.loads(p.read_text()))
    elif suffix in {".html", ".htm"}:
        registry = parse_registry_html(p.read_text())
    elif suffix == ".txt":
        registry = parse_registry_text(p.read_text())
    else:
        raise ValueError(f"{p}: unsupported registry file extension {suffix!r}")
    registry = EventRegistry(
        events=registry.events,
        source=p,
        parse_errors=registry.parse_errors,
    )
    if overrides_path is not None:
        overrides = load_window_overrides(overrides_path)
        if overrides:
            registry = apply_window_overrides(registry, overrides)
    return registry


def registry_to_json(registry: EventRegistry) -> dict[str, object]:
    """Render an ``EventRegistry`` as the dict written to the JSON sidecar."""
    return {
        "schema_version": REGISTRY_SCHEMA_VERSION,
        "events": [_event_to_json(e) for e in registry.events],
        "parse_errors": [
            {"row_index": e.row_index, "raw_num": e.raw_num, "message": e.message}
            for e in registry.parse_errors
        ],
    }


# ---------------------------------------------------------------------------
# Manual per-event window overrides
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WindowOverride:
    """A manually-resolved window list for an event the parser could not handle.

    An override always supplies the windows. Every applied override **injects** a record,
    so ``asterisk``, ``description``, ``resolution``, ``recipe``, ``statistic`` and
    ``include_status`` are all required, and ``include_note`` is required when
    ``include_status`` is ``"accepted_with_note"`` and permitted otherwise.

    The fields are typed ``| None`` because :func:`load_window_overrides` accepts a
    partial entry — the file is validated for shape at load time and for completeness at
    apply time, which is why a windows-only entry parses and then fails.

    *Corrected 2026-09-10 (review finding L4).* This said the fields "default to keep the
    parsed value when overriding an event the HTML parser produced". No such state exists:
    that was ``_merge_override``, deleted in round 3 when the last quadrant that reached it
    became a refusal. It also claimed ``include_note`` is required **iff** the status is
    ``accepted_with_note``; only one direction is enforced, and
    ``EventRecord.include_note``'s own docstring states the other explicitly — a note on an
    ``"accepted"`` record is accepted as-is.

    *Corrected 2026-09-09 (review finding C4).* This read "every field must be
    present" while :func:`_event_from_override` checked five of the seven, and the
    two it skipped are the ones that carry the meaning. An injected #25 — the case
    this paragraph names — came back ``include_status="accepted_with_note"`` with
    ``include_note=None``, a record that contradicts itself, and ``asterisk``
    defaulted to ``False``: the direction that erases GCP's informally-specified /
    post-hoc marker, which round 1's K6 fix exists to protect one screen above.
    """

    id: int
    windows: tuple[tuple[datetime, datetime], ...]
    asterisk: bool | None = None
    description: str | None = None
    resolution: str | None = None
    recipe: str | None = None
    statistic: str | None = None
    include_status: IncludeStatus | None = None
    include_note: str | None = None
    include_hedged: bool | None = None
    rationale: str = ""
    #: The windows the row parsed to, for an entry that REWRITES a cleanly parsed row (see
    #: :func:`apply_window_overrides`, outcome 4). ``None`` for a repair of a parse failure.
    replaces_parsed_windows: tuple[tuple[datetime, datetime], ...] | None = None


def _check_schema_version(value: object, *, source: str, expected: int) -> None:
    """Refuse a document whose declared schema version this module does not read.

    §5.2 calls the override table "schema-versioned", and a version field nobody reads is
    not a version — it is a comment that looks like a guarantee (review finding K4,
    2026-09-09).

    **Absence is refused too — corrected 2026-09-09, review finding C2.** The K4 fix
    exempted a missing field, arguing "the field post-dates some documents, and rejecting
    them would break reading artefacts this code itself wrote before the field existed".
    That set is empty. This module has two commits and the earlier one (``47116c4``,
    2026-05-06) already emitted ``"schema_version": 2``; ``configs/event_window_overrides``
    ``.json`` has one commit and carried ``schema_version: 1`` from it. No document this
    module reads has ever lacked the field, so the exemption bought compatibility with
    nothing while diverging from the sibling precedent it cites
    (``study2/gdelt/projection/gcam.py:361`` refuses ``None``) on a stated ground that was
    not a fact about this repository.

    ``bool`` is rejected explicitly: ``True`` is an ``int`` in Python and ``True == 1``, so a
    JSON ``"schema_version": true`` would otherwise be read as version 1 by the override
    table's reader. (This cited ``True in frozenset({1, 2})`` until 2026-09-10; finding R3
    replaced that frozenset with an equality check, leaving the justification an orphan of
    deleted machinery while its conclusion still held.)
    """
    if value is None:
        raise ValueError(
            f"{source}: no schema_version field; this module reads version {expected} "
            f"and every document it writes carries one"
        )
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{source}: schema_version {value!r} must be an integer")
    if value != expected:
        raise ValueError(f"{source}: schema_version {value!r} is not the expected {expected}")


def load_window_overrides(path: Path | str) -> dict[int, WindowOverride]:
    """Read manual window overrides from a JSON file.

    The JSON document must be an object with an ``overrides`` array of
    per-event dicts; ``"id"`` and ``"windows"`` are required, every other
    ``EventRecord`` field is optional. A missing file returns an empty
    dict — callers (notably :func:`load_event_registry`) treat that as
    "no overrides", not an error.
    """
    p = Path(path)
    if not p.exists():
        return {}
    raw = json.loads(p.read_text())
    if not isinstance(raw, dict):
        raise ValueError(f"{p}: window-override file must be a JSON object")
    _check_schema_version(
        raw.get("schema_version"), source=str(p), expected=OVERRIDES_SCHEMA_VERSION
    )
    # I7, 2026-09-09: this was `raw.get("overrides", [])`, so a mistyped or absent key
    # returned {} — indistinguishable from "this file correctly says no repairs are needed",
    # which `load_event_registry` then treats as "no overrides, not an error". The override
    # table is the SOLE resolution route for events 25 and 351, both accepted, so a typo
    # silently returned the registry to 507 parsed accepted events with no warning. The
    # sibling `_registry_from_json` already requires its own `"events"` key, and this
    # function's docstring already says the document "must be an object with an `overrides`
    # array" — the rule was stated and not enforced.
    if "overrides" not in raw:
        raise ValueError(f"{p}: window-override file has no 'overrides' key")
    entries = raw["overrides"]
    if not isinstance(entries, list):
        raise ValueError(f"{p}: 'overrides' must be a list of per-event objects")
    overrides: dict[int, WindowOverride] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"{p}: overrides[{index}] is not an object")
        override = _window_override_from_json(entry, source=p, index=index)
        if override.id in overrides:
            raise ValueError(f"{p}: duplicate override entry for event id {override.id}")
        overrides[override.id] = override
    return overrides


def apply_window_overrides(
    registry: EventRegistry, overrides: dict[int, WindowOverride]
) -> EventRegistry:
    """Return a copy of ``registry`` with ``overrides`` applied.

    Behavioural rules:

    A **repair** override is admissible for an id **iff** that id left a ``ParseError`` and
    no parsed row carries it. A **rewrite** override (one carrying ``replaces_parsed_windows``)
    is admissible only for an id exactly one row parsed cleanly. Every id lands in exactly one
    of four outcomes:

    1. **The id failed to parse, and exactly one row carries it** — the override must
       supply every required ``EventRecord`` field (there is no parsed row to fall back
       on) and a new record is injected. The matching ``ParseError`` is then removed.
    2. **The id parsed cleanly, or is absent from the document entirely** — the override
       is skipped and the skip is logged. §5.2 permits the table to repair parse failures
       only, and an id that is not in the document did not fail to parse.
    3. **Two rows carry the id** — whether both parsed, both failed, or one of each — the
       override names an id rather than a row, so it cannot say which it repairs, and this
       raises rather than guessing.
    4. **A rewrite override, and exactly one row parsed cleanly with that id** — the row's
       windows are replaced, and nothing else may change. It raises unless the row parsed to
       exactly the declared ``replaces_parsed_windows``, the entry gives a rationale, and every
       other field equals the parsed record's. A rewrite whose row is present but failed to
       parse raises; one whose id is absent from the document is skipped, as a repair's is. §5.2 (amendment 2026-10-08, sixth entry) licenses this only where the row's own
       text registers different windows than its Begin/End cells give: #223 and #274 state
       their schedules in the Recipe cell and parse as one 42-day and one 6-day window. The
       guard is the K1 lesson below: the declared parsed windows tie the entry to the row it
       transcribed, so a registry that changes refuses the rewrite instead of rewriting a
       different window.

    *Rewritten 2026-09-10 (review finding L2).* The three rules this replaces were last
    edited in round 1 and survived four subsequent rewrites of this function. Rule 1's
    stated precondition — id in ``events`` **and** a matching ``ParseError`` — is exactly
    the case round 3 made raise, and the merge it promised was deleted in the same commit.
    Rule 2's "if no such event exists … a new record is injected" is verbatim the round-3
    defect that made an empty ``<tbody>`` load as two scored events. The config file's own
    ``_comment`` had been more accurate than this docstring since that commit.

    The returned ``EventRegistry`` keeps the original ``source`` reference.
    """
    if not overrides:
        return registry

    # §5.2 constrains WHICH events an override may touch, and nothing enforced it until
    # 2026-09-09 (review finding K1). The clause reads: the table "repairs parse failures
    # only and makes NO ANALYTIC CHANGE to a cleanly-parsed window, so 'no modification' is
    # preserved". Measured against the COMMITTED override file: an event 25 that parsed
    # cleanly, in a registry with `parse_errors=()`, came back spanning 2,588,519 s instead
    # of 3,600 — a 719x change of the analysed window, with its description and its RECIPE
    # (the §11 dispatch key) replaced too, and no diagnostic anywhere.
    #
    # An override is admissible for an id only when a `ParseError` names it. *Corrected
    # 2026-09-09 (review finding I1).* The K1 fix wrote the rule as "it left a `ParseError`,
    # OR no record with that id is present at all" — but ABSENT IS NOT FAILED. An id in
    # neither `events` nor `parse_errors` did not fail to parse; it is not in the document.
    # Measured on a registry page whose `<tbody>` was empty: `load_event_registry` returned
    # TWO accepted events, ids 25 and 351, spanning 30 days and carrying 11 windows, with
    # `parse_errors=()` — and `reproduce_stouffer_z` scored them. A total parse outage was
    # indistinguishable from a healthy small registry, in the direction that fabricates
    # events. §5.2 licenses repair "where the registry HTML for an event is unparseable",
    # which is a fact produced at the parse_errors stage, so that is the stage to read.
    failed_ids = {
        event_id
        for event_id in overrides
        if any(_maybe_int(err.raw_num) == event_id for err in registry.parse_errors)
    }

    # K6: an id shared by more than one row is ambiguous, and `_parse_num_cell` maps both
    # `25` and `25*` to id 25 — the asterisk being GCP's "informally specified / post-hoc"
    # marker. Measured: both rows became the same event, same 31-day window, with `asterisk`
    # flipped True -> False, erasing exactly the distinction this project's threat model
    # exists to preserve. `load_window_overrides` already refuses duplicate ids WITHIN the
    # override file; this is the mirror it was missing on the registry side.
    counts: dict[int, int] = {}
    for event in registry.events:
        counts[event.id] = counts.get(event.id, 0) + 1
    ambiguous = {event_id for event_id, n in counts.items() if n > 1 and event_id in overrides}

    # I3, 2026-09-09: K6 counts PARSED rows only, so it cannot see an id carried by one row
    # that parsed and another that failed. The K1 rule then read "some row with this id
    # failed" and applied the repair to the record it found — the cleanly-parsed one.
    # Measured: id 25 parsed to a 3,600 s window, a different row left a `ParseError` with
    # `raw_num='25*'`, and the override rewrote the clean row to 2,588,519 s (719x) while
    # `filtered_errors` deleted the genuine failure, so the record showed a repaired
    # registry with nothing outstanding. An override cannot say WHICH row it repairs, so
    # neither answer is safe and this is refused rather than guessed.
    parsed_ids = {event.id for event in registry.events}
    ambiguous |= failed_ids & parsed_ids

    # L1, 2026-09-10: K6 counts collisions among PARSED rows and I3 added the cross-stage
    # case; neither counted collisions among the FAILED ones. `_maybe_int` deliberately maps
    # both `25` and `25*` to id 25 — the mapping I5 pinned, and the premise K6 argues from —
    # so when two rows fail, one override repaired one of them and `filtered_errors` then
    # struck BOTH failures from the record. Measured on the committed override for 25
    # against `raw_num` `"25"` and `"25*"`: one event out, `parse_errors=()`, one source row
    # never repaired and no outstanding failure reported. That is I3's own defect one stage
    # over, and both moved quantities are reported — `len(events)` feeds the §11 gate and
    # `parse_errors` is carried into `StoufferReport`.
    error_id_counts: dict[int, int] = {}
    for err in registry.parse_errors:
        failed_id = _maybe_int(err.raw_num)
        if failed_id is not None:
            error_id_counts[failed_id] = error_id_counts.get(failed_id, 0) + 1
    ambiguous |= {
        event_id for event_id, n in error_id_counts.items() if n > 1 and event_id in overrides
    }
    if ambiguous:
        raise ValueError(
            f"override id(s) {sorted(ambiguous)} match more than one registry row "
            f"(an asterisked 'N*' row shares its number with 'N' — two parsed, two failed, "
            f"or one of each); the override is ambiguous"
        )

    updated_events: list[EventRecord] = []
    seen_ids: set[int] = set()
    for event in registry.events:
        seen_ids.add(event.id)
        override = overrides.get(event.id)
        if override is not None and override.replaces_parsed_windows is not None:
            updated_events.append(_rewrite_parsed_windows(event, override))
            continue
        if override is not None:
            logger.warning(
                "Override for event %d skipped: the row parsed cleanly, and §5.2 "
                "permits repairs of parse failures only",
                event.id,
            )
        updated_events.append(event)

    for event_id, override in overrides.items():
        if event_id in seen_ids:
            continue
        if override.replaces_parsed_windows is not None:
            # A rewrite never injects, so an absent id is skipped as a repair's is (absent is
            # not failed; the committed table is applied to partial registries). A row that is
            # present but FAILED to parse is not the row the rewrite transcribed.
            if event_id in failed_ids:
                raise ValueError(
                    f"override for event id {event_id} rewrites a cleanly parsed row, but that "
                    f"row failed to parse, so it is not the row the rewrite transcribed"
                )
            logger.warning("Rewrite for event %d skipped: no row with that id is present", event_id)
            continue
        if event_id in failed_ids:
            # L3, 2026-09-10: the module already knows this row's asterisk — `_maybe_int`
            # STRIPPED it to match, and `_parse_num_cell` extracts it from the same cell —
            # and then took the marker from the override file instead, silently. K6 raises
            # to stop that flip on the parsed side ("erasing exactly the distinction this
            # project's threat model exists to preserve"); on the repair side it was
            # unchecked, and the committed table hardcodes `false` for both entries.
            for err in registry.parse_errors:
                match = _NUM_CELL_RE.match(err.raw_num.strip())
                if match is None or int(match.group("id")) != event_id:
                    continue
                row_asterisk = match.group("star") is not None
                if override.asterisk is not None and override.asterisk != row_asterisk:
                    raise ValueError(
                        f"override for event id {event_id} declares asterisk="
                        f"{override.asterisk} but the row it repairs carries "
                        f"{err.raw_num!r} (asterisk={row_asterisk})"
                    )
        if event_id not in failed_ids:
            logger.warning(
                "Override for event %d skipped: no row with that id failed to parse, and "
                "no row with that id is present — §5.2 repairs parse failures, and an id "
                "absent from the document did not fail to parse",
                event_id,
            )
            continue
        updated_events.append(_event_from_override(override))

    applied_ids = {e.id for e in updated_events if e.id in failed_ids}
    filtered_errors = tuple(
        err for err in registry.parse_errors if _maybe_int(err.raw_num) not in applied_ids
    )

    updated_events.sort(key=lambda e: e.id)
    return EventRegistry(
        events=tuple(updated_events),
        source=registry.source,
        parse_errors=filtered_errors,
    )


def _is_excluded(status: IncludeStatus) -> bool:
    """Derive the `is_excluded` convenience copy from the authoritative field.

    `EventRecord.is_excluded`'s docstring states the invariant once — "derived as
    ``include_status == 'rejected'`` by both constructors" — and it was implemented twice
    (review finding R1, 2026-09-09). Only one copy was pinned: flipping `==` to `!=` in
    `_parse_event_from_parts` failed 6 tests, and the same flip in `_event_from_override`
    left the whole acquisition suite green — while, applied to the committed override table,
    it made BOTH `reproduce_stouffer_z` and `enrichment.from_event_registry` raise on events
    25 and 351, the two rows that table exists for.
    """
    return status == "rejected"


def check_include_status_consistency(events: Sequence[EventRecord]) -> None:
    """Refuse a registry whose ``include_status`` and ``is_excluded`` disagree.

    Both consumers of an ``EventRegistry`` need this and both had their own copy: chunk 1's
    S4 added it to `validate.py`, round 4's S3 added it to `anomaly.enrichment`, and
    `enrichment`'s comment claimed the two "mirror" each other with nothing enforcing that
    (review finding R4, 2026-09-09). The predicates were byte-identical; only the prose
    differed. Measured: changing one copy to ``include_status.startswith("rejected")`` —
    equivalent under today's three-status vocabulary, divergent the moment a fourth exists —
    left `tests/acquisition`, `tests/anomaly` and `mypy` all green, because each copy has
    its own test and no test compared them.

    That vocabulary has a filed reason to move: `s1-hedged-include-verdict` asks whether a
    hedged ``Yes?`` should route to a status of its own. If it does, one consumer would raise
    and the other would not — `reproduce_stouffer_z` running clean while the sole unblinder
    dies, or the reverse, in which `from_event_registry` silently emits an event set
    `validate` refuses. That is round 4's own S3 defect class, one level down.

    It lives here because `registry.py` is the module that *documents* the invariant
    (`EventRecord.is_excluded`) and imports nothing from `gcpsig`, so it cannot close an
    import cycle. `enrichment.py` already imports `EventRegistry` from here, and the
    blinding boundary permits exactly that one edge.
    """
    disagreeing = [
        event.id for event in events if _is_excluded(event.include_status) != event.is_excluded
    ]
    if disagreeing:
        raise ValueError(
            f"registry rows {sorted(disagreeing)} have include_status disagreeing with "
            f"is_excluded; EventRecord documents them as derived, so the registry snapshot "
            f"is internally inconsistent and the event set is ambiguous"
        )


def _check_status_note_consistency(event_id: int, status: IncludeStatus, note: str | None) -> None:
    """Refuse a record that says "accepted with note" and carries no note.

    Round 2's C4 fix put this in `_event_from_override` only, so the two sibling
    constructors disagreed about a record `EventRecord.include_note`'s own docstring
    describes — and which of them ran was decided purely by whether the id had a parsed
    counterpart (review finding I4, 2026-09-09).
    """
    if status == "accepted_with_note" and note is None:
        raise ValueError(
            f"event {event_id}: include_status 'accepted_with_note' with no include_note"
        )


def _rewrite_parsed_windows(event: EventRecord, override: WindowOverride) -> EventRecord:
    """Replace a cleanly parsed row's windows with the ones its own text registers.

    Outcome 4 of :func:`apply_window_overrides`. The override must name the windows the row
    parsed to, give a rationale, and agree with the parsed record on every other field, so
    the only change it can make is to the windows.
    """
    where = f"override for event id {event.id}"
    assert override.replaces_parsed_windows is not None
    if not override.rationale.strip():
        raise ValueError(f"{where} rewrites a cleanly parsed row and gives no rationale")
    declared = tuple(
        (_as_utc(start, start, where), _as_utc(end, end, where))
        for start, end in override.replaces_parsed_windows
    )
    if event.windows != declared:
        raise ValueError(
            f"{where} declares that the row parsed to {declared}, but it parsed to "
            f"{event.windows}: the registry row has changed, so the transcription no longer "
            f"applies"
        )
    replacement = _event_from_override(override)
    changed = [
        name
        for name in (
            "asterisk",
            "description",
            "resolution",
            "recipe",
            "statistic",
            "include_status",
            "include_note",
            "include_hedged",
        )
        if getattr(replacement, name) != getattr(event, name)
    ]
    if changed:
        raise ValueError(
            f"{where} may change only the windows of the row it rewrites; it also changes "
            f"{', '.join(changed)}"
        )
    return replacement


def _event_from_override(override: WindowOverride) -> EventRecord:
    """Promote an override to a full ``EventRecord`` (used when no parsed event exists).

    Every field the record cannot default is required — there is no parsed row to
    fall back on. ``asterisk`` is in that set (review finding C4, 2026-09-09):
    ``bool(None)`` is ``False``, the value that reads as "not informally specified",
    so omitting it did not leave the marker unknown, it asserted the opposite.
    """
    missing = [
        name
        for name in (
            "asterisk",
            "include_hedged",
            "description",
            "resolution",
            "recipe",
            "statistic",
            "include_status",
        )
        if getattr(override, name) is None
    ]
    if missing:
        raise ValueError(
            f"override for event id {override.id} has no parsed counterpart and is "
            f"missing required field(s): {', '.join(missing)}"
        )
    assert override.asterisk is not None
    assert override.include_hedged is not None
    assert override.description is not None
    assert override.resolution is not None
    assert override.recipe is not None
    assert override.statistic is not None
    assert override.include_status is not None
    _check_status_note_consistency(override.id, override.include_status, override.include_note)
    # R2, 2026-09-09: this is the FOURTH window-carrying constructor, and it reached none of
    # the three checks the other paths gained today. Round 4's commit said the ordering guard
    # was "reached by all four constructors" — that count read the two text parsers as two
    # constructors (they share one helper) and missed this one. Measured through the public
    # `WindowOverride` + `apply_window_overrides` pair, it accepted an inverted window, a
    # naive datetime, an unconverted `+05:30` (reproducing S2's defect verbatim through the
    # constructor S2's fix did not reach) and an empty window list.
    where = f"override for event id {override.id}"
    windows = tuple(
        (_as_utc(start, start, where), _as_utc(end, end, where)) for start, end in override.windows
    )
    if not windows:
        raise ValueError(f"{where}: an override must supply at least one window")
    _check_window_order(list(windows), where)
    return EventRecord(
        id=override.id,
        asterisk=override.asterisk,
        description=override.description,
        windows=windows,
        resolution=override.resolution,
        recipe=override.recipe,
        statistic=override.statistic,
        include_status=override.include_status,
        include_note=override.include_note,
        include_hedged=override.include_hedged,
        is_excluded=_is_excluded(override.include_status),
    )


def _window_override_from_json(
    entry: dict[str, object], source: Path, index: int
) -> WindowOverride:
    if "id" not in entry or "windows" not in entry:
        raise ValueError(f"{source}: overrides[{index}] missing required 'id' or 'windows' field")
    windows_raw = entry["windows"]
    if not isinstance(windows_raw, list) or not windows_raw:
        raise ValueError(f"{source}: overrides[{index}] 'windows' must be a non-empty list")
    windows: list[tuple[datetime, datetime]] = []
    where = f"{source}: overrides[{index}]"
    for pair in windows_raw:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"{where} window entry {pair!r} must be [start, end]")
        # S4, 2026-09-09: this was a bare `datetime.fromisoformat`, so the ONE producer the
        # round-3 tz guard did not cover accepted naive timestamps — and `registry_to_json`
        # then wrote a sidecar `_registry_from_json` refuses, breaking the round trip whose
        # cost that guard's docstring called nothing. Its three consumers disagreed three
        # ways: `validate` silently localised, `enrichment.EventWindow` raised, the sidecar
        # reader raised. The override table is the sole resolution route for events 25/351.
        windows.append((_utc_datetime(pair[0], where), _utc_datetime(pair[1], where)))
    _check_window_order(windows, where)
    replaces: tuple[tuple[datetime, datetime], ...] | None = None
    replaces_raw = entry.get("replaces_parsed_windows")
    if replaces_raw is not None:
        if not isinstance(replaces_raw, list) or not replaces_raw:
            raise ValueError(f"{where} 'replaces_parsed_windows' must be a non-empty list")
        replaced: list[tuple[datetime, datetime]] = []
        for pair in replaces_raw:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError(f"{where} replaced window {pair!r} must be [start, end]")
            replaced.append((_utc_datetime(pair[0], where), _utc_datetime(pair[1], where)))
        replaces = tuple(replaced)
    status_raw = entry.get("include_status")
    if status_raw is not None and (
        not isinstance(status_raw, str) or status_raw not in _INCLUDE_VALUES
    ):
        raise ValueError(f"{source}: overrides[{index}] has invalid include_status {status_raw!r}")
    include_status = cast(IncludeStatus, status_raw) if status_raw is not None else None
    note_raw = entry.get("include_note")
    note = None if note_raw is None else str(note_raw)
    asterisk_raw = entry.get("asterisk")
    hedged_raw = entry.get("include_hedged")
    if hedged_raw is not None and not isinstance(hedged_raw, bool):
        raise ValueError(f"{where} include_hedged {hedged_raw!r} must be a JSON boolean")
    if asterisk_raw is not None and not isinstance(asterisk_raw, bool):
        # L3, 2026-09-10: this was `bool(asterisk_raw)`, so `"false"` and `"no"` both became
        # True while `id` and `include_status` — two sibling fields of the same entry — are
        # strictly validated (findings R7 and R5).
        raise ValueError(f"{where} asterisk {asterisk_raw!r} must be a JSON boolean")
    # R7, 2026-09-09: this was a bare `int()`, which accepts `+25`, `-25`, `2_5`, `25.9`
    # (truncating) and `True` — while `_maybe_int`, the reader whose answer this id is
    # COMPARED against, was aligned to `_NUM_CELL_RE` the same day. A negative id is the
    # sharp case: no `EventRecord` can hold one, so the repair silently never happens.
    raw_id = entry["id"]
    if isinstance(raw_id, bool) or not isinstance(raw_id, int):
        parsed_id = _maybe_int(str(raw_id))
        if parsed_id is None:
            raise ValueError(f"{where} id {raw_id!r} is not a registry Num")
    else:
        parsed_id = raw_id
    if parsed_id < 0:
        raise ValueError(f"{where} id {raw_id!r} is negative; registry Nums are non-negative")
    return WindowOverride(
        id=parsed_id,
        windows=tuple(windows),
        asterisk=None if asterisk_raw is None else bool(asterisk_raw),
        description=_optional_str(entry, "description"),
        resolution=_optional_str(entry, "resolution"),
        recipe=_optional_str(entry, "recipe"),
        statistic=_optional_str(entry, "statistic"),
        include_status=include_status,
        include_note=note,
        include_hedged=hedged_raw,
        rationale=str(entry.get("rationale", "")),
        replaces_parsed_windows=replaces,
    )


def _optional_str(entry: dict[str, object], key: str) -> str | None:
    value = entry.get(key)
    return None if value is None else str(value)


def _maybe_int(text: str) -> int | None:
    """Parse a Num cell text (e.g. ``'25'``, ``'25*'``) as an int, or ``None``.

    Reads the cell with ``_NUM_CELL_RE`` — the SAME grammar ``_parse_num_cell`` used to
    produce the ids this is compared against (review finding I5, 2026-09-09). It used to
    call ``int()`` on ``text.strip().rstrip("*")``, which additionally accepts a sign,
    PEP-515 underscores and internal whitespace: ``'+25'``, ``'2_5'`` and ``'25 *'`` all
    returned 25 where the parser raises, and ``'-25'`` returned -25, an id no ``EventRecord``
    can hold. Those disagreements land exactly where they matter — this function reads
    ``ParseError.raw_num``, which by construction is a cell the strict parser REFUSED, and
    its answer decides both override admissibility and which errors are cleared.
    """
    match = _NUM_CELL_RE.match(text.strip())
    return int(match.group("id")) if match is not None else None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


_NUM_CELL_RE: Final[re.Pattern[str]] = re.compile(r"^(?P<id>\d+)(?P<star>\*+)?$")
_TRAILING_ASTERISK_RE: Final[re.Pattern[str]] = re.compile(r"\*+\s*$")
_DATETIME_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<year>\d{4})-(?P<mon>\d{2})-(?P<day>\d{2})\s+"
    r"(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})$"
)
_DATE_ONLY_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<year>\d{4})-(?P<mon>\d{2})-(?P<day>\d{2})$"
)
_TIME_OF_DAY_RE: Final[re.Pattern[str]] = re.compile(
    r"^\+?(?P<h>\d{1,2}):(?P<m>\d{2}):(?P<s>\d{2})$"
)
#: Include-cell grammar: a verdict, optionally followed by a delimiter and a free-text note.
#:
#: The note branch requires at least one delimiter character (review finding I8,
#: 2026-09-09). It was ``[\s,;:.]*``, matching zero, so nothing separated verdict from note
#: and any cell merely BEGINNING "Yes"/"No" was classified rather than refused: ``'Nope'``
#: became ``rejected`` with note ``'pe'`` and ``'Yesterday'`` became ``accepted_with_note``
#: with note ``'terday'``. A strict-vocabulary field that cannot fail on an unrecognised
#: value is the opposite of the guard it looks like — one row down, ``'Maybe'`` is refused.
#: The no-note branch still absorbs trailing punctuation, so ``'Yes ,;:. '`` stays accepted.
#:
#: ``Yes?`` remains folded into ``accepted``, deliberately un-decided here — see
#: `s1-hedged-include-verdict` in the commitment registry.
_INCLUDE_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?P<verdict>Yes\??|No)(?:[\s,;:.]*$|[\s,;:.]+(?P<note>.+)$)"
)


def _parse_event_from_parts(
    *,
    num_text: str,
    description_text: str,
    begin_tokens: list[str],
    end_tokens: list[str],
    resolution_text: str,
    recipe_text: str,
    statistic_text: str,
    include_text: str,
    line_no: int,
) -> EventRecord:
    """Build an ``EventRecord`` from already-tokenised cell content.

    Both the HTML and the pipe-delimited parsers funnel through this
    helper, so the schema and error semantics stay identical between paths.
    """
    event_id, num_asterisk = _parse_num_cell(num_text, line_no)
    description, desc_asterisk = _strip_trailing_asterisk(description_text)
    asterisk = num_asterisk or desc_asterisk

    windows = tuple(_resolve_windows(begin_tokens, end_tokens, line_no))

    include_status, include_note, include_hedged = _parse_include(include_text, line_no)

    return EventRecord(
        id=event_id,
        asterisk=asterisk,
        description=description,
        windows=windows,
        resolution=resolution_text.strip(),
        recipe=recipe_text.strip(),
        statistic=statistic_text.strip(),
        include_status=include_status,
        include_note=include_note,
        include_hedged=include_hedged,
        is_excluded=_is_excluded(include_status),
    )


def _parse_num_cell(cell: str, line_no: int) -> tuple[int, bool]:
    match = _NUM_CELL_RE.match(cell.strip())
    if match is None:
        raise ValueError(f"line {line_no}: cannot parse Num cell {cell!r}")
    return int(match.group("id")), match.group("star") is not None


def _strip_trailing_asterisk(text: str) -> tuple[str, bool]:
    if _TRAILING_ASTERISK_RE.search(text):
        return _TRAILING_ASTERISK_RE.sub("", text).strip(), True
    return text.strip(), False


def _check_window_order(windows: list[tuple[datetime, datetime]], where: str) -> None:
    """Refuse a window that ends before it starts.

    *Hoisted 2026-09-09 (review finding S1).* The guard landed inside `_resolve_windows`,
    which only the two TEXT parsers call, so the two JSON constructors still accepted the
    inverted window — and `load_event_registry`'s default source is a `.json` sidecar, which
    `reproduce_stouffer_z`'s Notes call "the live path". Measured on the same content the text parser
    refuses: `_event_from_json` returned it, `evaluate_event` scored chi2_600 =
    603.4903087530961, BYTE-IDENTICAL to the same event with that epoch deleted, and
    `excluded_reason` was None while `len(windows)` read 2. Fixing one of four constructors
    left the defect reachable through the one the analysis actually reads.

    The comparison is ``end < start``. Which operator is right follows from the endpoint
    convention, and the three sites in this package differ because their conventions do:

    - here and at `download.py:422` (``end_date < start_date``) the end is **inclusive**, so
      ``start == end`` is a legitimate one-second window / one-day fetch. #48's 20-minute
      epochs run 04:00:00 -> 04:19:59: 1,200 one-second rows, an ``end - start`` of 1,199 s.
    - at `clean.py:316` (``end_utc <= start_utc``) the end is **exclusive** —
      ``RottenEggPeriod`` documents ``[start_utc, end_utc)`` — so a zero-length period is
      empty and correctly refused.

    *Corrected 2026-09-09 (review finding R6).* This said `download.py:422` used ``<=``. It
    uses ``<``, for the reason above, so this comparison follows a precedent one module over
    rather than dissenting from two — and `clean.py` is the lone outlier, with its own
    justification in place. The earlier "i.e. 1,199 s" conflated the difference with the
    count and was corrected in round 4.
    """
    for index, (start, end) in enumerate(windows, start=1):
        if end < start:
            raise ValueError(
                f"{where}: window {index} ends before it starts "
                f"({start.isoformat()} -> {end.isoformat()})"
            )


def _resolve_windows(
    begin_tokens: list[str], end_tokens: list[str], line_no: int
) -> list[tuple[datetime, datetime]]:
    if not begin_tokens or not end_tokens:
        raise ValueError(f"line {line_no}: Begin/End cells must be non-empty")
    if len(begin_tokens) != len(end_tokens):
        raise ValueError(
            f"line {line_no}: Begin/End sub-token count mismatch "
            f"(begin={len(begin_tokens)}, end={len(end_tokens)})"
        )
    begin_resolved = _resolve_token_chain(begin_tokens, line_no, "Begin")
    end_resolved = _resolve_token_chain(end_tokens, line_no, "End")
    windows = list(zip(begin_resolved, end_resolved, strict=True))

    # The registry's own multi-window syntax reaches an inverted window without a malformed
    # cell: `_resolve_token` places a `[+]HH:MM:SS` continuation on the ANCHOR's date, so an
    # epoch straddling midnight lands the day before its start. Whether the `+` form SHOULD
    # advance the date is open (`s1-continuation-token-midnight-wrap`); the guard below does
    # not decide it, it turns a silent wrong number into a parse error. See
    # `_check_window_order` for the measurement and for why the comparison is strict.
    _check_window_order(windows, f"line {line_no}")
    return windows


def _split_cell_tokens(cell: str, sep: str) -> list[str]:
    return [tok.strip() for tok in cell.split(sep) if tok.strip()]


def _resolve_token_chain(tokens: list[str], line_no: int, label: str) -> list[datetime]:
    anchor_match = _DATETIME_RE.match(tokens[0])
    if anchor_match is None:
        raise ValueError(
            f"line {line_no}: {label} sub-token 1 must be 'YYYY-MM-DD HH:MM:SS', got {tokens[0]!r}"
        )
    anchor = _datetime_from_match(anchor_match)
    resolved: list[datetime] = [anchor]
    for tok in tokens[1:]:
        value = _resolve_token(tok, anchor, line_no, label)
        if _TIME_OF_DAY_RE.match(tok) is None:
            # A token carrying a date (a full datetime, or a date-only continuation) becomes
            # the anchor for the bare times after it. Until 2026-10-08 every bare time took
            # the cell's FIRST date, so #96 ("2001-12-09 18:15:00 | 2001-12-14 00:06:00 |
            # 04:35:00 | 05:03:00 | 09:10:00") put its last three windows on 9 December,
            # before its first and five days early, with no error (§5.2 as amended
            # 2026-10-08, seventh entry).
            anchor = value
        else:
            # A bare time earlier than the token before it has crossed midnight: it rolls
            # forward to the first day on which it is not earlier. Measured on the
            # 2026-09-26 snapshot, no row needs it; it decides the case the I2 review
            # finding raised, where #48's shape with a "+23:50:00 / +00:09:59" epoch
            # produced a window running backwards.
            while value < resolved[-1]:
                value += timedelta(days=1)
        resolved.append(value)
    return resolved


def _resolve_token(tok: str, anchor: datetime, line_no: int, label: str) -> datetime:
    if (m := _DATETIME_RE.match(tok)) is not None:
        return _datetime_from_match(m)
    if (m := _DATE_ONLY_RE.match(tok)) is not None:
        return datetime(
            year=int(m.group("year")),
            month=int(m.group("mon")),
            day=int(m.group("day")),
            hour=anchor.hour,
            minute=anchor.minute,
            second=anchor.second,
            tzinfo=timezone.utc,
        )
    if (m := _TIME_OF_DAY_RE.match(tok)) is not None:
        # L7, 2026-09-10: only `hour` was range-checked, though `_TIME_OF_DAY_RE` admits
        # `\d{1,2}:\d{2}:\d{2}` and so lets minute and second reach 99. The hour test's own
        # docstring argues the point — loosening it "is replaced by `datetime.replace`'s own
        # 'hour must be in 0..23', losing the line number and the sub-token" — and that loss
        # was unmitigated for the two sibling fields. The resulting string is what
        # `ParseError.message` carries into `StoufferReport`, which is what an operator
        # reads to decide whether an override entry is owed.
        for name, group, ceiling in (("hour", "h", 23), ("minute", "m", 59), ("second", "s", 59)):
            if int(m.group(group)) > ceiling:
                raise ValueError(
                    f"line {line_no}: {label} sub-token {tok!r} has out-of-range {name}"
                )
        return anchor.replace(
            hour=int(m.group("h")), minute=int(m.group("m")), second=int(m.group("s"))
        )
    raise ValueError(
        f"line {line_no}: cannot resolve {label} sub-token {tok!r} "
        f"(expected absolute datetime, date-only, or '[+]HH:MM:SS' time-of-day)"
    )


def _flatten_cell_text(cell: Tag) -> str:
    """Render a cell's text with ``<br>`` collapsed to a single space.

    Used for single-value cells (Num, Description, Resolution, Recipe,
    Statistic, Include). Whitespace runs are normalised so that
    indentation inside the source HTML does not leak into the data.
    """
    for br in cell.find_all("br"):
        br.replace_with(" ")
    return " ".join(cell.get_text().split())


def _cell_subtokens(cell: Tag) -> list[str]:
    """Render a Begin/End cell as the list of its non-empty ``<br>``-delimited sub-tokens.

    ``<br>`` is the structural separator between sub-tokens; everything
    else is whitespace. Empty / whitespace-only sub-tokens (introduced by
    the HTML's source indentation) are dropped.
    """
    for br in cell.find_all("br"):
        br.replace_with("\n")
    raw = cell.get_text()
    return [tok.strip() for tok in raw.split("\n") if tok.strip()]


def _datetime_from_match(match: re.Match[str]) -> datetime:
    return datetime(
        year=int(match.group("year")),
        month=int(match.group("mon")),
        day=int(match.group("day")),
        hour=int(match.group("h")),
        minute=int(match.group("m")),
        second=int(match.group("s")),
        tzinfo=timezone.utc,
    )


def _parse_include(cell: str, line_no: int) -> tuple[IncludeStatus, str | None, bool]:
    s = cell.strip()
    match = _INCLUDE_RE.match(s)
    if match is None:
        raise ValueError(f"line {line_no}: cannot parse Include cell {cell!r}")
    verdict = match.group("verdict")
    note_raw = match.group("note")
    note = note_raw.strip() if note_raw is not None else None
    if note == "":
        note = None
    # A hedged `Yes?` is an acceptance with a note (§4.2, amendment 2026-12-05): its comment
    # is the note, or, where it has none, the source's own token `Yes?`, so the note holds only
    # what the registry says. The hedge itself stays on the record as `include_hedged`.
    hedged = verdict == "Yes?"
    if verdict.startswith("No"):
        return ("rejected", note, hedged)
    if hedged:
        return ("accepted_with_note", verdict if note is None else note, hedged)
    if note is None:
        return ("accepted", None, hedged)
    return ("accepted_with_note", note, hedged)


# ---------------------------------------------------------------------------
# JSON round-trip
# ---------------------------------------------------------------------------


def _event_to_json(event: EventRecord) -> dict[str, object]:
    return {
        "id": event.id,
        "asterisk": event.asterisk,
        "description": event.description,
        "windows": [[start.isoformat(), end.isoformat()] for start, end in event.windows],
        "resolution": event.resolution,
        "recipe": event.recipe,
        "statistic": event.statistic,
        "include_status": event.include_status,
        "include_note": event.include_note,
        "include_hedged": event.include_hedged,
        "is_excluded": event.is_excluded,
    }


def _registry_from_json(data: object) -> EventRegistry:
    if not isinstance(data, dict) or "events" not in data:
        raise ValueError("registry JSON must be an object with an 'events' array")
    _check_schema_version(
        data.get("schema_version"), source="registry JSON", expected=REGISTRY_SCHEMA_VERSION
    )
    events_raw = data["events"]
    if not isinstance(events_raw, list):
        raise ValueError("registry 'events' must be a list")
    events = tuple(_event_from_json(item) for item in events_raw)
    errors_raw = data.get("parse_errors", [])
    if not isinstance(errors_raw, list):
        raise ValueError("registry 'parse_errors' must be a list")
    parse_errors = tuple(_parse_error_from_json(item) for item in errors_raw)
    return EventRegistry(events=events, parse_errors=parse_errors)


def _required(entry: dict[str, object], key: str, where: str) -> object:
    """Fetch a required JSON key as a located ``ValueError`` rather than a bare ``KeyError``.

    The sidecar constructors raised `KeyError: 'include_status'` — no file, no index, no
    event id — where their override-side siblings raise a fully located `ValueError`
    (review finding I6, 2026-09-09). `load_event_registry` documents `ValueError` as its
    failure mode, and this project treats an exception's TYPE as behaviour a caller can
    branch on, so the class is the defect, not the wording.
    """
    if key not in entry:
        raise ValueError(f"{where}: missing required key {key!r}")
    return entry[key]


def _utc_datetime(raw: object, where: str) -> datetime:
    """Read an ISO timestamp, refusing a naive one.

    `EventRecord.windows` documents "both timezone-aware UTC", and both text parsers
    guarantee it — `_datetime_from_match` always sets `tzinfo`. The two JSON constructors
    were the only producers that could violate it (review finding I6, 2026-09-09), and the
    consumers disagree about whose job the zone is: `validate.py` silently localises to UTC
    while `anomaly/enrichment.py` builds a bare `pd.Timestamp` that will compare-error
    against tz-aware bin stamps. `registry_to_json` always writes an offset, so requiring
    one costs the round trip nothing.
    """
    return _as_utc(datetime.fromisoformat(str(raw)), raw, where)


def _as_utc(value: datetime, raw: object, where: str) -> datetime:
    """Refuse a naive datetime and normalise an aware one to UTC.

    Split out of :func:`_utc_datetime` 2026-09-09 (review finding R2) so the constructor
    that receives ``datetime`` objects rather than ISO strings — `_event_from_override`,
    reached from the public `WindowOverride` + `apply_window_overrides` pair — gets the same
    treatment as the two that parse text.

    The conversion, not just the check, is the point (review finding S2). `EventRecord`
    ``.windows`` promises "timezone-aware UTC" and consumers read the date straight off it:
    `validate.py` calls ``end.date()``, which is the UTC date only if ``tzinfo`` IS UTC.
    Measured, ``2004-09-09T02:00:00+05:30`` has ``.date()`` 2004-09-09 against a UTC date of
    2004-09-08, and at the §2.1 ``through_date`` waypoint that dropped the event from every
    field of ``StoufferReport`` — including ``excluded_events``, the list that exists to make
    dropping visible.
    """
    if value.tzinfo is None:
        raise ValueError(f"{where}: timestamp {raw!r} is naive; an explicit UTC offset is required")
    return value.astimezone(timezone.utc)


def _parse_error_from_json(data: object) -> ParseError:
    if not isinstance(data, dict):
        raise ValueError("parse_errors entry must be a JSON object")
    where = "registry JSON parse_errors entry"
    return ParseError(
        row_index=int(cast(int, _required(data, "row_index", where))),
        raw_num=str(_required(data, "raw_num", where)),
        message=str(_required(data, "message", where)),
    )


def _event_from_json(data: object) -> EventRecord:
    if not isinstance(data, dict):
        raise ValueError("registry event entry must be a JSON object")
    where = f"registry JSON event {data.get('id', '<no id>')!r}"
    status_raw = _required(data, "include_status", where)
    if not isinstance(status_raw, str) or status_raw not in _INCLUDE_VALUES:
        raise ValueError(f"invalid include_status value: {status_raw!r}")
    include_status = cast(IncludeStatus, status_raw)
    windows_raw = _required(data, "windows", where)
    if not isinstance(windows_raw, list):
        raise ValueError("event 'windows' must be a list of [start, end] pairs")
    windows: list[tuple[datetime, datetime]] = []
    for pair in windows_raw:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"event 'windows' entries must be 2-element lists, got {pair!r}")
        windows.append((_utc_datetime(pair[0], where), _utc_datetime(pair[1], where)))
    _check_window_order(windows, where)
    note_raw = data.get("include_note")
    note: str | None = None if note_raw is None else str(note_raw)
    _check_status_note_consistency(
        int(cast(int, _required(data, "id", where))), include_status, note
    )
    return EventRecord(
        id=int(cast(int, _required(data, "id", where))),
        asterisk=bool(_required(data, "asterisk", where)),
        description=str(_required(data, "description", where)),
        windows=tuple(windows),
        resolution=str(_required(data, "resolution", where)),
        recipe=str(_required(data, "recipe", where)),
        statistic=str(_required(data, "statistic", where)),
        include_status=include_status,
        include_note=note,
        include_hedged=bool(_required(data, "include_hedged", where)),
        is_excluded=bool(_required(data, "is_excluded", where)),
    )
