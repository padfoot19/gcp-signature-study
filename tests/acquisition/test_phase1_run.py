"""The Phase-1 run's parts: its spans, the lock state, the contact rules, coverage, the verdict reader.

The steps themselves are driven through the driver's command line in
``tests/acquisition/test_phase1_run_driver.py``; this file pins what those steps read.

Oracles, by part:

- **The spans** against the pre-registration's own text: §4.1's span and §4.3's table, read from
  ``docs/pre_registration.md``.
- **The measured gaps** against the dated record they come from, ``docs/phase1_diagnostics.md``
  2026-11-07, read from the document as it is written (``docs/testing_instructions.md`` §2.8).
- **The registry pin** against the copy the Phase-4 calendar script holds.
- **The lock state** against git itself, on repositories built here: a draft, R recorded, K added,
  the code moved, K older than R, an R git cannot read.
- **The contact rules** against the Lock-in clause, quoted where a cell turns on it.
- **Coverage** against set arithmetic on the seconds a test wrote, including a second split
  between two row groups.
- **The Phase-1 hold** against its four conditions as ``proposal_v2.tex`` (Phase 1: "On failure: a
  Phase 1 hold") and §11 ("Reproduced means that two checks both pass") give them, with the main
  set's span from :data:`gcpsig.config.MAIN_SET`, at its exact edges. Each refusal has its mirror,
  the releasing verdict, and the file's sha256 is hashed here.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition import phase1_run
from gcpsig.acquisition._gcp_format import ARCHIVE_END, ARCHIVE_START
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.days_not_held import DaysNotHeldError
from gcpsig.acquisition.phase1_run import (
    CONTROL_ID,
    FETCH_MANIFEST,
    KNOWN_ABSENT_DAYS,
    KNOWN_UNDERSIZED_DAYS,
    REGISTRY_SNAPSHOT_SHA256,
    SPANS,
    Contact,
    ContactOrderError,
    Phase1HoldError,
    completeness_report,
    configs_failures,
    contact_failures,
    phase1_hold_failures,
    phase1_verdict_failures,
    read_lock_state,
    read_manifest,
    read_phase1_verdict,
    require_contact,
    require_reproduced,
    window_seconds_present,
)
from gcpsig.acquisition.reproduction import PIPELINE_BAND
from gcpsig.audit.post_lock_freeze import registration_commit
from gcpsig.config import MAIN_SET, TUNING_SET
from tests._system_path import SYSTEM_PATH
from tests.acquisition.phase1_days import (
    AFTER_K,
    AFTER_R,
    DAYS_NOT_HELD_CITATION,
    DRAFT,
    HEAD,
    phase1_envelope,
    write_phase1_verdict,
)

UTC = timezone.utc
_ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------------------------- the spans


class TestTheSpans:
    def test_the_spans_are_section_4s(self) -> None:
        """§4.1: "The full GCP raw archive (1998-08-01 through 2015-12-31)"; §4.3's table: Tuning
        "1998-08-01 to 1999-12-31", Main "2000-01-01 to 2015-12-31". Read from the document."""
        text = (_ROOT / "docs" / "pre_registration.md").read_text(encoding="utf-8")
        span = re.search(r"\((\d{4}-\d{2}-\d{2}) through (\d{4}-\d{2}-\d{2})\)", text)
        tuning = re.search(r"\| \*\*Tuning\*\* \| (\S+) to (\S+) \|", text)
        main = re.search(r"\| \*\*Main\*\* \| (\S+) to (\S+) \|", text)
        assert span and tuning and main
        as_dates = [tuple(date.fromisoformat(g) for g in m.groups()) for m in (span, tuning, main)]
        assert SPANS["archive"] == as_dates[0] == (ARCHIVE_START, ARCHIVE_END)
        assert SPANS["tuning"] == as_dates[1] == TUNING_SET
        assert SPANS["main"] == as_dates[2] == MAIN_SET

    def test_the_two_sets_tile_the_span(self) -> None:
        """§4.3: "The archive is partitioned into two disjoint sets"; so the whole span's cleaning
        reads every day of both and no other."""
        tuning, main, whole = SPANS["tuning"], SPANS["main"], SPANS["archive"]
        assert tuning[1] + timedelta(days=1) == main[0]
        assert (tuning[0], main[1]) == whole
        assert len(phase1_run.span_days("archive")) == 6_362  # the 2026-11-07 table's count

    def test_an_unknown_span_is_refused(self) -> None:
        with pytest.raises(ValueError):
            phase1_run.span_days("replication")


# -------------------------------------------------------------------------- the measured gaps


def _diagnostics_entry() -> str:
    text = (_ROOT / "docs" / "phase1_diagnostics.md").read_text(encoding="utf-8")
    start = text.index("## 2026-11-07 — The daily files are served again")
    return text[start : text.index("\n## ", start + 1)]


class TestTheMeasuredGaps:
    def test_the_absent_days_are_the_ones_the_record_lists(self) -> None:
        """``docs/phase1_diagnostics.md`` 2026-11-07, "Study 1's missing days": read from the
        bullet as written, ranges ("1998-08-01 to 04") expanded, wrapped across its two lines."""
        entry = _diagnostics_entry()
        bullet = entry[entry.index("**Study 1's missing days.**") :]
        bullet = bullet[: bullet.index("\n- None of them")]
        days: set[date] = set()
        for year, month, day, to in re.findall(r"(\d{4})-(\d{2})-(\d{2})(?: to (\d{2}))?", bullet):
            first = date(int(year), int(month), int(day))
            last = first.replace(day=int(to)) if to else first
            days.update(first + timedelta(days=i) for i in range((last - first).days + 1))
        assert days == KNOWN_ABSENT_DAYS
        assert len(KNOWN_ABSENT_DAYS) == 31  # the table's "31 (0.5%)"
        assert "| Study 1, 1998-08-01 to 2015-12-31 | 6,362 | 6,331 | 31 (0.5%) |" in entry

    def test_the_undersized_day_is_one_the_record_names(self) -> None:
        """The other two the record lists as unreadable declare a trial size of 32 (2026-12-26)."""
        entry = _diagnostics_entry()
        assert "`basketdata-2014-01-01.csv.gz` is served at 46 bytes" in entry
        headers = {date(2012, 11, 12), date(2012, 11, 13)}
        assert {date(2014, 1, 1)} == KNOWN_UNDERSIZED_DAYS - headers
        assert headers < KNOWN_UNDERSIZED_DAYS
        assert not KNOWN_UNDERSIZED_DAYS & KNOWN_ABSENT_DAYS

    def test_every_measured_gap_lies_in_the_span(self) -> None:
        assert all(ARCHIVE_START <= d <= ARCHIVE_END for d in KNOWN_ABSENT_DAYS)


class TestTheRegistryPin:
    def test_the_pin_is_the_phase4_calendars(self) -> None:
        """One snapshot read by both runs: the Phase-4 calendar's builder holds the same digest."""
        source = (_ROOT / "scripts" / "study1_phase4_control_sizing.py").read_text(encoding="utf-8")
        match = re.search(r'REGISTRY_SHA256 = "([0-9a-f]{64})"', source)
        assert match is not None
        assert match.group(1) == REGISTRY_SNAPSHOT_SHA256

    def test_the_pin_is_the_snapshot_check_1_ran_on(self) -> None:
        """``docs/phase1_diagnostics.md`` 2026-11-13: "sha256 `ee5479c1…`"."""
        text = (_ROOT / "docs" / "phase1_diagnostics.md").read_text(encoding="utf-8")
        entry = text[text.index("## 2026-11-13 — §11's check 1") :]
        assert "`data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1…`" in entry
        assert REGISTRY_SNAPSHOT_SHA256.startswith("ee5479c1")


