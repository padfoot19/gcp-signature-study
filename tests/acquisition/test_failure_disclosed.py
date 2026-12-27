"""The hold that ends with check 2's failure disclosed (§11, amendment 2026-12-27, second entry).

What is tested: each of §11's three conditions broken alone holds the runs, through the release step's
own script and through the hold every real step calls; whether check 2 passes its band decides
nothing; and what a report says is what the figures give.

Oracles: the conditions as §11 states them, each broken by one edit to a set of made-up files that
meets them all; the figures of the statement, worked by hand; the sha256 of the diagnosis's record,
read from the pre-registration's own text. No real archive file is read: the comparisons, cleaning
records and verdicts are made here, and the made-up diagnosis's record is let through by moving the
one constant that names the real one.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import math
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, ClassVar

import pytest

from gcpsig.acquisition import failure_disclosed as fd
from gcpsig.acquisition import phase1_run
from gcpsig.acquisition.days_not_held import load_days_not_held
from gcpsig.acquisition.phase1_run import CLEAN_RECORD, Phase1HoldError
from gcpsig.acquisition.rotten_list import SOURCE_PATH
from tests.acquisition.phase1_days import (
    BROKEN_RELEASES,
    HEAD,
    MAIN_SET_DAYS,
    MAIN_SET_DAYS_LEFT_OUT,
    break_release,
    phase1_envelope,
    write_phase1_verdict,
)

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "study1_failure_disclosed_release.py"
_COMPARED_AT = "c" * 40
#: Four values a held day has: enough for a value lost, added, moved or doubled to be seen.
_VALUES = 4


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("study1_failure_disclosed_release", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _load_script()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _span() -> list[str]:
    first = date(2000, 1, 1)
    return [(first + timedelta(days=k)).isoformat() for k in range(MAIN_SET_DAYS)]


LEFT_OUT = {day.isoformat() for day in load_days_not_held().days}


def _cleaning(arm: str) -> dict[str, Any]:
    """The cleaning record's fields the release reads, one file a held day and one a year."""
    return {
        "arm": arm,
        "raw_sha256": {day: _sha(day.encode()) for day in _span() if day not in LEFT_OUT},
        "parquet_sha256": {
            f"{year}.parquet": _sha(f"{arm} {year}".encode()) for year in range(1998, 2016)
        },
    }


def _comparison(arm: str) -> dict[str, Any]:
    """The second program's comparison of :func:`_cleaning`'s archive, every value found."""
    cleaned = _cleaning(arm)
    days: dict[str, Any] = {}
    for day in _span():
        if day in LEFT_OUT:
            days[day] = {"held": False, "archive": 0}
        else:
            days[day] = {
                "held": True,
                "archive": _VALUES,
                "second": _VALUES,
                "equal": _VALUES,
                "only_archive": 0,
                "only_second": 0,
                "differ": 0,
                "twice": 0,
                "file_sha256": cleaned["raw_sha256"][day],
            }
    return {
        "program": "whole_archive",
        "program_commit": _COMPARED_AT,
        "arm": arm,
        "error_list_sha256": _sha(SOURCE_PATH.read_bytes()),
        "more_sha256": None if arm == "primary" else _sha(phase1_run.CLEAN_ARMS[arm].read_bytes()),
        "parquet_sha256": {
            name: sha for name, sha in cleaned["parquet_sha256"].items() if name >= "2000"
        },
        "days": days,
    }


#: Check 2 failing over two events in two periods. GCP's Z are 1 and 2, the pipeline's 0.9 and 1.7.
OURS, THEIRS = (0.9, 1.7), (1.0, 2.0)


def _envelope(**changes: Any) -> dict[str, Any]:
    envelope = phase1_envelope(HEAD, reproduced=False, **changes)
    pipeline = envelope["result"]["reproduction"]["pipeline"]
    pipeline.update(
        pipeline_composite=math.fsum(OURS) / math.sqrt(2),
        published_composite=math.fsum(THEIRS) / math.sqrt(2),
        compared=[
            {"event_id": n, "pipeline_z": ours, "published_z": theirs}
            for n, (ours, theirs) in enumerate(zip(OURS, THEIRS, strict=True), start=1)
        ],
    )
    return envelope


