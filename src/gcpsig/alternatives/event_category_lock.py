r"""§6.9.3's locked coding and the two raters' returned sheets, built from their frozen codes.

Why this exists
---------------
§6.9.3 has every event double-coded, by the protocol owner (rater A, the first rater) and a
language model (rater B, the second, :data:`~gcpsig.alternatives.event_category.
SECOND_RATER_MODEL`), a disagreement resolving to ``unclassifiable``, and the result frozen in
``data/auxiliary/event_category_locked.csv``. §11 freezes that file by SHA-256, and the battery
freezes each rater's returned sheet beside it (``configs/auxiliary_manifest.yaml``'s
``event_category``, ``event_category_first`` and ``event_category_second``). §11's row records the
raters with it, and for the model rater its model, its prompt and its sealed codes' SHA-256
(amendment 2026-12-05, third entry). Each rater's codes are frozen as JSON outside the repository,
each file's SHA-256 committed in a table of ``docs/auxiliary/event_category_model_rater.md``.
:func:`build_lock` builds the three files from those frozen files, and the provenance beside them.

What it reads
-------------
The codes of each stage's final round (:data:`ROUNDS`): the tuning set's round 2, on which §9.4's κ
is read, and the main set's round 1. Round 1 of the tuning set is left unread. Rater A recorded no
rule number, so the first rater's ``rule_matched`` column is blank (:data:`FIRST_RULE_MATCHED`).

The checks, every one before anything is written
------------------------------------------------
1. **The procedure file, as committed.** It is read at the repository's ``HEAD``. Its two tables
   are parsed (:func:`parse_procedure_tables`), one row for each file read, and its prompt
   section (:func:`prompt_section`).
2. **Each frozen file** (:func:`read_frozen`). The SHA-256 of its bytes is the table's. Its rater,
   stage and round are the table row's. Its rubric SHA-256 is the committed rubric's. For rater B,
   its model is :data:`~gcpsig.alternatives.event_category.SECOND_RATER_MODEL`. Every category is
   one of §6.9.3's four. Every one of B's rules is its category's (:data:`RULE_CATEGORY`). Its
   events are the plan's for that stage (:func:`gcpsig.alternatives.event_category.sheet_sets`),
   as many as the table states.
3. **The sealing** (:func:`sealing_commits`). Each file's commit is the one that first added its
   hash to the procedure file, as the tables state it. Each of B's commits is authored before A
   submitted the same stage (the table's UTC time), which is the procedure's step 4. The prompt
   section at that commit is the prompt at ``HEAD``, so the prompt recorded is the one in force
   when B's codes were sealed.

Each failure raises its own subclass of :class:`LockRefusedError`.

What it writes, each file once
------------------------------
- The two raters' returned sheets, in :data:`~gcpsig.alternatives.event_category.SHEET_READ` and
  :data:`~gcpsig.alternatives.event_category.SHEET_WRITE` columns, each row the registry's fields
  with the rater's category, rule and justification.
- The locked coding (:data:`LOCKED_COLUMNS`), :func:`gcpsig.alternatives.event_category.reconcile`
  of the two: each event's category, both raters' codes, and whether they agreed. The rubric's
  "Coding record" section lists these columns and leaves the exact ones to be fixed at coding
  time. Its ``rule_matched`` and ``justification`` are each rater's, so they stay on the sheets.
- The provenance (:data:`PROVENANCE_FILE`): each input's path, SHA-256, table row and commit; the
  rubric's and the procedure file's SHA-256; the prompt section's SHA-256; the second rater's
  model and limit; and each output's SHA-256.

A file already at an output path is refused before anything is written. Each file is made read-only
(mode 444). The three CSVs must read back as written, through
:func:`gcpsig.alternatives.event_category.read_coding_sheet` as the battery reads them, and the
locked coding must pass the battery's own check against the two sheets
(:func:`gcpsig.alternatives.battery_run.coding_failure`). Otherwise every file written is removed.
Nothing here writes ``configs/auxiliary_manifest.yaml``: the caller prints the three SHA-256s for
the owner to commit before R.

References
----------
- ``docs/pre_registration.md`` §6.9.3 (the raters, the default, the frozen file), §9.4 (κ on the
  tuning set), §11 (the event-categories row).
- ``docs/amendments.md`` 2026-12-05 (third entry: the model rater); 2026-12-07 (the one recode,
  round 2).
- ``docs/auxiliary/event_category_model_rater.md`` (the procedure, the prompt, the sealed and
  frozen hashes).
- ``configs/event_category_rubric.md`` §4 (rules 1 to 4) and §6 (the coding record).
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final, Literal

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives.battery_run import coding_failure

Rater = Literal["A", "B"]
Stage = Literal["tuning", "main"]

#: The procedure file and the rubric, each read as committed at the repository's ``HEAD``.
PROCEDURE_REL: Final[str] = "docs/auxiliary/event_category_model_rater.md"
RUBRIC_REL: Final[str] = "configs/event_category_rubric.md"
#: The first rater and the second: §11's ``event_category_first`` and ``event_category_second``.
FIRST: Final[Rater] = "A"
SECOND: Final[Rater] = "B"
#: The round each stage's codes are read from: the tuning set's round 2, the one recode §9.4 and
#: §10 allow and the round its final κ is read on (amendment 2026-12-07), and the main set's one.
ROUNDS: Final[dict[Stage, int]] = {"tuning": 2, "main": 1}
#: The rubric's §4 rules, in order, each to the category it assigns.
RULE_CATEGORY: Final[dict[int, str]] = {
    1: "broadcast_synchronous",
    2: "diffuse_onset",
    3: "scheduled_low_broadcast",
    4: "unclassifiable",
}
#: Each of the procedure file's two tables by its header row, to the rater whose files it lists.
TABLE_HEADERS: Final[dict[tuple[str, ...], Rater]] = {
    ("stage", "round", "file", "SHA-256", "events", "sealed (commit)"): SECOND,
    ("stage", "round", "file", "SHA-256", "events", "submitted (UTC)"): FIRST,
}
#: The heading that opens the procedure file's prompt section.
PROMPT_HEADING: Final[str] = "## The prompt"
#: How rater A's table writes a submission's time, in UTC.
SUBMITTED_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S"
#: The fields of a code, by rater: A recorded no rule number.
CODE_FIELDS: Final[dict[Rater, frozenset[str]]] = {
    FIRST: frozenset({"category", "justification"}),
    SECOND: frozenset({"category", "rule", "justification"}),
}
#: §11's three files, by their manifest key.
OUTPUTS: Final[dict[str, str]] = {
    "event_category": "event_category_locked.csv",
    "event_category_first": "event_category_first.csv",
    "event_category_second": "event_category_second.csv",
}
#: The provenance written beside them.
PROVENANCE_FILE: Final[str] = "event_category_provenance.json"
#: The locked coding's columns: the rubric's "Coding record" list, less the two that are a rater's.
LOCKED_COLUMNS: Final[tuple[str, ...]] = (
    "event_id",
    "category",
    "rater_A",
    "rater_B",
    "agreed",
    "resolved_to_unclassifiable_by_default",
)
#: What the first rater's ``rule_matched`` column holds, as the provenance states it.
FIRST_RULE_MATCHED: Final[str] = "blank: rater A recorded no rule number"

_SHA256: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{64}")
_EVENT_ID: Final[re.Pattern[str]] = re.compile(r"[1-9][0-9]*")
_SEPARATOR: Final[re.Pattern[str]] = re.compile(r":?-{3,}:?")
_COMMIT: Final[re.Pattern[str]] = re.compile(r"([0-9a-f]{40}) (\S+)")
_READ_ONLY: Final[int] = 0o444


class LockRefusedError(Exception):
    """A check failed. Nothing was written, or what was written has been removed."""


class RepositoryError(LockRefusedError):
    """The repository cannot be read at ``HEAD``: no git, no repository, or no such file there."""


class ProcedureTableError(LockRefusedError):
    """The procedure file's tables do not give exactly one well-formed row for each file read."""