# ----------------------------------------------------------------------------- the lock state


class _Repo:
    """A git repository standing in for the project, with the files the lock state reads."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.driver = root / "scripts" / "study1_phase1_run.py"
        (root / "docs").mkdir(parents=True)
        (root / "src" / "gcpsig").mkdir(parents=True)
        (root / "scripts").mkdir()
        (root / "src" / "gcpsig" / "__init__.py").write_text("")
        self.driver.write_text("# stand-in\n")
        self.header("_the registration commit R to be recorded at registration_")
        self._git("init", "-q")

    def _git(self, *args: str) -> str:
        env = {"PATH": SYSTEM_PATH, "HOME": str(self.root), "GIT_CONFIG_NOSYSTEM": "1"}
        done = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=self.root,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        return done.stdout.strip()

    def header(self, companion: str) -> None:
        (self.root / "docs" / "pre_registration.md").write_text(
            f"# Pre-Registration\n\n**Companion code:** {companion}\n\n---\n\n## Lock-in clause\n"
        )

    def commit(self, message: str) -> str:
        self._git("add", "-A")
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "HEAD")

    def state(self) -> phase1_run.LockState:
        return read_lock_state(self.root, driver=self.driver)


@pytest.fixture
def repo(tmp_path: Path) -> _Repo:
    return _Repo(tmp_path / "repo")


def _record_r(repo: _Repo, r: str) -> str:
    """Record R in the header, as the commit after registration does."""
    repo.header(f"the registration commit R `{r}`, filed on OSF")
    return repo.commit("record R")


class TestTheLockState:
    def test_a_draft_records_no_r(self, repo: _Repo) -> None:
        head = repo.commit("draft")
        state = repo.state()
        assert state.head == head
        assert state.registration_commit is None and not state.registration_unreadable
        assert state.calibration_commit is None
        assert contact_failures(state, Contact.TUNING)

    def test_r_recorded_lets_the_tuning_set_in_and_not_the_main_set(self, repo: _Repo) -> None:
        r = repo.commit("R")
        _record_r(repo, r)
        state = repo.state()
        assert state.registration_commit == r
        assert state.head_contains_r and state.code_at_r
        assert contact_failures(state, Contact.TUNING) == []
        assert contact_failures(state, Contact.MAIN)

    def test_an_abbreviated_r_resolves(self, repo: _Repo) -> None:
        r = repo.commit("R")
        _record_r(repo, r[:12])
        assert repo.state().registration_commit == r

    def test_k_after_r_lets_the_main_set_in(self, repo: _Repo) -> None:
        r = repo.commit("R")
        _record_r(repo, r)
        (repo.root / "configs").mkdir()
        (repo.root / "configs" / "registered.yaml").write_text("schema_version: 1\n")
        k = repo.commit("K")
        state = repo.state()
        assert state.calibration_commit == k and state.k_descends_from_r
        assert contact_failures(state, Contact.MAIN) == []

    def test_configs_moved_since_k_is_read_and_closes_both(self, repo: _Repo) -> None:
        """Review round 11, C1: the paths under ``configs/`` that differ from K's, the era freeze
        aside (amendment 2026-12-05, second entry), are read from the commits; an edit before K
        is K's own and is not."""
        (repo.root / "configs").mkdir()
        (repo.root / "configs" / "rotten_eggs.json").write_text("[]\n")
        r = repo.commit("R")
        _record_r(repo, r)
        (repo.root / "configs" / "rotten_eggs.json").write_text('["before K"]\n')
        repo.commit("before K")
        assert repo.state().configs_moved_since_k == ()
        (repo.root / "configs" / "registered.yaml").write_text("schema_version: 1\n")
        repo.commit("K")
        assert repo.state().configs_moved_since_k == ()
        (repo.root / "configs" / "era_freeze.json").write_text("{}\n")
        repo.commit("F")
        state = repo.state()
        assert state.configs_moved_since_k == ()
        assert contact_failures(state, Contact.MAIN) == []
        (repo.root / "configs" / "rotten_eggs.json").write_text('["after K"]\n')
        (repo.root / "configs" / "added.json").write_text("{}\n")
        repo.commit("after K")
        state = repo.state()
        assert state.configs_moved_since_k == ("configs/added.json", "configs/rotten_eggs.json")
        assert state.as_record()["configs_moved_since_k"] == [
            "configs/added.json",
            "configs/rotten_eggs.json",
        ]
        assert contact_failures(state, Contact.TUNING)
        assert contact_failures(state, Contact.MAIN)

    def test_code_moved_since_r_closes_both(self, repo: _Repo) -> None:
        r = repo.commit("R")
        _record_r(repo, r)
        (repo.root / "src" / "gcpsig" / "moved.py").write_text("x = 1\n")
        repo.commit("a change to src/ after R")
        state = repo.state()
        assert not state.code_at_r
        assert contact_failures(state, Contact.TUNING)

    def test_a_driver_moved_since_r_closes_both(self, repo: _Repo) -> None:
        r = repo.commit("R")
        _record_r(repo, r)
        repo.driver.write_text("# edited after R\n")
        repo.commit("the driver edited after R")
        assert not repo.state().code_at_r

    def test_a_k_older_than_r_does_not_count(self, repo: _Repo) -> None:
        (repo.root / "configs").mkdir()
        (repo.root / "configs" / "registered.yaml").write_text("schema_version: 1\n")
        k = repo.commit("registered.yaml before R")
        (repo.root / "src" / "gcpsig" / "later.py").write_text("y = 2\n")
        r = repo.commit("R")
        _record_r(repo, r)
        state = repo.state()
        assert state.calibration_commit == k and not state.k_descends_from_r
        assert contact_failures(state, Contact.MAIN)
        assert contact_failures(state, Contact.TUNING) == []

    def test_an_r_git_cannot_read_closes_both(self, repo: _Repo) -> None:
        repo.commit("R")
        _record_r(repo, "1234567890abcdef1234567890abcdef12345678")
        state = repo.state()
        assert state.registration_unreadable and state.registration_commit is None
        assert contact_failures(state, Contact.TUNING)

    def test_the_real_repository_reads_as_its_header_says(self) -> None:
        """The project's own pre-registration, read as the driver reads it: while it records no R,
        no step may touch the archive."""
        if not (_ROOT / ".git").exists():
            pytest.skip(
                "the lock state reads this checkout's git state, which a harness copy lacks"
            )
        driver = _ROOT / "scripts" / "study1_phase1_run.py"
        state = read_lock_state(_ROOT, driver=driver)
        header_r = registration_commit(
            (_ROOT / "docs" / "pre_registration.md").read_text(encoding="utf-8")
        )
        if header_r is not None:
            pytest.skip("the pre-registration records R; this case is the draft's")
        assert state.registration_commit is None
        assert contact_failures(state, Contact.TUNING)
        assert contact_failures(state, Contact.MAIN)


