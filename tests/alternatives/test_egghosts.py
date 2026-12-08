"""The egg-host table's parser and the periods built from it.

Oracles, by part:

- **The parser**: rows copied from GCP's ``markers.xml`` of 2026-11-20 (the host's name replaced),
  read field by field against the text written here.
- **The periods**: hand-worked periods for a small mapping in the real file's shape, and the
  rules ``gcpsig.alternatives.egghosts`` states (default, override, alias, uncertain site,
  succession, overlap), each through :func:`build_periods`.
- **The real mapping**: its snapshot hash against the provenance record's, and its families
  against §6.9.1's.
"""

from __future__ import annotations

import csv
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gcpsig.alternatives import egghosts as eh

REPO = Path(__file__).resolve().parents[2]
HOST = "A. Host"

# Six markers in GCP's format, their fields as the snapshot has them but for the host's name.
MARKERS = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>

<markers>

<marker>
<number>1</number>
<id>1-ETH</id>
<device>MINDSONG>TrueRNG 20200125</device>
<lat>40.364</lat>
<lng>-74.656</lng>
<state>Princeton, NJ, USA</state>
<contact>{HOST}</contact>
<start>1998-08-02</start>
<comments>was PEAR to 010810, Mindsong to 200125</comments>
</marker>

<marker>
<number>5</number>
<id>33</id>
<device>PEAR</device>
<lat>35.989</lat>
<lng>-84.225</lng>
<state>USA Knoxville, TN, USA</state>
<contact>{HOST}</contact>
<start>1998-08-26</start>
<end>XXXX-XX-XX</end>
<comments>OFF; Packets offtime</comments>
</marker>

<marker>
<number>32</number>
<id>142-ETH</id>
<device>MINDSONG Debian to Win XP</device>
<lat>55.44</lat>
<lng>12.529</lng>
<state>Soeborg to Valby, Denmark</state>
<contact>{HOST}</contact>
<start>2005-02-28, was 2000-09-25</start>
<comments>was 55.733, 12.666</comments>
</marker>

<marker>
<number>41</number>
<id>2006-ETH</id>
<device>ORION Win 2K</device>
<lat>51.5</lat>
<lng>-0.116</lng>
<state>London, England, UK</state>
<contact>{HOST}</contact>
<start>2001-05-25</start>
<comments>Transfer to 98</comments>
</marker>

<marker>
<number>97</number>
<id>2006-ETH</id>
<device>ORION Windows 2000?</device>
<lat>53.682</lat>
<lng>-2.165</lng>
<state>Rochdale, England, UK</state>
<contact>{HOST}</contact>
<start>2006-03-15</start>
<comments>was 41</comments>
</marker>

<marker>
<number>139</number>
<id>3066-ETH</id>
<device>TrueRNG, was Orion, Raspbian</device>
<lat>40.495</lat>
<lng>-3.621</lng>
<state>Madrid, Spain</state>
<contact>{HOST}</contact>
<start>2013-06-04</start>
<comments>Was 1066 in Seville</comments>
</marker>

