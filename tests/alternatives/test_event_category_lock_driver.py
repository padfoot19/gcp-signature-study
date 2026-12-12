"""§6.9.3's lock, ``scripts/study1_event_category_lock.py``, driven through ``main``.

Each test builds a scratch repository holding a rubric and a procedure file, the procedure file being
the real one with the four rows the lock reads pointed at frozen files written here
(``docs/testing_instructions.md`` §2.8: the tables are parsed as the real document writes them).
The registry is the fixture's eleven events: five in the tuning set, six in the main set.

Oracles, by part:

- **The coding**: §6.9.3's rule worked by hand: where the raters agree, their category; where they
  do not, ``unclassifiable`` (:data:`LOCKED`). The battery's own check of a locked coding,
  :func:`gcpsig.alternatives.battery_run.coding_failure`, run here on the files as read.
- **The sheets**: the blank sheet the raters were given (the fixture's rows through
  :func:`gcpsig.alternatives.event_category.coding_sheet_rows`), with each rater's codes as written
  here. B's rule is the rubric's §4 number for its category, written here (:data:`RULE_OF`).
- **The provenance**: each frozen file's SHA-256 recomputed here, and the commit read here with
  ``git rev-parse``.
- **The guards**: one change at a time from the world that builds, each through ``main``, each
  refusal's type read by a spy that passes the call through, and nothing left at the outputs.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives import battery_run as br
from gcpsig.alternatives import event_category as ec
from gcpsig.alternatives import event_category_lock as lock
from tests.alternatives.test_event_category_lock import FROZEN

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_event_category_lock.py"
REGISTRY = _ROOT / "tests" / "fixtures" / "registry_sample.html"
REAL_PROCEDURE = _ROOT / "docs" / "auxiliary" / "event_category_model_rater.md"

BS, DO, SL, UN = (
    "broadcast_synchronous",
    "diffuse_onset",
    "scheduled_low_broadcast",
    "unclassifiable",
)
#: The rubric's §4: rule 1 assigns broadcast_synchronous, 2 diffuse_onset, 3 scheduled_low_broadcast,
#: 4 unclassifiable.
RULE_OF = {BS: 1, DO: 2, SL: 3, UN: 4}
TUNING = (1, 2, 10, 17, 18)
MAIN = (48, 51, 149, 210, 251, 340)
FIRST = {1: DO, 2: DO, 10: BS, 17: SL, 18: BS, 48: SL, 51: DO, 149: BS, 210: UN, 251: DO, 340: SL}
SECOND = {1: DO, 2: SL, 10: BS, 17: BS, 18: UN, 48: SL, 51: DO, 149: SL, 210: UN, 251: DO, 340: BS}
#: By hand: 1, 10, 48, 51, 210 and 251 coded alike; 2, 17, 18, 149 and 340 not.
LOCKED = {1: DO, 2: UN, 10: BS, 17: UN, 18: UN, 48: SL, 51: DO, 149: UN, 210: UN, 251: DO, 340: UN}
#: The round read for each stage: the tuning set's round 2, the main set's round 1.
ROUND = {"tuning": 2, "main": 1}
#: The real document's rows for the four files the lock reads: each file and its SHA-256.
REAL_ROWS = {
    (rater, stage): (
        f"/home/prayas/gcpsig-sealed/event_coding/rater_{rater.lower()}_{stage}_round{n}.json",
        sha,
    )
    for (rater, stage, n), sha in FROZEN.items()
}
#: Before rater A's submissions in the real tables, 2026-12-10 14:34:11 and 2026-12-12 07:04:16 UTC.
SEALED_BEFORE = "2026-12-06T16:29:56+00:00"
#: After A submitted the tuning set and before A submitted the main set.
SEALED_BETWEEN = "2026-12-11T00:00:00+00:00"
RUBRIC_TEXT = "# Event-Category Coding Rubric (§6.9.3)\n\nA rubric stood in.\n"

Key = tuple[str, str]
Docs = dict[Key, dict[str, Any]]


def _driver() -> Any:
    spec = importlib.util.spec_from_file_location("study1_event_category_lock", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(
    repo: Path, *args: str, authored: str | None = SEALED_BEFORE, committed: str | None = None
) -> str:
    """Git in ``repo``, away from the user's configuration, at the dates given (none: git's)."""
    home = repo.parent / "home"
    home.mkdir(exist_ok=True)
    env = {
        k: v for k, v in os.environ.items() if k not in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE")
    }
    env |= {"HOME": str(home), "XDG_CONFIG_HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1"}
    if authored is not None:
        env["GIT_AUTHOR_DATE"] = authored
    if committed or authored:
        env["GIT_COMMITTER_DATE"] = committed or str(authored)
    base = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
    done = subprocess.run(
        [*base, "-c", "commit.gpgsign=false", *args],
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return done.stdout.strip()


def _justification(rater: str, event: int) -> str:
    # Commas, quotes and, for one of A's, a line break: each must survive the CSV.
    text = f'rater {rater} on event {event}: "the facts", as read'
    return text + "\nand a second line" if (rater, event) == ("A", 17) else text


def _docs(rubric_sha256: str) -> Docs:
    docs: Docs = {}
    for (rater, coding), stage, events, round_ in (
        (("A", FIRST), "tuning", TUNING, 2),
        (("A", FIRST), "main", MAIN, 1),
        (("B", SECOND), "tuning", TUNING, 2),
        (("B", SECOND), "main", MAIN, 1),
    ):
        codes: dict[str, dict[str, Any]] = {}
        for e in events:
            code: dict[str, Any] = {
                "category": coding[e],
                "justification": _justification(rater, e),
            }
            if rater == "B":
                code = {"category": coding[e], "rule": RULE_OF[coding[e]], **code}
            codes[str(e)] = code
        head: dict[str, Any] = {"rater": rater}
        if rater == "B":
            head["model"] = "claude-opus-5-5"
        head |= {"stage": stage, "round": round_, "rubric_sha256": rubric_sha256}
        if rater == "A":
            head |= {"source": "the coding page", "submitted_at": "2026-12-10T14:34:11.271Z"}
        docs[(rater, stage)] = {**head, "codes": codes}
    return docs


def _procedure(files: Mapping[Key, Path], counts: Mapping[Key, int]) -> str:
    """The real procedure file, its four rows pointed at ``files`` with their hashes and counts."""
    lines = REAL_PROCEDURE.read_text(encoding="utf-8").splitlines(keepends=True)
    for key, (real_path, real_sha) in REAL_ROWS.items():
        (i,) = [i for i, line in enumerate(lines) if f"`{real_path}`" in line]
        line = lines[i].replace(real_path, str(files[key]))
        line = line.replace(real_sha, _sha(files[key].read_bytes()))
        lines[i] = re.sub(r"\| (42|468) \|", f"| {counts[key]} |", line, count=1)
    return "".join(lines)


@dataclass(frozen=True)
class World:
    repo: Path
    files: dict[Key, Path]
    out: Path
    rubric_sha256: str

    def argv(self, **change: Any) -> list[str]:
        values = {"--registry": REGISTRY, "--out-dir": self.out, "--repo": self.repo}
        values |= {f"--{k.replace('_', '-')}": v for k, v in change.items()}
        return [x for k, v in values.items() for x in (k, str(v))]

    def procedure(self) -> Path:
        return self.repo / lock.PROCEDURE_REL

    def commit(self, message: str, authored: str = SEALED_BEFORE) -> str:
        _git(self.repo, "add", "-A", authored=authored)
        _git(self.repo, "commit", "-q", "-m", message, authored=authored)
        return _git(self.repo, "rev-parse", "HEAD")


def _world(
    tmp_path: Path,
    *,
    change: Callable[[Docs], None] | None = None,
    raw: Mapping[Key, bytes] | None = None,
    counts: Mapping[Key, int] | None = None,
    authored: str = SEALED_BEFORE,
) -> World:
    """The world that builds, ``change`` applied to the four documents before they are hashed."""
    repo = tmp_path / "repo"
    (repo / "configs").mkdir(parents=True)
    (repo / "docs" / "auxiliary").mkdir(parents=True)
    _git(repo, "init", "-q")
    (repo / lock.RUBRIC_REL).write_text(RUBRIC_TEXT, encoding="utf-8")
    rubric_sha256 = _sha(RUBRIC_TEXT.encode("utf-8"))
    docs = _docs(rubric_sha256)
    if change is not None:
        change(docs)
    sealed = tmp_path / "sealed"
    sealed.mkdir()
    files = {}
    for (rater, stage), doc in docs.items():
        path = sealed / f"rater_{rater.lower()}_{stage}_round{ROUND[stage]}.json"
        data = (raw or {}).get((rater, stage))
        path.write_bytes(data if data is not None else json.dumps(doc, indent=2).encode("utf-8"))
        files[(rater, stage)] = path
    sizes = {key: len(doc["codes"]) for key, doc in docs.items()} | dict(counts or {})
    (repo / lock.PROCEDURE_REL).write_text(_procedure(files, sizes), encoding="utf-8")
    world = World(repo=repo, files=files, out=tmp_path / "out", rubric_sha256=rubric_sha256)
    world.commit("the rubric and the procedure, the seals committed", authored=authored)
    return world


def _run(world: World, monkeypatch: pytest.MonkeyPatch, **change: Any) -> tuple[int, Any]:
    """``main`` on the world, and what ``build_lock`` raised, read by a spy passing it through."""
    raised: list[BaseException] = []
    real = lock.build_lock

    def spy(*a: Any, **k: Any) -> lock.LockBuilt:
        try:
            return real(*a, **k)
        except BaseException as refused:
            raised.append(refused)
            raise

    driver = _driver()
    monkeypatch.setattr(driver.lock, "build_lock", spy)
    code = driver.main(world.argv(**change))
    return code, (raised[0] if raised else None)


def _nothing_written(world: World) -> bool:
    names = [*lock.OUTPUTS.values(), lock.PROVENANCE_FILE]
    return not any((world.out / name).exists() for name in names)


def _refused(
    world: World, monkeypatch: pytest.MonkeyPatch, kind: type[lock.LockRefusedError], **change: Any
) -> None:
    code, raised = _run(world, monkeypatch, **change)
    assert (code, type(raised)) == (2, kind)
    assert _nothing_written(world)


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------------------
# What it builds
# ---------------------------------------------------------------------------


@pytest.fixture
def built(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[World, str]:
    world = _world(tmp_path)
    code, raised = _run(world, monkeypatch)
    assert (code, raised) == (0, None)
    return world, capsys.readouterr().out


def test_the_locked_coding_is_the_two_raters_reconciled_and_passes_the_battery_s_check(
    built: tuple[World, str],
) -> None:
    world, _ = built
    paths = {key: world.out / name for key, name in lock.OUTPUTS.items()}
    first = ec.read_coding_sheet(paths["event_category_first"])
    second = ec.read_coding_sheet(paths["event_category_second"])
    locked = ec.read_coding_sheet(paths["event_category"])
    assert (first, second, locked) == (FIRST, SECOND, LOCKED)
    assert br.coding_failure(locked, first, second, [*TUNING, *MAIN]) is None
    rows = _rows(paths["event_category"])
    assert tuple(rows[0]) == lock.LOCKED_COLUMNS
    assert [r["event_id"] for r in rows] == [str(e) for e in sorted(LOCKED)]
    for r in rows:
        e = int(r["event_id"])
        alike = FIRST[e] == SECOND[e]
        assert (r["rater_A"], r["rater_B"]) == (FIRST[e], SECOND[e])
        assert (r["agreed"], r["resolved_to_unclassifiable_by_default"]) == (
            str(alike).lower(),
            str(not alike).lower(),
        )


def test_each_sheet_is_the_blank_sheet_with_its_rater_s_codes(built: tuple[World, str]) -> None:
    world, _ = built
    registry = load_event_registry(REGISTRY)
    blank = ec.coding_sheet_rows(registry.events)
    for key, coding, rater in (
        ("event_category_first", FIRST, "A"),
        ("event_category_second", SECOND, "B"),
    ):
        rows = _rows(world.out / lock.OUTPUTS[key])
        assert tuple(rows[0]) == (*ec.SHEET_READ, *ec.SHEET_WRITE)
        assert len(rows) == len(blank) == 11
        for row, empty in zip(rows, blank, strict=True):
            e = int(row["event_id"])
            # Rater A recorded no rule number; B's is the rubric's for its category.
            rule = "" if rater == "A" else str(RULE_OF[coding[e]])
            assert row == empty | {
                "category": coding[e],
                "rule_matched": rule,
                "justification": _justification(rater, e),
            }


def test_every_file_is_read_only_and_printed_by_the_manifest_s_key(
    built: tuple[World, str],
) -> None:
    world, out = built
    for key, name in lock.OUTPUTS.items():
        path = world.out / name
        assert stat.S_IMODE(path.stat().st_mode) == 0o444
        assert f"\n{key}: {_sha(path.read_bytes())}\n" in out
    assert stat.S_IMODE((world.out / lock.PROVENANCE_FILE).stat().st_mode) == 0o444


def test_the_provenance_records_each_file_its_commit_the_prompt_and_the_second_rater(
    built: tuple[World, str],
) -> None:
    world, _ = built
    doc = json.loads((world.out / lock.PROVENANCE_FILE).read_text(encoding="utf-8"))
    head = _git(world.repo, "rev-parse", "HEAD")
    procedure = world.procedure().read_text(encoding="utf-8")
    prompt = procedure[procedure.index("## The prompt") : procedure.index("## Sealed codes")]
    assert doc["built_from"]["head"] == head
    assert doc["procedure"]["sha256"] == _sha(procedure.encode("utf-8"))
    assert doc["prompt"]["sha256"] == _sha(prompt.encode("utf-8"))
    assert doc["rubric"]["sha256"] == world.rubric_sha256
    assert doc["registry"]["sha256"] == _sha(REGISTRY.read_bytes())
    assert doc["second_rater"] == {
        "rater": "B",
        "model": "claude-opus-5-5",
        "limit": ec.SECOND_RATER_LIMIT,
    }
    assert doc["first_rater"]["rule_matched"] == lock.FIRST_RULE_MATCHED
    # The tuning set's round 2 and the main set's round 1, each committed in the one commit here.
    assert [(i["rater"], i["stage"], i["round"]) for i in doc["inputs"]] == [
        ("A", "tuning", 2),
        ("A", "main", 1),
        ("B", "tuning", 2),
        ("B", "main", 1),
    ]
    for item in doc["inputs"]:
        path = world.files[(item["rater"], item["stage"])]
        assert (item["path"], item["sha256"]) == (str(path), _sha(path.read_bytes()))
        assert (item["commit"], item["authored"]) == (head, SEALED_BEFORE)
    assert doc["outputs"] == {
        key: {"file": name, "sha256": _sha((world.out / name).read_bytes())}
        for key, name in lock.OUTPUTS.items()
    }


def test_the_counts_are_the_coding_s_by_hand(built: tuple[World, str]) -> None:
    """Tuning: 1 and 10 alike, 2, 17 and 18 not. Main: 48, 51, 210 and 251 alike, 149 and 340
    not."""
    world, _ = built
    counts = json.loads((world.out / lock.PROVENANCE_FILE).read_text(encoding="utf-8"))["counts"]
    assert counts == {
        "tuning": {"events": 5, "agreed": 2, "locked": {BS: 1, DO: 1, SL: 0, UN: 3}},
        "main": {"events": 6, "agreed": 4, "locked": {BS: 0, DO: 2, SL: 1, UN: 3}},
        "all": {"events": 11, "agreed": 6, "locked": {BS: 1, DO: 3, SL: 1, UN: 6}},
    }


def test_the_tables_are_read_as_committed_not_as_in_the_working_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A table edited and not committed is not the record: the committed one is read."""
    world = _world(tmp_path)
    text = world.procedure().read_text(encoding="utf-8")
    right = _sha(world.files[("A", "tuning")].read_bytes())
    world.procedure().write_text(text.replace(right, "0" * 64), encoding="utf-8")
    world.commit("a wrong hash committed")
    world.procedure().write_text(text, encoding="utf-8")
    _refused(world, monkeypatch, lock.SealHashError)


