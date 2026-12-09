"""What §11's two checks read from GCP's two pinned pages, counted from records alone (round 11).

A dated pre-R measurement for the draft ``docs/drafts/amendments_r11_phase1.md``. It reads the
registry snapshot (``pred_formal.html`` of 2026-09-26) and GCP's published results table
(``results.html`` of 2026-11-13), each checked against the sha256 the code pins, and the committed
correspondence between them. Both pages hold event labels and GCP's published per-event Z; neither
holds a trial value. It reads no archive file and no RNG data, and draws nothing at random except
part B's swap sample, from its own fixed seed.

Part A: check 2's compared set (round 11's A1–A4)
-------------------------------------------------
Check 2 compares the events of check 1 that the pipeline can compute. Round 11 found that 28
events are scored on another statistic than the one their registry row names (the 22 "Sig Avg"
epoch events and six whose Resolution is not the block their recipe is computed at), and that
#250 ("Negative Stouffer Z") enters a signed sum with a sign convention nothing in the repository
records. The draft leaves those 29 out as "recipe not implemented". This part lists them by
registry number with each reason, prints GCP's own table's Resolution beside each (the table has a
Resolution column the code does not read), and derives the count check 2 can be expected to
compare: events with an implemented recipe, less those touching a day the cleaned archive cannot
hold (the 31 days GCP's server did not serve on 2026-11-07, the day it served unreadable, and the
four days GCP's procedure removes, ``gcpdata.html``).

Part B: "the same event" (round 11's B4)
----------------------------------------
Check 1 reads the two pages through a correspondence naming how they differ, among them table
rows whose number is not the registry's for the same event. As built it cannot see a renumbering
at all. This part states a rule for "the same event", from each page's date and title, and shows
what it flags on the pinned pages: read number for number, read through the committed
correspondence, read through the two wrong correspondences round 11 built, and read through every
adjacent swap, 300 random swaps and every four-row rotation of rows the correspondence leaves
alone. It then repeats the headline reads under nearby settings of the rule's two parameters, and
reads the four simpler rules a pair could be judged by (date alone, title alone, either, both), to
show why each was not taken.

The rule (R*). A table row and a registry event agree on **title** when a word of one equals a word
of the other, or one word of four or more letters begins the other; words are runs of letters, of
three or more, case and apostrophes ignored. They agree on **date** when the table's Timeframe and
the registry event's windows, read as UTC days, come within one day of each other. Read through a
correspondence, a table row is the same event as the registry event it is read as when the two
agree on title or on date, and no registry event that agrees with the row on both is left
unclaimed, that is, read by no row that agrees with it on both. A row named as having no registry
row agrees on both with no unclaimed registry event, and an event named as having no published
value agrees on both with no row. Every accepted event is read by one row or named.

Seed
----
Part B's 300 random swaps draw from ``random.Random(SWAP_SEED)``, ``SWAP_SEED = 2026120712``,
fixed in this file before any draw.

Usage::

    python docs/drafts/study1_phase1_check2_records.py REGISTRY_HTML RESULTS_HTML

References
----------
- ``docs/pre_registration.md`` §11, checks 1 and 2; §4.1.
- ``docs/phase1_diagnostics.md`` 2026-11-07 (the missing days), 2026-11-13 (check 1's first
  read, and the hand reading of the renumberings this rule reproduces).
- Round 11's findings: ``.review-wip/R11/adjudication.md`` (F-CF3, F-CF4, F-CF2, O-C1 = O-K2).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import random
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta, timezone
from pathlib import Path

from bs4 import BeautifulSoup

from gcpsig.acquisition._gcp_format import BAD_DAYS_REMOVED
from gcpsig.acquisition.phase1_run import (
    KNOWN_ABSENT_DAYS,
    KNOWN_UNDERSIZED_DAYS,
    REGISTRY_SNAPSHOT_SHA256,
)
from gcpsig.acquisition.registry import EventRecord, load_event_registry
from gcpsig.acquisition.reproduction import (
    DEFAULT_CORRESPONDENCE_PATH,
    check_published_record,
    event_days,
    load_published_correspondence,
    load_published_results,
)
from gcpsig.acquisition.validate import RecipeKind, route_recipe

SWAP_SEED = 2026120712
#: The block each routed recipe is computed at, as the registry's Resolution cell spells it.
COMPUTED_BLOCK = {
    RecipeKind.RECIPE_1: "1-sec",
    RecipeKind.RECIPE_1_5: "1-sec",
    RecipeKind.RECIPE_2: "15-min",
}
#: The floors part A prints, as fractions of the expected count.
FLOOR_FRACTIONS = (0.95, 0.90)


@dataclass(frozen=True)
class TableRow:
    """One row of GCP's per-event results table, the columns part B reads."""

    number: int
    starred: bool
    name: str
    first: date
    last: date
    resolution: str