</markers>
"""

KEYWORDS = (
    ("PEAR", "PEAR_portable"),
    ("MINDSONG", "Mindsong"),
    ("ORION", "Orion"),
    ("ARANEUS", "other"),
    ("TRUERNG", "other"),
)


def _utc(
    year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


#: A mapping as the tests write it: row index → (site ID, periods, basis).
Written = dict[int, tuple[str, list[dict[str, object]], str]]


def _mapping(rows: Written) -> eh.FamilyMapping:
    return eh.FamilyMapping(
        snapshot_sha256="",
        keywords=KEYWORDS,
        rows={i: tuple(periods) for i, (_, periods, _) in rows.items()},
        site_ids={i: site for i, (site, _, _) in rows.items()},
        bases={i: basis for i, (_, _, basis) in rows.items()},
    )


MAPPED: Written = {
    1: (
        "1-ETH",
        [
            {"family": "PEAR_portable", "from": "1998-08-02", "to": "2001-08-10"},
            {"family": "Mindsong", "from": "2001-08-10", "to": "2020-01-25"},
            {"family": "other", "from": "2020-01-25"},
        ],
        "was PEAR to 010810, Mindsong to 200125",
    ),
    3: (
        "142-ETH",
        [
            {
                "family": "Mindsong",
                "from": "2000-09-25",
                "to": "2005-02-28",
                "lat": 55.733,
                "lon": 12.666,
            },
            {"family": "Mindsong", "from": "2005-02-28"},
            {"egg": 9142, "family": "Mindsong", "site": "uncertain"},
        ],
        "was 55.733, 12.666",
    ),
}


def test_the_parser_reads_every_field_as_written_and_not_the_host() -> None:
    rows = eh.parse_markers(MARKERS)
    assert [r.index for r in rows] == [1, 2, 3, 4, 5, 6]
    first = rows[0]
    assert (first.number, first.site_id, first.egg_id) == ("1", "1-ETH", 1)
    assert first.device == "MINDSONG>TrueRNG 20200125"
    assert (first.latitude, first.longitude) == (40.364, -74.656)
    assert (first.start, first.end) == ("1998-08-02", "")
    assert first.comments == "was PEAR to 010810, Mindsong to 200125"
    assert (rows[1].site_id, rows[1].egg_id, rows[1].end) == ("33", 33, "XXXX-XX-XX")
    assert rows[2].start == "2005-02-28, was 2000-09-25"
    assert rows[2].location == "Soeborg to Valby, Denmark"
    # GCP's number repeats in the real file; the row's position is the key.
    assert [r.egg_id for r in rows[3:5]] == [2006, 2006]
    assert all(HOST not in repr(r) for r in rows)


@pytest.mark.parametrize(
    "broken",
    [
        "<marker><id>1</id></marker>",
        MARKERS.replace("<lat>40.364</lat>", "<lat>north</lat>"),
        MARKERS.replace("<lat>40.364</lat>", "<lat>140.364</lat>"),
        MARKERS.replace("<device>PEAR</device>", "<device></device>"),
    ],
)
def test_the_parser_refuses_a_document_or_a_marker_it_cannot_read(broken: str) -> None:
    with pytest.raises(ValueError):
        eh.parse_markers(broken)


@pytest.mark.parametrize(
    ("site_id", "egg"),
    [("1245-ETH", 1245), ("33", 33), ("114-DD", 114), ("2027-PPP", 2027), (" 7 ", 7)],
)
def test_an_egg_number_is_the_site_id_without_its_connection(site_id: str, egg: int) -> None:
    assert eh.egg_number(site_id) == egg


@pytest.mark.parametrize("site_id", ["", "ETH-12", "12-", "1a"])
def test_a_site_id_that_is_not_a_number_is_refused(site_id: str) -> None:
    with pytest.raises(ValueError):
        eh.egg_number(site_id)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2005-02-28, was 2000-09-25", _utc(2005, 2, 28)),
        ("2006-10-25 (orig 2003-09-01)", _utc(2006, 10, 25)),
        ("2012-04-09,", _utc(2012, 4, 9)),
        ("XXXX-00-00 then 2003-02-03", _utc(2003, 2, 3)),
        ("2001-02-30, was 2001-02-03", _utc(2001, 2, 3)),
        ("XXXX-XX-XX", None),
        ("2009-??-??", None),
        ("2011-05?", None),
        ("late 2010, early 2011", None),
        ("2001-02-30", None),
        ("", None),
    ],
)
def test_a_date_is_the_first_real_iso_date_in_the_field(
    text: str, expected: datetime | None
) -> None:
    assert eh.first_iso_date(text) == expected


@pytest.mark.parametrize(
    ("device", "family"),
    [
        ("MINDSONG>TrueRNG 20200125", "Mindsong"),
        ("ORION was MINDSONG to 030620 Win ME", "Orion"),
        ("TrueRNG, was Orion, Raspbian", "other"),
        ("Araneus Alea 1, Linux", "other"),
        ("PEAR Linux", "PEAR_portable"),
        ("Orion, Windows 7", "Orion"),
    ],
)
def test_the_family_is_the_earliest_keyword_in_the_device(device: str, family: str) -> None:
    assert eh.keyword_family(device, KEYWORDS) == family


def test_a_device_no_keyword_names_is_refused() -> None:
    with pytest.raises(ValueError):
        eh.keyword_family("Quantis USB", KEYWORDS)


def test_periods_by_default_by_mapping_by_alias_and_by_succession() -> None:
    periods = eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED))
    got = {(p.egg_id, p.valid_from, p.valid_to, p.family, p.latitude, p.row) for p in periods}
    assert got == {
        # Row 1, mapped: three devices on one site.
        (1, _utc(1998, 8, 2), _utc(2001, 8, 10), "PEAR_portable", 40.364, 1),
        (1, _utc(2001, 8, 10), _utc(2020, 1, 25), "Mindsong", 40.364, 1),
        (1, _utc(2020, 1, 25), None, "other", 40.364, 1),
        # Row 2, by default: its end "XXXX-XX-XX" is no date, so the period is open.
        (33, _utc(1998, 8, 26), None, "PEAR_portable", 35.989, 2),
        # Row 3, mapped: two sites, and an alias whose site is uncertain.
        (142, _utc(2000, 9, 25), _utc(2005, 2, 28), "Mindsong", 55.733, 3),
        (142, _utc(2005, 2, 28), None, "Mindsong", 55.44, 3),
        (9142, None, None, "Mindsong", None, 3),
        # Rows 4 and 5, by default and one egg ID: the later row ends the earlier.
        (2006, _utc(2001, 5, 25), _utc(2006, 3, 15), "Orion", 51.5, 4),
        (2006, _utc(2006, 3, 15), None, "Orion", 53.682, 5),
        # Row 6, by default: TrueRNG is named first.
        (3066, _utc(2013, 6, 4), None, "other", 40.495, 6),
    }
    assert {p.basis for p in periods if p.row in (2, 4, 5, 6)} == {"keyword"}
    assert {p.basis for p in periods if p.row == 3} == {"was 55.733, 12.666"}


def test_overlapping_periods_of_one_egg_are_refused() -> None:
    rows = eh.parse_markers(MARKERS)
    # Row 4 closed after row 5 begins: succession cannot cut a closed period, so they overlap.
    closed: Written = {
        4: ("2006-ETH", [{"family": "Orion", "from": "2001-05-25", "to": "2007-01-01"}], "x")
    }
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping(closed))
    # And one row's own periods.
    twice: Written = {
        6: (
            "3066-ETH",
            [
                {"family": "other", "from": "2013-06-04", "to": "2014-01-01"},
                {"family": "Orion", "from": "2013-12-01"},
            ],
            "x",
        )
    }
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping(twice))


def test_two_rows_opening_one_egg_at_one_instant_are_refused_in_either_file_order() -> None:
    """Round 8, I2. Oracle: §6.9.1's file holds "one row per egg ID per device-and-site period",
    so two rows that open one egg's periods at the same instant give it two sites at once, and
    nothing in the table says which holds. Until 2026-12-08 succession cut the row earlier in the
    file to a period of no length and the later one took the egg, the file's order deciding. Rows
    4 and 5 are egg 2006's (London, then Rochdale); each order of the two in the file is tried."""
    rows = eh.parse_markers(MARKERS)
    swapped = [replace(r, index={4: 5, 5: 4}.get(r.index, r.index)) for r in rows]
    assert [r.location for r in swapped if r.index == 4] == ["Rochdale, England, UK"]
    for table, later in ((rows, 5), (swapped, 4)):
        same: Written = {later: ("2006-ETH", [{"family": "Orion", "from": "2001-05-25"}], "x")}
        with pytest.raises(ValueError):
            eh.build_periods(table, _mapping(same))
    # A day apart, succession closes the earlier period where the later begins.
    after: Written = {5: ("2006-ETH", [{"family": "Orion", "from": "2001-05-26"}], "x")}
    periods = [p for p in eh.build_periods(rows, _mapping(after)) if p.egg_id == 2006]
    assert [(p.row, p.valid_from, p.valid_to) for p in periods] == [
        (4, _utc(2001, 5, 25), _utc(2001, 5, 26)),
        (5, _utc(2001, 5, 26), None),
    ]