# ---------------------------------------------------------------------------
# The guards, each through main
# ---------------------------------------------------------------------------


def test_a_file_whose_bytes_are_not_the_committed_hash_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path)
    path = world.files[("B", "main")]
    path.write_bytes(path.read_bytes().replace(b'"diffuse_onset"', b'"scheduled_low_broadcast"', 1))
    _refused(world, monkeypatch, lock.SealHashError)


def test_a_file_that_is_gone_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    world = _world(tmp_path)
    world.files[("A", "main")].unlink()
    _refused(world, monkeypatch, lock.SealHashError)


def _set(key: Key, field: str, value: Any) -> Callable[[Docs], None]:
    def change(docs: Docs) -> None:
        docs[key][field] = value

    return change


@pytest.mark.parametrize(
    "change",
    [
        _set(("A", "tuning"), "rater", "B"),
        _set(("B", "main"), "rater", "A"),
        _set(("A", "tuning"), "stage", "main"),
        _set(("A", "tuning"), "round", 1),
        _set(("B", "tuning"), "round", 1),
        _set(("A", "main"), "round", True),
        _set(("A", "main"), "rubric_sha256", "0" * 64),
        _set(("B", "tuning"), "rubric_sha256", "0" * 64),
        _set(("B", "main"), "model", "claude-opus-4-1"),
    ],
    ids=[
        "A-rater",
        "B-rater",
        "stage",
        "A-tuning-round-1",
        "B-tuning-round-1",
        "round-as-bool",
        "A-rubric",
        "B-rubric",
        "B-model",
    ],
)
def test_a_file_of_another_rater_stage_round_rubric_or_model_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: Callable[[Docs], None]
) -> None:
    """Each file's hash is committed as written, so only its header is wrong."""
    _refused(_world(tmp_path, change=change), monkeypatch, lock.HeaderError)


