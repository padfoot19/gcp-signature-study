"""Tests for ``gcpsig.acquisition.registry``.

The fixture pair ``tests/fixtures/registry_sample.html`` (the input — a
hand-picked subset of real rows scraped from the live GCP page on 2026-05-05)
and ``tests/fixtures/registry_sample.json`` (the canonical expected parser
output) is the heart of this suite. Every test against real data either
loads the HTML and asserts against parsed values, or compares the parser's
``registry_to_json`` output to the JSON fixture exactly.
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import cast, get_args

import pytest

import gcpsig.acquisition.registry as registry_module
from gcpsig.acquisition import (
    EventRecord,
    EventRegistry,
    ParseError,
    WindowOverride,
    apply_window_overrides,
    load_event_registry,
    load_window_overrides,
    parse_registry_html,
    parse_registry_text,
    registry_to_json,
)
from gcpsig.acquisition.registry import (
    _INCLUDE_VALUES,
    DEFAULT_WINDOW_OVERRIDES_PATH,
    OVERRIDES_SCHEMA_VERSION,
    REGISTRY_SCHEMA_VERSION,
    IncludeStatus,
    _is_excluded,
    _maybe_int,
    _parse_error_from_json,
    _parse_num_cell,
    _registry_from_json,
    _window_override_from_json,
)

#: A minimal well-formed registry-JSON event, so a test can vary one field at a time.
_JSON_EVENT: dict[str, object] = {
    "id": 25,
    "asterisk": False,
    "description": "d",
    "windows": [["1999-04-03T20:00:00+00:00", "1999-05-03T19:01:59+00:00"]],
    "resolution": "1-sec",
    "recipe": "r",
    "statistic": "s",
    "include_status": "accepted",
    "include_note": None,
    "include_hedged": False,
    "is_excluded": False,
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def sample_html_path(fixtures_dir: Path) -> Path:
    return fixtures_dir / "registry_sample.html"


@pytest.fixture(scope="module")
def sample_json_path(fixtures_dir: Path) -> Path:
    return fixtures_dir / "registry_sample.json"


@pytest.fixture(scope="module")
def sample_registry(sample_html_path: Path) -> EventRegistry:
    return parse_registry_html(sample_html_path.read_text())


# ---------------------------------------------------------------------------
# Canonical fixture round-trip
# ---------------------------------------------------------------------------


def test_html_parser_output_matches_canonical_json_exactly(
    sample_registry: EventRegistry, sample_json_path: Path
) -> None:
    """``registry_sample.html`` parsed → ``registry_sample.json`` byte-for-byte."""
    expected = json.loads(sample_json_path.read_text())
    actual = registry_to_json(sample_registry)
    assert actual == expected


def test_fixture_loads_eleven_events_no_parse_errors(
    sample_registry: EventRegistry,
) -> None:
    assert len(sample_registry.events) == 11
    assert sample_registry.parse_errors == ()
    ids = sorted(e.id for e in sample_registry)
    assert ids == [1, 2, 10, 17, 18, 48, 51, 149, 210, 251, 340]


def test_event_record_field_types(sample_registry: EventRegistry) -> None:
    """Every record carries the locked schema with the documented types."""
    for event in sample_registry:
        assert isinstance(event, EventRecord)
        assert isinstance(event.id, int)
        assert isinstance(event.asterisk, bool)
        assert isinstance(event.description, str)
        assert isinstance(event.windows, tuple)
        assert len(event.windows) >= 1
        for start, end in event.windows:
            assert isinstance(start, datetime)
            assert isinstance(end, datetime)
            assert start.tzinfo is timezone.utc
            assert end.tzinfo is timezone.utc
            assert start <= end
        assert isinstance(event.recipe, str)
        assert isinstance(event.statistic, str)
        assert isinstance(event.resolution, str)
        assert event.include_status in {"accepted", "rejected", "accepted_with_note"}
        assert event.is_excluded is (event.include_status == "rejected")


# ---------------------------------------------------------------------------
# Asterisk handling — real HTML places the marker on Description
# ---------------------------------------------------------------------------


def test_asterisk_on_description_sets_flag_and_strips_text(
    sample_registry: EventRegistry,
) -> None:
    """In the live HTML the trailing ``*`` is on Description ('Omagh*'), not Num."""
    for eid, expected_desc in (
        (2, "Omagh"),
        (10, "11th Hour Iraq"),
        (18, "New Year 1999 Times Sq"),
    ):
        event = sample_registry.by_id(eid)
        assert event is not None
        assert event.asterisk is True
        assert event.description == expected_desc
        assert "*" not in event.description


def test_no_asterisk_for_plain_event(sample_registry: EventRegistry) -> None:
    embassy = sample_registry.by_id(1)
    assert embassy is not None
    assert embassy.asterisk is False
    assert embassy.description == "Embassy"


def test_asterisk_on_num_column_still_works_via_pipe_delimited_path() -> None:
    """The fallback parser must still strip ``2*`` from the Num cell."""
    line = "2*|Omagh|1998-08-15 14:30:00|1998-08-15 17:29:59|15-min|Sum Variance|Chi|Yes\n"
    registry = parse_registry_text(line)
    assert len(registry) == 1
    assert registry.events[0].id == 2
    assert registry.events[0].asterisk is True


# ---------------------------------------------------------------------------
# Multi-window events — explicit <br> handling
# ---------------------------------------------------------------------------


def test_multi_window_event_48_produces_three_windows(sample_registry: EventRegistry) -> None:
    """#48 World Earth Healing Day: <br>-separated +HH:MM:SS times-of-day."""
    event = sample_registry.by_id(48)
    assert event is not None
    assert event.description == "World Earth Healing Day"
    assert len(event.windows) == 3
    assert [w[0] for w in event.windows] == [
        datetime(2000, 5, 4, 4, 0, 0, tzinfo=timezone.utc),
        datetime(2000, 5, 4, 12, 0, 0, tzinfo=timezone.utc),
        datetime(2000, 5, 4, 19, 0, 0, tzinfo=timezone.utc),
    ]
    assert [w[1] for w in event.windows] == [
        datetime(2000, 5, 4, 4, 19, 59, tzinfo=timezone.utc),
        datetime(2000, 5, 4, 12, 19, 59, tzinfo=timezone.utc),
        datetime(2000, 5, 4, 19, 19, 59, tzinfo=timezone.utc),
    ]


def test_multi_window_event_340_produces_four_windows(sample_registry: EventRegistry) -> None:
    """#340 Pakistani Flooding: <br>-separated date-only continuations inheriting time."""
    event = sample_registry.by_id(340)
    assert event is not None
    assert event.description == "Pakistani Flooding"
    assert len(event.windows) == 4
    assert [w[0] for w in event.windows] == [
        datetime(2010, 7, 21, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2010, 7, 22, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2010, 7, 31, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2010, 8, 1, 0, 0, 0, tzinfo=timezone.utc),
    ]
    assert [w[1] for w in event.windows] == [
        datetime(2010, 7, 21, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2010, 7, 22, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2010, 7, 31, 23, 59, 59, tzinfo=timezone.utc),
        datetime(2010, 8, 1, 23, 59, 59, tzinfo=timezone.utc),
    ]


def test_br_tags_separate_subtokens_not_collapsed_into_strings() -> None:
    """An explicit synthetic <br>-handling check, independent of the main fixture."""
    html = """
    <table id="registry"><tbody>
      <tr>
        <td>1</td>
        <td>BR test</td>
        <td>2024-01-01 00:00:00<br/>+06:00:00<br/>+12:00:00</td>
        <td>2024-01-01 00:59:59<br/>+06:59:59<br/>+12:59:59</td>
        <td>1-sec</td><td>R</td><td>S</td><td>Yes</td>
      </tr>
    </tbody></table>
    """
    registry = parse_registry_html(html)
    assert len(registry) == 1
    event = registry.events[0]
    assert len(event.windows) == 3
    starts = [w[0] for w in event.windows]
    ends = [w[1] for w in event.windows]
    assert starts == [
        datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2024, 1, 1, 6, 0, 0, tzinfo=timezone.utc),
        datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
    ]
    assert ends == [
        datetime(2024, 1, 1, 0, 59, 59, tzinfo=timezone.utc),
        datetime(2024, 1, 1, 6, 59, 59, tzinfo=timezone.utc),
        datetime(2024, 1, 1, 12, 59, 59, tzinfo=timezone.utc),
    ]


def test_br_in_recipe_cell_collapses_to_space_not_newline(
    sample_registry: EventRegistry,
) -> None:
    """The committed fixture's Recipe cell flattens to a single space.

    **This test does not exercise `br.replace_with(" ")`** — corrected 2026-09-10, review
    finding V4. In the fixture the tag sits between a newline and `(`
    (``Sum Variance\n            <br/>(Sum block Z²)``), so `" ".join(text.split())` collapses
    the surrounding indentation to the same single space the substitution would have
    inserted: measured, with and without it the cell reads `'Sum Variance (Sum block Z²)'`.
    The substitution is pinned by `test_a_br_in_a_non_window_cell_becomes_a_space`, on an
    unpadded synthetic cell.

    The removed assertion `"\n" not in embassy.recipe` could not fail for ANY input:
    `" ".join(s.split())` discards every whitespace run and reinserts only `" "`, so it is
    true of every string. What remains is a real check on the real fixture.
    """
    embassy = sample_registry.by_id(1)
    assert embassy is not None
    assert embassy.recipe == "Sum Variance (Sum block Z²)"


def test_single_window_events_still_carry_a_one_element_tuple(
    sample_registry: EventRegistry,
) -> None:
    embassy = sample_registry.by_id(1)
    assert embassy is not None
    assert len(embassy.windows) == 1
    assert embassy.windows[0] == (
        datetime(1998, 8, 7, 7, 15, 0, tzinfo=timezone.utc),
        datetime(1998, 8, 7, 10, 14, 59, tzinfo=timezone.utc),
    )


# ---------------------------------------------------------------------------
# Include status — three categories and note extraction across reasons
# ---------------------------------------------------------------------------


def test_include_status_accepted_no_note(sample_registry: EventRegistry) -> None:
    embassy = sample_registry.by_id(1)
    assert embassy is not None
    assert embassy.include_status == "accepted"
    assert embassy.include_note is None
    assert embassy.is_excluded is False


def test_include_status_rejected_with_note(sample_registry: EventRegistry) -> None:
    omagh = sample_registry.by_id(2)
    assert omagh is not None
    assert omagh.include_status == "rejected"
    assert omagh.include_note == "Bad data period"
    assert omagh.is_excluded is True


def test_include_status_accepted_with_note(sample_registry: EventRegistry) -> None:
    db_rank = sample_registry.by_id(149)
    assert db_rank is not None
    assert db_rank.include_status == "accepted_with_note"
    assert db_rank.include_note == "DB rank"
    assert db_rank.is_excluded is False


@pytest.mark.parametrize(
    ("event_id", "expected_status", "expected_note"),
    [
        (10, "rejected", "Not Prespec"),
        (18, "rejected", "Redundant"),
        (17, "accepted_with_note", "Post Facto Analysis"),
        (51, "accepted_with_note", "Indp Part"),
    ],
)
def test_include_note_extraction_across_reasons(
    sample_registry: EventRegistry,
    event_id: int,
    expected_status: str,
    expected_note: str,
) -> None:
    """Note text is preserved verbatim across distinct rejection / annotation reasons."""
    event = sample_registry.by_id(event_id)
    assert event is not None
    assert event.include_status == expected_status
    assert event.include_note == expected_note


def test_include_no_comma_form_yes_word_word(sample_registry: EventRegistry) -> None:
    """#210 carries 'Yes Confirm 7-yr Pred' (no comma) — must still parse with note."""
    event = sample_registry.by_id(210)
    assert event is not None
    assert event.include_status == "accepted_with_note"
    assert event.include_note == "Confirm 7-yr Pred"


# ---------------------------------------------------------------------------
# Recipe family coverage in the fixture
# ---------------------------------------------------------------------------


def test_top_three_recipe_families_each_represented(
    sample_registry: EventRegistry,
) -> None:
    """Stouffer Z Meanshift, Sum Variance, and plain Stouffer Z all appear."""
    recipes = {e.recipe for e in sample_registry}
    assert "Stouffer Z Meanshift" in recipes
    assert "Sum Variance (Sum block Z²)" in recipes
    assert "Stouffer Z" in recipes


# ---------------------------------------------------------------------------
# Lenient mode — bespoke per-event annotations are recorded, not raised
# ---------------------------------------------------------------------------


def test_lenient_mode_collects_unparseable_rows() -> None:
    html = """
    <table id="registry"><tbody>
      <tr><td>1</td><td>OK</td><td>2020-01-01 00:00:00</td><td>2020-01-01 00:00:59</td>
          <td>1-sec</td><td>R</td><td>S</td><td>Yes</td></tr>
      <tr><td>2</td><td>Bespoke</td><td>2020-01-01 00:00:00<br/>10-min begins</td>
          <td>2020-01-01 00:09:59<br/>10-min ends</td>
          <td>1-sec</td><td>R</td><td>S</td><td>Yes</td></tr>
    </tbody></table>
    """
    registry = parse_registry_html(html)
    assert len(registry.events) == 1
    assert registry.events[0].id == 1
    assert len(registry.parse_errors) == 1
    err = registry.parse_errors[0]
    assert err.row_index == 2
    assert err.raw_num == "2"
    assert "10-min begins" in err.message