class PromptError(LockRefusedError):
    """The prompt section is not found once, or is not the prompt at a sealing commit."""


class SealHashError(LockRefusedError):
    """A frozen file cannot be read, or its bytes are not the SHA-256 the table commits."""


class SealOrderError(LockRefusedError):
    """Rater B's codes for a stage were not sealed in a commit before rater A submitted it."""


class HeaderError(LockRefusedError):
    """A frozen file is not JSON, or its rater, stage, round, rubric or model is not the expected."""


class CodeFormError(LockRefusedError):
    """A code is not an object of its rater's fields, each of its type, or a key repeats."""


class CategoryError(LockRefusedError):
    """A code's category is not one of §6.9.3's four."""


class RuleError(LockRefusedError):
    """One of rater B's codes names a rule that is not its category's."""


class EventSetError(LockRefusedError):
    """A file's events are not the plan's for its stage, or not as many as the table states."""


class OutputExistsError(LockRefusedError):
    """A file is already at an output path."""


class ReadBackError(LockRefusedError):
    """A file written does not read back as written, or fails the battery's check of the coding."""


@dataclass(frozen=True)
class TableRow:
    """One row of the procedure file's tables: a frozen file and what the table states of it."""

    rater: Rater
    stage: Stage
    round: int
    file: Path
    sha256: str
    events: int
    #: The last column as written: the sealing commit's description (B) or the submission time (A).
    note: str