def test_a_mapping_that_names_the_wrong_row_or_ends_a_period_early_is_refused() -> None:
    rows = eh.parse_markers(MARKERS)
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping({2: ("1-ETH", [{"family": "Orion"}], "x")}))
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping({7: ("1-ETH", [{"family": "Orion"}], "x")}))
    early: Written = {
        6: ("3066-ETH", [{"family": "other", "from": "2013-06-04", "to": "2013-06-04"}], "x")
    }
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping(early))
    # A later row with no start cannot succeed the earlier one.
    unstarted: Written = {5: ("2006-ETH", [{"family": "Orion"}], "x")}
    with pytest.raises(ValueError):
        eh.build_periods(rows, _mapping(unstarted))


def test_the_family_lookup_reads_the_period_at_the_time_and_other_outside_any() -> None:
    family = eh.family_of(eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED)))
    assert family(1, _utc(2001, 8, 9, 23, 59, 59)) == "PEAR_portable"
    assert family(1, _utc(2001, 8, 10)) == "Mindsong"
    # A naive time is UTC, as the archive's are.
    assert family(1, datetime(2001, 8, 10)) == "Mindsong"
    assert family(1, _utc(1998, 8, 1)) == "other"
    assert family(28, _utc(2005, 1, 1)) == "other"
    assert family(2006, _utc(2006, 3, 14)) == family(2006, _utc(2006, 3, 15)) == "Orion"


def test_the_site_lookup_gives_the_egg_at_its_site_and_nothing_where_uncertain() -> None:
    site = eh.site_of(eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED)))
    assert site(142, _utc(2004, 1, 1)) == (142, 55.733, 12.666)
    assert site(142, _utc(2006, 1, 1)) == (142, 55.44, 12.529)
    assert site(9142, _utc(2006, 1, 1)) is None
    assert site(28, _utc(2006, 1, 1)) is None
    # One egg ID at two sites is two units.
    assert site(2006, _utc(2005, 1, 1)) != site(2006, _utc(2007, 1, 1))