def test_strict_mode_raises_on_first_unparseable_row() -> None:
    html = """
    <table id="registry"><tbody>
      <tr><td>2</td><td>Bespoke</td><td>2020-01-01 00:00:00<br/>10-min begins</td>
          <td>2020-01-01 00:09:59<br/>10-min ends</td>
          <td>1-sec</td><td>R</td><td>S</td><td>Yes</td></tr>
    </tbody></table>
    """
    with pytest.raises(ValueError, match="cannot resolve Begin sub-token"):
        parse_registry_html(html, strict=True)


def test_html_missing_table_raises() -> None:
    with pytest.raises(ValueError, match="<table id='registry'>"):
        parse_registry_html("<html><body>no table here</body></html>")


# ---------------------------------------------------------------------------
# JSON round-trip and load_event_registry dispatch
# ---------------------------------------------------------------------------


def test_json_round_trip_preserves_every_record(sample_registry: EventRegistry) -> None:
    payload = registry_to_json(sample_registry)
    rebuilt = _registry_from_json(json.loads(json.dumps(payload)))
    assert tuple(rebuilt.events) == tuple(sample_registry.events)
    assert rebuilt.parse_errors == sample_registry.parse_errors


def test_json_round_trip_preserves_parse_errors() -> None:
    """A registry with parse errors round-trips through JSON intact."""
    html = """
    <table id="registry"><tbody>
      <tr><td>2</td><td>Bespoke</td><td>2020-01-01 00:00:00<br/>10-min begins</td>
          <td>2020-01-01 00:09:59<br/>10-min ends</td>
          <td>1-sec</td><td>R</td><td>S</td><td>Yes</td></tr>
    </tbody></table>
    """
    registry = parse_registry_html(html)
    rebuilt = _registry_from_json(json.loads(json.dumps(registry_to_json(registry))))
    assert len(rebuilt.parse_errors) == 1
    assert rebuilt.parse_errors[0] == registry.parse_errors[0]


def test_load_event_registry_reads_html_extension(
    sample_html_path: Path, sample_registry: EventRegistry
) -> None:
    # overrides_path=None — these dispatch tests compare against the raw
    # parser output, not against an overrides-applied registry.
    loaded = load_event_registry(sample_html_path, overrides_path=None)
    assert tuple(loaded.events) == tuple(sample_registry.events)
    assert loaded.source == sample_html_path


def test_load_event_registry_reads_json_extension(
    sample_json_path: Path, sample_registry: EventRegistry
) -> None:
    loaded = load_event_registry(sample_json_path, overrides_path=None)
    assert tuple(loaded.events) == tuple(sample_registry.events)


def test_load_event_registry_reads_text_extension(tmp_path: Path) -> None:
    """The pipe-delimited fallback path is still wired into the dispatcher."""
    txt = tmp_path / "registry.txt"
    txt.write_text("1|Embassy|1998-08-07 07:15:00|1998-08-07 10:14:59|15-min|R|S|Yes\n")
    loaded = load_event_registry(txt, overrides_path=None)
    assert len(loaded) == 1
    assert loaded.events[0].id == 1


def test_load_event_registry_unsupported_extension_raises(tmp_path: Path) -> None:
    bad = tmp_path / "registry.csv"
    bad.write_text("anything")
    with pytest.raises(ValueError, match="unsupported registry file extension"):
        load_event_registry(bad)


# ---------------------------------------------------------------------------
# Pipe-delimited (fallback) parser — kept reachable
# ---------------------------------------------------------------------------


def test_pipe_delimited_fallback_still_parses_basic_event() -> None:
    line = (
        "48|World Earth Healing Day|"
        "2000-05-04 04:00:00; +12:00:00; +19:00:00|"
        "2000-05-04 04:19:59; +12:19:59; +19:19:59|"
        "1-sec|Stouffer Z Sig Avg 3 20-min Epochs|Chisquare 600 df weight|Yes\n"
    )
    registry = parse_registry_text(line)
    assert len(registry) == 1
    event = registry.events[0]
    assert event.id == 48
    assert len(event.windows) == 3


def test_pipe_delimited_wrong_field_count_raises() -> None:
    with pytest.raises(ValueError, match="expected 8 pipe-separated fields"):
        parse_registry_text(
            "1|Embassy|1998-08-07 07:15:00|1998-08-07 10:14:59|15-min|R|Yes\n", strict=True
        )


def test_pipe_delimited_unparseable_num_cell_raises() -> None:
    line = "X1|Embassy|1998-08-07 07:15:00|1998-08-07 10:14:59|15-min|R|S|Yes\n"
    with pytest.raises(ValueError, match="cannot parse Num cell"):
        parse_registry_text(line, strict=True)


def test_pipe_delimited_token_count_mismatch_raises() -> None:
    line = "1|x|2000-05-04 04:00:00; +12:00:00|2000-05-04 04:19:59|1-sec|R|S|Yes\n"
    with pytest.raises(ValueError, match="Begin/End sub-token count mismatch"):
        parse_registry_text(line, strict=True)


def test_pipe_delimited_invalid_include_cell_raises() -> None:
    line = "1|x|2000-05-04 04:00:00|2000-05-04 04:19:59|1-sec|R|S|Maybe later\n"
    with pytest.raises(ValueError, match="cannot parse Include cell"):
        parse_registry_text(line, strict=True)


def test_pipe_delimited_comment_and_blank_lines_are_skipped() -> None:
    text = (
        "# comment\n"
        "\n"
        "1|x|2000-05-04 04:00:00|2000-05-04 04:19:59|1-sec|R|S|Yes\n"
        "# another comment\n"
    )
    registry = parse_registry_text(text)
    assert len(registry) == 1
    assert registry.events[0].id == 1
    # The name says "skipped", so nothing may reach `parse_errors` either. Without this the
    # comment-skip condition could invert (`or` -> `and`) and the test stayed green: the
    # mutation campaign found exactly that.
    assert registry.parse_errors == ()


# ---------------------------------------------------------------------------
# ParseError JSON round-trip
# ---------------------------------------------------------------------------


def test_parse_error_from_json_roundtrip() -> None:
    # `row_index` and `raw_num` were both "42" until 2026-09-10, so `int(...)` and `str(...)`
    # were interchangeable and a transposition of the two field reads round-tripped cleanly
    # (review finding V6). Two values that cannot be confused, matching the shape the file's
    # other fixtures use.
    err = ParseError(row_index=7, raw_num="351", message="example")
    rebuilt = _parse_error_from_json(
        {"row_index": err.row_index, "raw_num": err.raw_num, "message": err.message}
    )
    assert rebuilt == err


# ---------------------------------------------------------------------------
# Manual per-event window overrides
# ---------------------------------------------------------------------------


def _write_overrides_file(path: Path, payload: dict[str, object]) -> Path:
    path.write_text(json.dumps(payload))
    return path


def test_window_override_injects_event_missing_from_registry(tmp_path: Path) -> None:
    """Override for an event the parser failed on inserts a full record and clears the error."""
    registry = EventRegistry(
        events=(),
        parse_errors=(
            ParseError(row_index=1, raw_num="100", message="cannot resolve Begin sub-token"),
        ),
    )
    override = WindowOverride(
        id=100,
        windows=(
            (
                datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2020, 1, 1, 0, 59, 59, tzinfo=timezone.utc),
            ),
        ),
        asterisk=False,
        description="Synthetic Test Event",
        resolution="1-sec",
        recipe="Stouffer Z",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_hedged=False,
        rationale="test",
    )
    out = apply_window_overrides(registry, {100: override})
    assert len(out.events) == 1
    assert out.events[0].id == 100
    assert out.events[0].description == "Synthetic Test Event"
    assert out.events[0].include_status == "accepted"
    assert len(out.events[0].windows) == 1
    assert out.parse_errors == ()


def test_an_id_that_both_parsed_and_failed_is_refused_as_ambiguous(
    tmp_path: Path,
) -> None:
    """I3 — K6 counts PARSED rows, so it cannot see a parsed row colliding with a failed one.

    This fixture used to assert that the override APPLIED here, under the name
    "replaces windows only when event already present". Its own docstring said "an event
    that FAILED to parse" while the fixture put that event in `events` — where only rows
    that PARSED go — and round 1 added the matching `ParseError` to keep it green under K1
    without noticing the fixture now claimed both at once.

    Measured on the committed override for 25: the clean 3,600 s window was rewritten to
    2,588,519 s (719x) and `filtered_errors` then deleted the genuine parse failure, so the
    record showed a repaired registry with nothing outstanding. An override names an id, not
    a row, so it cannot say which of the two it repairs — refused rather than guessed.
    """
    original = EventRecord(
        id=42,
        asterisk=False,
        description="Already parsed",
        windows=(
            (
                datetime(2019, 5, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2019, 5, 1, 0, 0, 59, tzinfo=timezone.utc),
            ),
        ),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_hedged=False,
        include_note=None,
        is_excluded=False,
    )
    registry = EventRegistry(
        events=(original,),
        parse_errors=(ParseError(row_index=3, raw_num="42", message="bespoke Begin cell"),),
    )
    new_window = (
        datetime(2019, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
        datetime(2019, 5, 1, 12, 59, 59, tzinfo=timezone.utc),
    )
    with pytest.raises(ValueError, match="ambiguous"):
        apply_window_overrides(registry, {42: WindowOverride(id=42, windows=(new_window,))})


def test_an_override_for_an_id_absent_from_the_whole_document_is_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """I1 — absent is not failed, and the difference is two fabricated accepted events.

    `repairable` read "it left a `ParseError`, OR no record with that id is present at all",
    and the injection loop did not consult even that. Measured through the production entry
    point with the production default overrides path: a registry page whose `<tbody>` was
    EMPTY loaded as 2 accepted events (ids 25 and 351, spanning 30 days and carrying 11
    windows) with `parse_errors=()`, and `reproduce_stouffer_z` scored them. A total parse
    outage was indistinguishable from a healthy small registry, in the direction that
    invents events.

    §5.2 licenses repair "where the registry HTML for an event is unparseable" — a fact
    produced at the `parse_errors` stage, which is therefore the stage the guard must read.
    """
    overrides = load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)
    assert overrides, "the committed override file is the fixture here"

    empty = EventRegistry(events=(), parse_errors=())
    with caplog.at_level("WARNING", logger="gcpsig.acquisition.registry"):
        assert apply_window_overrides(empty, overrides).events == ()
    # The skip must be VISIBLE. I1's defect was a silent injection; a silent skip would be
    # the same failure of disclosure pointing the other way, and the campaign showed this
    # warning could be dropped with the suite green.
    assert len(caplog.records) == len(overrides)

    # The intended §5.2 path is unaffected: an id that DID fail to parse is still repaired.
    failed = EventRegistry(
        events=(),
        parse_errors=(ParseError(row_index=25, raw_num="25", message="bespoke Begin cell"),),
    )
    repaired = apply_window_overrides(failed, overrides)
    assert [e.id for e in repaired.events] == [25]
    assert repaired.parse_errors == ()

    # Finding S8 replaced `__iter__`'s "source order" with a documented id-ascending order
    # after `apply_window_overrides`; the campaign showed the sort itself was unpinned.
    def _row(event_id: int) -> EventRecord:
        return EventRecord(
            id=event_id,
            asterisk=False,
            description="d",
            windows=(
                (
                    datetime(2000, 1, 1, tzinfo=timezone.utc),
                    datetime(2000, 1, 1, 1, tzinfo=timezone.utc),
                ),
            ),
            resolution="1-sec",
            recipe="r",
            statistic="s",
            include_status="accepted",
            include_hedged=False,
            include_note=None,
            is_excluded=False,
        )

    out_of_order = EventRegistry(events=(_row(351), _row(25), _row(48)))
    applied = apply_window_overrides(out_of_order, overrides)
    assert [e.id for e in applied.events] == [25, 48, 351]