@dataclass(frozen=True)
class Commit:
    """A commit: its hash and its author date."""

    sha: str
    authored: datetime


@dataclass(frozen=True)
class Codes:
    """A rater's codes: each event's category, rule (B's; none of A's) and justification."""

    categories: dict[int, str]
    rules: dict[int, int]
    justifications: dict[int, str]

    @classmethod
    def union(cls, parts: Iterable[Codes]) -> Codes:
        """Return the codes of ``parts`` together, by event; the parts code disjoint events."""
        listed = list(parts)
        return cls(
            categories=dict(sorted(kv for p in listed for kv in p.categories.items())),
            rules=dict(sorted(kv for p in listed for kv in p.rules.items())),
            justifications=dict(sorted(kv for p in listed for kv in p.justifications.items())),
        )


@dataclass(frozen=True)
class LockBuilt:
    """What was written: each output's path and SHA-256 by manifest key, and the provenance."""

    paths: dict[str, Path]
    sha256: dict[str, str]
    provenance: Path
    counts: dict[str, Any]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cells(line: str) -> list[str] | None:
    stripped = line.strip()
    if len(stripped) < 2 or not (stripped.startswith("|") and stripped.endswith("|")):
        return None
    return [cell.strip() for cell in stripped[1:-1].split("|")]


def _integer(cell: str, what: str) -> int:
    if not re.fullmatch(r"[0-9]+", cell):
        raise ProcedureTableError(f"the table's {what} {cell!r} is not a whole number")
    return int(cell)


def _row(rater: Rater, cells: list[str]) -> TableRow:
    if len(cells) != len(next(iter(TABLE_HEADERS))):
        raise ProcedureTableError(f"a row of rater {rater}'s table has {len(cells)} cells: {cells}")
    stage, round_, file, sha, events, note = cells
    if stage not in ROUNDS:
        raise ProcedureTableError(f"a row of rater {rater}'s table names stage {stage!r}")
    sha = sha.strip("`")
    if not _SHA256.fullmatch(sha):
        raise ProcedureTableError(f"a row of rater {rater}'s table has SHA-256 {sha!r}")
    return TableRow(
        rater=rater,
        stage=stage,
        round=_integer(round_, "round"),
        file=Path(file.strip("`")),
        sha256=sha,
        events=_integer(events, "event count"),
        note=note,
    )


def parse_procedure_tables(text: str) -> dict[tuple[Rater, Stage, int], TableRow]:
    """Return every row of the procedure file's two tables, by rater, stage and round.

    The tables are found by their header rows (:data:`TABLE_HEADERS`): ``Sealed codes`` lists
    rater B's files, ``Rater A's submissions, frozen`` rater A's. A table's rows are the lines
    after its separator that are table lines.

    Raises
    ------
    ProcedureTableError
        If either table is missing or given twice, has no separator row, or has a row that is not
        a stage, a round, a file, a lower-case hex SHA-256, an event count and a note, or two rows
        for one rater, stage and round.
    """
    rows: dict[tuple[Rater, Stage, int], TableRow] = {}
    found: set[Rater] = set()
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        header = _cells(lines[i])
        rater = None if header is None else TABLE_HEADERS.get(tuple(header))
        i += 1
        if rater is None:
            continue
        if rater in found:
            raise ProcedureTableError(f"two tables list rater {rater}'s files")
        found.add(rater)
        separator = _cells(lines[i]) if i < len(lines) else None
        if separator is None or not all(_SEPARATOR.fullmatch(c) for c in separator):
            raise ProcedureTableError(f"rater {rater}'s table has no separator row")
        i += 1
        while i < len(lines) and (cells := _cells(lines[i])) is not None:
            row = _row(rater, cells)
            key = (row.rater, row.stage, row.round)
            if key in rows:
                raise ProcedureTableError(
                    f"two rows for rater {rater}, {row.stage}, round {row.round}"
                )
            rows[key] = row
            i += 1
    missing = sorted(set(TABLE_HEADERS.values()) - found)
    if missing:
        raise ProcedureTableError(f"the procedure file has no table of rater {missing}'s files")
    return rows