def test_the_site_units_are_every_unit_the_site_lookup_gives() -> None:
    """Round 8, R3. Oracle: the lookup itself, asked at each period's own opening instant (or at
    1998-08-01 for one open from the start): the set of units it gives is the set
    :func:`eh.site_units` returns, the moved egg 142 at both its sites and no unsited period's."""
    periods = eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED))
    site = eh.site_of(periods)
    asked = {
        site(p.egg_id, p.valid_from if p.valid_from is not None else _utc(1998, 8, 1))
        for p in periods
    }
    units = eh.site_units(periods)
    assert units == asked - {None}
    assert {(142, 55.733, 12.666), (142, 55.44, 12.529)} <= units
    assert all(u[0] != 28 for u in units)


def test_the_locked_file_holds_one_row_per_period_in_its_columns(tmp_path: Path) -> None:
    periods = eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED))
    path = tmp_path / "egghosts_locked.csv"
    eh.write_locked(periods, path)
    with path.open(encoding="utf-8") as handle:
        table = list(csv.reader(handle))
    assert tuple(table[0]) == eh.LOCKED_COLUMNS
    assert len(table) == 1 + len(periods)
    rows = {(r[0], r[2]): r for r in table[1:]}
    assert rows[("1", "2001-08-10T00:00:00Z")][1:4] == [
        "Mindsong",
        "2001-08-10T00:00:00Z",
        "2020-01-25T00:00:00Z",
    ]
    assert rows[("9142", "")][4:6] == ["", ""]
    assert rows[("142", "2000-09-25T00:00:00Z")][4:6] == ["55.733", "12.666"]


def test_the_locked_file_reads_back_as_the_periods_written(tmp_path: Path) -> None:
    # Oracle: the periods write_locked was given. Every field round-trips, an open end and an
    # uncertain site included, and the lookups built on what was read answer as on the original.
    periods = eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED))
    path = tmp_path / "egghosts_locked.csv"
    eh.write_locked(periods, path)
    read = eh.read_locked(path)
    assert read == list(periods)
    assert any(p.valid_from is None for p in read) and any(p.latitude is None for p in read)
    assert eh.site_of(read)(142, _utc(2006, 1, 1)) == (142, 55.44, 12.529)


def test_a_locked_file_with_other_columns_or_a_stranger_family_is_refused(tmp_path: Path) -> None:
    periods = eh.build_periods(eh.parse_markers(MARKERS), _mapping(MAPPED))
    path = tmp_path / "egghosts_locked.csv"
    eh.write_locked(periods, path)
    text = path.read_text(encoding="utf-8")
    renamed = tmp_path / "renamed.csv"
    renamed.write_text(text.replace("device_family", "family", 1), encoding="utf-8")
    with pytest.raises(ValueError):
        eh.read_locked(renamed)
    stranger = tmp_path / "stranger.csv"
    stranger.write_text(text.replace(",Mindsong,", ",Mindsongs,", 1), encoding="utf-8")
    with pytest.raises(ValueError):
        eh.read_locked(stranger)


def test_a_mapping_file_with_a_stranger_family_a_repeated_row_or_no_basis_is_refused(
    tmp_path: Path,
) -> None:
    head = "snapshot_sha256: x\nkeywords:\n  - {keyword: ORION, family: Orion}\nrows:\n"
    good = "  - row: 1\n    site_id: 1-ETH\n    basis: b\n    periods:\n      - {family: Orion}\n"
    path = tmp_path / "mapping.yaml"
    path.write_text(head + good, encoding="utf-8")
    assert eh.load_mapping(path).rows[1] == ({"family": "Orion"},)
    for text in (
        head + good.replace("family: Orion}", "family: Quantis}"),
        head + good + good,
        head + good.replace("basis: b", "basis: ''"),
    ):
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            eh.load_mapping(path)


def test_the_real_mapping_reads_and_names_the_snapshot_the_provenance_record_does() -> None:
    mapping = eh.load_mapping(REPO / "configs" / "device_family_mapping.yaml")
    record = (REPO / "docs" / "auxiliary" / "egghosts_provenance.md").read_text(encoding="utf-8")
    markers_line = next(line for line in record.splitlines() if "`markers.xml` |" in line)
    assert re.findall(r"`([0-9a-f]{64})`", markers_line) == [mapping.snapshot_sha256]
    assert {family for _, family in mapping.keywords} <= set(eh.PERIOD_FAMILIES)
    assert len(mapping.rows) == len(mapping.site_ids) == len(mapping.bases) > 0