def test_window_override_clears_matching_parse_error(tmp_path: Path) -> None:
    err_to_clear = ParseError(row_index=5, raw_num="500", message="bespoke")
    err_to_keep = ParseError(row_index=6, raw_num="601", message="other")
    override = WindowOverride(
        id=500,
        windows=(
            (
                datetime(2021, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2021, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
            ),
        ),
        asterisk=False,
        description="X",
        resolution="1-sec",
        recipe="Stouffer Z",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_hedged=False,
    )
    registry = EventRegistry(events=(), parse_errors=(err_to_clear, err_to_keep))
    out = apply_window_overrides(registry, {500: override})
    assert err_to_clear not in out.parse_errors
    assert err_to_keep in out.parse_errors


def test_window_override_missing_required_field_raises_when_no_parsed_event(
    tmp_path: Path,
) -> None:
    """Injecting a brand-new event must supply every required EventRecord field."""
    override = WindowOverride(
        id=999,
        windows=(
            (
                datetime(2022, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2022, 1, 1, 0, 0, 59, tzinfo=timezone.utc),
            ),
        ),
        # description, resolution, recipe, statistic, include_status all None
    )
    registry = EventRegistry(
        events=(),
        parse_errors=(ParseError(row_index=9, raw_num="999", message="bespoke Begin cell"),),
    )
    with pytest.raises(ValueError, match="missing required field"):
        apply_window_overrides(registry, {999: override})


def test_load_window_overrides_synthetic_two_event_file(tmp_path: Path) -> None:
    """A synthetic two-event override file is parsed into the right WindowOverride objects."""
    path = _write_overrides_file(
        tmp_path / "overrides.json",
        {
            "schema_version": 3,
            "overrides": [
                {
                    "id": 25,
                    "asterisk": False,
                    "description": "Pray for Peace",
                    "windows": [["1999-04-03T20:00:00+00:00", "1999-05-03T19:01:59+00:00"]],
                    "resolution": "1-sec",
                    "recipe": "Concat 2-min Z(s) 31 days",
                    "statistic": "Chisquare 600 df weight",
                    "include_status": "accepted_with_note",
                    "include_note": "Indp Part",
                    "include_hedged": False,
                    "rationale": "test",
                },
                {
                    "id": 351,
                    "asterisk": False,
                    "description": "New Reality, 11 days",
                    "windows": [
                        ["2010-11-12T04:00:00+00:00", "2010-11-12T04:59:59+00:00"],
                        ["2010-11-13T04:00:00+00:00", "2010-11-13T04:59:59+00:00"],
                    ],
                    "resolution": "1-sec",
                    "recipe": "Concatenate 11 Hrs Stouffer Z",
                    "statistic": "Chisquare 600 df weight",
                    "include_status": "accepted",
                    "include_note": None,
                    "include_hedged": False,
                    "rationale": "test",
                },
            ],
        },
    )
    overrides = load_window_overrides(path)
    assert sorted(overrides) == [25, 351]
    assert len(overrides[25].windows) == 1
    assert len(overrides[351].windows) == 2
    assert overrides[25].include_status == "accepted_with_note"
    assert overrides[25].include_note == "Indp Part"


def test_load_window_overrides_missing_file_returns_empty_dict(tmp_path: Path) -> None:
    """Spec: 'absence of override file is gracefully handled (no error, no overrides applied)'."""
    missing = tmp_path / "definitely-not-there.json"
    assert load_window_overrides(missing) == {}


def test_load_event_registry_applies_overrides_by_default(tmp_path: Path) -> None:
    """``load_event_registry`` reaches for the overrides path by default."""
    json_path = tmp_path / "registry.json"
    overrides_path = tmp_path / "overrides.json"
    # Build a two-event registry where one is in events and one is in parse_errors.
    payload = {
        "schema_version": 2,
        "events": [
            {
                "id": 1,
                "asterisk": False,
                "description": "Embassy",
                "windows": [["1998-08-07T07:15:00+00:00", "1998-08-07T10:14:59+00:00"]],
                "resolution": "15-min",
                "recipe": "Sum Variance",
                "statistic": "Chisquare 600 df weight",
                "include_status": "accepted",
                "include_note": None,
                "include_hedged": False,
                "is_excluded": False,
            }
        ],
        "parse_errors": [
            {"row_index": 25, "raw_num": "25", "message": "bespoke"},
        ],
    }
    json_path.write_text(json.dumps(payload))
    _write_overrides_file(
        overrides_path,
        {
            "schema_version": 3,
            "overrides": [
                {
                    "id": 25,
                    "windows": [["1999-04-03T20:00:00+00:00", "1999-05-03T19:01:59+00:00"]],
                    "asterisk": False,
                    "description": "Pray for Peace",
                    "resolution": "1-sec",
                    "recipe": "Concat 2-min Z(s) 31 days",
                    "statistic": "Chisquare 600 df weight",
                    "include_status": "accepted_with_note",
                    "include_note": "Indp Part",
                    "include_hedged": False,
                }
            ],
        },
    )
    loaded = load_event_registry(json_path, overrides_path=overrides_path)
    assert sorted(e.id for e in loaded.events) == [1, 25]
    assert loaded.parse_errors == ()
    pray = loaded.by_id(25)
    assert pray is not None
    assert pray.description == "Pray for Peace"
    assert pray.include_status == "accepted_with_note"


def test_load_event_registry_overrides_path_none_disables_overrides(tmp_path: Path) -> None:
    """Explicit ``overrides_path=None`` opts out entirely, even if the default file exists."""
    json_path = tmp_path / "registry.json"
    json_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "events": [],
                "parse_errors": [
                    {"row_index": 25, "raw_num": "25", "message": "bespoke"},
                ],
            }
        )
    )
    loaded = load_event_registry(json_path, overrides_path=None)
    assert loaded.events == ()
    assert len(loaded.parse_errors) == 1


def test_load_event_registry_missing_overrides_file_does_not_raise(tmp_path: Path) -> None:
    """Pointing at a non-existent overrides file is treated as 'no overrides'."""
    json_path = tmp_path / "registry.json"
    json_path.write_text(json.dumps({"schema_version": 2, "events": [], "parse_errors": []}))
    missing = tmp_path / "no-overrides-here.json"
    loaded = load_event_registry(json_path, overrides_path=missing)
    assert loaded.events == ()


def test_the_committed_override_file_carries_exactly_its_nine_events() -> None:
    """The committed override table's contents.

    *Renamed 2026-09-10 (review finding V2).* This was called
    `test_real_overrides_file_resolves_to_509_events_3_errors_against_live_html`, and no
    assertion in it mentioned an event count, a parse-error count, or HTML: `html_path` was
    assigned and then only checked for existence, so substituting `README.md` for the
    fixture changed nothing. The deferral it offered — "asserted via
    `tests/acquisition/test_registry_live_html.py` if/when that fixture is committed" —
    names a file that has never existed. The 509/3 target now sits in the xfail below, where
    an absent gate is red rather than green.
    """
    repo_root = Path(__file__).resolve().parents[2]
    overrides_path = repo_root / "configs" / "event_window_overrides.json"
    assert overrides_path.exists()
    overrides = load_window_overrides(overrides_path)
    assert sorted(overrides) == [25, 72, 223, 274, 350, 351, 392, 488, 505]
    assert [len(overrides[i].windows) for i in sorted(overrides)] == [1, 5, 14, 7, 1, 11, 1, 1, 1]
    # Five entries replace a parsed row: #223 and #274 from their own Recipe cells (amendment
    # 2026-10-08, sixth entry), #350, #488 and #505 from GCP's event pages (amendment 2026-11-13,
    # fourth entry). The other four repair parse failures, #392 among them.
    assert sorted(i for i, o in overrides.items() if o.replaces_parsed_windows) == [
        223,
        274,
        350,
        488,
        505,
    ]


@pytest.mark.xfail(
    reason=(
        "The full live registry HTML is not committed: global-mind.org has returned HTTP "
        "404 since 2026-05-06 (docs/freeze_provenance.md §2), and tests/fixtures/"
        "registry_sample.html is an 11-row slice. The 509/3 target was carried in a test "
        "NAME with no assertion behind it until 2026-09-10 (review finding V2); it is an "
        "xfail so the gap reads as owed rather than met. Since 2026-11-13 the override table "
        "repairs #392, so the target is 510/2 (measured on the 2026-09-26 snapshot, which is "
        "GCP's page and stays out of the repository). Remove the marker in the same commit "
        "that lands the full fixture."
    ),
    strict=True,
)
def test_live_registry_html_with_overrides_resolves_to_510_events_and_2_parse_errors() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    live_html = repo_root / "tests" / "fixtures" / "registry_live.html"
    registry = load_event_registry(live_html)
    assert len(registry.events) == 510
    assert len(registry.parse_errors) == 2


def test_real_overrides_file_applied_to_synthetic_pre_override_registry() -> None:
    """Apply the real configs file to a synthetic pre-override registry mirroring the live one."""
    repo_root = Path(__file__).resolve().parents[2]
    overrides_path = repo_root / "configs" / "event_window_overrides.json"
    overrides = load_window_overrides(overrides_path)
    # Pre-override: 5 parse_errors (matching the 5 the real HTML produces).
    pre = EventRegistry(
        events=(),
        parse_errors=(
            ParseError(row_index=19, raw_num="19", message="to <time>"),
            ParseError(row_index=20, raw_num="20", message="10-min begins"),
            ParseError(row_index=25, raw_num="25", message="(DST) annotation"),
            ParseError(row_index=72, raw_num="72", message="comma list"),
            ParseError(row_index=351, raw_num="351", message="through <date>"),
            ParseError(row_index=392, raw_num="392", message="window 1 ends before it starts"),
        ),
    )
    post = apply_window_overrides(pre, overrides)
    # #25, #72, #351 and #392 are now resolved; the rejected #19 and #20 stay. (#72 stayed too
    # until 2026-10-08, on a record that called it rejected; the registry says Yes. #392 stayed
    # until 2026-11-13, when GCP's event page gave its window.)
    assert {e.id for e in post.events} == {25, 72, 351, 392}
    remaining = {err.raw_num for err in post.parse_errors}
    assert remaining == {"19", "20"}


# ---------------------------------------------------------------------------
# Window overrides — the values, not just the counts
# ---------------------------------------------------------------------------


class TestOverrideWindowsCarryTheirActualTimes:
    """The override windows are what slice the archive; nothing pinned their values.

    Why this class exists. Both override tests
    (``test_load_window_overrides_synthetic_two_event_file`` and
    ``test_the_committed_override_file_carries_exactly_events_25_and_351``, renamed
    from ``test_real_overrides_file_resolves_to_509_events_3_errors_against_live_html``
    by finding V2)
    assert only ``len(overrides[id].windows)``. That leaves
    ``windows.append((fromisoformat(pair[0]), fromisoformat(pair[1])))`` free to
    read the same element twice: ``(end, end)``, ``(start, start)``, or
    ``(pair[-1], pair[1])`` all produce exactly the counts those tests check,
    and all three collapse the window to zero length. A zero-length event
    window loads no rows, so ``evaluate_event`` stands the event aside — the
    manual overrides exist precisely to *rescue* events #25 and #351 from being
    dropped, and this defect would silently drop them again.
    """

    @staticmethod
    def _overrides(tmp_path: Path) -> dict[int, WindowOverride]:
        path = _write_overrides_file(
            tmp_path / "overrides.json",
            {
                "schema_version": 3,
                "overrides": [
                    {
                        "id": 351,
                        "windows": [
                            ["2010-11-12T04:00:00+00:00", "2010-11-12T04:59:59+00:00"],
                            ["2010-11-13T04:00:00+00:00", "2010-11-13T04:59:59+00:00"],
                        ],
                        "rationale": "test",
                    }
                ],
            },
        )
        return load_window_overrides(path)

    def test_each_window_keeps_its_own_start_and_end(self, tmp_path: Path) -> None:
        overrides = self._overrides(tmp_path)
        assert overrides[351].windows == (
            (
                datetime(2010, 11, 12, 4, 0, 0, tzinfo=timezone.utc),
                datetime(2010, 11, 12, 4, 59, 59, tzinfo=timezone.utc),
            ),
            (
                datetime(2010, 11, 13, 4, 0, 0, tzinfo=timezone.utc),
                datetime(2010, 11, 13, 4, 59, 59, tzinfo=timezone.utc),
            ),
        )

    def test_no_window_is_degenerate(self, tmp_path: Path) -> None:
        """The property the count assertions were standing in for."""
        for start, end in self._overrides(tmp_path)[351].windows:
            assert end > start


class TestOverrideFileValidation:
    """The malformed-override guards, each with a fixture that violates it alone.

    Every guard here is an ``or`` of two conditions and every existing override
    fixture is well-formed, so each ``or`` could become an ``and`` — satisfying
    both conditions at once is the only way the surviving guard still fires.
    The three failure modes that opens are: a ``KeyError`` escaping where the
    module contracts a ``ValueError`` naming the file and index; an empty
    ``"windows": []`` accepted, giving an event with no window at all; and a
    three-element window entry silently truncated to its first two.
    """

    def test_entry_missing_only_windows_is_a_valueerror(self, tmp_path: Path) -> None:
        path = _write_overrides_file(
            tmp_path / "o.json",
            {"schema_version": 3, "overrides": [{"id": 25, "rationale": "t"}]},
        )
        with pytest.raises(ValueError, match="missing required 'id' or 'windows'"):
            load_window_overrides(path)

    def test_entry_missing_only_id_is_a_valueerror(self, tmp_path: Path) -> None:
        path = _write_overrides_file(
            tmp_path / "o.json",
            {
                "schema_version": 3,
                "overrides": [
                    {"windows": [["2010-01-01T00:00:00+00:00", "2010-01-01T00:00:01+00:00"]]}
                ],
            },
        )
        with pytest.raises(ValueError, match="missing required 'id' or 'windows'"):
            load_window_overrides(path)

    def test_empty_windows_list_is_rejected(self, tmp_path: Path) -> None:
        """``"windows": []`` is a list, so only the emptiness test can catch it."""
        path = _write_overrides_file(
            tmp_path / "o.json",
            {"schema_version": 3, "overrides": [{"id": 25, "windows": [], "rationale": "t"}]},
        )
        with pytest.raises(ValueError, match="must be a non-empty list"):
            load_window_overrides(path)

    def test_three_element_window_entry_is_rejected_not_truncated(self, tmp_path: Path) -> None:
        """A list of the wrong length is still a list; only the length test catches it."""
        path = _write_overrides_file(
            tmp_path / "o.json",
            {
                "schema_version": 3,
                "overrides": [
                    {
                        "id": 25,
                        "windows": [
                            [
                                "2010-01-01T00:00:00+00:00",
                                "2010-01-01T00:00:01+00:00",
                                "2010-01-01T00:00:02+00:00",
                            ]
                        ],
                        "rationale": "t",
                    }
                ],
            },
        )
        with pytest.raises(ValueError, match="must be \\[start, end\\]"):
            load_window_overrides(path)

    def test_include_status_is_optional(self, tmp_path: Path) -> None:
        """Omitting ``include_status`` means "keep the parsed event's" — not an error.

        The guard reads ``status_raw is not None and (...)``; inverted to
        ``is None`` it rejects every override that leaves the field out, which
        is the common case for an override that only replaces windows.
        """
        path = _write_overrides_file(
            tmp_path / "o.json",
            {
                "schema_version": 3,
                "overrides": [
                    {
                        "id": 25,
                        "windows": [["2010-01-01T00:00:00+00:00", "2010-01-01T00:00:01+00:00"]],
                        "rationale": "t",
                    }
                ],
            },
        )
        assert load_window_overrides(path)[25].include_status is None

    def test_unknown_include_status_string_is_rejected(self, tmp_path: Path) -> None:
        """A string that is not one of the three verdicts must not pass through."""
        path = _write_overrides_file(
            tmp_path / "o.json",
            {
                "schema_version": 3,
                "overrides": [
                    {
                        "id": 25,
                        "windows": [["2010-01-01T00:00:00+00:00", "2010-01-01T00:00:01+00:00"]],
                        "include_status": "probably",
                        "rationale": "t",
                    }
                ],
            },
        )
        with pytest.raises(ValueError, match="invalid include_status"):
            load_window_overrides(path)