def read_table(path: Path) -> dict[int, TableRow]:
    """Read every numbered row of the results table's per-event table."""
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    rows: dict[int, TableRow] = {}
    for header in soup.find_all("tr"):
        cells = [
            " ".join(c.get_text().split())
            for c in header.find_all(["th", "td"])
            if c.find_parent("tr") is header
        ]
        names = [c.casefold() for c in cells]
        if "event" not in names or "z-score" not in names:
            continue
        col = {name: names.index(name) for name in ("event", "description", "timeframe")}
        res_col = names.index("resolution")
        table = header.find_parent("table")
        trs = [r for r in table.find_all("tr") if r.find_parent("table") is table]
        for tr in trs[trs.index(header) + 1 :]:
            c = [
                " ".join(x.get_text().split())
                for x in tr.find_all(["th", "td"])
                if x.find_parent("tr") is tr
            ]
            if len(c) != len(cells):
                continue
            m = re.match(r"^~?(\d+)(\**)$", c[col["event"]])
            if m is None:
                continue
            days = [
                date(int(d[:4]), int(d[4:6]), int(d[6:]))
                for d in re.findall(r"\d{8}", c[col["timeframe"]])
            ]
            rows[int(m.group(1))] = TableRow(
                number=int(m.group(1)),
                starred=bool(m.group(2)) or c[col["description"]].endswith("*"),
                name=c[col["description"]].rstrip(" *"),
                first=days[0],
                last=days[-1],
                resolution=c[res_col],
            )
    return rows


def not_implemented(event: EventRecord) -> str | None:
    """Round 11's reason an event's recipe is not implemented, read from its labels alone."""
    kind = route_recipe(event.recipe)
    if kind is RecipeKind.UNSUPPORTED:
        return "a recipe the pipeline does not route"
    if "sig avg" in event.recipe.casefold():
        return "an epoch-averaged ('Sig Avg') recipe"
    if kind is RecipeKind.RECIPE_1_5:
        return "a signed recipe ('Negative Stouffer Z') whose sign convention is not on record"
    if event.resolution.strip() != COMPUTED_BLOCK[kind]:
        return f"Resolution {event.resolution!r}, not the {COMPUTED_BLOCK[kind]} block"
    return None