def prompt_section(text: str) -> str:
    """Return the procedure file's prompt section, as written: its heading line up to the next.

    The section opens with the line starting :data:`PROMPT_HEADING` and runs to the line before
    the next level-2 heading (``## ``), or to the end, line endings kept. Its SHA-256 is the
    prompt's record.

    Raises
    ------
    PromptError
        If no line, or more than one, opens a prompt section.
    """
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.startswith(PROMPT_HEADING)]
    if len(starts) != 1:
        raise PromptError(f"{len(starts)} prompt sections, not one")
    start = starts[0]
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    return "".join(lines[start:end])


def _git(repo: Path, *args: str) -> bytes:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, timeout=120
        )
    except (OSError, subprocess.SubprocessError) as failed:
        raise RepositoryError(f"git {' '.join(args)} failed in {repo}: {failed}") from failed
    return done.stdout


def committed(repo: Path, rel: str, commit: str = "HEAD") -> bytes:
    """Return a file's bytes as committed at ``commit``.

    Raises
    ------
    RepositoryError
        If ``repo`` is not a git repository, or holds no such file at ``commit``.
    """
    return _git(repo, "cat-file", "blob", f"{commit}:{rel}")


def adding_commit(repo: Path, sha256: str) -> Commit:
    """Return the commit that first added ``sha256`` to the procedure file, in ``HEAD``'s history.

    That is the commit the tables name: the one that "adds this hash", or that froze a rater A
    file by committing its hash. Found by git's pickaxe on the procedure file, oldest first.

    Raises
    ------
    RepositoryError
        If git fails, or no commit in ``HEAD``'s history adds the hash.
    """
    out = _git(
        repo, "log", "--reverse", f"-S{sha256}", "--format=%H %aI", "HEAD", "--", PROCEDURE_REL
    )
    for line in out.decode("utf-8").splitlines():
        match = _COMMIT.fullmatch(line.strip())
        if match is not None:
            return Commit(sha=match[1], authored=datetime.fromisoformat(match[2]))
    raise RepositoryError(f"no commit in HEAD's history adds {sha256} to {PROCEDURE_REL}")


def _no_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        repeated = sorted(k for k, n in Counter(keys).items() if n > 1)
        raise CodeFormError(f"a JSON object repeats the keys {repeated[:5]}")
    return dict(pairs)