# ---------------------------------------------------------------------------
# Registry JSON sidecar validation
# ---------------------------------------------------------------------------


def _event_json(**overrides: object) -> dict[str, object]:
    """A minimal well-formed registry-event dict, with fields overridable."""
    base: dict[str, object] = {
        "id": 1,
        "asterisk": False,
        "description": "Embassy",
        "windows": [["1998-08-07T07:15:00+00:00", "1998-08-07T10:14:59+00:00"]],
        "resolution": "1-sec",
        "recipe": "Stouffer Z Meanshift",
        "statistic": "Chisquare 600 df weight",
        "include_status": "accepted",
        "include_note": None,
        "include_hedged": False,
        "is_excluded": False,
    }
    base.update(overrides)
    return base


class TestRegistryJsonSidecarValidation:
    """The ``or`` guards in the JSON reader, each violated one condition at a time.

    ``registry_sample.json`` is well-formed, so every ``or`` in
    ``_registry_from_json`` / ``_event_from_json`` had both conditions false on
    every input the suite ever supplied and could become an ``and``. The
    consequential one is ``include_status``: with ``and``, a *string* that is
    not one of the three verdicts sails through the isinstance test and is cast
    straight onto the ``EventRecord``. ``include_status`` is what
    ``reproduce_stouffer_z`` reads to decide whether an event is considered at
    all, so an unrecognised verdict silently becomes "not rejected".
    """

    def test_object_without_an_events_key_is_a_valueerror(self) -> None:
        with pytest.raises(ValueError, match="must be an object with an 'events' array"):
            _registry_from_json({"schema_version": 2})

    def test_unknown_include_status_string_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="invalid include_status"):
            _registry_from_json(
                {"schema_version": 2, "events": [_event_json(include_status="maybe")]}
            )

    def test_three_element_window_entry_is_rejected_not_truncated(self) -> None:
        with pytest.raises(ValueError, match="2-element lists"):
            _registry_from_json(
                {
                    "schema_version": 2,
                    "events": [
                        _event_json(
                            windows=[
                                [
                                    "1998-08-07T07:15:00+00:00",
                                    "1998-08-07T10:14:59+00:00",
                                    "1998-08-07T11:00:00+00:00",
                                ]
                            ]
                        )
                    ],
                }
            )


# ---------------------------------------------------------------------------
# Time-of-day sub-token hour bound
# ---------------------------------------------------------------------------


def test_time_of_day_subtoken_accepts_hour_23_and_rejects_hour_24() -> None:
    """23 is the last legal hour; the guard is ``> 23``, and both sides need a fixture.

    Every Begin/End sub-token in the fixtures resolves to a small hour, so
    ``hour > 23`` was never the deciding comparison. Tightened to ``>= 23`` (or
    ``> 22``) it rejects the whole event whenever a window is expressed as a
    late-evening time-of-day — and ``23:xx:xx`` is how the registry writes an
    event running to the end of a day, which is a large fraction of them.
    Loosened to ``> 24`` the diagnostic is replaced by ``datetime.replace``'s
    own "hour must be in 0..23", losing the line number and the sub-token.
    """
    legal = (
        "48|late window|"
        "2000-05-04 04:00:00; 23:30:00|"
        "2000-05-04 04:19:59; 23:59:59|"
        "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes\n"
    )
    registry = parse_registry_text(legal)
    second_window = registry.events[0].windows[1]
    assert second_window[0] == datetime(2000, 5, 4, 23, 30, 0, tzinfo=timezone.utc)
    assert second_window[1] == datetime(2000, 5, 4, 23, 59, 59, tzinfo=timezone.utc)

    illegal = legal.replace("23:30:00", "24:30:00")
    with pytest.raises(ValueError, match="out-of-range hour"):
        parse_registry_text(illegal, strict=True)


def test_an_override_does_not_touch_a_cleanly_parsed_event() -> None:
    """§5.2 — "repairs parse failures only ... no analytic change to a cleanly-parsed window".

    Nothing enforced that clause until 2026-09-09 (review finding K1). Measured against the
    COMMITTED `configs/event_window_overrides.json`: an event 25 that parsed cleanly, in a
    registry with `parse_errors=()`, came back spanning 2,588,519 s instead of 3,600 — a
    719x change of the analysed window — with its description and its RECIPE replaced too.
    The recipe is the §11 reproduction's dispatch key, so an override could silently
    re-route an event's statistic.

    The existing coverage could not see it: the only test that applies the real config
    builds its pre-override registry with `events=()`.
    """
    clean = EventRecord(
        id=25,
        asterisk=False,
        description="cleanly parsed",
        windows=(
            (
                datetime(1999, 4, 3, 20, 0, 0, tzinfo=timezone.utc),
                datetime(1999, 4, 3, 21, 0, 0, tzinfo=timezone.utc),
            ),
        ),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_hedged=False,
        include_note=None,
        is_excluded=False,
    )
    registry = EventRegistry(events=(clean,), parse_errors=())
    overrides = load_window_overrides(
        Path(__file__).resolve().parents[2] / "configs" / "event_window_overrides.json"
    )
    assert 25 in overrides, "the real config must carry an override for 25, or this proves nothing"

    out = apply_window_overrides(registry, overrides)
    kept = next(e for e in out.events if e.id == 25 and e.description == "cleanly parsed")
    assert kept.windows == clean.windows, "a cleanly-parsed window must not be modified"
    assert kept.recipe == clean.recipe


def test_an_override_is_refused_when_two_rows_share_its_id() -> None:
    """K6 — `_parse_num_cell` maps both `25` and `25*` to id 25.

    The asterisk is GCP's "informally specified / post-hoc" marker. Measured before the
    fix: both rows became the same event — same description, same 31-day window — with
    `asterisk` flipped True to False, erasing exactly the distinction this project's threat
    model exists to preserve. `load_window_overrides` already refuses duplicate ids WITHIN
    the override file; this is the mirror it was missing on the registry side.
    """
    window = (
        datetime(1999, 4, 3, 20, 0, 0, tzinfo=timezone.utc),
        datetime(1999, 4, 3, 21, 0, 0, tzinfo=timezone.utc),
    )

    def _row(star: bool, desc: str) -> EventRecord:
        return EventRecord(
            id=25,
            asterisk=star,
            description=desc,
            windows=(window,),
            resolution="1-sec",
            recipe="Stouffer Z Meanshift",
            statistic="Chisquare 600 df weight",
            include_status="accepted",
            include_hedged=False,
            include_note=None,
            is_excluded=False,
        )

    # No `ParseError` here, deliberately. This fixture carried one until 2026-09-09, and
    # round 3's cross-stage union (`failed_ids & parsed_ids`) then raised FIRST — so the
    # duplicate-row counting this test is named for stopped being the deciding branch and
    # went untested. The mutation campaign found it: five mutants on `counts` and the
    # `n > 1` comparison all survived. Two rows, one id, no parse failure.
    registry = EventRegistry(events=(_row(False, "row 25"), _row(True, "row 25-star")))
    with pytest.raises(ValueError, match="more than one registry row"):
        apply_window_overrides(registry, {25: WindowOverride(id=25, windows=(window,))})

    # A single row with that id is not ambiguous, so the count is what decides.
    single = EventRegistry(events=(_row(False, "row 25"),))
    apply_window_overrides(single, {25: WindowOverride(id=25, windows=(window,))})


def test_the_overrides_path_is_repo_anchored_not_cwd_relative(tmp_path: Path) -> None:
    """K5 — the §5.2 repair did not happen outside the repo root, silently.

    `DEFAULT_WINDOW_OVERRIDES_PATH` was `Path("configs/event_window_overrides.json")`, and
    `load_window_overrides` returns `{}` for a missing file while `load_event_registry`
    treats that as "no overrides — not an error". Measured on identical input:
    `cwd=<repo>` gave 2 events and 0 parse errors; `cwd=/` gave 0 events and 1 parse error,
    with no warning. Event 25 is a 31-day window and 351 carries eleven, so the analysed
    event set changed with the launch directory — an input to the §11 gate, which reads a
    fixed 7.31 target.

    The tests already resolved the config repo-relatively, so they were cwd-independent
    while production was not, which is exactly why they could not see it.
    """
    import os

    assert DEFAULT_WINDOW_OVERRIDES_PATH.is_absolute()
    assert DEFAULT_WINDOW_OVERRIDES_PATH.exists()

    original = Path.cwd()
    try:
        os.chdir(tmp_path)
        from_elsewhere = load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)
    finally:
        os.chdir(original)
    from_repo = load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)
    assert from_elsewhere.keys() == from_repo.keys()
    assert from_repo, "the committed config must be non-empty, or this proves nothing"


def test_a_schema_version_this_module_does_not_read_is_refused(tmp_path: Path) -> None:
    """K4 — §5.2 calls the table "schema-versioned"; nothing read the field.

    `load_window_overrides` never looked at it and `_registry_from_json` accepted 999 or
    the key's absence, while `registry_to_json` wrote 2 — write-only on both sides in one
    file. The identical defect was found, argued and CLOSED one package over, in
    `study2/gdelt/projection/gcam.py`, and left standing here.

    **Absence is refused too, from 2026-09-09 (review finding C2).** K4 exempted it,
    arguing the field "post-dates some documents" and that refusing them "would break
    reading artefacts this code itself wrote". That set is empty and the claim was checked
    only after it shipped: `registry.py` has two commits and the earlier (`47116c4`)
    already wrote `"schema_version": 2`; `configs/event_window_overrides.json` has one
    commit and carried `schema_version: 1` from it. The exemption bought compatibility with
    no document that has ever existed, while diverging from the very precedent it cited.

    `bool` is its own case: `True` is an `int` and `True == 1`, so `"schema_version": true`
    would be read as version 1 by the override table's reader. (This cited
    `True in frozenset({1, 2})` until 2026-09-10; finding R3 replaced that frozenset with an
    equality check, so the justification outlived the machinery it named.)
    """
    good = tmp_path / "ok.json"
    good.write_text(json.dumps({"schema_version": 3, "overrides": []}))
    assert load_window_overrides(good) == {}

    no_version = tmp_path / "novers.json"
    no_version.write_text(json.dumps({"overrides": []}))
    with pytest.raises(ValueError):
        load_window_overrides(no_version)

    future = tmp_path / "future.json"
    future.write_text(json.dumps({"schema_version": 999, "overrides": []}))
    with pytest.raises(ValueError, match="schema_version"):
        load_window_overrides(future)

    boolean = tmp_path / "bool.json"
    boolean.write_text(json.dumps({"schema_version": True, "overrides": []}))
    with pytest.raises(ValueError):
        load_window_overrides(boolean)

    # Both writers emit the field, so strictness costs the round trip nothing.
    assert registry_to_json(EventRegistry(events=()))["schema_version"] == 2
    assert json.loads(DEFAULT_WINDOW_OVERRIDES_PATH.read_text())["schema_version"] == 3


def test_both_parsers_survive_a_bespoke_row_and_agree_on_what_they_kept() -> None:
    """C7 — the module claims both parsers "produce the identical in-memory schema".

    Until 2026-09-09 `parse_registry_text` had no lenient mode, justified in its own
    `Raises` block as "pipe-delimited input is synthetic-fixture territory". It is not:
    this module documents the pipe-delimited path as the restore route for the same ~512
    real rows if the CGI endpoint returns, and `load_event_registry` dispatches any `.txt`
    to it. Five of those rows carry bespoke Begin/End annotations
    (`docs/phase1_diagnostics.md`, rows 19/20/25/72/351), so on the real registry the HTML
    path yielded 507 events and the identical input aborted this one at 0 — the whole load
    lost to the first bad row.

    Same logical rows in both syntaxes, built from one list so the two cannot drift apart.
    The bespoke cell is the real row-19 form.
    """
    rows = [
        (1, "Embassy", "1998-08-07 07:15:00", "1998-08-07 10:14:59"),
        (19, "Bespoke", "to 23:00:59", "1998-08-07 23:00:59"),
        (48, "Healing", "2000-05-04 04:00:00", "2000-05-04 04:19:59"),
    ]
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
    text = "\n".join(f"{n}|{d}|{b}|{e}|{tail}" for n, d, b, e in rows)
    cells = (
        "<td>1-sec</td><td>Stouffer Z Meanshift</td><td>Chisquare 600 df weight</td><td>Yes</td>"
    )
    body = "".join(
        f"<tr><td>{n}</td><td>{d}</td><td>{b}</td><td>{e}</td>{cells}</tr>" for n, d, b, e in rows
    )
    html = f'<table id="registry"><tbody>{body}</tbody></table>'

    from_text = parse_registry_text(text)
    from_html = parse_registry_html(html)

    assert [e.id for e in from_text.events] == [1, 48]
    assert [e.id for e in from_html.events] == [1, 48]
    assert len(from_text.parse_errors) == 1
    assert len(from_html.parse_errors) == 1
    assert from_text.parse_errors[0].raw_num == from_html.parse_errors[0].raw_num == "19"

    # The abort behaviour still exists, behind the flag the four `*_raises` tests now pass.
    with pytest.raises(ValueError, match="Begin sub-token"):
        parse_registry_text(text, strict=True)