def part_a(registry_path: Path, results_path: Path) -> None:
    """Print check 2's compared set as the records give it."""
    registry = load_event_registry(registry_path)
    corr = load_published_correspondence(DEFAULT_CORRESPONDENCE_PATH)
    published = load_published_results(results_path, expected_sha256=corr.snapshot_sha256)
    record = check_published_record(published, registry, corr)
    table = read_table(results_path)
    by_id = {e.id: e for e in registry.events if e.include_status != "rejected"}
    events = [by_id[i] for i in record.event_ids]
    table_number = {r: t for t, r in corr.renumbered.items()}
    print(
        f"A. check 1 passes: {record.passed}; its registry events: {len(events)}; "
        f"table-only: {list(record.published_without_registry_row)}"
    )
    reasons: dict[int, str] = {}
    for event in events:
        why = not_implemented(event)
        if why is not None:
            reasons[event.id] = why
    counts = Counter(reasons.values())
    print("A. recipe not implemented, by reason:")
    for why, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"   {n:3d}  {why}")
    print("A. round 11's 29 (all but the unrouted 21), with GCP's table's Resolution beside each:")
    for event in events:
        why = reasons.get(event.id)
        if why is None or why == "a recipe the pipeline does not route":
            continue
        row = table.get(table_number.get(event.id, event.id))
        seconds = sum(int((b - a).total_seconds()) + 1 for a, b in event.windows)
        print(
            f"   #{event.id:3d} {event.description[:30]:30s} recipe {event.recipe!r}; "
            f"registry Resolution {event.resolution!r}; table Resolution "
            f"{row.resolution if row else None!r}; {len(event.windows)} window(s), {seconds} s"
        )
    implemented = [e for e in events if e.id not in reasons]
    gaps = KNOWN_ABSENT_DAYS | KNOWN_UNDERSIZED_DAYS | BAD_DAYS_REMOVED
    touching = {e.id: sorted(event_days(e) & gaps) for e in events if event_days(e) & gaps}
    print("A. events touching a day the cleaned archive cannot hold:")
    for i, days in sorted(touching.items()):
        state = "already out" if i in reasons else "out for this"
        print(f"   #{i}: {[d.isoformat() for d in days]} ({state})")
    expected = [e for e in implemented if e.id not in touching]
    print(
        f"A. expected count: {len(events)} - {len(events) - len(implemented)} not implemented - "
        f"{len(implemented) - len(expected)} on a day not held = {len(expected)}"
    )
    for fraction in FLOOR_FRACTIONS:
        floor = -(-len(expected) * round(fraction * 100) // 100)
        print(f"A. floor at {fraction:.0%} of it: {floor} (slack {len(expected) - floor} events)")
    print(f"A. the same against check 1's 500 at 90%: {-(-500 * 9 // 10)} > {len(expected)}")
    kinds = Counter(route_recipe(e.recipe).value for e in expected)
    print(f"A. the expected events by recipe: {dict(kinds)}")


def words(text: str, minimum: int = 3) -> set[str]:
    """Return a title's words: runs of letters of three or more, case and apostrophes ignored."""
    folded = re.sub("['\u2019]", "", text.casefold())
    return {w for w in re.findall(r"[a-z]+", folded) if len(w) >= minimum}


def _words_agree(x: str, y: str, prefix: int) -> bool:
    """Return whether two words agree.

    They agree when equal, or when the shorter, of ``prefix`` letters or more, begins the longer.
    Two different words of one length never agree.
    """
    if x == y:
        return True
    short, long_ = sorted((x, y), key=len)
    return len(short) < len(long_) and len(short) >= prefix and long_.startswith(short)


class Rule:
    """R*, at a prefix length and a date slack."""

    def __init__(
        self,
        table: dict[int, TableRow],
        accepted: dict[int, EventRecord],
        *,
        prefix: int = 4,
        slack: int = 1,
    ) -> None:
        self.table, self.accepted = table, accepted
        span = {
            i: (
                min(a for a, _ in e.windows).astimezone(timezone.utc).date(),
                max(b for _, b in e.windows).astimezone(timezone.utc).date(),
            )
            for i, e in accepted.items()
        }
        reg_words = {i: words(e.description) for i, e in accepted.items()}
        self.grade: dict[tuple[int, int], int] = {}
        self.title: dict[tuple[int, int], bool] = {}
        self.date: dict[tuple[int, int], bool] = {}
        self.both: dict[int, list[int]] = {}
        for n, row in table.items():
            row_words = words(row.name)
            both = []
            for i in accepted:
                title = any(
                    _words_agree(x, y, prefix)
                    for x, y in itertools.product(row_words, reg_words[i])
                )
                r0, r1 = span[i]
                when = (
                    row.first <= r1 + timedelta(days=slack)
                    and r0 - timedelta(days=slack) <= row.last
                )
                self.grade[n, i] = int(title) + int(when)
                self.title[n, i], self.date[n, i] = title, when
                if title and when:
                    both.append(i)
            self.both[n] = both

    def judge(
        self, renumbered: dict[int, int], table_only: set[int], without: set[int]
    ) -> list[str]:
        """Return every failure of a reading of the two pages."""
        pairing = {n: renumbered.get(n, n) for n in self.table if n not in table_only}
        claimed = {r for n, r in pairing.items() if self.grade.get((n, r)) == 2}
        fails: list[str] = []
        for n, r in sorted(pairing.items()):
            if r not in self.accepted:
                fails.append(f"row {n} read as {r}: no accepted registry event {r}")
                continue
            g = self.grade[n, r]
            if g == 0:
                fails.append(f"row {n} read as {r}: they agree on neither title nor date")
            elif g == 1:
                rivals = [i for i in self.both[n] if i != r and i not in claimed]
                if rivals:
                    fails.append(
                        f"row {n} read as {r}: they agree on one; unclaimed {rivals} on both"
                    )
        for n in sorted(table_only):
            rivals = [i for i in self.both[n] if i not in claimed]
            if rivals:
                fails.append(f"row {n}, named as no registry row: unclaimed {rivals} on both")
        for r in sorted(without):
            rows = [n for n in self.table if self.grade[n, r] == 2]
            if rows:
                fails.append(f"event {r}, named as no published value: rows {rows} on both")
        unread = sorted(set(self.accepted) - set(pairing.values()) - without)
        if unread:
            fails.append(f"accepted events read by no row and not named: {unread}")
        return fails


def part_b(registry_path: Path, results_path: Path) -> None:
    """Print what R* flags on the pinned pages."""
    registry = load_event_registry(registry_path)
    corr = load_published_correspondence(DEFAULT_CORRESPONDENCE_PATH)
    table = {n: t for n, t in read_table(results_path).items() if not t.starred}
    accepted = {e.id: e for e in registry.events if e.include_status != "rejected"}
    ren = dict(corr.renumbered)
    only = set(corr.published_without_registry_row)
    without = set(corr.accepted_without_published_value)
    print(
        f"B. unstarred table rows {len(table)}; accepted registry events {len(accepted)}; "
        f"named: renumbered {ren}, table-only {sorted(only)}, without a value {sorted(without)}"
    )
    rule = Rule(table, accepted)
    pinned = [(n, ren.get(n, n)) for n in table if n not in only]
    grades = Counter(rule.grade[n, r] for n, r in pinned)
    print(f"B. the pinned reading's pairs by agreement (2 = both, 1 = one): {dict(grades)}")
    for n, r in sorted(pinned):
        if rule.grade[n, r] == 1:
            row, event = table[n], accepted[r]
            print(
                f"   one only: row {n} {row.name!r} {row.first} / event {r} "
                f"{event.description!r} {min(a for a, _ in event.windows).date()}"
            )
    print(f"B1. the pinned correspondence: {rule.judge(ren, only, without) or 'passes'}")
    print("B2. number for number, nothing named:")
    for line in rule.judge({}, set(), set()):
        print(f"      {line}")
    print("B3. round 11's (a), naming only table row 508:")
    for line in rule.judge({}, {508}, set()):
        print(f"      {line}")
    swapped = {**ren, 400: 401, 401: 400}
    print(
        f"B4. round 11's (b), the pinned one with 400 and 401 swapped: {rule.judge(swapped, only, without)}"
    )
    for t in ren:
        less = {k: v for k, v in ren.items() if k != t}
        print(f"B5. the pinned one less {t} -> {ren[t]}: {rule.judge(less, only, without)}")
    free = sorted(n for n in table if n not in ren and n not in only and n in accepted)
    missed = [
        (a, b)
        for a, b in itertools.pairwise(free)
        if not rule.judge({**ren, a: b, b: a}, only, without)
    ]
    print(f"B6. adjacent swaps of rows it leaves alone: {len(free) - 1}; passed (unseen): {missed}")
    alike = [(a, b) for a, b in missed if rule.grade[a, b] == 2 and rule.grade[b, a] == 2]
    print(f"B6. of those, pairs whose rows each agree with the other's event on both: {len(alike)}")
    rng = random.Random(SWAP_SEED)
    pairs = [tuple(rng.sample(free, 2)) for _ in range(300)]
    missed = [(a, b) for a, b in pairs if not rule.judge({**ren, a: b, b: a}, only, without)]
    print(f"B7. 300 random swaps: passed (unseen): {missed}")
    missed_shifts = []
    for k in range(len(free) - 3):
        block = free[k : k + 4]
        rotated = {**ren, **dict(itertools.pairwise(block)), block[-1]: block[0]}
        if not rule.judge(rotated, only, without):
            missed_shifts.append(block[0])
    print(f"B8. four-row rotations: {len(free) - 3}; passed (unseen): {missed_shifts}")
    for prefix, slack in ((3, 1), (5, 1), (4, 2), (4, 0)):
        alt = Rule(table, accepted, prefix=prefix, slack=slack)
        flags = alt.judge({}, set(), set())
        rows = sorted({int(m.group(1)) for f in flags if (m := re.match(r"row (\d+)", f))})
        print(
            f"B9. prefix {prefix}, slack {slack}: pinned {alt.judge(ren, only, without) or 'passes'}; "
            f"number for number flags rows {rows}"
        )
    simple = {
        "date alone": lambda n, r: rule.date[n, r],
        "title alone": lambda n, r: rule.title[n, r],
        "title or date": lambda n, r: rule.title[n, r] or rule.date[n, r],
        "title and date": lambda n, r: rule.title[n, r] and rule.date[n, r],
    }
    for name, agrees in simple.items():
        through = sorted(n for n, r in pinned if not agrees(n, r))
        plain = sorted(n for n in table if n in accepted and not agrees(n, n))
        print(
            f"B10. a pair is the same event by {name}: through the correspondence it flags rows "
            f"{through}; number for number, rows {plain}"
        )


def main() -> None:
    """Check the two snapshots against their pins, then print parts A and B."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("registry", type=Path, help="pred_formal.html of 2026-09-26")
    parser.add_argument("results", type=Path, help="results.html of 2026-11-13")
    args = parser.parse_args()
    registry_sha = hashlib.sha256(args.registry.read_bytes()).hexdigest()
    if registry_sha != REGISTRY_SNAPSHOT_SHA256:
        raise SystemExit(f"{args.registry}: sha256 {registry_sha} is not the pinned snapshot")
    print(f"registry {registry_sha[:8]}…, results checked against the correspondence's pin")
    part_a(args.registry, args.results)
    part_b(args.registry, args.results)


if __name__ == "__main__":
    main()