def test_a_file_that_is_not_json_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path, raw={("B", "tuning"): b"not json\n"})
    _refused(world, monkeypatch, lock.HeaderError)


def _code(key: Key, event: int | str, code: Any) -> Callable[[Docs], None]:
    def change(docs: Docs) -> None:
        docs[key]["codes"][str(event)] = code

    return change


@pytest.mark.parametrize(
    "change",
    [
        _code(("A", "tuning"), 1, {"category": DO, "rule": 2, "justification": "j"}),
        _code(("B", "tuning"), 1, {"category": DO, "justification": "j"}),
        _code(("B", "main"), 48, {"category": SL, "rule": "3", "justification": "j"}),
        _code(("B", "main"), 48, {"category": SL, "rule": True, "justification": "j"}),
        _code(("A", "main"), 48, {"category": SL, "justification": None}),
        _code(("A", "main"), 48, "scheduled_low_broadcast"),
    ],
    ids=["A-with-a-rule", "B-without", "rule-as-text", "rule-as-bool", "no-text", "bare"],
)
def test_a_code_that_is_not_its_rater_s_fields_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: Callable[[Docs], None]
) -> None:
    _refused(_world(tmp_path, change=change), monkeypatch, lock.CodeFormError)


def test_an_event_coded_twice_in_one_file_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """JSON keeps the last of two equal keys, so a repeated event would read as coded once."""
    docs = _docs(_sha(RUBRIC_TEXT.encode("utf-8")))
    text = json.dumps(docs[("A", "main")], indent=2)
    first = '"48": {'
    twice = text.replace(first, f'"48": {{"category": "{BS}", "justification": "j"}},\n{first}', 1)
    assert twice.count(first) == 2
    world = _world(tmp_path, raw={("A", "main"): twice.encode("utf-8")})
    _refused(world, monkeypatch, lock.CodeFormError)