class TestTheContactRules:
    """Each cell of the rule, against the Lock-in clause: "Registration comes first because the
    archive is read only after it (§11)"; "Before any main-set file is read: K's hash and the
    manifest are filed on OSF"."""

    def test_the_tuning_set_needs_r(self) -> None:
        assert contact_failures(DRAFT, Contact.TUNING)
        assert contact_failures(AFTER_R, Contact.TUNING) == []

    def test_the_main_set_needs_k(self) -> None:
        assert contact_failures(AFTER_R, Contact.MAIN)
        assert contact_failures(AFTER_K, Contact.MAIN) == []

    @pytest.mark.parametrize(
        "change",
        [
            {"head_contains_r": False},
            {"code_at_r": False},
            {"registration_unreadable": True},
            {"registration_commit": None},
        ],
        ids=["head_without_r", "code_moved", "r_unreadable", "no_r"],
    )
    def test_each_r_condition_closes_both(self, change: dict[str, Any]) -> None:
        state = replace(AFTER_K, **change)
        assert contact_failures(state, Contact.TUNING)
        assert contact_failures(state, Contact.MAIN)

    @pytest.mark.parametrize(
        "change",
        [{"calibration_commit": None}, {"k_descends_from_r": False}],
        ids=["no_k", "k_not_after_r"],
    )
    def test_each_k_condition_closes_the_main_set_only(self, change: dict[str, Any]) -> None:
        state = replace(AFTER_K, **change)
        assert contact_failures(state, Contact.TUNING) == []
        assert contact_failures(state, Contact.MAIN)

    def test_configs_moved_since_k_closes_both(self) -> None:
        """Review round 11, C1: once K is in the step's history every step that reads ``configs/``
        holds it to K's, the tuning set's as the main set's."""
        state = replace(AFTER_K, configs_moved_since_k=("configs/rotten_eggs.json",))
        assert contact_failures(state, Contact.TUNING)
        assert contact_failures(state, Contact.MAIN)
        assert len(configs_failures(state)) == 1
        assert configs_failures(AFTER_K) == []

    def test_a_refusal_is_its_own_type(self) -> None:
        """Typed, so the driver tells an order refusal (exit 3) from a bad input (exit 1)."""
        with pytest.raises(ContactOrderError):
            require_contact(DRAFT, Contact.TUNING)
        require_contact(AFTER_R, Contact.TUNING)
        assert issubclass(ContactOrderError, RuntimeError)
        assert not issubclass(ContactOrderError, ValueError)


# --------------------------------------------------------------------------- the manifest