def read_frozen(row: TableRow, *, rubric_sha256: str, planned: Iterable[int]) -> Codes:
    """Return one frozen file's codes, once each of its checks passes.

    ``row`` is the file's table row, ``rubric_sha256`` the committed rubric's and ``planned`` the
    plan's events for the row's stage.

    Raises
    ------
    SealHashError
        If the file cannot be read or its SHA-256 is not the row's.
    HeaderError
        If it is not a JSON object, or its ``rater``, ``stage``, ``round`` or ``rubric_sha256`` is
        not the row's and the rubric's, or, for rater B, its ``model`` is not
        :data:`~gcpsig.alternatives.event_category.SECOND_RATER_MODEL`.
    CodeFormError
        If its ``codes`` is not an object of codes, each an object of exactly its rater's fields
        (:data:`CODE_FIELDS`), the category and justification strings and B's rule an integer, or
        an object repeats a key.
    CategoryError
        If a category is not one of §6.9.3's four.
    RuleError
        If one of B's rules is not its category's (:data:`RULE_CATEGORY`).
    EventSetError
        If an event id is not a positive whole number as written, or the events are not
        ``planned``, or not as many as the row states.
    """
    try:
        data = row.file.read_bytes()
    except OSError as unread:
        raise SealHashError(f"{row.file} cannot be read ({type(unread).__name__})") from unread
    digest = _sha256(data)
    if digest != row.sha256:
        raise SealHashError(f"{row.file} has SHA-256 {digest}, not the table's {row.sha256}")
    try:
        document = json.loads(data, object_pairs_hook=_no_repeated_keys)
    except ValueError as unparsed:
        raise HeaderError(f"{row.file} is not JSON: {unparsed}") from unparsed
    if not isinstance(document, dict):
        raise HeaderError(f"{row.file} is not a JSON object")
    expected: dict[str, object] = {
        "rater": row.rater,
        "stage": row.stage,
        "round": row.round,
        "rubric_sha256": rubric_sha256,
    }
    if row.rater == SECOND:
        expected["model"] = ec.SECOND_RATER_MODEL
    for field, want in expected.items():
        got = document.get(field)
        if type(got) is not type(want) or got != want:
            raise HeaderError(f"{row.file}'s {field} is {got!r}, not {want!r}")
    codes = document.get("codes")
    if not isinstance(codes, dict):
        raise CodeFormError(f"{row.file}'s codes are not an object")
    fields = CODE_FIELDS[row.rater]
    for key, code in codes.items():
        if not isinstance(code, dict) or set(code) != fields:
            raise CodeFormError(
                f"{row.file}'s code for {key!r} is not an object of {sorted(fields)}"
            )
        if not (isinstance(code["category"], str) and isinstance(code["justification"], str)):
            raise CodeFormError(f"{row.file}'s code for {key!r} has a field that is not text")
        if row.rater == SECOND and type(code["rule"]) is not int:
            raise CodeFormError(f"{row.file}'s code for {key!r} has a rule that is not a number")
    allowed = (*ec.CATEGORIES, ec.UNCLASSIFIABLE)
    strangers = sorted({str(code["category"]) for code in codes.values()} - set(allowed))
    if strangers:
        raise CategoryError(f"{row.file} uses categories {strangers} that §6.9.3 does not have")
    if row.rater == SECOND:
        wrong = sorted(k for k, c in codes.items() if RULE_CATEGORY.get(c["rule"]) != c["category"])
        if wrong:
            raise RuleError(f"{row.file}'s rule is not its category's for events {wrong[:5]}")
    unnumbered = sorted(k for k in codes if not _EVENT_ID.fullmatch(k))
    if unnumbered:
        raise EventSetError(
            f"{row.file} has event ids {unnumbered[:5]} that are not whole numbers as written"
        )
    events = {int(key): code for key, code in codes.items()}
    plan = set(planned)
    if set(events) != plan or len(events) != row.events:
        raise EventSetError(
            f"{row.file} codes {len(events)} events; the plan's {row.stage} set is {len(plan)} "
            f"and the table states {row.events}: missing {sorted(plan - set(events))[:5]}, "
            f"extra {sorted(set(events) - plan)[:5]}"
        )
    ordered = sorted(events.items())
    return Codes(
        categories={e: str(c["category"]) for e, c in ordered},
        rules={e: int(c["rule"]) for e, c in ordered} if row.rater == SECOND else {},
        justifications={e: str(c["justification"]) for e, c in ordered},
    )


def _submitted(row: TableRow) -> datetime:
    try:
        return datetime.strptime(row.note.strip(), SUBMITTED_FORMAT).replace(tzinfo=UTC)
    except ValueError as unparsed:
        raise ProcedureTableError(
            f"rater A's {row.stage} row gives no submission time as {SUBMITTED_FORMAT}: {row.note!r}"
        ) from unparsed


