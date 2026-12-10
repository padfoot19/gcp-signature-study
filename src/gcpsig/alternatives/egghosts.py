"""GCP's egg-host table: the frozen snapshot parsed, and the periods §6.9.1 and §6.9.2 read.

Two steps, kept apart because only the second holds judgements.

1. :func:`parse_markers` reads ``markers.xml``, the file GCP's egg-host page is built from, into
   one :class:`HostRow` per ``<marker>``, every field as GCP wrote it. The host's name
   (``<contact>``) is not read, so nothing downstream holds it.
2. :func:`build_periods` turns the rows into one :class:`Period` per egg ID per device-and-site
   span, by the mapping in ``configs/device_family_mapping.yaml``:

   - *by default* a row gives one period: the family named by the first keyword found in its
     device string, from the first ISO date in its start field to the first in its end field
     (open where there is none), at its coordinates;
   - *a row the mapping names* gives the periods the mapping writes for it instead, each with the
     text of the table it rests on. A period whose site is uncertain carries no coordinates;
   - *succession*: where two rows give one egg ID and the earlier's period is still open when the
     later's begins, the earlier ends there.

   Periods of one egg ID may not overlap after that, a period may not end before it begins, and
   a period with no start must be its egg ID's only one.

:func:`family_of` gives §6.9.1's :data:`gcpsig.alternatives.device_family.FamilyOf`, and
:func:`site_of` §6.9.2's unit, an egg at a site (amendment 2026-11-20, third entry). An egg ID or
a time no period covers is ``other`` for the first and has no site for the second, so an archive
egg the table lacks (egg 28 is one) leaves §6.9.1's families and §6.9.2 rather than guessing.

References
----------
- ``docs/pre_registration.md`` §6.9.1 (the auxiliary data), §6.9.2, §11.
- ``docs/auxiliary/egghosts_provenance.md`` (the snapshot, its hashes, and what a parser meets).
- ``configs/device_family_mapping.yaml`` (the keywords and the rows read otherwise).
"""

from __future__ import annotations

import csv
import hashlib
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import yaml

from gcpsig.alternatives.device_family import FAMILIES, OTHER, FamilyOf

#: The families a period may carry: §6.9.1's three and ``other``.
PERIOD_FAMILIES: Final[tuple[str, ...]] = (*FAMILIES, OTHER)
#: The columns of the locked file, in order.
LOCKED_COLUMNS: Final[tuple[str, ...]] = (
    "egg_id",
    "device_family",
    "valid_from",
    "valid_to",
    "latitude",
    "longitude",
    "row",
    "basis",
)
_ISO_DATE: Final = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_SITE_NUMBER: Final = re.compile(r"^(\d+)(?:-[A-Za-z]+)?$")


@dataclass(frozen=True)
class HostRow:
    """One ``<marker>`` of the egg-host table, its fields as GCP wrote them, without the host."""

    #: The marker's 1-based position in the file: the key the mapping uses, since GCP's own
    #: ``number`` repeats.
    index: int
    number: str
    #: The egg's identifier with its connection suffix, as ``1245-ETH``.
    site_id: str
    device: str
    latitude: float
    longitude: float
    #: GCP's location text, which sometimes records a move ("Austin, TX, USA (was San Antonio)").
    location: str
    start: str
    end: str
    comments: str

    @property
    def egg_id(self) -> int:
        """The egg's number in the archive's columns: the site ID without its suffix."""
        return egg_number(self.site_id)


@dataclass(frozen=True)
class Period:
    """One egg ID's device family and site over a span of time, and what it rests on."""

    egg_id: int
    family: str
    #: Inclusive, UTC. ``None``: from before the archive.
    valid_from: datetime | None
    #: Exclusive, UTC. ``None``: still open.
    valid_to: datetime | None
    #: ``None`` where the site over this span is uncertain.
    latitude: float | None
    longitude: float | None
    #: The table row the period comes from.
    row: int
    #: ``"keyword"`` for a default reading, else the text of the table the period rests on.
    basis: str

    def covers(self, when: datetime) -> bool:
        """Whether ``when`` falls in this period."""
        after = self.valid_from is None or when >= self.valid_from
        before = self.valid_to is None or when < self.valid_to
        return after and before


def egg_number(site_id: str) -> int:
    """Return the archive's egg number from a site ID: ``"1245-ETH"`` → 1245.

    Raises
    ------
    ValueError
        If the site ID is not a number with an optional letter suffix.
    """
    match = _SITE_NUMBER.match(site_id.strip())
    if match is None:
        raise ValueError(f"site ID {site_id!r} is not an egg number")
    return int(match.group(1))