def _injectable(**kwargs: object) -> WindowOverride:
    """A WindowOverride with every field the injection path needs, minus any overridden."""
    fields: dict[str, object] = {
        "id": 25,
        "windows": (
            (
                datetime(2020, 1, 1, tzinfo=timezone.utc),
                datetime(2020, 1, 1, 1, tzinfo=timezone.utc),
            ),
        ),
        "asterisk": False,
        "description": "d",
        "resolution": "1-sec",
        "recipe": "Stouffer Z",
        "statistic": "Chisquare 600 df weight",
        "include_status": "accepted",
        "include_hedged": False,
    }
    fields.update(kwargs)
    return WindowOverride(**fields)  # type: ignore[arg-type]


def test_injection_requires_asterisk_rather_than_defaulting_it_to_false() -> None:
    """C4 — `bool(None)` is `False`, which asserts "not marked" rather than "unknown".

    `WindowOverride`'s docstring said every field must be present when supplementing an
    event the parser failed on entirely; the guard checked five of the seven. `asterisk`
    was one it skipped, and its silent default erases GCP's informally-specified /
    post-hoc marker — the same distinction round 1's K6 fix exists to protect.
    """
    plain = EventRegistry(
        events=(), parse_errors=(ParseError(row_index=1, raw_num="25", message="bespoke"),)
    )
    with pytest.raises(ValueError, match="asterisk"):
        apply_window_overrides(plain, {25: _injectable(asterisk=None)})

    # The row it repairs decides the marker, so the fixture has to carry one for a
    # `True` override to be consistent with it (review finding L3, 2026-09-10 — this used
    # `raw_num="25"` with `asterisk=True`, a combination the module can now see is wrong).
    starred = EventRegistry(
        events=(), parse_errors=(ParseError(row_index=1, raw_num="25*", message="bespoke"),)
    )
    injected = apply_window_overrides(starred, {25: _injectable(asterisk=True)}).by_id(25)
    assert injected is not None
    assert injected.asterisk is True, "a supplied marker must survive the injection"

    assert apply_window_overrides(plain, {25: _injectable(asterisk=False)}).by_id(25) is not None


def test_an_override_may_not_contradict_the_marker_on_the_row_it_repairs() -> None:
    """L3 — `_maybe_int` strips the asterisk to match, then the marker was taken on trust.

    `_parse_num_cell` extracts the star from the same cell the match consumed, so the module
    already knows the answer and discarded it at exactly the point the record is built. K6
    raises to stop that flip on the PARSED side — "erasing exactly the distinction this
    project's threat model exists to preserve" — and on the repair side it was unchecked.
    The committed table hardcodes `false` for both of its entries.
    """
    for raw_num, claimed in (("25*", False), ("25", True)):
        registry = EventRegistry(
            events=(),
            parse_errors=(ParseError(row_index=1, raw_num=raw_num, message="bespoke"),),
        )
        with pytest.raises(ValueError, match="asterisk"):
            apply_window_overrides(registry, {25: _injectable(asterisk=claimed)})


def test_an_override_file_asterisk_must_be_a_json_boolean(tmp_path: Path) -> None:
    """L3 — `bool(asterisk_raw)` made `"false"` and `"no"` both True.

    Two sibling fields of the same entry are strictly validated — `id` against
    `_NUM_CELL_RE` (finding R7) and `include_status` against `_INCLUDE_VALUES` (R5). This
    one took any JSON value, in the direction that silently asserts the post-hoc marker.
    """

    def write(value: object) -> Path:
        path = tmp_path / f"o{abs(hash(repr(value)))}.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": OVERRIDES_SCHEMA_VERSION,
                    "overrides": [
                        {
                            "id": 25,
                            "asterisk": value,
                            "windows": [["2020-01-01T00:00:00+00:00", "2020-01-01T00:59:59+00:00"]],
                        }
                    ],
                }
            )
        )
        return path

    bad_values: tuple[object, ...] = ("false", "no", 0, 1, [], {"a": 1})
    for bad in bad_values:
        with pytest.raises(ValueError, match="asterisk"):
            load_window_overrides(write(bad))

    assert load_window_overrides(write(True))[25].asterisk is True
    assert load_window_overrides(write(False))[25].asterisk is False


def test_injection_refuses_accepted_with_note_carrying_no_note() -> None:
    """C4 — an "accepted **with note**" record with no note contradicts itself.

    The #25 case `WindowOverride`'s docstring names is exactly
    `include_status="accepted_with_note"` with `include_note="Indp Part"`; omitting the
    note used to yield the self-contradictory record with no error at all.
    """
    registry = EventRegistry(
        events=(), parse_errors=(ParseError(row_index=1, raw_num="25", message="bespoke"),)
    )
    with pytest.raises(ValueError, match="include_note"):
        apply_window_overrides(
            registry, {25: _injectable(include_status="accepted_with_note", include_note=None)}
        )

    ok = apply_window_overrides(
        registry,
        {25: _injectable(include_status="accepted_with_note", include_note="Indp Part")},
    ).by_id(25)
    assert ok is not None
    assert ok.include_note == "Indp Part"


def test_the_roster_docstring_does_not_promise_work_it_has_already_shipped() -> None:
    """C6 — the module docstring said two exported names "will follow in later commits".

    `validate` (Stouffer Z reproduction) and `download_archive` had both shipped, both sat
    in this file's own `__all__`, and both had been through a full review round. The
    sentence was never re-read after the scaffold it described stopped being true.

    Scanned against the real docstring, not a fixture in the shape the check expects
    (`docs/testing_instructions.md` §2.8).
    """
    import gcpsig.acquisition as package

    doc = package.__doc__ or ""
    assert doc.strip(), "the check needs a docstring to scan"
    future = ("will follow", "not yet implemented", "is planned", "to be implemented")
    offenders = [
        (name, sentence.strip())
        for sentence in re.split(r"(?<=\.)\s", doc)
        for name in package.__all__
        if name in sentence and any(phrase in sentence for phrase in future)
    ]
    assert not offenders, f"docstring promises shipped exports as future work: {offenders}"


def test_a_window_that_ends_before_it_starts_is_a_parse_error() -> None:
    """I2 — a window running backwards was accepted and nothing noticed.

    Found on a midnight-straddling continuation: measured on the real #48 multi-window shape,
    a -85,201 s window, no error, and `evaluate_event` returned chi2_600 = 568.1720886383471,
    BYTE-IDENTICAL to the same event with that epoch deleted, while `len(windows)` still read
    2 and `excluded_reason` was None. That case now resolves (a bare time rolls past midnight,
    §5.2 as amended 2026-10-08, seventh entry; see the test below), so the guard is pinned on
    the shape no resolution rule can repair: absolute datetimes that run backwards.

    `clean.py:316` and `download.py:422` both refuse this shape; `registry.py` was the only
    one of the three without the guard, and the only one feeding `evaluate_event`.
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
    backwards = f"9|Backwards|2001-09-11 09:00:00|2001-09-11 08:00:00|{tail}"
    assert parse_registry_text(backwards).events == ()
    with pytest.raises(ValueError, match="ends before it starts"):
        parse_registry_text(backwards, strict=True)

    # The comparison is `end < start`, not `<=`: the registry writes an INCLUSIVE end
    # (#48's 20-minute epochs run 04:00:00 -> 04:19:59, 1,199 s), so a one-second event is
    # legitimately start == end and must survive.
    one_second = f"1|One second|2000-05-04 04:00:00|2000-05-04 04:00:00|{tail}"
    kept = parse_registry_text(one_second)
    assert len(kept.events) == 1
    assert kept.events[0].windows[0][0] == kept.events[0].windows[0][1]


def test_maybe_int_reads_the_num_cell_with_the_parser_s_own_grammar() -> None:
    """I5 — `_maybe_int` used `int()`, which accepts strictly more than `_NUM_CELL_RE`.

    Its answer decides override admissibility and which `ParseError`s are cleared, and it
    reads `raw_num`, which by construction is a cell the strict parser REFUSED. `'+25'`,
    `'2_5'` and `'25 *'` all returned 25 where the parser raises; `'-25'` returned -25, an
    id no `EventRecord` can hold. The oracle is the parser itself, not a re-typed list.
    """
    for raw in ("25", "25*", " 25 ", "+25", "-25", "25.0", "2_5", "25 *", "025", "", "**"):
        try:
            expected: int | None = _parse_num_cell(raw, 1)[0]
        except ValueError:
            expected = None
        assert _maybe_int(raw) == expected, f"{raw!r}: grammars disagree"


def test_an_include_cell_needs_a_delimiter_before_its_note() -> None:
    """I8 — `[\\s,;:.]*` matched zero characters, so `Nope` classified as rejected.

    Any cell merely BEGINNING "Yes"/"No" was classified rather than refused: `'Nope'` became
    `rejected` with note `'pe'`, `'Yesterday'` became `accepted_with_note` with note
    `'terday'`. A strict-vocabulary field that cannot fail on an unrecognised value is the
    opposite of the guard it looks like — one row down, `'Maybe'` is refused.

    The real forms are the regression half: `'Yes? Post Facto Analysis'` is scraped from the
    live page (`tests/fixtures/registry_sample.html`), and `'Yes ,;:. '` must stay accepted.
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight"

    def status_of(include: str) -> tuple[str, str | None] | None:
        parsed = parse_registry_text(
            f"1|x|2000-05-04 04:00:00|2000-05-04 04:19:59|{tail}|{include}"
        )
        if not parsed.events:
            return None
        return (parsed.events[0].include_status, parsed.events[0].include_note)

    assert status_of("Nope") is None
    assert status_of("Yesterday") is None
    assert status_of("Maybe") is None

    assert status_of("Yes") == ("accepted", None)
    assert status_of("Yes ,;:. ") == ("accepted", None)
    assert status_of("Yes? Post Facto Analysis") == ("accepted_with_note", "Post Facto Analysis")
    assert status_of("No, Redundant") == ("rejected", "Redundant")


def test_an_override_file_without_its_documented_overrides_key_is_refused(
    tmp_path: Path,
) -> None:
    """I7 — a mistyped key returned `{}`, which reads as "no repairs are needed".

    `load_event_registry` treats `{}` as "no overrides, not an error", and this table is the
    SOLE resolution route for events 25 and 351, both accepted. A typo silently returned the
    registry to its unrepaired state with no warning. The sibling `_registry_from_json`
    already requires its own `"events"` key, and this function's docstring already said the
    document "must be an object with an `overrides` array".
    """
    for payload in ({"schema_version": 3}, {"schema_version": 3, "override": []}):
        path = tmp_path / f"o{len(payload)}.json"
        path.write_text(json.dumps(payload))
        with pytest.raises(ValueError, match="overrides"):
            load_window_overrides(path)

    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"schema_version": 3, "overrides": []}))
    assert load_window_overrides(empty) == {}, "an explicitly empty list still means no repairs"

    missing = tmp_path / "nope.json"
    assert load_window_overrides(missing) == {}, "an absent file still means no repairs"


def test_the_json_sidecar_reports_a_located_valueerror_not_a_bare_keyerror(
    tmp_path: Path,
) -> None:
    """I6 — the sidecar constructors raised `KeyError: 'include_status'`, unlocated.

    `load_event_registry` documents `ValueError` as its failure mode and the override-side
    siblings already raise a located one. This project treats an exception's TYPE as
    behaviour a caller can branch on, so the class is the defect, not the wording.

    The naive-timestamp half is the same boundary: `EventRecord.windows` documents "both
    timezone-aware UTC" and both text parsers guarantee it, so these two constructors were
    the only producers that could violate it — and the consumers disagree, `validate.py`
    silently localising to UTC where `anomaly/enrichment.py` builds a bare `pd.Timestamp`.
    """
    full = {
        "id": 1,
        "asterisk": False,
        "description": "d",
        "windows": [["2001-09-11T08:00:00+00:00", "2001-09-11T09:00:00+00:00"]],
        "resolution": "1-sec",
        "recipe": "r",
        "statistic": "s",
        "include_status": "accepted",
        "include_note": None,
        "include_hedged": False,
        "is_excluded": False,
    }
    assert _registry_from_json({"schema_version": 2, "events": [full]}).events[0].id == 1

    for key in ("id", "asterisk", "description", "windows", "resolution", "include_status"):
        partial = {k: v for k, v in full.items() if k != key}
        with pytest.raises(ValueError, match=key):
            _registry_from_json({"schema_version": 2, "events": [partial]})

    naive = {**full, "windows": [["2001-09-11T08:00:00", "2001-09-11T09:00:00"]]}
    with pytest.raises(ValueError, match="naive"):
        _registry_from_json({"schema_version": 2, "events": [naive]})

    contradictory = {**full, "include_status": "accepted_with_note", "include_note": None}
    with pytest.raises(ValueError, match="accepted_with_note"):
        _registry_from_json({"schema_version": 2, "events": [contradictory]})