def sealing_commits(
    repo: Path, rows: Mapping[tuple[Rater, Stage], TableRow], prompt: str
) -> dict[tuple[Rater, Stage], Commit]:
    """Return each file's commit, once each of B's seals precedes A's submission under one prompt.

    ``rows`` holds the four files' table rows and ``prompt`` the prompt section at ``HEAD``. Each
    file's commit is :func:`adding_commit`'s. For each stage, rater B's commit must be authored
    before rater A's submission of that stage, as the table states it: the procedure's step 4,
    "before rater A submits the same stage". The author date is read since a rebase keeps it and
    resets the committer date. The prompt section at B's commit must be ``prompt``, so the prompt
    recorded is the one in force when B's codes were sealed.

    Raises
    ------
    RepositoryError
        As :func:`adding_commit` and :func:`committed`.
    ProcedureTableError
        If rater A's row gives no submission time as :data:`SUBMITTED_FORMAT`.
    SealOrderError
        If one of B's commits is not authored before A's submission of the same stage.
    PromptError
        If the prompt section at one of B's commits is not ``prompt``, or not found once there.
    """
    commits = {key: adding_commit(repo, row.sha256) for key, row in rows.items()}
    for stage in ROUNDS:
        seal, submitted = commits[(SECOND, stage)], _submitted(rows[(FIRST, stage)])
        if not seal.authored < submitted:
            raise SealOrderError(
                f"rater B's {stage} codes were sealed in {seal.sha} at {seal.authored.isoformat()}, "
                f"not before rater A submitted them at {submitted.isoformat()}"
            )
        then = prompt_section(committed(repo, PROCEDURE_REL, seal.sha).decode("utf-8"))
        if then != prompt:
            raise PromptError(
                f"the prompt at {seal.sha}, which sealed B's {stage} codes, is not HEAD's"
            )
    return commits


def _remove(paths: Iterable[Path]) -> None:
    for path in paths:
        path.unlink(missing_ok=True)