def _record() -> dict[str, Any]:
    return {
        "to_look_at_as_a_fault": [],
        "events": {
            "1": {"z": OURS[0], "period": "2000-2005"},
            "2": {"z": OURS[1], "period": "2006-2015"},
        },
        "test_1": {"met": True},
        "test_2": {"met": False},
        "test_3": {"met": False},
    }


@dataclass
class Evidence:
    """The release step's six inputs on disk, all three conditions met."""

    root: Path

    @property
    def verdict(self) -> Path:
        return self.root / "p1" / "phase1_reproduction.json"

    @property
    def release(self) -> Path:
        return self.root / "p1" / "phase1_failure_disclosed_release.json"

    @property
    def record(self) -> Path:
        return self.root / "record.json"

    def archive(self, arm: str) -> Path:
        return self.root / arm

    def cleaning(self, arm: str) -> Path:
        return self.archive(arm) / CLEAN_RECORD

    def comparison(self, arm: str) -> Path:
        return self.root / f"{arm}.json"

    def argv(self) -> list[str]:
        return [
            *("--phase1-verdict", str(self.verdict), "--diagnosis-record", str(self.record)),
            *("--archive", str(self.archive("primary"))),
            *("--comparison", str(self.comparison("primary"))),
            *("--error-list-archive", str(self.archive("error_list"))),
            *("--error-list-comparison", str(self.comparison("error_list"))),
        ]

    def edit(self, path: Path, change: Callable[[dict[str, Any]], Any]) -> None:
        doc = json.loads(path.read_text())
        change(doc)
        path.write_text(json.dumps(doc))


@pytest.fixture(scope="module")
def templates() -> dict[str, dict[str, Any]]:
    return {
        **{f"comparison {arm}": _comparison(arm) for arm in fd.ARMS},
        **{f"cleaning {arm}": _cleaning(arm) for arm in fd.ARMS},
    }


@pytest.fixture
def given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, templates: dict[str, dict[str, Any]]
) -> Evidence:
    evidence = Evidence(tmp_path)
    for arm in fd.ARMS:
        evidence.archive(arm).mkdir()
        evidence.cleaning(arm).write_text(json.dumps(templates[f"cleaning {arm}"]))
        evidence.comparison(arm).write_text(json.dumps(templates[f"comparison {arm}"]))
    evidence.record.write_text(json.dumps(_record()))
    monkeypatch.setattr(fd, "DIAGNOSIS_RECORD_SHA256", _sha(evidence.record.read_bytes()))
    evidence.verdict.parent.mkdir()
    evidence.verdict.write_text(
        json.dumps(
            _envelope(
                clean_record_sha256=_sha(evidence.cleaning("primary").read_bytes()),
                error_list_clean_record_sha256=_sha(evidence.cleaning("error_list").read_bytes()),
            )
        )
    )
    monkeypatch.setattr(script, "start_state", lambda _driver: HEAD)
    monkeypatch.setattr(script, "unmoved", lambda _commit, _driver: None)
    return evidence


# ------------------------------------------------------------------------------ the release step