def test_every_window_constructor_enforces_order_and_utc_not_just_the_text_parsers() -> None:
    """S1/S2/S4 — the round-3 guards landed on 2 of the 4 constructors.

    The ordering guard lived inside `_resolve_windows`, which only the two TEXT parsers
    call, and the tz guard covered `_event_from_json` but not `_window_override_from_json`.
    `load_event_registry`'s default source is a `.json` sidecar — the path `validate.py`
    itself calls "the live path" — so the same content the text parser refused was scored
    through it: `evaluate_event` returned chi2_600 = 603.4903087530961, byte-identical to
    the same event with that epoch DELETED, `excluded_reason` None, `len(windows)` 2.

    Enumerated over the constructors rather than spot-checked, so a fifth one cannot be
    added and quietly miss both checks.
    """
    inverted = [["2000-05-04T23:50:00+00:00", "2000-05-04T00:09:59+00:00"]]
    naive = [["1999-04-03T20:00:00", "1999-05-03T19:01:59"]]
    forward = [["1999-04-03T20:00:00+00:00", "1999-05-03T19:01:59+00:00"]]

    def via_event_json(windows: list[list[str]]) -> object:
        return _registry_from_json(
            {"schema_version": 2, "events": [{**_JSON_EVENT, "windows": windows}]}
        )

    def via_override_json(windows: list[list[str]]) -> object:
        return _window_override_from_json({"id": 25, "windows": windows}, Path("o.json"), 0)

    def via_text(windows: list[list[str]]) -> object:
        (start, end), *_ = windows
        tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
        line = f"25|x|{start.replace('T', ' ')[:19]}|{end.replace('T', ' ')[:19]}|{tail}"
        return parse_registry_text(line, strict=True)

    def via_override_record(windows: list[list[str]]) -> object:
        """The fourth path: `WindowOverride` built in Python, applied to a failed row.

        Round 4 said the guard was "reached by all four constructors"; that count read the
        two text parsers as two (they share one helper) and missed this one, which reached
        none of the three checks (review finding R2). It is public API — `WindowOverride`
        and `apply_window_overrides` are both in `acquisition.__all__`.
        """
        pairs = tuple(
            (datetime.fromisoformat(start), datetime.fromisoformat(end)) for start, end in windows
        )
        override = WindowOverride(
            id=25,
            windows=pairs,
            asterisk=False,
            description="d",
            resolution="1-sec",
            recipe="r",
            statistic="s",
            include_status="accepted",
            include_hedged=False,
        )
        failed = EventRegistry(
            events=(),
            parse_errors=(ParseError(row_index=1, raw_num="25", message="bespoke"),),
        )
        return apply_window_overrides(failed, {25: override})

    for name, build in (
        ("_event_from_json", via_event_json),
        ("_window_override_from_json", via_override_json),
        ("parse_registry_text", via_text),
        ("_event_from_override", via_override_record),
    ):
        with pytest.raises(ValueError, match="ends before it starts"):
            build(inverted)
        assert build(forward) is not None, f"{name} must still accept a forward window"

    # The tz half: the three constructors that can be handed a naive timestamp at all.
    # (This comment said "the two JSON constructors" over a three-entry loop until
    # 2026-09-10 — the same miscount the commit above it was written to fix.)
    #
    # Written as an explicit try/except rather than `pytest.raises` + a labelling context
    # manager. The `_named` helper that used to wrap this could never fire (review finding
    # V5): a failing `pytest.raises` raises `_pytest.outcomes.Failed`, which is not an
    # `AssertionError` — it is not even an `Exception` — and `with A, B:` closes B before A
    # raises anyway. Its `# pragma: no cover` suppressed the always-zero branch that would
    # have shown it. Here the constructor's name reaches the failure message for real.
    for name, build in (
        ("_event_from_json", via_event_json),
        ("_window_override_from_json", via_override_json),
        ("_event_from_override", via_override_record),
    ):
        try:
            build(naive)
        except ValueError as exc:
            assert "naive" in str(exc), f"{name}: a different guard fired: {exc}"
        else:
            raise AssertionError(f"{name} accepted a naive timestamp")


def test_an_aware_but_non_utc_window_is_normalised_not_merely_accepted() -> None:
    """S2 — the guard checked AWARE where the field promises "timezone-aware UTC".

    `validate.py:898` reads `end.date()` straight off the value to apply a `through_date`
    waypoint, which is the UTC date only if `tzinfo` IS UTC. Measured:
    `2004-09-09T02:00:00+05:30` has `.date()` 2004-09-09 against a UTC date of 2004-09-08,
    and at the §2.1 waypoint that difference removed the event from EVERY field of
    `StoufferReport` — including `excluded_events`, the list that exists to make dropping
    visible.

    The oracle is the instant, not a re-typed expected string: the same moment written two
    ways must produce the same stored value.
    """
    same_instant_utc = "2004-09-08T20:30:00+00:00"
    same_instant_offset = "2004-09-09T02:00:00+05:30"

    def stored(text: str) -> datetime:
        registry = _registry_from_json(
            {
                "schema_version": 2,
                "events": [{**_JSON_EVENT, "windows": [[text, "2004-09-10T00:00:00+00:00"]]}],
            }
        )
        return registry.events[0].windows[0][0]

    assert stored(same_instant_offset) == stored(same_instant_utc)
    assert stored(same_instant_offset).tzinfo == timezone.utc
    assert stored(same_instant_offset).date() == date(2004, 9, 8)


def test_is_excluded_has_one_derivation_that_every_constructor_shares() -> None:
    """R1 — the invariant was stated once and implemented twice; one copy was unpinned.

    Flipping `==` to `!=` in `_parse_event_from_parts` failed 6 tests. The same flip in
    `_event_from_override` — the sole resolution route for events 25 and 351 — left the
    entire acquisition suite green, while against the committed override table it made BOTH
    `reproduce_stouffer_z` and `enrichment.from_event_registry` raise on those two rows.

    The oracle is the derivation itself, applied across every status, so a constructor that
    derived it differently could not agree with this by accident.
    """
    for status in sorted(_INCLUDE_VALUES):
        expected = status == "rejected"
        assert _is_excluded(cast(IncludeStatus, status)) is expected

    # Every constructor routes through it: same status in, same flag out.
    parsed = parse_registry_text(
        "9|x|2000-05-04 04:00:00|2000-05-04 04:19:59|1-sec|R|S|No, Redundant"
    ).events[0]
    injected = apply_window_overrides(
        EventRegistry(events=(), parse_errors=(ParseError(row_index=1, raw_num="9", message="b"),)),
        {
            9: WindowOverride(
                id=9,
                windows=parsed.windows,
                asterisk=False,
                description="d",
                resolution="1-sec",
                recipe="r",
                statistic="s",
                include_status="rejected",
                include_hedged=False,
            )
        },
    ).events[0]
    assert parsed.is_excluded is injected.is_excluded is True


def test_the_include_vocabulary_is_derived_from_its_type_not_re_typed() -> None:
    """R5 — `_INCLUDE_VALUES` re-typed `IncludeStatus`'s members on the adjacent line.

    Both JSON constructors launder their input through `cast(IncludeStatus, ...)`, which is
    what makes the runtime set load-bearing and what stops `mypy --strict` from checking it.
    Measured with the two hand-typed declarations: adding a fourth member left ruff, mypy and
    397 tests green, and then `_registry_from_json` refused the file `registry_to_json` had
    just written. `s1-hedged-include-verdict` is a filed reason that member may arrive.
    """
    assert _INCLUDE_VALUES == frozenset(get_args(IncludeStatus))
    assert len(_INCLUDE_VALUES) == 3


def test_each_document_refuses_the_other_document_s_schema_version(tmp_path: Path) -> None:
    """R3 — one frozenset gated two independently-incremented version namespaces.

    Measured: `load_window_overrides` accepted a table declaring version 2, and
    `_registry_from_json` accepted a sidecar declaring version 1 — a version the module's own
    comment establishes has never existed. The override table's schema moved four times on
    2026-09-09 and its next number is 2, which was already in the set, so the bump would have
    required no edit to the constant that records which versions are read.

    The sibling precedent this module cites twice (`gcam.py:361`) checks equality.
    """
    assert REGISTRY_SCHEMA_VERSION != OVERRIDES_SCHEMA_VERSION

    swapped = tmp_path / "swapped.json"
    swapped.write_text(json.dumps({"schema_version": REGISTRY_SCHEMA_VERSION, "overrides": []}))
    with pytest.raises(ValueError, match="schema_version"):
        load_window_overrides(swapped)

    with pytest.raises(ValueError, match="schema_version"):
        _registry_from_json({"schema_version": OVERRIDES_SCHEMA_VERSION, "events": []})

    # Each still reads its own, and the writer agrees with the reader.
    correct = tmp_path / "ok.json"
    correct.write_text(json.dumps({"schema_version": OVERRIDES_SCHEMA_VERSION, "overrides": []}))
    assert load_window_overrides(correct) == {}
    assert registry_to_json(EventRegistry(events=()))["schema_version"] == REGISTRY_SCHEMA_VERSION


def test_an_override_id_is_read_with_the_registry_s_own_num_grammar(tmp_path: Path) -> None:
    """R7 — the override's `id` was read with bare `int()`.

    `_maybe_int` — the reader this id is COMPARED against — was aligned to `_NUM_CELL_RE` by
    finding I5 the same day, and both operands of that comparison matter. A negative id is
    the sharp case: no `EventRecord` can hold one, so the repair silently never happens.
    """

    def load(raw_id: object) -> dict[int, WindowOverride]:
        path = tmp_path / f"o{abs(hash(repr(raw_id)))}.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": OVERRIDES_SCHEMA_VERSION,
                    "overrides": [
                        {
                            "id": raw_id,
                            "windows": [["2020-01-01T00:00:00+00:00", "2020-01-01T00:59:59+00:00"]],
                        }
                    ],
                }
            )
        )
        return load_window_overrides(path)

    for bad in (-1, -25, 25.9, True, "+25", "2_5"):
        with pytest.raises(ValueError):
            load(bad)

    assert list(load(25)) == [25]
    assert list(load("25")) == [25]
    # `_NUM_CELL_RE` is `^\d+$`, so 0 is grammatical and the two readers must agree on it —
    # the campaign showed `parsed_id < 0` could become `<= 0` with nothing failing.
    assert _parse_num_cell("0", 1)[0] == 0
    assert list(load(0)) == [0]


def test_the_pipe_delimited_parser_maps_every_column_to_the_right_field() -> None:
    """Mutation campaign — `cells[4]`, `cells[5]` and `cells[6]` could be transposed freely.

    Six mutants moved the Description, Resolution, Recipe and Statistic column indices and
    every one survived the whole `tests/acquisition` package: nothing checked that the
    pipe-delimited parser reads the columns the module docstring documents. That parser is
    the documented restore route for the real ~512-row registry (finding C7), and
    `validate.route_recipe(event.recipe)` selects which GCP analysis recipe an event gets —
    so a transposed Recipe column would silently re-route every event's analysis.

    One distinct sentinel per column, so any transposition fails rather than one chosen pair.
    """
    row = "|".join(
        [
            "25",
            "DESCRIPTION-CELL",
            "2000-05-04 04:00:00",
            "2000-05-04 04:19:59",
            "RESOLUTION-CELL",
            "RECIPE-CELL",
            "STATISTIC-CELL",
            "Yes, INCLUDE-NOTE",
        ]
    )
    (event,) = parse_registry_text(row, strict=True).events
    assert event.id == 25
    assert event.description == "DESCRIPTION-CELL"
    assert event.windows[0][0] == datetime(2000, 5, 4, 4, 0, 0, tzinfo=timezone.utc)
    assert event.windows[0][1] == datetime(2000, 5, 4, 4, 19, 59, tzinfo=timezone.utc)
    assert event.resolution == "RESOLUTION-CELL"
    assert event.recipe == "RECIPE-CELL"
    assert event.statistic == "STATISTIC-CELL"
    assert event.include_status == "accepted_with_note"
    assert event.include_note == "INCLUDE-NOTE"


def test_a_field_count_failure_reaches_parse_errors_in_both_parsers() -> None:
    """Mutation campaign — dropping `errors.append` in either lenient branch went unnoticed.

    Round 2's C7 test covers the lenient path for a row whose CONTENT fails to resolve.
    Neither parser had a test for the row-shape branch — wrong `<td>` count, wrong pipe
    count — so `errors.append(...)` could become `pass` in both and the suite stayed green.
    A dropped ParseError is the silent-loss direction: the row vanishes from both `events`
    and `parse_errors`, and §5.2's override repair is keyed on the latter.
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
    # A comment and a blank line first, so the physical LINE number (what this path records)
    # and the data-row ordinal differ. Without them the two are the same function on this
    # input and the assertion below could not tell them apart — review finding V3, against
    # a test written the day before, whose own comment cited finding S7's line/ordinal split.
    text = "\n".join(
        [
            "# a comment line",
            "",
            f"1|ok|2000-05-04 04:00:00|2000-05-04 04:19:59|{tail}",
            "2|too|few|cells",
        ]
    )
    from_text = parse_registry_text(text)
    assert [e.id for e in from_text.events] == [1]
    assert len(from_text.parse_errors) == 1
    assert from_text.parse_errors[0].raw_num == "2"
    # `row_index` is the physical LINE number on this path (finding S7) and is carried into
    # `StoufferReport.parse_errors`; the campaign showed the enumerate base was unpinned.
    assert from_text.parse_errors[0].row_index == 4

    cells = "<td>1-sec</td><td>R</td><td>S</td><td>Yes</td>"
    good = (
        "<tr><td>1</td><td>ok</td><td>2000-05-04 04:00:00</td>"
        f"<td>2000-05-04 04:19:59</td>{cells}</tr>"
    )
    short = "<tr><td>2</td><td>too</td><td>few</td></tr>"
    from_html = parse_registry_html(f'<table id="registry"><tbody>{good}{short}</tbody></table>')
    assert [e.id for e in from_html.events] == [1]
    assert len(from_html.parse_errors) == 1
    assert from_html.parse_errors[0].raw_num == "2"
    # On the HTML path the same field is the `<tbody>` row ordinal, not a line number.
    assert from_html.parse_errors[0].row_index == 2


def test_the_record_types_are_frozen() -> None:
    """Mutation campaign — `frozen=True` could be dropped on all four dataclasses.

    Nothing in the suite mutates a record, so unfreezing them broke no test. Immutability is
    the reason a parsed `EventRecord` can be handed to `validate`, `anomaly.enrichment` and a
    JSON writer without any of them defensively copying it.
    """
    window = (
        datetime(2000, 5, 4, 4, 0, 0, tzinfo=timezone.utc),
        datetime(2000, 5, 4, 4, 19, 59, tzinfo=timezone.utc),
    )
    event = EventRecord(
        id=1,
        asterisk=False,
        description="d",
        windows=(window,),
        resolution="1-sec",
        recipe="r",
        statistic="s",
        include_status="accepted",
        include_hedged=False,
        include_note=None,
        is_excluded=False,
    )
    for obj, field_name, value in (
        (event, "include_status", "rejected"),
        (EventRegistry(events=(event,)), "events", ()),
        (ParseError(row_index=1, raw_num="1", message="m"), "raw_num", "2"),
        (WindowOverride(id=1, windows=(window,)), "id", 2),
    ):
        with pytest.raises(AttributeError):
            setattr(obj, field_name, value)


def test_one_empty_begin_or_end_cell_is_refused_not_only_both() -> None:
    """Mutation campaign — `not begin_tokens or not end_tokens` could become `and`.

    Every fixture emptied both cells at once, so the disjunction never decided anything. With
    `and`, a row with a Begin and no End falls through to the count-mismatch guard, which is
    still an error — but the diagnostic then blames sub-token counts for a cell that is
    simply absent, and the guard nearest the defect stops firing.
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
    for begin, end in (("2000-05-04 04:00:00", ""), ("", "2000-05-04 04:19:59")):
        with pytest.raises(ValueError, match="Begin/End cells must be non-empty"):
            parse_registry_text(f"1|x|{begin}|{end}|{tail}", strict=True)