class TestTheManifest:
    def _write(self, raw: Path, lines: list[str]) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        (raw / FETCH_MANIFEST).write_text("".join(lines))

    def test_a_later_line_replaces_an_earlier_one(self, tmp_path: Path) -> None:
        day = {"kind": "day", "day": "1999-01-02"}
        self._write(
            tmp_path,
            [
                json.dumps({**day, "status": "absent"}) + "\n",
                json.dumps({**day, "status": "fetched", "sha256": "0" * 64, "size": 5}) + "\n",
            ],
        )
        (rec,) = read_manifest(tmp_path).values()
        assert (rec.status, rec.sha256, rec.size) == ("fetched", "0" * 64, 5)

    def test_an_unfinished_last_line_is_not_read(self, tmp_path: Path) -> None:
        self._write(
            tmp_path,
            [json.dumps({"kind": "day", "day": "1999-01-02", "status": "absent"}) + "\n", '{"kin'],
        )
        assert list(read_manifest(tmp_path)) == [date(1999, 1, 2)]

    @pytest.mark.parametrize(
        "line",
        [
            "not json",
            json.dumps({"kind": "other"}),
            json.dumps({"kind": "day", "day": "1999-01-02", "status": "maybe"}),
            json.dumps({"kind": "day", "day": "1999-01-02", "status": "fetched", "size": 1}),
            json.dumps({"kind": "day", "day": "nope", "status": "absent"}),
            json.dumps({"kind": "day", "day": "1999-01-02", "status": "failed", "reason": "x"}),
            json.dumps({"kind": "day", "day": "1999-01-02", "status": "failed", "body_bytes": -1}),
        ],
        ids=[
            "not_json",
            "unknown_kind",
            "unknown_status",
            "fetched_without_sha",
            "no_day",
            "unknown_failure",
            "negative_body",
        ],
    )
    def test_a_malformed_line_is_refused(self, tmp_path: Path, line: str) -> None:
        self._write(tmp_path, [line + "\n"])
        with pytest.raises(ValueError):
            read_manifest(tmp_path)

    def test_the_completeness_says_why_each_day_is_missing(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Over 1998-08-03 to 08-07: 08-03 and 08-04 are among the 2026-11-07 gaps, so their 404
        passes; 08-05's 404 does not; 08-06 failed; 08-07 was never asked for."""
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(1998, 8, 3), date(1998, 8, 7)))
        lines = [
            {"kind": "day", "day": "1998-08-03", "status": "absent"},
            {"kind": "day", "day": "1998-08-04", "status": "absent"},
            {"kind": "day", "day": "1998-08-05", "status": "absent"},
            {"kind": "day", "day": "1998-08-06", "status": "failed"},
        ]
        self._write(tmp_path, [json.dumps(line) + "\n" for line in lines])
        report = completeness_report(tmp_path, "archive")
        by_day = {m["day"]: m for m in report["missing"]}
        assert {d: (m["status"], m["passable"]) for d, m in by_day.items()} == {
            "1998-08-03": ("absent", True),
            "1998-08-04": ("absent", True),
            "1998-08-05": ("absent", False),
            "1998-08-06": ("failed", False),
            "1998-08-07": ("not_requested", False),
        }
        assert report["counts"] == {"fetched": 0, "absent": 3, "failed": 1, "not_requested": 1}
        assert not report["complete"] and not report["cleanable"]

    @pytest.mark.parametrize(
        ("failure", "passable"),
        [
            ({"reason": "below_size_floor", "body_bytes": 46}, True),
            ({"reason": "not_gzip", "body_bytes": 46}, True),
            ({"reason": "below_size_floor", "body_bytes": 47}, False),
            ({"reason": "request_error", "body_bytes": None}, False),
            ({"reason": "http_status", "body_bytes": None}, False),
            ({}, False),
        ],
        ids=["the_46_byte_body", "as_not_gzip", "another_body", "no_answer", "a_status", "no_why"],
    )
    def test_the_undersized_day_passes_only_as_the_body_measured(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        failure: dict[str, Any],
        passable: bool,
    ) -> None:
        """2014-01-01 passes the cleaning only when its failure is the 46-byte body the server
        sent on 2026-11-07 (``docs/phase1_diagnostics.md``), refused for its content; a timeout, a
        status, another body, or a line from before the reason was recorded does not (review
        round 11, F-S-D = F-I1)."""
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(2014, 1, 1), date(2014, 1, 1)))
        line = {"kind": "day", "day": "2014-01-01", "status": "failed", **failure}
        self._write(tmp_path, [json.dumps(line) + "\n"])
        report = completeness_report(tmp_path, "archive")
        assert report["missing"][0]["listed"]
        assert report["missing"][0]["passable"] is passable and report["cleanable"] is passable

    def test_a_measured_gap_now_served_is_named(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(1998, 8, 4), date(1998, 8, 4)))
        line = {"kind": "day", "day": "1998-08-04", "status": "fetched", "sha256": "1" * 64}
        self._write(tmp_path, [json.dumps({**line, "size": 9}) + "\n"])
        report = completeness_report(tmp_path, "archive")
        assert report["complete"] and report["listed_days_served"] == ["1998-08-04"]