class TestTheReleaseStep:
    def test_the_conditions_met_release_the_runs(
        self, given: Evidence, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Through the script. Hand oracles: 5,814 of the main set's 5,844 days compared, four values
        each, 30 left out; the release at the run's commit, on the verdict's bytes."""
        assert script.main(given.argv()) == 0
        doc = json.loads(given.release.read_text())
        assert (doc["control_id"], doc["git_commit"]) == (fd.CONTROL_ID, HEAD)
        result = doc["result"]
        assert result["phase1_verdict_sha256"] == _sha(given.verdict.read_bytes())
        assert result["diagnosis_record_sha256"] == _sha(given.record.read_bytes())
        for arm in ("primary", "error_list"):
            assert result["archives"][arm] == {
                "comparison_sha256": _sha(given.comparison(arm).read_bytes()),
                "program_commit": _COMPARED_AT,
                "clean_record_sha256": _sha(given.cleaning(arm).read_bytes()),
                "days_compared": 5814,
                "days_left_out": 30,
                "values": 5814 * _VALUES,
                "values_equal": 5814 * _VALUES,
            }
        seen = fd.require_disclosed_release(given.verdict, git_head=HEAD)
        assert seen["sha256"] == _sha(given.verdict.read_bytes())
        assert seen["failure_disclosed"] == {
            "release_sha256": _sha(given.release.read_bytes()),
            **result["failure_disclosed"],
        }
        out = capsys.readouterr().out
        for sentence in result["failure_disclosed"]["says"]:
            assert sentence in out

    def test_the_release_is_written_once(self, given: Evidence) -> None:
        assert script.main(given.argv()) == 0
        written = given.release.read_bytes()
        assert script.main(given.argv()) == 1
        assert given.release.read_bytes() == written

    def test_the_step_reads_its_own_release_back(
        self, given: Evidence, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A release that did not reach the disk whole is not announced as one."""
        write = script.write_verdict

        def torn(*args: Any, **kwargs: Any) -> None:
            write(*args, **kwargs)
            given.edit(given.release, lambda d: d["result"]["events"].pop("2"))

        monkeypatch.setattr(script, "write_verdict", torn)
        assert script.main(given.argv()) == 3

    def test_a_tree_that_moved_writes_no_release(
        self, given: Evidence, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def moved(_commit: str, _driver: Path) -> None:
            raise RuntimeError("the tree moved")

        monkeypatch.setattr(script, "unmoved", moved)
        assert script.main(given.argv()) == 1
        assert not given.release.exists()


_HELD_DAY, _ANOTHER_DAY = "2004-02-29", "2004-03-01"
_LEFT_OUT_DAY = min(day for day in LEFT_OUT if day >= "2000")

#: Condition 1 broken alone, on either arm's comparison.
_COMPARISON_BREAKS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "a_value_only_in_the_archive": lambda d: d["days"][_HELD_DAY].update(
        only_archive=1, second=3, equal=3
    ),
    "a_value_only_in_the_file": lambda d: d["days"][_HELD_DAY].update(only_second=1, second=5),
    "a_value_that_differs": lambda d: d["days"][_HELD_DAY].update(differ=1, equal=3),
    "a_second_given_twice": lambda d: d["days"][_HELD_DAY].update(twice=1),
    "fewer_equal_and_no_difference_counted": lambda d: d["days"][_HELD_DAY].update(equal=3),
    "a_day_with_no_value": lambda d: d["days"][_HELD_DAY].update(archive=0, second=0, equal=0),
    "a_day_missing": lambda d: d["days"].pop(_HELD_DAY),
    "a_day_too_many": lambda d: d["days"].update({"1999-12-31": d["days"][_HELD_DAY]}),
    "a_file_not_read": lambda d: d["days"][_HELD_DAY].update(not_read="OSError"),
    "a_held_day_called_not_held": lambda d: d["days"].update(
        {_HELD_DAY: {"held": False, "archive": 0}}
    ),
    "a_left_out_day_with_values": lambda d: d["days"][_LEFT_OUT_DAY].update(archive=4),
    "a_left_out_day_called_held": lambda d: d["days"][_LEFT_OUT_DAY].update(held=True),
    "another_day_s_file": lambda d: d["days"][_HELD_DAY].update(
        file_sha256=d["days"][_ANOTHER_DAY]["file_sha256"]
    ),
    "a_number_of_values_that_is_none": lambda d: d["days"][_HELD_DAY].update(
        archive=4.0, second=4.0, equal=4.0
    ),
    "no_days": lambda d: d.update(days={}),
    "another_archive_s_year": lambda d: d["parquet_sha256"].update({"2004.parquet": "0" * 64}),
    "a_year_not_named": lambda d: d["parquet_sha256"].pop("2015.parquet"),
    "another_error_list": lambda d: d.update(error_list_sha256="0" * 64),
    "other_exclusions": lambda d: d.update(more_sha256="0" * 64),
    "another_program": lambda d: d.update(program="windows"),
    "no_program_commit": lambda d: d.update(program_commit="unknown"),
}


class TestConditionOne:
    """§11: "every value of the main set is the files'", in both cleaned archives, on every day but
    those §4.1 leaves out."""

    @pytest.mark.parametrize("arm", ["primary", "error_list"])
    @pytest.mark.parametrize("broken", sorted(_COMPARISON_BREAKS))
    def test_each_way_it_fails_keeps_the_hold(
        self, given: Evidence, arm: str, broken: str, capsys: pytest.CaptureFixture[str]
    ) -> None:
        given.edit(given.comparison(arm), _COMPARISON_BREAKS[broken])
        assert script.main(given.argv()) == 3
        assert not given.release.exists()
        assert capsys.readouterr().err.count("archive's comparison") >= 1

    def test_one_arm_s_comparison_is_not_the_other_s(self, given: Evidence) -> None:
        given.comparison("error_list").write_bytes(given.comparison("primary").read_bytes())
        assert script.main(given.argv()) == 3

    def test_the_primary_archive_given_as_the_arm_s_is_refused(self, given: Evidence) -> None:
        argv = given.argv()
        argv[argv.index("--error-list-archive") + 1] = str(given.archive("primary"))
        assert script.main(argv) == 3

    @pytest.mark.parametrize("arm", ["primary", "error_list"])
    def test_the_archive_is_the_cleaning_the_verdict_names(self, given: Evidence, arm: str) -> None:
        """The comparison still holds for the archive given; the verdict is on another cleaning."""
        given.edit(given.cleaning(arm), lambda d: d.update(cleaned_again=True))
        assert script.main(given.argv()) == 3
        assert not given.release.exists()

    def test_a_cleaning_that_names_no_file_for_a_day_is_refused(self, given: Evidence) -> None:
        """Both sides naming no file is no agreement."""
        given.edit(given.cleaning("primary"), lambda d: d["raw_sha256"].pop(_HELD_DAY))
        given.edit(given.comparison("primary"), lambda d: d["days"][_HELD_DAY].pop("file_sha256"))
        given.edit(
            given.verdict,
            lambda d: d["result"]["inputs"].update(
                {
                    phase1_run.RELEASED_CLEANING_KEYS["primary"]: _sha(
                        given.cleaning("primary").read_bytes()
                    )
                }
            ),
        )
        assert script.main(given.argv()) == 3


class TestConditionsTwoAndThree:
    """§11: "check 1 passes", and "check 2 gives what it gave"."""

    def test_check_1_failing_keeps_the_hold(self, given: Evidence) -> None:
        """One event fewer on GCP's side, the file's other figures agreeing with that, so the verdict
        is a Phase-1 verdict and check 1 is all that is wrong with it."""

        def fails(d: dict[str, Any]) -> None:
            record = d["result"]["reproduction"]["published_record"]
            record.update(passed=False, count=record["count"] - 1, count_matches=False)

        given.edit(given.verdict, fails)
        assert phase1_run.phase1_verdict_failures(json.loads(given.verdict.read_text())) == []
        assert script.main(given.argv()) == 3
        assert not given.release.exists()

    @pytest.mark.parametrize(("moved", "code"), [(0.9e-6, 0), (1.1e-6, 3), (-1.1e-6, 3)])
    def test_each_event_s_z_is_the_record_s_to_within_a_millionth(
        self, given: Evidence, moved: float, code: int
    ) -> None:
        def move(d: dict[str, Any]) -> None:
            pipeline = d["result"]["reproduction"]["pipeline"]
            pipeline["compared"][1]["pipeline_z"] += moved
            pipeline["pipeline_composite"] += moved / math.sqrt(2)

        given.edit(given.verdict, move)
        assert script.main(given.argv()) == code
        assert given.release.exists() is (code == 0)

    @pytest.mark.parametrize(
        "events", ["one_fewer", "one_more", "another_number"], ids=lambda e: str(e)
    )
    def test_the_events_are_the_record_s(
        self, given: Evidence, monkeypatch: pytest.MonkeyPatch, events: str
    ) -> None:
        def change(d: dict[str, Any]) -> None:
            if events == "one_fewer":
                del d["events"]["2"]
            elif events == "one_more":
                d["events"]["3"] = {"z": 0.0, "period": "2006-2015"}
            else:
                d["events"]["3"] = d["events"].pop("2")

        given.edit(given.record, change)
        monkeypatch.setattr(fd, "DIAGNOSIS_RECORD_SHA256", _sha(given.record.read_bytes()))
        assert script.main(given.argv()) == 3

    def test_another_record_is_refused(self, given: Evidence) -> None:
        """§11's record is one file: a record that agrees in every figure is not it."""
        given.record.write_text(given.record.read_text() + "\n")
        assert script.main(given.argv()) == 3
        assert not given.release.exists()

    def test_a_record_that_names_a_fault_is_refused(
        self, given: Evidence, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        given.edit(given.record, lambda d: d.update(to_look_at_as_a_fault=["event 2"]))
        monkeypatch.setattr(fd, "DIAGNOSIS_RECORD_SHA256", _sha(given.record.read_bytes()))
        assert script.main(given.argv()) == 3

    @pytest.mark.parametrize(
        "changes", [{"last_day": date(2015, 12, 30)}, {"first_day": date(2000, 1, 2)}]
    )
    def test_the_verdict_covers_the_main_set(
        self, given: Evidence, changes: dict[str, date]
    ) -> None:
        inputs = json.loads(given.verdict.read_text())["result"]["inputs"]
        keys = phase1_run.RELEASED_CLEANING_KEYS
        given.verdict.write_text(
            json.dumps(
                _envelope(
                    clean_record_sha256=inputs[keys["primary"]],
                    error_list_clean_record_sha256=inputs[keys["error_list"]],
                    **changes,
                )
            )
        )
        assert script.main(given.argv()) == 3

    def test_the_verdict_is_at_the_run_s_commit(
        self, given: Evidence, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(script, "start_state", lambda _driver: "d" * 40)
        assert script.main(given.argv()) == 3


# --------------------------------------------------------------------------------------- the hold


def _result(change: Callable[[dict[str, Any]], Any]) -> Callable[[dict[str, Any]], Any]:
    return lambda d: change(d["result"])


#: A release edited after it was written, one way each. The hold reads both files again.
_RELEASE_BREAKS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "another_control": lambda d: d.update(control_id="phase1_reproduction"),
    "another_commit": lambda d: d.update(git_commit="d" * 40),
    "another_record": _result(lambda r: r.update(diagnosis_record_sha256="0" * 64)),
    "no_error_list_arm": _result(lambda r: r["archives"].pop("error_list")),
    "another_cleaning": _result(
        lambda r: r["archives"]["primary"].update(clean_record_sha256="0" * 64)
    ),
    "a_value_not_found": _result(lambda r: r["archives"]["primary"].update(values_equal=9)),
    "no_values": _result(lambda r: r["archives"]["primary"].update(values=0, values_equal=0)),
    "a_day_not_compared": _result(
        lambda r: r["archives"]["error_list"].update(days_compared=5813, days_left_out=31)
    ),
    "no_program_commit": _result(lambda r: r["archives"]["primary"].update(program_commit=None)),
    "no_comparison": _result(lambda r: r["archives"]["primary"].update(comparison_sha256=None)),
    "an_event_missing": _result(lambda r: r["events"].pop("2")),
    "an_event_with_no_period": _result(lambda r: r["events"]["1"].pop("period")),
    "no_tests": _result(lambda r: r.pop("tests_met")),
    "a_test_that_is_not_yes_or_no": _result(lambda r: r["tests_met"].update({"2": None})),
    "a_test_said_to_be_met": _result(lambda r: r["tests_met"].update({"2": True})),
    "a_sentence_taken_out": _result(lambda r: r["failure_disclosed"]["says"].pop()),
    "another_composite_said": _result(
        lambda r: r["failure_disclosed"]["check_2"].update(pipeline_composite=0.99)
    ),
}


class TestTheHold:
    @pytest.mark.parametrize("reproduced", [True, False], ids=["check_2_passes", "check_2_fails"])
    def test_whether_check_2_passes_decides_nothing(self, tmp_path: Path, reproduced: bool) -> None:
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD, reproduced=reproduced)
        seen = fd.require_disclosed_release(verdict, git_head=HEAD)
        assert seen["failure_disclosed"]["says"]

    def test_a_reproduced_verdict_alone_releases_nothing(self, tmp_path: Path) -> None:
        """The registered hold lets this verdict through; §11's new one does not."""
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD)
        break_release(verdict, "no_release")
        phase1_run.require_reproduced(verdict, git_head=HEAD)
        with pytest.raises(Phase1HoldError):
            fd.require_disclosed_release(verdict, git_head=HEAD)

    @pytest.mark.parametrize("broken", [*BROKEN_RELEASES, *sorted(_RELEASE_BREAKS)])
    def test_a_release_broken_after_it_was_written_holds(self, tmp_path: Path, broken: str) -> None:
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD, reproduced=False)
        fd.require_disclosed_release(verdict, git_head=HEAD)
        if broken in BROKEN_RELEASES:
            break_release(verdict, broken)
        else:
            beside = fd.release_beside(verdict)
            doc = json.loads(beside.read_text())
            _RELEASE_BREAKS[broken](doc)
            beside.write_text(json.dumps(doc))
        with pytest.raises(Phase1HoldError):
            fd.require_disclosed_release(verdict, git_head=HEAD)

    @pytest.mark.parametrize(
        "changes",
        [
            {"clean_record_sha256": None},
            {"error_list_clean_record_sha256": None},
            {"last_day": date(2015, 12, 30)},
        ],
        ids=["no_cleaning", "no_error_list_cleaning", "short_of_the_main_set"],
    )
    def test_the_verdict_names_both_cleanings_and_covers_the_main_set(
        self, tmp_path: Path, changes: dict[str, Any]
    ) -> None:
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD, **changes)
        with pytest.raises(Phase1HoldError):
            fd.require_disclosed_release(verdict, git_head=HEAD)

    @pytest.mark.parametrize("given", ["none", "absent", "not_json", "a_list"])
    def test_a_verdict_that_cannot_be_read_holds(self, tmp_path: Path, given: str) -> None:
        path = tmp_path / "v.json"
        if given == "not_json":
            path.write_text("{")
        elif given == "a_list":
            path.write_text("[]")
        with pytest.raises(Phase1HoldError):
            fd.require_disclosed_release(None if given == "none" else path, git_head=HEAD)

    def test_a_verdict_at_another_commit_holds(self, tmp_path: Path) -> None:
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD)
        with pytest.raises(Phase1HoldError):
            fd.require_disclosed_release(verdict, git_head="d" * 40)

    def test_a_compared_row_without_gcp_s_value_holds(self, tmp_path: Path) -> None:
        """As a hold, not as a KeyError from the statement that reads it."""
        verdict = write_phase1_verdict(tmp_path / "v.json", HEAD)
        doc = json.loads(verdict.read_text())
        events = {"1": {"z": 1.0, "period": "a"}, "2": {"z": 1.0, "period": "a"}}
        for row in doc["result"]["reproduction"]["pipeline"]["compared"]:
            row.update(pipeline_z=1.0)
            del row["published_z"]
        assert len(fd.event_failures(doc, events)) == 2