def test_a_category_section_6_9_3_does_not_have_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    change = _code(("A", "tuning"), 10, {"category": "spectacle", "justification": "j"})
    _refused(_world(tmp_path, change=change), monkeypatch, lock.CategoryError)


@pytest.mark.parametrize("rule", [3, 4, 5])
def test_a_rule_that_is_not_its_category_s_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rule: int
) -> None:
    """Event 51 is diffuse_onset, the rubric's rule 2."""
    change = _code(("B", "main"), 51, {"category": DO, "rule": rule, "justification": "j"})
    _refused(_world(tmp_path, change=change), monkeypatch, lock.RuleError)


def _drop(key: Key, event: int) -> Callable[[Docs], None]:
    def change(docs: Docs) -> None:
        del docs[key]["codes"][str(event)]

    return change


@pytest.mark.parametrize(
    ("change", "counts"),
    [
        (_drop(("A", "tuning"), 18), {("A", "tuning"): 5}),
        (_drop(("B", "main"), 340), None),
        (_code(("B", "tuning"), 48, {"category": SL, "rule": 3, "justification": "j"}), None),
        (_code(("A", "main"), 19, {"category": SL, "justification": "j"}), None),
        (_code(("A", "main"), "048", {"category": SL, "justification": "j"}), {("A", "main"): 6}),
        (None, {("B", "main"): 468}),
    ],
    ids=[
        "an-event-left-out",
        "left-out-and-counted",
        "another-stage-s",
        "unplanned",
        "not-as-written",
        "count",
    ],
)
def test_a_file_whose_events_are_not_the_plan_s_for_its_stage_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: Callable[[Docs], None] | None,
    counts: Mapping[Key, int] | None,
) -> None:
    """The plan's tuning set is 1, 2, 10, 17 and 18, its main set 48 to 340; a table counts the
    file's events too (``count``: the file is the plan's, its row says 468). Where one check would
    also catch a case, the table's count is set so that only the check the case names can:
    ``left-out-and-counted`` is counted as written, and ``not-as-written``'s "048" is counted as
    the six events it would read as, its 48 overwritten."""
    world = _world(tmp_path, change=change, counts=counts)
    _refused(world, monkeypatch, lock.EventSetError)