class TestTheRecordOfTheDaysNotHeld:
    """§4.1 as amended 2026-12-08 (first entry): "The days the cleaned archive does not hold are
    listed in one data file outside the code ... A day absent or failed that the file does not
    list stops Phase 1 for that span. It is asked for again, and if it stays absent or
    unreadable it is added to the file by an amendment ...; it is never added by a change to the
    code." Each test writes its own record and points the completeness report at it, so a day
    passes or stops on what the file says."""

    @staticmethod
    def _record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *rows: str) -> Path:
        path = tmp_path / "days_not_held.csv"
        path.write_text("day,outcome,seen,evidence\n" + "".join(f"{r}\n" for r in rows))
        monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", path)
        return path

    @staticmethod
    def _manifest(raw: Path, *lines: dict[str, Any]) -> None:
        raw.mkdir(parents=True, exist_ok=True)
        (raw / FETCH_MANIFEST).write_text("".join(json.dumps(line) + "\n" for line in lines))

    @pytest.mark.parametrize("listed", [True, False])
    def test_an_absent_day_passes_only_when_the_file_lists_it(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, listed: bool
    ) -> None:
        """2003-06-10 is in no record of this project's; a 404 passes the cleaning only once the
        file lists it, and the report cites the file it read by its sha256."""
        rows = ("2003-06-10,absent,2026-12-10,HTTP 404",) if listed else ()
        path = self._record(tmp_path, monkeypatch, *rows)
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(2003, 6, 10), date(2003, 6, 10)))
        self._manifest(tmp_path / "raw", {"kind": "day", "day": "2003-06-10", "status": "absent"})
        report = completeness_report(tmp_path / "raw", "archive")
        (missing,) = report["missing"]
        assert (missing["listed"], missing["passable"], report["cleanable"]) == (
            listed,
            listed,
            listed,
        )
        assert report["days_not_held"] == {
            "path": "docs/archive_days_not_held.csv",
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "n_days": len(rows),
        }

    @pytest.mark.parametrize(
        ("record", "line", "passable"),
        [
            ("absent,2026-11-07,HTTP 404", {"status": "absent"}, True),
            ("absent,2026-11-07,HTTP 404", {"status": "failed", "reason": "request_error"}, False),
            ("absent,2026-11-07,HTTP 404", {"status": "failed"}, False),
            ("unreadable,2026-11-07,46 bytes", {"status": "absent"}, False),
            (
                "unreadable,2026-11-07,46 bytes",
                {"status": "failed", "reason": "not_gzip", "body_bytes": 46},
                True,
            ),
            (
                "unreadable,2026-11-07,46 bytes",
                {"status": "failed", "reason": "not_gzip", "body_bytes": 47},
                False,
            ),
            (
                "unreadable,2026-11-07,a gzip cut short",
                {"status": "failed", "reason": "not_gzip", "body_bytes": 900},
                True,
            ),
            (
                "unreadable,2026-11-07,a gzip cut short",
                {"status": "failed", "reason": "http_status"},
                False,
            ),
        ],
        ids=[
            "absent_404",
            "absent_timeout",
            "absent_no_reason",
            "unreadable_404",
            "unreadable_its_size",
            "unreadable_another_size",
            "unreadable_no_size_recorded",
            "unreadable_a_status",
        ],
    )
    def test_a_listed_day_passes_only_as_the_server_did_what_the_file_says(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        record: str,
        line: dict[str, Any],
        passable: bool,
    ) -> None:
        """A failed day "is asked for again": a listed day whose request did not complete, or
        whose server now does another thing than the file records, is not passed on the listing.
        The evidence is read for a body's size where it gives one ("46 bytes"), and for nothing
        otherwise (round 11's F-S-D = F-I1, read from the file for every listed day)."""
        self._record(tmp_path, monkeypatch, f"2003-06-10,{record}")
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(2003, 6, 10), date(2003, 6, 10)))
        self._manifest(tmp_path / "raw", {"kind": "day", "day": "2003-06-10", **line})
        report = completeness_report(tmp_path / "raw", "archive")
        assert report["missing"][0]["listed"]
        assert report["missing"][0]["passable"] is passable and report["cleanable"] is passable

    def test_a_listed_day_the_server_now_serves_is_named_and_fetched(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._record(tmp_path, monkeypatch, "2003-06-10,absent,2026-11-07,HTTP 404")
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(2003, 6, 10), date(2003, 6, 10)))
        line = {"kind": "day", "day": "2003-06-10", "status": "fetched", "sha256": "1" * 64}
        self._manifest(tmp_path / "raw", {**line, "size": 9})
        report = completeness_report(tmp_path / "raw", "archive")
        assert report["complete"] and report["missing"] == []
        assert report["listed_days_served"] == ["2003-06-10"]

    def test_a_record_of_another_form_stops_the_report(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._record(tmp_path, monkeypatch, "2003-06-10,lost,2026-11-07,HTTP 404")
        monkeypatch.setitem(phase1_run.SPANS, "archive", (date(2003, 6, 10), date(2003, 6, 10)))
        self._manifest(tmp_path / "raw", {"kind": "day", "day": "2003-06-10", "status": "absent"})
        with pytest.raises(DaysNotHeldError):
            completeness_report(tmp_path / "raw", "archive")

    def test_the_record_is_the_committed_file(self) -> None:
        assert phase1_run.DAYS_NOT_HELD_PATH == _ROOT / "docs" / "archive_days_not_held.csv"
        assert phase1_run.read_days_not_held().citation()["n_days"] == 34


class TestTheTwoOutOfBoundReadings:
    """§4.1 as amended 2026-12-08 (second entry): "If the first is zero, the stream may have been
    cleaned upstream. If the second is zero, the retention rule and the §8 out-of-bound arm are
    reported as having had nothing to act on."""

    @pytest.mark.parametrize(
        ("served", "retained", "upstream", "nothing"),
        [(0, 0, True, True), (5, 0, False, True), (5, 3, False, False), (5, 5, False, False)],
    )
    def test_each_zero_is_read_on_its_own_count(
        self, served: int, retained: int, upstream: bool, nothing: bool
    ) -> None:
        reading = phase1_run.out_of_bound_reading(served, retained)
        assert reading == {
            "served": served,
            "retained": retained,
            "stream_may_be_cleaned_upstream": upstream,
            "nothing_to_act_on": nothing,
        }
        assert isinstance(phase1_run.out_of_bound_disclosure(served, retained), str)

    @pytest.mark.parametrize(("served", "retained"), [(-1, 0), (0, -1), (3, 4)])
    def test_counts_that_cannot_be_are_refused(self, served: int, retained: int) -> None:
        with pytest.raises(ValueError):
            phase1_run.out_of_bound_reading(served, retained)
        with pytest.raises(ValueError):
            phase1_run.out_of_bound_disclosure(served, retained)


# -------------------------------------------------------------------------------- coverage


def _archive(
    directory: Path, seconds: list[int], *, eggs: int = 3, group_rows: int | None = None
) -> None:
    """Write a cleaned year file holding rows at ``seconds`` (epoch), ``eggs`` a second."""
    directory.mkdir(parents=True, exist_ok=True)
    by_year: dict[int, list[int]] = {}
    for s in seconds:
        by_year.setdefault(datetime.fromtimestamp(s, UTC).year, []).append(s)
    for year, secs in by_year.items():
        ts = np.repeat(np.asarray(sorted(secs), dtype=np.int64), eggs)
        table = pa.Table.from_pandas(
            pd.DataFrame(
                {
                    "timestamp": pd.to_datetime(ts, unit="s", utc=True),
                    "egg_id": np.tile(np.arange(1, eggs + 1, dtype=np.int32), len(secs)),
                    "trial_sum": np.full(ts.size, np.nan, dtype=np.float32),
                    "out_of_bound": np.zeros(ts.size, dtype=bool),
                    "rotten": np.zeros(ts.size, dtype=bool),
                }
            ),
            schema=PARQUET_SCHEMA,
            preserve_index=False,
        )
        pq.write_table(table, directory / f"{year}.parquet", row_group_size=group_rows)


def _epoch(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())


def _moment(epoch: int) -> datetime:
    return datetime.fromtimestamp(epoch, UTC)


class TestWindowSecondsPresent:
    """Oracle: the size of the set of written seconds inside each window, both ends included."""

    def test_a_split_second_is_counted_once(self, tmp_path: Path) -> None:
        """Three eggs a second and seven rows a group, so most seconds straddle two groups."""
        base = _epoch("2001-03-01T00:00:00")
        written = [base + s for s in range(0, 40) if s not in {10, 11, 25}]
        _archive(tmp_path, written, group_rows=7)
        assert pq.ParquetFile(tmp_path / "2001.parquet").num_row_groups > 10  # the premise
        windows = [
            (base + 5, base + 30),
            (base, base + 39),
            (base + 10, base + 11),
            (base + 39, base + 45),
        ]
        got = window_seconds_present(tmp_path, [(_moment(a), _moment(b)) for a, b in windows])
        expected = [len([s for s in written if a <= s <= b]) for a, b in windows]
        assert got == expected == [23, 37, 0, 1]

    def test_a_window_across_the_new_year_reads_both_files(self, tmp_path: Path) -> None:
        base = _epoch("2001-12-31T23:59:50")
        written = list(range(base, base + 20))
        _archive(tmp_path, written)
        assert {p.name for p in tmp_path.glob("*.parquet")} == {"2001.parquet", "2002.parquet"}
        got = window_seconds_present(tmp_path, [(_moment(base + 2), _moment(base + 17))])
        assert got == [16]

    def test_a_missing_year_holds_nothing(self, tmp_path: Path) -> None:
        tmp_path.mkdir(exist_ok=True)
        got = window_seconds_present(
            tmp_path, [(datetime(2003, 1, 1, tzinfo=UTC), datetime(2003, 1, 1, 0, 1, tzinfo=UTC))]
        )
        assert got == [0]

    def test_a_row_of_null_trials_is_a_held_second(self, tmp_path: Path) -> None:
        """Every trial written here is NaN: the second is held, as a row; §4.2's null fraction is
        another reading."""
        base = _epoch("2001-05-05T00:00:00")
        _archive(tmp_path, [base, base + 1])
        assert window_seconds_present(tmp_path, [(_moment(base), _moment(base + 1))]) == [2]


# -------------------------------------------------------------------------- the verdict reader


def _envelope(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """A verdict of the form :func:`phase1_run.reproduce` writes, with the pins moved onto it."""
    corr = tmp_path / "corr.json"
    corr.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_sha256": "e" * 64,
                "renumbered": [],
                "published_without_registry_row": [],
                "accepted_without_published_value": [],
            }
        )
    )
    monkeypatch.setattr(phase1_run, "CORRESPONDENCE_PATH", corr)
    compared = [{"event_id": 1}, {"event_id": 2}]
    # The checks' figures as the writer gives them (O-S4 = O-I2): check 1 one value short, so it
    # fails; check 2's composites agree, so it passes.
    checks = phase1_envelope("d" * 40)["result"]["reproduction"]
    record = {**checks["published_record"], "count": 499, "count_matches": False}
    return {
        "control_id": CONTROL_ID,
        "git_commit": "d" * 40,
        "result": {
            "inputs": {
                "registry_sha256": REGISTRY_SNAPSHOT_SHA256,
                "published_sha256": "e" * 64,
                "span": {"first_day": "1998-08-01", "last_day": "2015-12-31"},
                "days_not_held": DAYS_NOT_HELD_CITATION,
            },
            "reproduction": {
                "reproduced": False,
                "published_record": {**record, "passed": False},
                "pipeline": {
                    **checks["pipeline"],
                    "passed": True,
                    "compared": compared,
                    "left_out": [{"event_id": 3, "reason_class": "day_not_held", "reason": "why"}],
                },
            },
            "window_coverage": [
                {
                    "event_id": 1,
                    "seconds_registered": 60,
                    "seconds_present": 60,
                    "coverage": "full",
                    "compared": True,
                },
                {
                    "event_id": 2,
                    "seconds_registered": 60,
                    "seconds_present": 30,
                    "coverage": "partial",
                    "compared": True,
                },
                {
                    "event_id": 3,
                    "seconds_registered": 60,
                    "seconds_present": 0,
                    "coverage": "none",
                    "compared": False,
                },
            ],
            # The writer's disclosure of check 1's departure beside rounding (round 11, C4),
            # :func:`phase1_envelope`'s: check 1's figures are its.
            "disclosures": phase1_envelope("d" * 40)["result"]["disclosures"],
        },
    }