# ----------------------------------------------------------------------------------- what is said


class TestTheStatement:
    def test_its_figures_are_the_ones_worked_by_hand(self) -> None:
        """GCP's Z 1 and 2, the pipeline's 0.9 and 1.7. The composites are 2.6/√2 and 3/√2, so 1.838
        and 2.121; the difference is −0.4/√2 = −0.283, of which the first period's event makes
        −0.1/√2 = −0.071 and the second's −0.3/√2 = −0.212."""
        said = fd.statement(_envelope(), _record()["events"], {"1": True, "2": False, "3": False})
        check = said["check_2"]
        assert check["events"] == 2
        assert check["difference"] == pytest.approx(-0.4 / math.sqrt(2), abs=1e-12)
        assert check["period_parts"] == {
            "2000-2005": pytest.approx(-0.1 / math.sqrt(2), abs=1e-12),
            "2006-2015": pytest.approx(-0.3 / math.sqrt(2), abs=1e-12),
        }
        everything = " ".join(said["says"])
        for figure in ("1.838", "2.121", "-0.283", "2000-2005 -0.071", "2006-2015 -0.212", "0.05"):
            assert figure in everything
        assert "Met: 1. Not met: 2, 3." in everything
        assert "1.838 against 2.121" in said["abstract"]

    def test_it_says_everything_section_11_asks(self) -> None:
        """§11 lists what each report says. Each item by a word only its sentence has: both
        composites and the band; each period's part; which tests were met; that no fault was found
        and the cause is not known; when the decision was made; what the results are of."""
        said = fd.statement(_envelope(), _record()["events"], {"1": True, "2": False, "3": False})
        for item, words in enumerate(
            (
                ("failed", "1.838", "2.121", "0.05"),
                ("2000-2005", "2006-2015"),
                ("three tests", "written after"),
                ("No fault", "not known"),
                ("2026-12-27", "before any result"),
                ("as GCP served it", "not said to be"),
            )
        ):
            assert all(word in said["says"][item] for word in words), item