def test_a_seal_committed_after_rater_a_submitted_the_stage_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sealed after A submitted the tuning set (2026-12-10 14:34:11 UTC), before the main set."""
    _refused(_world(tmp_path, authored=SEALED_BETWEEN), monkeypatch, lock.SealOrderError)


def test_the_seal_order_reads_the_author_date_a_rebase_keeps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A commit rewritten after A submitted both stages keeps its author date, before them, and
    takes a committer date after them: the seal still precedes the submissions."""
    world = _world(tmp_path)
    late = "2026-12-13T00:00:00+00:00"
    _git(world.repo, "commit", "-q", "--amend", "--no-edit", authored=None, committed=late)
    # Read as instants: git 2.34 writes UTC as +00:00, later gits as Z (Vanda, 2026-12-12).
    shown = _git(world.repo, "log", "-1", "--format=%aI %cI").split()
    assert [datetime.fromisoformat(d) for d in shown] == [
        datetime.fromisoformat(SEALED_BEFORE),
        datetime.fromisoformat(late),
    ]
    assert _run(world, monkeypatch) == (0, None)


def test_a_prompt_changed_after_the_seal_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path)
    text = world.procedure().read_text(encoding="utf-8")
    anchor = "> Code every listed event exactly once.\n"
    assert text.count(anchor) == 1
    world.procedure().write_text(
        text.replace(anchor, anchor + "> And one more instruction.\n"), encoding="utf-8"
    )
    world.commit("the prompt edited after the seals")
    _refused(world, monkeypatch, lock.PromptError)