class TestTheVerdictReader:
    def test_a_well_formed_verdict_reads(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        reading = read_phase1_verdict(_envelope(monkeypatch, tmp_path))
        assert reading.reproduced is False and reading.pipeline_passed is True
        assert (reading.n_compared, reading.n_left_out) == (2, 1)
        assert reading.partly_covered_compared == (2,)
        assert (reading.first_day, reading.last_day) == (date(1998, 8, 1), date(2015, 12, 31))

    @pytest.mark.parametrize(
        "tamper",
        [
            lambda e: e.update(control_id="phase4_anomaly_scan"),
            lambda e: e.update(git_commit="unknown"),
            lambda e: e["result"]["inputs"].update(registry_sha256="0" * 64),
            lambda e: e["result"]["inputs"].update(published_sha256="0" * 64),
            lambda e: e["result"]["reproduction"].update(reproduced=True),
            lambda e: e["result"]["window_coverage"][1].update(coverage="full"),
            lambda e: e["result"]["window_coverage"][0].update(seconds_present=61),
            lambda e: e["result"]["window_coverage"][2].update(compared=True),
            lambda e: e["result"]["window_coverage"].pop(1),
            lambda e: e["result"]["window_coverage"][0].update(seconds_present=60.0),
            lambda e: e["result"]["inputs"].pop("span"),
            lambda e: e["result"]["inputs"]["span"].update(first_day="2016-01-01"),
            lambda e: e["result"]["inputs"]["span"].update(last_day="2015-12-32"),
            lambda e: e["result"]["inputs"]["span"].update(first_day=None),
        ],
        ids=[
            "control_id",
            "commit",
            "registry",
            "published",
            "reproduced_flipped",
            "coverage_misread",
            "more_held_than_registered",
            "comparison_disagrees",
            "compared_without_row",
            "not_whole_seconds",
            "no_span",
            "span_backwards",
            "span_not_a_date",
            "span_not_a_string",
        ],
    )
    def test_a_tampered_verdict_is_refused(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tamper: Any
    ) -> None:
        envelope = _envelope(monkeypatch, tmp_path)
        assert phase1_verdict_failures(envelope) == []  # the mirror: untampered, it reads
        bad = copy.deepcopy(envelope)
        tamper(bad)
        assert phase1_verdict_failures(bad)
        with pytest.raises(ValueError):
            read_phase1_verdict(bad)


# ---------------------------------------------------------------------------- the Phase-1 hold

#: The main set's edges, the hold's oracle (§4.3, ``gcpsig.config.MAIN_SET``).
MAIN_FIRST, MAIN_LAST = MAIN_SET
ONE_DAY = timedelta(days=1)


def _verdict(tmp_path: Path, **changes: Any) -> Path:
    return write_phase1_verdict(tmp_path / "phase1_reproduction.json", HEAD, **changes)


def _check(envelope: dict[str, Any], block: str) -> dict[str, Any]:
    check: dict[str, Any] = envelope["result"]["reproduction"][block]
    return check


def _uncompared(envelope: dict[str, Any]) -> None:
    """Leave the coverage rows agreeing that nothing was compared, so only check 2 is at fault."""
    for row in envelope["result"]["window_coverage"]:
        row["compared"] = False


def _compared_nothing(envelope: dict[str, Any], *, composites: bool) -> None:
    _check(envelope, "pipeline")["compared"] = []
    if not composites:
        _check(envelope, "pipeline").update(pipeline_composite=None, published_composite=None)
    _uncompared(envelope)


def _pop_compared(envelope: dict[str, Any]) -> None:
    _check(envelope, "pipeline").pop("compared")
    _uncompared(envelope)


def _compared_null(envelope: dict[str, Any]) -> None:
    _check(envelope, "pipeline")["compared"] = None
    _uncompared(envelope)


#: A releasing verdict made unsound one way each: a ``passed`` its own figures do not give, or a
#: check block a reader cannot read (review round 11, O-S4 = O-I2). Oracles: §11's cuts, the
#: 500 values composing to 7.310 within 0.002 and check 2's composites within 0.05 on the events
#: it compared, and ``require_reproduced``'s contract that a verdict is refused by the hold's type.
UNSOUND_CHECKS: dict[str, Any] = {
    "check_1_a_value_short": lambda e: _check(e, "published_record").update(
        count=499, count_matches=False
    ),
    "check_1_composites_off_the_total": lambda e: _check(e, "published_record").update(
        composites={"stouffer": 7.4, "chi2_600": 7.2},
        returns_total={"stouffer": False, "chi2_600": False},
        composition=None,
    ),
    "check_1_an_event_without_a_value_unnamed": lambda e: _check(e, "published_record").update(
        accepted_without_published_z=[7]
    ),
    "check_1_no_count": lambda e: _check(e, "published_record").pop("count"),
    "check_2_six_bands_out": lambda e: _check(e, "pipeline").update(
        pipeline_composite=1.0 + 6 * PIPELINE_BAND
    ),
    "check_1_read_against_another_band": lambda e: _check(e, "published_record").update(band=0.5),
    "check_2_read_against_another_band": lambda e: _check(e, "pipeline").update(band=1.0),
    "check_2_compared_nothing": lambda e: _compared_nothing(e, composites=True),
    "check_2_compared_nothing_composites_null": lambda e: _compared_nothing(e, composites=False),
    "check_2_no_left_out": lambda e: _check(e, "pipeline").pop("left_out"),
    "check_2_no_compared": _pop_compared,
    "check_2_compared_null": _compared_null,
    "check_2_an_event_number_a_list": lambda e: _check(e, "pipeline")["compared"][0].update(
        event_id=[1]
    ),
    # Amendment 2026-12-08, third entry: two compared and one left out for want of a statistic
    # is three the first two reasons leave, at a floor of three, stated so; it cannot pass.
    "check_2_below_its_floor": lambda e: _check(e, "pipeline").update(
        left_out=[{"event_id": 9, "reason_class": "no_usable_statistic", "reason": "x"}],
        n_eligible=3,
        floor=3,
    ),
    # A count its events do not give, though the pass they give is the one it reads.
    "check_2_floor_misstated": lambda e: _check(e, "pipeline").update(n_eligible=1, floor=1),
    "check_2_another_floor_percent": lambda e: _check(e, "pipeline").update(floor_percent=90),
    "check_2_within_band_misstated": lambda e: _check(e, "pipeline").update(within_band=False),
    "check_2_left_out_without_a_reason_class": lambda e: _check(e, "pipeline").update(
        left_out=[{"event_id": 9, "reason": "x"}]
    ),
    "check_2_left_out_with_another_reason_class": lambda e: _check(e, "pipeline").update(
        left_out=[{"event_id": 9, "reason_class": "its_value", "reason": "x"}]
    ),
    "check_2_read_another_record_of_days": lambda e: _check(e, "pipeline").update(
        days_not_held_sha256="0" * 64
    ),
    "check_2_no_record_of_days_cited": lambda e: e["result"]["inputs"].pop("days_not_held"),
    # Amendment 2026-12-08, fifth entry: the same-event rule's failures fail check 1.
    "check_1_a_same_event_failure": lambda e: _check(e, "published_record")["same_event"][
        "failures"
    ].append({"kind": "neither", "row": 400, "event": 400, "others": []}),
    "check_1_same_event_rule_at_other_settings": lambda e: _check(e, "published_record")[
        "same_event"
    ]["rule"].update(prefix=3),
    "check_1_no_same_event_rule": lambda e: _check(e, "published_record").pop("same_event"),
}


class TestThePhase1Hold:
    """``proposal_v2.tex``, Phase 1: "On failure: a Phase 1 hold". A real run of Phases 3-5 is
    released only by a Phase-1 verdict that reads reproduced, at its own commit, covering the main
    set. Each refusal below is one condition failing on an otherwise releasing verdict."""

    def test_a_reproduced_verdict_at_this_commit_releases_the_run(self, tmp_path: Path) -> None:
        path = _verdict(tmp_path)
        seen = require_reproduced(path, git_head=HEAD)
        assert seen == {
            "verdict": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "git_commit": HEAD,
            "first_day": ARCHIVE_START.isoformat(),
            "last_day": ARCHIVE_END.isoformat(),
        }

    def test_the_main_set_exactly_releases(self, tmp_path: Path) -> None:
        """The edge: a verdict on exactly the main set covers it (mirror of the next test)."""
        path = _verdict(tmp_path, first_day=MAIN_FIRST, last_day=MAIN_LAST)
        assert require_reproduced(path, git_head=HEAD)["first_day"] == MAIN_FIRST.isoformat()

    @pytest.mark.parametrize(
        "span",
        [(MAIN_FIRST + ONE_DAY, MAIN_LAST), (MAIN_FIRST, MAIN_LAST - ONE_DAY)],
        ids=["a_day_late", "a_day_short"],
    )
    def test_a_dry_runs_verdict_short_of_the_main_set_is_refused(
        self, tmp_path: Path, span: tuple[date, date]
    ) -> None:
        """A Phase-1 run on a synthetic archive of a few days (the driver's own tests) covers no
        main set, and releases no real run."""
        path = _verdict(tmp_path, first_day=span[0], last_day=span[1])
        with pytest.raises(Phase1HoldError):
            require_reproduced(path, git_head=HEAD)

    def test_a_verdict_that_does_not_reproduce_is_refused(self, tmp_path: Path) -> None:
        """§11: "failure to reproduce triggers a Phase 1 hold"."""
        envelope = phase1_envelope(HEAD, reproduced=False)
        assert phase1_verdict_failures(envelope) == []  # a well-formed verdict, read as failing
        with pytest.raises(Phase1HoldError):
            require_reproduced(_verdict(tmp_path, reproduced=False), git_head=HEAD)

    @pytest.mark.parametrize("cell", sorted(UNSOUND_CHECKS))
    def test_a_check_its_own_figures_do_not_pass_is_refused_as_the_hold(
        self, tmp_path: Path, cell: str
    ) -> None:
        """Each check's ``passed`` is re-derived from the figures stored beside it, and a block a
        reader cannot read is refused by the hold's type, not escaping as ``KeyError`` or
        ``TypeError``: through ``require_reproduced``, which the real drivers of Phases 3-5 call.
        The mirror, the same verdict unchanged, releases (the first test of this class)."""
        envelope = phase1_envelope(HEAD)
        UNSOUND_CHECKS[cell](envelope)
        path = tmp_path / "phase1_reproduction.json"
        path.write_text(json.dumps(envelope))
        with pytest.raises(Phase1HoldError):
            require_reproduced(path, git_head=HEAD)

    @pytest.mark.parametrize(
        ("difference", "releases"),
        [(5 / 128, True), (1 / 16, False)],
        ids=["inside_by_5_128", "outside_by_1_16"],
    )
    def test_check_2_is_read_with_its_own_band(
        self, tmp_path: Path, difference: float, releases: bool
    ) -> None:
        """Round 11's test-vacuity lens, V3: the hold re-derives check 2's ``passed`` from its
        composites, and the suite held them at a difference of 0 and of six bands only, so any band
        in between read the same. Oracle: §11, check 2's composites "within 0.05", at differences
        exactly representable (``docs/testing_instructions.md`` §6) either side of it: 5/128 inside
        releases; 1/16 outside, its ``passed`` still claiming a pass, is refused by the hold."""
        envelope = phase1_envelope(HEAD)
        pipeline = _check(envelope, "pipeline")
        pipeline.update(pipeline_composite=1.0 + difference, published_composite=1.0)
        assert pipeline["pipeline_composite"] - pipeline["published_composite"] == difference
        assert pipeline["passed"] is True and envelope["result"]["reproduction"]["reproduced"]
        path = tmp_path / "phase1_reproduction.json"
        path.write_text(json.dumps(envelope))
        if releases:
            assert require_reproduced(path, git_head=HEAD)["git_commit"] == HEAD
        else:
            with pytest.raises(Phase1HoldError):
                require_reproduced(path, git_head=HEAD)

    def test_another_commits_verdict_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(Phase1HoldError):
            require_reproduced(_verdict(tmp_path), git_head="f" * 40)

    def test_no_verdict_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(Phase1HoldError):
            require_reproduced(None, git_head=HEAD)
        with pytest.raises(Phase1HoldError):
            require_reproduced(tmp_path / "absent.json", git_head=HEAD)

    @pytest.mark.parametrize("bad", ["not json", "[]", "{}"], ids=["not_json", "a_list", "empty"])
    def test_a_file_that_is_no_verdict_is_refused_as_the_hold(
        self, tmp_path: Path, bad: str
    ) -> None:
        """Every refusal for a verdict is the hold's type, so a caller can tell it by type."""
        path = tmp_path / "phase1_reproduction.json"
        path.write_text(bad)
        with pytest.raises(Phase1HoldError):
            require_reproduced(path, git_head=HEAD)

    def test_another_controls_verdict_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "phase1_reproduction.json"
        envelope = phase1_envelope(HEAD)
        envelope["control_id"] = "phase4_anomaly_scan"
        path.write_text(json.dumps(envelope))
        with pytest.raises(Phase1HoldError):
            require_reproduced(path, git_head=HEAD)

    def test_every_reason_is_listed(self) -> None:
        """A verdict failing all three of the hold's own conditions names three reasons; each
        condition alone names one; the releasing verdict none."""
        short: dict[str, Any] = {"first_day": MAIN_FIRST + ONE_DAY, "last_day": MAIN_LAST}
        other = "f" * 40
        assert phase1_hold_failures(phase1_envelope(HEAD), git_head=HEAD) == []
        assert (
            len(phase1_hold_failures(phase1_envelope(HEAD, reproduced=False), git_head=HEAD)) == 1
        )
        assert len(phase1_hold_failures(phase1_envelope(HEAD), git_head=other)) == 1
        assert len(phase1_hold_failures(phase1_envelope(HEAD, **short), git_head=HEAD)) == 1
        everything = phase1_envelope(HEAD, reproduced=False, **short)
        assert len(phase1_hold_failures(everything, git_head=other)) == 3
        assert len(phase1_hold_failures(None, git_head=HEAD)) == 1

    def test_the_hold_is_a_contact_order_refusal(self) -> None:
        """A contact the protocol does not yet allow: the Phase-1 driver's exit 3 reads it so."""
        assert issubclass(Phase1HoldError, ContactOrderError)