def snapshot_sha256(path: Path) -> str:
    """Return the SHA-256 of a snapshot file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_markers(xml_text: str) -> list[HostRow]:
    """Return the table's rows, in file order.

    Raises
    ------
    ValueError
        If the text is not a ``<markers>`` document, or a marker lacks an ID, a device or
        coordinates that read as numbers in range.
    """
    root = ET.fromstring(xml_text)
    if root.tag != "markers":
        raise ValueError(f"expected a <markers> document; got <{root.tag}>")
    rows = []
    for index, marker in enumerate(root.findall("marker"), start=1):

        def field(name: str, marker: ET.Element = marker) -> str:
            return (marker.findtext(name) or "").strip()

        site_id, device = field("id"), field("device")
        if not site_id or not device:
            raise ValueError(f"marker {index} has no ID or no device")
        try:
            latitude, longitude = float(field("lat")), float(field("lng"))
        except ValueError as exc:
            raise ValueError(f"marker {index} ({site_id}) has no numeric coordinates") from exc
        if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
            raise ValueError(f"marker {index} ({site_id}) has coordinates out of range")
        rows.append(
            HostRow(
                index=index,
                number=field("number"),
                site_id=site_id,
                device=device,
                latitude=latitude,
                longitude=longitude,
                location=field("state"),
                start=field("start"),
                end=field("end"),
                comments=field("comments"),
            )
        )
    return rows


def first_iso_date(text: str) -> datetime | None:
    """Return the first ``YYYY-MM-DD`` in a field as midnight UTC, or ``None``.

    A date that does not exist (GCP writes ``XXXX-00-00`` for unknown) is not one.
    """
    for match in _ISO_DATE.finditer(text):
        try:
            day = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
        return datetime(day.year, day.month, day.day, tzinfo=UTC)
    return None


def keyword_family(device: str, keywords: Sequence[tuple[str, str]]) -> str:
    """Return the family of the keyword found earliest in a device string.

    Raises
    ------
    ValueError
        If no keyword is in the string: a device the mapping must name.
    """
    text = device.upper()
    found = [(text.find(k.upper()), family) for k, family in keywords if k.upper() in text]
    if not found:
        raise ValueError(f"no keyword names the device {device!r}")
    return min(found)[1]


def _instant(value: Any, *, row: int) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        when = value
    elif isinstance(value, date):
        when = datetime(value.year, value.month, value.day)
    elif isinstance(value, str):
        when = datetime.fromisoformat(value)
    else:
        raise ValueError(f"row {row}: {value!r} is not a date or a time")
    return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)


@dataclass(frozen=True)
class FamilyMapping:
    """The mapping file, read: what turns rows into periods."""

    snapshot_sha256: str
    keywords: tuple[tuple[str, str], ...]
    #: Row index → the periods the mapping writes for it, as written in the file.
    rows: Mapping[int, tuple[Mapping[str, Any], ...]]
    #: Row index → the site ID the mapping expects there: a check that it names the right row.
    site_ids: Mapping[int, str]
    #: Row index → the text the row's periods rest on.
    bases: Mapping[int, str]


def load_mapping(path: Path) -> FamilyMapping:
    """Read ``configs/device_family_mapping.yaml``.

    Raises
    ------
    ValueError
        If a keyword or a period names a family that is not §6.9.1's or ``other``, or a row is
        named twice or without a basis.
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    keywords = tuple((str(k["keyword"]), str(k["family"])) for k in raw["keywords"])
    rows: dict[int, tuple[Mapping[str, Any], ...]] = {}
    site_ids: dict[int, str] = {}
    bases: dict[int, str] = {}
    for entry in raw.get("rows") or ():
        index = int(entry["row"])
        if index in rows:
            raise ValueError(f"row {index} is named twice")
        if not str(entry.get("basis", "")).strip():
            raise ValueError(f"row {index} has no basis")
        rows[index] = tuple(entry["periods"])
        site_ids[index] = str(entry["site_id"])
        bases[index] = str(entry["basis"])
    families = {family for _, family in keywords} | {
        str(p["family"]) for periods in rows.values() for p in periods
    }
    strangers = sorted(families - set(PERIOD_FAMILIES))
    if strangers:
        raise ValueError(f"families {strangers} are not §6.9.1's three or {OTHER!r}")
    return FamilyMapping(
        snapshot_sha256=str(raw["snapshot_sha256"]),
        keywords=keywords,
        rows=rows,
        site_ids=site_ids,
        bases=bases,
    )


def _default_period(row: HostRow, keywords: Sequence[tuple[str, str]]) -> Period:
    return Period(
        egg_id=row.egg_id,
        family=keyword_family(row.device, keywords),
        valid_from=first_iso_date(row.start),
        valid_to=first_iso_date(row.end),
        latitude=row.latitude,
        longitude=row.longitude,
        row=row.index,
        basis="keyword",
    )