def test_a_br_in_a_non_window_cell_becomes_a_space() -> None:
    """Mutation campaign — `br.replace_with(" ")` could become `pass`.

    Every fixture put `<br>` only in Begin/End cells, which take a different code path
    (`_cell_subtokens`). The live page uses `<br/>` inside Resolution too —
    `docs/phase1_diagnostics.md` records `1-sec\n4-min knn smooth` and `1-sec\nEurope/US`
    among the nine surface forms — and without the replacement those two words run together.
    """
    cells = "<td>1-sec<br/>4-min knn smooth</td><td>R</td><td>S</td><td>Yes</td>"
    row = (
        "<tr><td>1</td><td>x</td><td>2000-05-04 04:00:00</td>"
        f"<td>2000-05-04 04:19:59</td>{cells}</tr>"
    )
    (event,) = parse_registry_html(f'<table id="registry"><tbody>{row}</tbody></table>').events
    assert event.resolution == "1-sec 4-min knn smooth"


def test_a_cleanly_parsed_override_warns_once_not_twice(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Mutation campaign — `seen_ids.add(event.id)` could become `pass`.

    `seen_ids` is not redundant, and the campaign's survivor says nothing proved that. Its
    only effect is which diagnostic fires: without it, an override for a cleanly-parsed row
    ALSO reaches the second loop and emits "no row with that id is present" about a row that
    is present. The count is the assertion — the wording is not pinned.
    """
    window = (
        datetime(1999, 4, 3, 20, 0, 0, tzinfo=timezone.utc),
        datetime(1999, 4, 3, 21, 0, 0, tzinfo=timezone.utc),
    )
    parsed = EventRecord(
        id=25,
        asterisk=False,
        description="parsed cleanly",
        windows=(window,),
        resolution="1-sec",
        recipe="r",
        statistic="s",
        include_status="accepted",
        include_hedged=False,
        include_note=None,
        is_excluded=False,
    )
    with caplog.at_level("WARNING", logger="gcpsig.acquisition.registry"):
        apply_window_overrides(
            EventRegistry(events=(parsed,)), {25: WindowOverride(id=25, windows=(window,))}
        )
    assert len(caplog.records) == 1


def test_load_event_registry_binds_its_default_overrides_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """V1 — nothing drove the signature default, from any cwd.

    `test_load_event_registry_applies_overrides_by_default` is named for the default and
    passes `overrides_path` explicitly, so the default was never bound; the repo-anchoring
    test checks the CONSTANT is absolute but never asks whether `load_event_registry` reads
    it, and its cwd demonstration passes the same absolute `Path` twice, which is true for
    every implementation. Measured: changing the signature default to `None` left all 3,116
    tests in the project green.

    That default is the §5.2 repair route for events 25 and 351, both accepted — one a
    31-day window, one eleven windows — feeding the §11 Stouffer-Z gate. This test binds it
    by omission, and does so from a directory that is not the repo root, so the constant's
    repo-anchoring is exercised through the function rather than asserted about the string.
    """
    payload = {
        "schema_version": REGISTRY_SCHEMA_VERSION,
        "events": [],
        "parse_errors": [
            {"row_index": 25, "raw_num": "25", "message": "bespoke Begin cell"},
            {"row_index": 351, "raw_num": "351", "message": "bespoke Begin cell"},
        ],
    }
    json_path = tmp_path / "registry.json"
    json_path.write_text(json.dumps(payload))

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    loaded = load_event_registry(json_path)  # no overrides_path — the point of the test

    assert [e.id for e in loaded.events] == [25, 351]
    assert loaded.parse_errors == ()
    pray = loaded.by_id(25)
    assert pray is not None
    assert pray.description == "Pray for Peace"
    new_reality = loaded.by_id(351)
    assert new_reality is not None
    assert len(new_reality.windows) == 11


def test_two_failed_rows_sharing_an_id_are_refused_not_half_repaired() -> None:
    """L1 — the fourth quadrant. K6 counted parsed collisions, I3 added the cross-stage one.

    Neither counted collisions among the FAILED rows. `_maybe_int` deliberately maps both
    `25` and `25*` to id 25 — the mapping finding I5 pinned, and the premise K6 argues from
    — so one override repaired one of the two rows and `filtered_errors` then struck BOTH
    failures from the record. Measured against the committed override for 25: one event out,
    `parse_errors=()`, one source row never repaired and no outstanding failure reported.

    That is I3's own defect one stage over, and both quantities are reported —
    `len(events)` feeds the §11 Stouffer-Z gate and `parse_errors` is carried into
    `StoufferReport`.
    """
    overrides = load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)
    two_failures = EventRegistry(
        events=(),
        parse_errors=(
            ParseError(row_index=25, raw_num="25", message="(DST) annotation"),
            ParseError(row_index=26, raw_num="25*", message="(DST), post-hoc row"),
        ),
    )
    with pytest.raises(ValueError, match="ambiguous"):
        apply_window_overrides(two_failures, {25: overrides[25]})

    # One failure is the intended §5.2 route and must still repair.
    one_failure = EventRegistry(
        events=(), parse_errors=(ParseError(row_index=25, raw_num="25", message="(DST)"),)
    )
    repaired = apply_window_overrides(one_failure, {25: overrides[25]})
    assert [e.id for e in repaired.events] == [25]
    assert repaired.parse_errors == ()


def test_minute_and_second_get_the_same_located_diagnostic_as_hour() -> None:
    r"""L7 — `_TIME_OF_DAY_RE` admits `\d{1,2}:\d{2}:\d{2}`, so all three can exceed range.

    Only `hour` was checked. The hour test's own docstring argues why that matters —
    loosening it "is replaced by `datetime.replace`'s own 'hour must be in 0..23', losing the
    line number and the sub-token" — and the loss was unmitigated for the two siblings. The
    resulting string is what `ParseError.message` carries into `StoufferReport`, which is
    what an operator reads to decide whether an override entry is owed.
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"
    for token, field in (("24:30:00", "hour"), ("12:99:00", "minute"), ("12:00:99", "second")):
        line = f"48|x|2000-05-04 04:00:00; {token}|2000-05-04 04:19:59; 04:20:00|{tail}"
        (error,) = parse_registry_text(line).parse_errors
        assert error.message == (f"line 1: Begin sub-token '{token}' has out-of-range {field}"), (
            f"{field} lost its located diagnostic"
        )

    # The legal boundaries all still resolve.
    legal = f"48|x|2000-05-04 04:00:00; 23:59:59|2000-05-04 04:19:59; 23:59:59|{tail}"
    assert len(parse_registry_text(legal, strict=True).events) == 1


def test_a_hedged_yes_is_an_acceptance_with_a_note() -> None:
    """§4.2 as amended 2026-12-05: a hedged `Yes?` is an acceptance with a note.

    The oracle is the amendment's text: a `Yes?` is admitted as `Yes` is, its comment is its
    note, or the token `Yes?` where it has none, and the hedge stays on the record. Until the
    amendment a bare `Yes?` read as a plain acceptance with no note (the routing was the open
    question `s1-hedged-include-verdict`; the `?` itself was kept from 2026-09-10).
    """
    tail = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight"

    def parsed(include: str) -> EventRecord:
        line = f"1|x|2000-05-04 04:00:00|2000-05-04 04:19:59|{tail}|{include}"
        return parse_registry_text(line, strict=True).events[0]

    plain, bare, commented = parsed("Yes"), parsed("Yes?"), parsed("Yes? Post Facto Analysis")
    assert (plain.include_status, plain.include_note, plain.include_hedged) == (
        "accepted",
        None,
        False,
    )
    assert (bare.include_status, bare.include_note, bare.include_hedged) == (
        "accepted_with_note",
        "Yes?",
        True,
    )
    assert (commented.include_status, commented.include_note, commented.include_hedged) == (
        "accepted_with_note",
        "Post Facto Analysis",
        True,
    )
    # Admitted as `Yes` is: no hedge excludes an event.
    assert plain.is_excluded is bare.is_excluded is commented.is_excluded is False
    # A trailing delimiter is no comment.
    assert parsed("Yes?.").include_note == "Yes?"
    assert parsed("No, Redundant").include_hedged is False

    # It survives the sidecar round trip, and the record it gives is a consistent one.
    registry = EventRegistry(events=(bare,))
    back = _registry_from_json(registry_to_json(registry)).events[0]
    assert (back.include_status, back.include_note, back.include_hedged) == (
        "accepted_with_note",
        "Yes?",
        True,
    )


def _include_before_2026_12_05(cell: str, line_no: int) -> tuple[str, str | None, bool]:
    """The Include parser as it stood before amendment 2026-12-05, kept verbatim as the oracle."""
    s = cell.strip()
    match = registry_module._INCLUDE_RE.match(s)
    if match is None:
        raise ValueError(f"line {line_no}: cannot parse Include cell {cell!r}")
    verdict = match.group("verdict")
    note_raw = match.group("note")
    note = note_raw.strip() if note_raw is not None else None
    if note == "":
        note = None
    hedged = verdict == "Yes?"
    if verdict.startswith("No"):
        return ("rejected", note, hedged)
    if note is None:
        return ("accepted", None, hedged)
    return ("accepted_with_note", note, hedged)


def _parse_before_and_after(
    monkeypatch: pytest.MonkeyPatch, html: str
) -> tuple[dict[str, object], dict[str, object]]:
    after = registry_to_json(parse_registry_html(html))
    with monkeypatch.context() as m:
        m.setattr(registry_module, "_parse_include", _include_before_2026_12_05)
        before = registry_to_json(parse_registry_html(html))
    return before, after


def test_the_amendment_moves_only_a_bare_hedged_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Amendment 2026-12-05 changes the parse of a bare `Yes?` and of nothing else.

    The oracle is the pre-amendment parser, verbatim. Every Include form the grammar admits
    parses identically under both, except a bare `Yes?`; the committed fixture, whose one
    hedged row carries a comment, parses identically as a whole.
    """
    forms = ["Yes", "Yes.", "Yes ,;:. ", "Yes, Bad data period", "No", "No, Redundant", "Yes?"]
    forms += ["Yes? Post Facto Analysis", "Yes?.", "No pe"]
    moved = [
        f for f in forms if registry_module._parse_include(f, 1) != _include_before_2026_12_05(f, 1)
    ]
    assert moved == ["Yes?", "Yes?."]

    html = (Path(__file__).resolve().parents[1] / "fixtures" / "registry_sample.html").read_text()
    before, after = _parse_before_and_after(monkeypatch, html)
    assert before == after


_SNAPSHOT = (
    Path(__file__).resolve().parents[2] / "data" / "registry" / "pred_formal_2026-09-26.html"
)


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_the_amendment_changes_no_record_of_the_pinned_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Amendment 2026-12-05's claim on the snapshot the analysis reads: no record changes.

    Its one hedged row is #17, which carries a comment, so it read as an acceptance with a note
    before the amendment. The oracle is the pre-amendment parser on the same bytes.
    """
    html = _SNAPSHOT.read_text(errors="replace")
    before, after = _parse_before_and_after(monkeypatch, html)
    assert before == after
    events = parse_registry_html(html).events
    hedged = [(e.id, e.include_status, e.include_note) for e in events if e.include_hedged]
    assert hedged == [(17, "accepted_with_note", "Post Facto Analysis")]


def test_the_committed_fixture_is_the_source_of_the_hedged_verdict() -> None:
    """§2.8 — the pattern is exercised against the real scraped document, not a fixture
    written in the shape it expects.

    The 2026-05-05 scrape is the only evidence that `Yes?` occurs at all, and
    `docs/phase1_diagnostics.md` item 8 names `Yes? Post Facto Analysis` independently of
    this parser. Exactly one of the eleven committed rows carries it.
    """
    html = (Path(__file__).resolve().parents[1] / "fixtures" / "registry_sample.html").read_text()
    assert "Yes?" in html, "the fixture is the evidence; without it this flag has no source"
    events = parse_registry_html(html).events
    hedged = [e.id for e in events if e.include_hedged]
    assert hedged == [17], f"expected exactly event 17 hedged, got {hedged}"
    assert len(events) == 11


def test_the_acquisition_export_roster_does_not_drift() -> None:
    """K8 — the drift guard existed for one package and `acquisition` was not it.

    `tests/audit/test_commitment_registry.py` asserts `set(__all__) == set(_EXPORTS)` for
    `gcpsig.audit`, with the docstring "`__all__` is written out for ruff's re-export
    analysis, so a test closes the drift". The rule was written once and applied to one
    package; `registry.py` contributes 11 of `acquisition`'s 27 exports and had no such
    guard. Nothing is wrong today — this keeps it that way.

    GENERALISED 2026-09-12 (the l2/ chunk-2 reuse lens, R6). Applying the rule a second time
    was the finding restated rather than closed: sixteen lazy packages still had no guard,
    including `study2.gdelt.l2`. `tests/audit/test_lazy_export_rosters.py` now discovers every
    package defining `_EXPORTS` and asserts both directions plus name resolution. This stays
    as `acquisition`'s own instance.
    """
    import gcpsig.acquisition as package

    assert set(package.__all__) == set(package._EXPORTS)
    for name in package.__all__:
        assert getattr(package, name) is not None, f"{name} does not resolve"


# ---------------------------------------------------------------------------
# Rewrites of a cleanly parsed row (§5.2 as amended 2026-10-08, sixth entry)
# ---------------------------------------------------------------------------

_UTC = timezone.utc


def _parsed_223() -> EventRecord:
    """Event 223 as the parser reads its row: one window, Begin to End."""
    return EventRecord(
        id=223,
        asterisk=False,
        description="TM Flyer Aggregation",
        windows=(
            (
                datetime(2006, 7, 29, 12, 30, tzinfo=_UTC),
                datetime(2006, 9, 9, 23, 29, 59, tzinfo=_UTC),
            ),
        ),
        resolution="1-sec",
        recipe="12:30-13:30, 22:30-23:30 on 7 Saturdays",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def _committed_overrides() -> dict[int, WindowOverride]:
    return load_window_overrides(DEFAULT_WINDOW_OVERRIDES_PATH)


class TestRewritesOfAParsedRow:
    """A rewrite replaces the windows of the row it transcribed, and nothing else.

    The K1 defect this guards against: an override that rewrote a cleanly parsed #25 to 719x
    its window, with no diagnostic. A rewrite therefore names the windows the row parsed to,
    and refuses when the row no longer parses to them.
    """

    def test_the_committed_rewrite_replaces_only_the_windows(self) -> None:
        parsed = _parsed_223()
        out = apply_window_overrides(EventRegistry(events=(parsed,)), _committed_overrides())
        (event,) = out.events
        assert len(event.windows) == 14
        assert {start.strftime("%A") for start, _ in event.windows} == {"Saturday"}
        assert all((end - start).total_seconds() + 1 == 3600 for start, end in event.windows)
        assert replace(event, windows=parsed.windows) == parsed

    def test_a_row_that_parses_differently_refuses_the_rewrite(self) -> None:
        changed = replace(
            _parsed_223(),
            windows=(
                (
                    datetime(2006, 7, 29, 12, 30, tzinfo=_UTC),
                    datetime(2006, 9, 16, 23, 29, 59, tzinfo=_UTC),
                ),
            ),
        )
        with pytest.raises(ValueError):
            apply_window_overrides(EventRegistry(events=(changed,)), _committed_overrides())

    def test_a_rewrite_may_not_change_another_field(self) -> None:
        relabelled = replace(_parsed_223(), recipe="Stouffer Z Meanshift")
        with pytest.raises(ValueError):
            apply_window_overrides(EventRegistry(events=(relabelled,)), _committed_overrides())

    def test_a_rewrite_whose_row_did_not_parse_is_refused(self) -> None:
        failed = EventRegistry(
            events=(),
            parse_errors=(ParseError(row_index=223, raw_num="223", message="unparseable"),),
        )
        with pytest.raises(ValueError):
            apply_window_overrides(failed, _committed_overrides())

    def test_a_rewrite_without_a_rationale_is_refused(self) -> None:
        override = replace(_committed_overrides()[223], rationale="  ")
        with pytest.raises(ValueError):
            apply_window_overrides(EventRegistry(events=(_parsed_223(),)), {223: override})

    def test_a_repair_entry_still_skips_a_cleanly_parsed_row(self) -> None:
        """K1 stands: without ``replaces_parsed_windows`` a parsed row is left alone."""
        repair = replace(_committed_overrides()[223], replaces_parsed_windows=None)
        out = apply_window_overrides(EventRegistry(events=(_parsed_223(),)), {223: repair})
        assert out.events == (_parsed_223(),)


@pytest.mark.parametrize("event_id", [72, 223, 274])
def test_the_committed_entries_transcribe_their_own_row(event_id: int) -> None:
    """Oracle: each row's own text, re-derived here independently of the committed windows.

    #72's cells read "2001-04-01 14:00:00 02, 04, 08, 13" to "2001-04-01 14:59:59 02, 04,
    08, 13"; #223's Recipe "12:30-13:30, 22:30-23:30 on 7 Saturdays" between its Begin and
    End; #274's "15:45-16:25 on 7 days". For the two rewrites the schedule must also reproduce
    the row's Begin and End exactly, which is what makes the Recipe-cell reading the row's.
    """
    one_second = timedelta(seconds=1)
    if event_id == 72:
        days = [datetime(2001, 4, d, tzinfo=_UTC) for d in (1, 2, 4, 8, 13)]
        expected = [(d.replace(hour=14), d.replace(hour=15) - one_second) for d in days]
    elif event_id == 223:
        saturdays = [datetime(2006, 7, 29, tzinfo=_UTC) + timedelta(weeks=k) for k in range(7)]
        expected = [
            (
                d + timedelta(hours=h, minutes=30),
                d + timedelta(hours=h + 1, minutes=30) - one_second,
            )
            for d in saturdays
            for h in (12, 22)
        ]
    else:
        days = [datetime(2008, 9, 14, tzinfo=_UTC) + timedelta(days=k) for k in range(7)]
        expected = [
            (d + timedelta(hours=15, minutes=45), d + timedelta(hours=16, minutes=25) - one_second)
            for d in days
        ]
    override = _committed_overrides()[event_id]
    assert list(override.windows) == expected
    if override.replaces_parsed_windows is not None:
        ((begin, end),) = override.replaces_parsed_windows
        assert (expected[0][0], expected[-1][1]) == (begin, end)


#: The four entries corrected from GCP's event pages (amendment 2026-11-13, fourth entry). Oracle:
#: each registry row's Begin and End cells as the 2026-09-26 snapshot writes them, and the date
#: each event's page gives (``docs/phase1_diagnostics.md`` 2026-11-13), copied here by hand.
_PAGE_CORRECTED = {
    350: (
        ("2006-11-04 12:00:00", "2006-11-04 19:59:59"),
        date(2010, 11, 3),
        "Election 2010 Results",
    ),
    392: (
        ("2011-09-22 00:00:00", "2011-09-21 05:59:59"),
        date(2011, 9, 22),
        "Troy Davis Execution",
    ),
    488: (
        ("2014-09-22 14:00:00", "2014-09-22 19:59:59"),
        date(2014, 10, 22),
        "Ottowa Terror Shooting",
    ),
    505: (
        ("2015-05-18 00:00:00", "2015-05-18 07:59:59"),
        date(2015, 6, 18),
        "Charleston Hate Crime",
    ),
}


def _cell(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=_UTC)


@pytest.mark.parametrize("event_id", sorted(_PAGE_CORRECTED))
def test_a_page_corrected_entry_keeps_the_rows_times_and_takes_the_pages_date(
    event_id: int,
) -> None:
    """Each keeps its row's times of day and changes only the date, to the page's. A rewrite
    also declares the window the row parses to, Begin to End; #392's row does not parse, its End
    lying before its Begin, so its entry is a repair and declares none."""
    (begin_cell, end_cell), page_date, _ = _PAGE_CORRECTED[event_id]
    override = _committed_overrides()[event_id]
    ((start, end),) = override.windows
    assert (start.date(), end.date()) == (page_date, page_date)
    assert (start.timetz(), end.timetz()) == (_cell(begin_cell).timetz(), _cell(end_cell).timetz())
    if event_id == 392:
        assert override.replaces_parsed_windows is None
        assert _cell(end_cell) < _cell(begin_cell)
    else:
        assert override.replaces_parsed_windows == ((_cell(begin_cell), _cell(end_cell)),)
    assert re.search(r"https://global-mind\.org/\S+\.html", override.rationale)
    assert re.search(r"sha256 [0-9a-f]{64}\b", override.rationale)


@pytest.mark.parametrize("event_id", [350, 488, 505])
def test_a_page_corrected_rewrite_moves_the_parsed_rows_window_and_nothing_else(
    event_id: int,
) -> None:
    """Through the real entry point: the parsed row, as the snapshot's cells give it, comes back
    with the page's window and every other field unchanged."""
    (begin_cell, end_cell), page_date, description = _PAGE_CORRECTED[event_id]
    parsed = EventRecord(
        id=event_id,
        asterisk=False,
        description=description,
        windows=((_cell(begin_cell), _cell(end_cell)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )
    (out,) = apply_window_overrides(EventRegistry(events=(parsed,)), _committed_overrides()).events
    assert out.windows[0][0].date() == page_date
    assert replace(out, windows=parsed.windows) == parsed


# ---------------------------------------------------------------------------
# Bare times take the most recent date, and roll past midnight (§5.2, 2026-10-08 seventh)
# ---------------------------------------------------------------------------

_TAIL = "1-sec|Stouffer Z Meanshift|Chisquare 600 df weight|Yes"


def _windows_of(row: str) -> list[tuple[str, str]]:
    (event,) = parse_registry_text(row).events
    return [(a.strftime("%m-%d %H:%M:%S"), b.strftime("%m-%d %H:%M:%S")) for a, b in event.windows]


def test_a_bare_time_takes_the_date_of_the_most_recent_dated_token() -> None:
    """#96's row, verbatim. Oracle: the row lists its windows in time order.

    Anchored on the first date, windows 3-5 fell on 9 December, before window 1 and five days
    early, with no error. Anchored on the most recent date they fall on 14 December, after
    window 2, and every window follows the one before it.
    """
    begin = "2001-12-09 18:15:00; 2001-12-14 00:06:00; 04:35:00; 05:03:00; 09:10:00"
    end = "2001-12-09 22:14:59; 2001-12-14 04:05:59; 08:34:59; 09:02:59; 13:09:59"
    windows = _windows_of(f"96|Astrological Moments|{begin}|{end}|{_TAIL}")
    assert windows == [
        ("12-09 18:15:00", "12-09 22:14:59"),
        ("12-14 00:06:00", "12-14 04:05:59"),
        ("12-14 04:35:00", "12-14 08:34:59"),
        ("12-14 05:03:00", "12-14 09:02:59"),
        ("12-14 09:10:00", "12-14 13:09:59"),
    ]


def test_a_bare_time_before_its_predecessor_rolls_past_midnight() -> None:
    """The I2 shape: #48's epochs with one straddling midnight is a 20-minute window, not -85,201 s."""
    row = f"48|Healing|2000-05-04 04:00:00; +23:50:00|2000-05-04 04:19:59; +00:09:59|{_TAIL}"
    assert _windows_of(row) == [
        ("05-04 04:00:00", "05-04 04:19:59"),
        ("05-04 23:50:00", "05-05 00:09:59"),
    ]


def test_a_chain_crossing_midnight_twice_keeps_rolling() -> None:
    """Each bare time is placed on the first day it is not earlier than the token before it."""
    begin = "2000-05-04 23:00:00; +00:30:00; +23:30:00; +00:20:00"
    end = "2000-05-04 23:09:59; +00:39:59; +23:39:59; +00:29:59"
    assert [w[0] for w in _windows_of(f"7|Twice|{begin}|{end}|{_TAIL}")] == [
        "05-04 23:00:00",
        "05-05 00:30:00",
        "05-05 23:30:00",
        "05-06 00:20:00",
    ]


def test_ordinary_continuations_are_unchanged() -> None:
    """#48 as registered: three epochs on one day, no roll."""
    begin = "2000-05-04 04:00:00; +12:00:00; +19:00:00"
    end = "2000-05-04 04:19:59; +12:19:59; +19:19:59"
    assert [w[0] for w in _windows_of(f"48|Healing|{begin}|{end}|{_TAIL}")] == [
        "05-04 04:00:00",
        "05-04 12:00:00",
        "05-04 19:00:00",
    ]


def test_after_a_backwards_datetime_a_bare_time_takes_that_datetime_s_date() -> None:
    """The rule is the MOST RECENT dated token, not merely "never earlier than the one before".

    On a chronological row the two coincide, since rolling forward lands on the same day. They
    part only when an absolute datetime steps backwards: the bare time then takes that earlier
    date (14 -> 9 December here), where first-token anchoring kept the 14th.
    """
    begin = "2001-12-14 10:00:00; 2001-12-09 08:00:00; 09:00:00"
    end = "2001-12-14 10:59:59; 2001-12-09 08:59:59; 09:59:59"
    assert [w[0] for w in _windows_of(f"5|Backwards anchor|{begin}|{end}|{_TAIL}")] == [
        "12-14 10:00:00",
        "12-09 08:00:00",
        "12-09 09:00:00",
    ]