def test_a_commit_that_leaves_the_prompt_alone_is_not_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mirror: an edit elsewhere in the procedure file after the seals moves nothing."""
    world = _world(tmp_path)
    with world.procedure().open("a", encoding="utf-8") as handle:
        handle.write("\nA note added after the seals.\n")
    world.commit("a note")
    assert _run(world, monkeypatch) == (0, None)


def test_no_row_for_the_round_read_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B's tuning round 2 row renumbered round 3: the tables then give no round 2 for B."""
    world = _world(tmp_path)
    text = world.procedure().read_text(encoding="utf-8")
    (row,) = [line for line in text.splitlines() if str(world.files[("B", "tuning")]) in line]
    world.procedure().write_text(
        text.replace(row, row.replace("| tuning | 2 |", "| tuning | 3 |")), encoding="utf-8"
    )
    world.commit("B's round 2 row renumbered")
    _refused(world, monkeypatch, lock.ProcedureTableError)


def test_a_submission_time_the_table_does_not_write_in_full_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path)
    text = world.procedure().read_text(encoding="utf-8")
    assert text.count("| 2026-12-12 07:04:16 |") == 1
    world.procedure().write_text(
        text.replace("| 2026-12-12 07:04:16 |", "| 2026-12-12 |"), encoding="utf-8"
    )
    world.commit("A's main time cut to the day")
    _refused(world, monkeypatch, lock.ProcedureTableError)