def _mapped_periods(row: HostRow, written: Iterable[Mapping[str, Any]], basis: str) -> list[Period]:
    out = []
    for p in written:
        uncertain = p.get("site") == "uncertain"
        out.append(
            Period(
                egg_id=int(p.get("egg", row.egg_id)),
                family=str(p["family"]),
                valid_from=_instant(p.get("from"), row=row.index),
                valid_to=_instant(p.get("to"), row=row.index),
                latitude=None if uncertain else float(p.get("lat", row.latitude)),
                longitude=None if uncertain else float(p.get("lon", row.longitude)),
                row=row.index,
                basis=basis,
            )
        )
    return out


def build_periods(rows: Sequence[HostRow], mapping: FamilyMapping) -> list[Period]:
    """Return every egg ID's periods, by egg ID and then time.

    A later row for an egg ID ends the earlier row's open period where it begins (succession).

    Raises
    ------
    ValueError
        If the mapping names a row the table does not hold or holds under another site ID, a
        period ends before it begins after succession, or two periods of one egg ID overlap after
        it. Two rows that open one egg ID's periods at one instant are so refused: succession
        leaves the earlier row's period ending where it begins. Until 2026-12-08 the check on a
        period's ends ran before succession, so the row later in the file took the egg and the
        other was left a period of no length, the file's order deciding which (round 8, I2).
    """
    by_index = {row.index: row for row in rows}
    for index, site_id in mapping.site_ids.items():
        if index not in by_index or by_index[index].site_id != site_id:
            raise ValueError(f"the mapping's row {index} ({site_id}) is not the table's")
    periods: list[Period] = []
    for row in rows:
        if row.index in mapping.rows:
            periods.extend(_mapped_periods(row, mapping.rows[row.index], mapping.bases[row.index]))
        else:
            periods.append(_default_period(row, mapping.keywords))
    counts: dict[int, int] = {}
    for p in periods:
        counts[p.egg_id] = counts.get(p.egg_id, 0) + 1
    for p in periods:
        if p.valid_from is None and counts[p.egg_id] > 1:
            # With no start, a period's place among its egg's others cannot be read.
            raise ValueError(f"egg {p.egg_id}: row {p.row} has no start, and other periods")

    def start(p: Period) -> datetime:
        return p.valid_from or datetime.min.replace(tzinfo=UTC)

    periods.sort(key=lambda p: (p.egg_id, start(p), p.row))
    out: list[Period] = []
    for p in periods:
        prior = out[-1] if out and out[-1].egg_id == p.egg_id else None
        if prior is not None and prior.row != p.row and prior.valid_to is None:
            # Succession: a later row for the same egg ID ends the earlier one's open period.
            out[-1] = replace(prior, valid_to=p.valid_from)
            prior = out[-1]
        if prior is not None and (prior.valid_to is None or prior.valid_to > start(p)):
            raise ValueError(f"egg {p.egg_id}: rows {prior.row} and {p.row} overlap")
        out.append(p)
    for p in out:
        if p.valid_from is not None and p.valid_to is not None and p.valid_to <= p.valid_from:
            raise ValueError(f"row {p.row}: egg {p.egg_id}'s period ends before it begins")
    return out


def _lookup(periods: Sequence[Period]) -> Callable[[int, datetime], Period | None]:
    by_egg: dict[int, list[Period]] = {}
    for p in periods:
        by_egg.setdefault(p.egg_id, []).append(p)

    def find(egg: int, when: datetime) -> Period | None:
        moment = when.replace(tzinfo=UTC) if when.tzinfo is None else when
        for p in by_egg.get(egg, ()):
            if p.covers(moment):
                return p
        return None

    return find


def family_of(periods: Sequence[Period]) -> FamilyOf:
    """Return §6.9.1's family lookup: an egg's family at a time, ``other`` where none is known.

    A naive time is read as UTC, as the archive's are.
    """
    find = _lookup(periods)

    def family(egg: int, when: datetime) -> str:
        found = find(egg, when)
        return OTHER if found is None else found.family

    return family


#: §6.9.2's unit: an egg at a site, by its number and coordinates.
EggSite = tuple[int, float, float]


def _unit(egg: int, period: Period | None) -> EggSite | None:
    """Return §6.9.2's unit for an egg in a period: the egg at the period's site, or ``None``."""
    if period is None or period.latitude is None or period.longitude is None:
        return None
    return (egg, period.latitude, period.longitude)


def site_of(periods: Sequence[Period]) -> Callable[[int, datetime], EggSite | None]:
    """Return §6.9.2's unit lookup: the egg at its site at a time, or ``None`` if uncertain."""
    find = _lookup(periods)

    def site(egg: int, when: datetime) -> EggSite | None:
        return _unit(egg, find(egg, when))

    return site