def _write_locked(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=LOCKED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _sheet(blank: list[dict[str, str]], codes: Codes) -> list[dict[str, str]]:
    """Return the blank sheet's rows with a rater's codes: B's rule, A's ``rule_matched`` blank."""
    filled = []
    for row in blank:
        event = int(row["event_id"])
        rule = codes.rules.get(event)
        filled.append(
            row
            | {
                "category": codes.categories[event],
                "rule_matched": "" if rule is None else str(rule),
                "justification": codes.justifications[event],
            }
        )
    return filled


def _counts(
    sets: Mapping[int, str], first: Codes, second: Codes, locked: Mapping[int, str]
) -> dict[str, Any]:
    """Each stage's events, how many the raters coded alike, and the locked coding's categories."""
    out: dict[str, Any] = {}
    for name, stages in (*((stage, (stage,)) for stage in ROUNDS), ("all", tuple(ROUNDS))):
        events = [e for e, s in sets.items() if s in stages]
        tally = Counter(locked[e] for e in events)
        out[name] = {
            "events": len(events),
            "agreed": sum(first.categories[e] == second.categories[e] for e in events),
            "locked": {c: tally.get(c, 0) for c in (*ec.CATEGORIES, ec.UNCLASSIFIABLE)},
        }
    return out


def build_lock(registry_path: Path, out_dir: Path, repo: Path) -> LockBuilt:
    """Build §6.9.3's locked coding and the two raters' sheets in ``out_dir``, once.

    ``registry_path`` is the registry the coding sheets were built from, and ``repo`` the
    repository whose ``HEAD`` holds the procedure file and the rubric. Every check of the module
    docstring runs before anything is written.

    Raises
    ------
    LockRefusedError
        Its subclass names the check that failed; nothing is left in ``out_dir`` that this call
        wrote.
    """
    procedure = committed(repo, PROCEDURE_REL)
    text = procedure.decode("utf-8")
    table = parse_procedure_tables(text)
    prompt = prompt_section(text)
    rubric_sha256 = _sha256(committed(repo, RUBRIC_REL))
    rows: dict[tuple[Rater, Stage], TableRow] = {}
    for rater in (FIRST, SECOND):
        for stage, round_ in ROUNDS.items():
            if (rater, stage, round_) not in table:
                raise ProcedureTableError(f"no row for rater {rater}'s {stage} round {round_}")
            rows[(rater, stage)] = table[(rater, stage, round_)]
    registry = load_event_registry(registry_path)
    sets = ec.sheet_sets(registry)
    frozen = {
        key: read_frozen(
            row,
            rubric_sha256=rubric_sha256,
            planned=[e for e, s in sets.items() if s == key[1]],
        )
        for key, row in rows.items()
    }
    commits = sealing_commits(repo, rows, prompt)
    first = Codes.union(frozen[(FIRST, stage)] for stage in ROUNDS)
    second = Codes.union(frozen[(SECOND, stage)] for stage in ROUNDS)
    locked = ec.reconcile(first.categories, second.categories)
    blank = ec.coding_sheet_rows(e for e in registry.events if e.id in sets)
    sheets = {
        "event_category_first": _sheet(blank, first),
        "event_category_second": _sheet(blank, second),
    }
    locked_rows = [
        {
            "event_id": str(e),
            "category": locked[e],
            "rater_A": first.categories[e],
            "rater_B": second.categories[e],
            "agreed": str(first.categories[e] == second.categories[e]).lower(),
            "resolved_to_unclassifiable_by_default": str(
                first.categories[e] != second.categories[e]
            ).lower(),
        }
        for e in sorted(locked)
    ]

    paths = {key: out_dir / name for key, name in OUTPUTS.items()}
    provenance_path = out_dir / PROVENANCE_FILE
    present = [str(p) for p in (*paths.values(), provenance_path) if p.exists()]
    if present:
        raise OutputExistsError(f"already present, left as they are: {present}")
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        for key, sheet in sheets.items():
            ec.write_coding_sheet(sheet, paths[key])
            written.append(paths[key])
        _write_locked(paths["event_category"], locked_rows)
        written.append(paths["event_category"])
        _read_back(paths, sheets, locked_rows, first, second, locked, list(sets))
        sha256 = {key: _sha256(path.read_bytes()) for key, path in paths.items()}
        counts = _counts(sets, first, second, locked)
        provenance: dict[str, Any] = {
            "control_id": ec.CONTROL_ID,
            "built_from": {
                "repository": str(repo.resolve()),
                "head": _git(repo, "rev-parse", "HEAD").decode("utf-8").strip(),
            },
            "procedure": {"path": PROCEDURE_REL, "sha256": _sha256(procedure)},
            "prompt": {"section": PROMPT_HEADING, "sha256": _sha256(prompt.encode("utf-8"))},
            "rubric": {"path": RUBRIC_REL, "sha256": rubric_sha256},
            "registry": {
                "path": str(registry_path.resolve()),
                "sha256": _sha256(registry_path.read_bytes()),
            },
            "first_rater": {"rater": FIRST, "rule_matched": FIRST_RULE_MATCHED},
            "second_rater": {
                "rater": SECOND,
                "model": ec.SECOND_RATER_MODEL,
                "limit": ec.SECOND_RATER_LIMIT,
            },
            "rounds": dict(ROUNDS),
            "inputs": [
                {
                    "rater": rater,
                    "role": "first" if rater == FIRST else "second",
                    "stage": stage,
                    "round": row.round,
                    "path": str(row.file),
                    "sha256": row.sha256,
                    "events": row.events,
                    "table_note": row.note,
                    "commit": commits[(rater, stage)].sha,
                    "authored": commits[(rater, stage)].authored.isoformat(),
                }
                for (rater, stage), row in rows.items()
            ],
            "outputs": {key: {"file": OUTPUTS[key], "sha256": sha256[key]} for key in OUTPUTS},
            "counts": counts,
        }
        provenance_path.write_text(
            json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        written.append(provenance_path)
    except (LockRefusedError, OSError):
        _remove(written)
        raise
    for path in written:
        os.chmod(path, _READ_ONLY)
    return LockBuilt(paths=paths, sha256=sha256, provenance=provenance_path, counts=counts)


def _read_back(
    paths: Mapping[str, Path],
    sheets: Mapping[str, list[dict[str, str]]],
    locked_rows: list[dict[str, str]],
    first: Codes,
    second: Codes,
    locked: Mapping[int, str],
    event_ids: list[int],
) -> None:
    """Refuse unless each file reads back as written and the coding passes the battery's check."""
    try:
        read = {key: ec.read_coding_sheet(path) for key, path in paths.items()}
    except ValueError as unread:
        raise ReadBackError(f"a file written does not read as a coding sheet: {unread}") from unread
    want = {
        "event_category": dict(locked),
        "event_category_first": first.categories,
        "event_category_second": second.categories,
    }
    rows = {**sheets, "event_category": locked_rows}
    for key, path in paths.items():
        if read[key] != want[key] or _read_rows(path) != rows[key]:
            raise ReadBackError(f"{path} does not read back as written")
    failure = coding_failure(
        read["event_category"],
        read["event_category_first"],
        read["event_category_second"],
        event_ids,
    )
    if failure is not None:
        raise ReadBackError(f"the locked coding {failure}")