def test_a_repository_that_is_not_one_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path)
    elsewhere = tmp_path / "not_a_repository"
    elsewhere.mkdir()
    _refused(world, monkeypatch, lock.RepositoryError, repo=elsewhere)


def test_a_file_already_at_an_output_path_is_left_as_it_was_and_nothing_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (*lock.OUTPUTS.values(), lock.PROVENANCE_FILE):
        world = _world(tmp_path / name)
        world.out.mkdir()
        (world.out / name).write_bytes(b"frozen\n")
        code, raised = _run(world, monkeypatch)
        assert (code, type(raised)) == (2, lock.OutputExistsError)
        assert (world.out / name).read_bytes() == b"frozen\n"
        assert sorted(p.name for p in world.out.iterdir()) == [name]


def test_a_sheet_that_does_not_read_back_as_written_is_refused_and_not_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader that loses an event stands in for any loss between the writer and the reader."""
    world = _world(tmp_path)
    real = ec.read_coding_sheet
    monkeypatch.setattr(ec, "read_coding_sheet", lambda path: dict(list(real(path).items())[1:]))
    _refused(world, monkeypatch, lock.ReadBackError)


def test_a_sheet_whose_other_columns_do_not_read_back_is_refused_and_not_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A writer that drops the justifications keeps every category, which is all the battery's
    reader reads: the sheet must read back column for column."""
    world = _world(tmp_path)
    real = ec.write_coding_sheet

    def lossy(rows: Any, path: Path) -> None:
        real([r | {"justification": ""} for r in rows], path)

    monkeypatch.setattr(ec, "write_coding_sheet", lossy)
    _refused(world, monkeypatch, lock.ReadBackError)


def test_a_locked_coding_the_battery_s_check_refuses_is_not_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reconciliation that keeps the first rater's codes is written and reads back as written,
    and is not the two sheets reconciled: the battery's own check, run on the files read, refuses
    it (``battery_run.coding_failure``, which reconciles by its own import)."""
    world = _world(tmp_path)
    monkeypatch.setattr(ec, "reconcile", lambda first, second: dict(first))
    _refused(world, monkeypatch, lock.ReadBackError)


def test_the_out_dir_and_the_registry_are_required(tmp_path: Path) -> None:
    world = _world(tmp_path)
    driver = _driver()
    for left_out in ("--out-dir", "--registry"):
        argv = world.argv()
        i = argv.index(left_out)
        with pytest.raises(SystemExit) as refused:
            driver.main(argv[:i] + argv[i + 2 :])
        assert refused.value.code == 2
    assert not world.out.exists()


def test_the_script_runs_as_a_program(tmp_path: Path) -> None:
    """``main``'s exit status, through the interpreter."""
    world = _world(tmp_path)
    env = {**os.environ, "PYTHONPATH": str(_ROOT / "src")}
    done = subprocess.run(
        [sys.executable, str(_SCRIPT), *world.argv()],
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert ec.read_coding_sheet(world.out / lock.OUTPUTS["event_category"]) == LOCKED