def site_units(periods: Iterable[Period]) -> set[EggSite]:
    """Return every unit :func:`site_of` can give on ``periods``: each sited period's egg there.

    The units §6.9.2's regressor is read for, by the rule the windows are credited by, so the two
    cannot part (round 8, R3: the archive run re-typed the unit's key from the periods' fields).
    """
    return {u for p in periods if (u := _unit(p.egg_id, p)) is not None}


def write_locked(periods: Iterable[Period], path: Path) -> None:
    """Write the locked file: one row per period, in :data:`LOCKED_COLUMNS`' order."""

    def stamp(when: datetime | None) -> str:
        return "" if when is None else when.strftime("%Y-%m-%dT%H:%M:%SZ")

    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(LOCKED_COLUMNS)
        for p in periods:
            writer.writerow(
                (
                    p.egg_id,
                    p.family,
                    stamp(p.valid_from),
                    stamp(p.valid_to),
                    "" if p.latitude is None else repr(p.latitude),
                    "" if p.longitude is None else repr(p.longitude),
                    p.row,
                    p.basis,
                )
            )


def read_locked(path: Path) -> list[Period]:
    """Read the locked file :func:`write_locked` wrote: its periods, in its rows' order.

    Raises
    ------
    ValueError
        If the header is not :data:`LOCKED_COLUMNS`, a family is not one a period may carry
        (:data:`PERIOD_FAMILIES`), or a field does not parse as :func:`write_locked` writes it.
    """

    def instant(text: str) -> datetime | None:
        return (
            None
            if text == ""
            else datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        )

    def degrees(text: str) -> float | None:
        return None if text == "" else float(text)

    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    if not rows or tuple(rows[0]) != LOCKED_COLUMNS:
        raise ValueError(f"{path} does not begin with the locked file's columns {LOCKED_COLUMNS}")
    periods = []
    for n, row in enumerate(rows[1:], start=2):
        if len(row) != len(LOCKED_COLUMNS):
            raise ValueError(f"{path} line {n} has {len(row)} fields, not {len(LOCKED_COLUMNS)}")
        egg, family, start, end, latitude, longitude, source, basis = row
        if family not in PERIOD_FAMILIES:
            raise ValueError(f"{path} line {n}: {family!r} is not a family a period may carry")
        periods.append(
            Period(
                egg_id=int(egg),
                family=family,
                valid_from=instant(start),
                valid_to=instant(end),
                latitude=degrees(latitude),
                longitude=degrees(longitude),
                row=int(source),
                basis=basis,
            )
        )
    return periods


def locked_source(path: Path) -> dict[str, str]:
    """Return a plan's record of the egg-host locked file it reads: its path and sha256.

    The form :func:`gcpsig.controls.runners.e_calibration.egghosts_failures` holds to the sha256
    ``configs/auxiliary_manifest.yaml`` pins.
    """
    return {"egghosts_locked": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def read_plan_periods(
    *, egghosts: Path | None, snapshot: Path | None, mapping_path: Path
) -> tuple[list[Period], dict[str, Any]]:
    """Return the egg-host periods a calibration plan reads, and its record of what it read.

    The locked file (``egghosts``, :func:`read_locked`; recorded by :func:`locked_source`), or a
    draft: the snapshot under the mapping at ``mapping_path`` (:func:`build_periods`), recorded by
    the snapshot's and the mapping's sha256 and marked ``draft``. A real lock reads the locked file
    (§9.4: "every egg with a period open at its start in the egg-host locked file"); a draft is a
    design run's or a pilot's. Shared by §9.4's harness and §9.5's
    (``scripts/study1_battery_calibration.py``, ``scripts/study1_e_calibration.py``; round 8, S3);
    §9.5's driver reads a draft only since §9.5's retirement (amendment 2026-12-08, seventh entry),
    for its sizing reach probe.

    Raises
    ------
    ValueError
        If neither or both are given, or the snapshot is not the one the mapping was written for.
    """
    if (egghosts is None) == (snapshot is None):
        raise ValueError("give the egg-host locked file or a snapshot (a draft), one of them")
    if egghosts is not None:
        return read_locked(egghosts), locked_source(egghosts)
    assert snapshot is not None
    mapping = load_mapping(mapping_path)
    if snapshot_sha256(snapshot) != mapping.snapshot_sha256:
        raise ValueError("the snapshot is not the one the mapping was written for")
    periods = build_periods(parse_markers(snapshot.read_text(encoding="utf-8")), mapping)
    return periods, {
        "egghosts_snapshot": str(snapshot),
        "snapshot_sha256": mapping.snapshot_sha256,
        "mapping_sha256": hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
        "draft": True,
    }