# ---------------------------------------------------------------------------------- the protocol


class TestTheProtocol:
    def test_the_record_s_sha256_is_the_pre_registration_s(self) -> None:
        """The Lock-in clause names the record by its sha256, "from no other"."""
        text = (_ROOT / "docs" / "pre_registration.md").read_text(encoding="utf-8")
        assert text.count(fd.DIAGNOSIS_RECORD_SHA256) >= 1

    def test_the_days_left_out_are_section_4_1_s(self) -> None:
        """30 of the record's 34 days are the main set's, counted from the file here."""
        listed = re.findall(
            r"^(\d{4}-\d{2}-\d{2}),",
            (_ROOT / "docs" / "archive_days_not_held.csv").read_text(),
            flags=re.MULTILINE,
        )
        inside = [day for day in listed if "2000-01-01" <= day <= "2015-12-31"]
        assert (len(listed), len(inside)) == (34, MAIN_SET_DAYS_LEFT_OUT)
        assert (date(2015, 12, 31) - date(2000, 1, 1)).days + 1 == MAIN_SET_DAYS


# --------------------------------------------------------------------- no step on the old hold


def _calls(tree: ast.AST) -> Iterator[ast.Call]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield node


def _called(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


class TestNoStepIsOnTheOldHold:
    """The registered hold releases on ``reproduced`` alone. Two modules still call it, neither
    editable, and the scripts that run them stand the new hold in. A caller added later on the old
    hold fails here; the two drivers' own tests show that the standing-in works
    (``tests/controls/test_phase4_run_driver.py`` and ``tests/acquisition/
    test_phase1_run_driver.py``)."""

    #: Module, and the function in it that calls the registered hold.
    ON_THE_OLD_HOLD: ClassVar[dict[str, str]] = {
        "src/gcpsig/acquisition/phase1_run.py": "day_of_year_diagnostic",
        "src/gcpsig/controls/phase4_run.py": "fit_run",
    }

    @staticmethod
    def _trees() -> dict[str, ast.Module]:
        return {
            path.relative_to(_ROOT).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
            for folder in ("src", "scripts")
            for path in sorted((_ROOT / folder).rglob("*.py"))
        }

    def test_two_functions_call_it_and_their_callers_stand_the_new_one_in(self) -> None:
        trees = self._trees()
        old = {
            name
            for name, tree in trees.items()
            if any(
                _called(call) in {"require_reproduced", "phase1_hold_failures"}
                for call in _calls(tree)
            )
        }
        assert old == set(self.ON_THE_OLD_HOLD)
        steps = set(self.ON_THE_OLD_HOLD.values())
        for name, tree in trees.items():
            calls = [call for call in _calls(tree) if _called(call) in steps]
            inside = [
                call
                for node in ast.walk(tree)
                if isinstance(node, ast.With)
                and any(
                    isinstance(item.context_expr, ast.Call)
                    and _called(item.context_expr) == "released_with_the_failure_disclosed"
                    for item in node.items
                )
                for call in _calls(node)
                if _called(call) in steps
            ]
            assert len(calls) == len(inside), f"{name} runs a step on the old hold"
        assert {
            name
            for name, tree in trees.items()
            if any(_called(call) in steps for call in _calls(tree))
        } == {"scripts/study1_phase1_run.py", "scripts/study1_phase4_run.py"}

    def test_the_old_hold_is_back_after_the_step(self) -> None:
        before = phase1_run.require_reproduced
        with fd.released_with_the_failure_disclosed():
            assert phase1_run.require_reproduced is fd.require_disclosed_release
        assert phase1_run.require_reproduced is before


def test_the_made_up_evidence_is_not_shared(templates: dict[str, dict[str, Any]]) -> None:
    """The module's templates are written to disk and edited there, so no test sees another's edit."""
    assert templates["comparison primary"] == copy.deepcopy(_comparison("primary"))
