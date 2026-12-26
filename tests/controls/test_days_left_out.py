"""A day listed for the trial size its header declares is left out as a day never served is.

The oracle is the registered route for a day the server does not hold: the same steps on a fetch
whose server answers 404 for the day, with §4.1's record listing it as absent, no name of the
registered code replaced. Every file the two routes write must be the same, byte for byte, but for
the records that say why the day is missing.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from gcpsig.acquisition import phase1_run
from gcpsig.acquisition.parse import load_raw_day
from gcpsig.acquisition.phase1_run import CLEAN_RECORD, FETCH_MANIFEST
from gcpsig.controls import era_freeze, pseudorandom_clone
from gcpsig.controls.days_left_out import (
    declared_trial_size,
    listed_days_left_out,
    listed_trial_sizes,
)
from gcpsig.controls.pseudorandom_clone import CLONE_MARKER_NAME
from tests.acquisition.phase1_days import HEAD
from tests.acquisition.test_phase1_run_driver import (
    MAIN,
    _fetch_all,
    _isolated,  # noqa: F401 -- Phase 1's spans, commit and absent network, for every test here
    server,  # noqa: F401
)
from tests.acquisition.test_phase1_run_driver import drv as phase1
from tests.controls.test_many_core_archive import _one_thread, tree  # noqa: F401
from tests.controls.test_phase4_run_driver import drv as phase4

#: The day whose header is wrong, and the evidence §4.1's record gives.
DAY = MAIN[1]
LISTED = f"{DAY},unreadable,2026-12-26,header trial size 32 not 200"


def redeclared(data: bytes, size: int) -> bytes:
    """A daily file with another trial size in its header, and nothing else changed."""
    text = gzip.decompress(data)
    assert text.count(b"\n10,4,200,") == 1
    return gzip.compress(text.replace(b"\n10,4,200,", b"\n10,4,%d," % size), mtime=0)


class Steps:
    """The fetch, the clone and the cleaning through their scripts, in a directory of their own."""

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch, *listed: str) -> None:
        root.mkdir()
        self.root, self.raw = root, root / "raw"
        self.made = root / "clone", root / "clone_archive", root / "archive"
        record = root / "days_not_held.csv"
        record.write_text("\n".join(["day,outcome,seen,evidence", *listed]) + "\n")
        monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
        monkeypatch.setattr(phase4, "start_state", lambda _driver: HEAD)
        monkeypatch.setattr(phase4, "unmoved", lambda _commit, _driver: None)
        _fetch_all(monkeypatch, self.raw)

    def clone(self, *extra: str) -> object:
        argv = ["clone", "--raw", str(self.raw), "--clone", str(self.made[0])]
        try:
            return phase4.main([*argv, "--archive", str(self.made[1]), *extra])
        except SystemExit as stopped:
            return stopped.code

    def clean(self, *extra: str) -> object:
        argv = ["clean", "--raw", str(self.raw), "--span", "archive", "--out", str(self.made[2])]
        try:
            return phase1.main([*argv, "--clone-archive", str(self.made[1]), *extra])
        except SystemExit as stopped:
            return stopped.code

    def files(self) -> dict[str, bytes | None]:
        """What the clone and the cleaning wrote but their records, by path under the root."""
        held = {str(Path(p).relative_to(self.root)): b for p, b in tree(*self.made).items()}
        return {
            p: b for p, b in held.items() if Path(p).name not in (CLONE_MARKER_NAME, CLEAN_RECORD)
        }

    def record(self) -> dict[str, Any]:
        doc: dict[str, Any] = json.loads((self.made[2] / CLEAN_RECORD).read_text())
        return doc


@pytest.mark.parametrize("extra", [(), ("--workers", "2")])
def test_every_file_is_as_if_the_day_had_never_been_served(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
) -> None:
    whole = server.served[DAY]
    server.served[DAY] = redeclared(whole, 32)
    got = Steps(tmp_path / "listed", monkeypatch, LISTED)
    fetched = (got.raw / FETCH_MANIFEST).read_bytes()
    capsys.readouterr()
    assert got.clone(*extra) == 0
    assert f"{DAY} (32)" in capsys.readouterr().out
    assert got.clean(*extra) == 0
    assert f"{DAY} (32)" in capsys.readouterr().out
    assert (got.raw / FETCH_MANIFEST).read_bytes() == fetched, "the fetch's record is its own"
    assert phase1.main(["status", "--raw", str(got.raw), "--archive", str(got.made[2])]) == 0
    seen = json.loads(capsys.readouterr().out)["fetch"]
    assert [row["day"] for row in seen["missing"]] == [str(DAY)]
    assert seen["listed_days_served"] == [] and not seen["complete"] and seen["cleanable"]

    del server.served[DAY]
    want = Steps(tmp_path / "absent", monkeypatch, f"{DAY},absent,2026-12-26,HTTP 404")
    assert (want.clone(), want.clean()) == (0, 0)
    files = want.files()
    assert files == got.files()
    assert (
        sum(p.endswith(".parquet") for p in files) == 3
        and f"clone/basketdata-{MAIN[0]}.csv.gz" in files
    )

    ours, theirs = got.record(), want.record()
    assert ours["raw_sha256"] == theirs["raw_sha256"] and str(DAY) not in ours["raw_sha256"]
    assert ours["counts"] == theirs["counts"] and ours["parquet_sha256"] == theirs["parquet_sha256"]
    (missing,) = ours["missing_days"]
    assert (missing["day"], missing["status"], missing["listed"], missing["passable"]) == (
        str(DAY), "failed", True, True,
    )  # fmt: skip
    assert ours["listed_days_served"] == []


def test_a_file_with_the_fault_that_is_not_listed_stops_both_steps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
) -> None:
    whole = server.served[DAY]
    steps = Steps(tmp_path / "s", monkeypatch)
    assert steps.clone() == 0
    data = redeclared(whole, 32)
    path = steps.raw / f"basketdata-{DAY}.csv.gz"
    path.write_bytes(data)
    manifest = steps.raw / FETCH_MANIFEST
    old, new = (hashlib.sha256(d).hexdigest() for d in (whole, data))
    lines = manifest.read_text().replace(old, new)
    manifest.write_text(lines)
    assert "trial size" in str(steps.clean())
    steps.made = steps.root / "again", steps.root / "again_archive", steps.made[2]
    assert "trial size" in str(steps.clone())


@pytest.mark.parametrize("size", [200, 16])
def test_a_day_is_not_left_out_for_a_fault_its_file_does_not_have(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
    size: int,
) -> None:
    """The file declares what the parser takes, or a fault other than the one listed."""
    server.served[DAY] = redeclared(server.served[DAY], size)
    steps = Steps(tmp_path / "s", monkeypatch, LISTED)
    assert "2000-01-02" in str(steps.clone())
    assert not any(p.name.startswith("basketdata") for p in steps.made[0].glob("*"))
    with pytest.raises(ValueError), listed_days_left_out():
        phase1_run.completeness_report(steps.raw, "archive")


def test_a_left_out_file_must_be_the_one_fetched(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
) -> None:
    whole = server.served[DAY]
    server.served[DAY] = redeclared(whole, 32)
    steps = Steps(tmp_path / "s", monkeypatch, LISTED)
    path = steps.raw / f"basketdata-{DAY}.csv.gz"
    fetched = path.read_bytes()
    another = gzip.compress(gzip.decompress(fetched) + b"\n", mtime=0)
    path.write_bytes(another)
    assert "sha256" in str(steps.clone())
    path.write_bytes(fetched)
    assert steps.clone() == 0
    path.write_bytes(another)
    assert "sha256" in str(steps.clean())
    assert not steps.made[2].exists()


def test_a_listed_day_the_server_does_not_serve_is_read_as_registered(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    server: Any,  # noqa: F811
) -> None:
    """There is no file to hold to the record, and a 404 is not what the record says was seen."""
    del server.served[DAY]
    steps = Steps(tmp_path / "s", monkeypatch, LISTED)
    registered = phase1_run.completeness_report(steps.raw, "archive")
    with listed_days_left_out() as left:
        assert phase1_run.completeness_report(steps.raw, "archive") == registered
    assert left == {} and not registered["cleanable"]


def test_the_record_lists_no_day_for_a_size_of_200(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = tmp_path / "days.csv"
    record.write_text(f"day,outcome,seen,evidence\n{LISTED.replace('32', '200')}\n")
    monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
    with pytest.raises(ValueError):
        listed_trial_sizes()


@pytest.mark.parametrize(
    "row",
    [
        LISTED.replace("unreadable", "absent"),
        LISTED + " in part",
        LISTED.replace("header", "some header"),
    ],
)
def test_only_a_row_of_this_form_lists_a_day(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, row: str
) -> None:
    record = tmp_path / "days.csv"
    record.write_text(f"day,outcome,seen,evidence\n{row}\n")
    monkeypatch.setattr(phase1_run, "DAYS_NOT_HELD_PATH", record)
    assert listed_trial_sizes() == {}


def test_the_committed_record_lists_the_two_days() -> None:
    assert listed_trial_sizes() == {date(2012, 11, 12): 32, date(2012, 11, 13): 32}


@pytest.mark.parametrize("size", [32, 199, 201])
def test_the_declared_size_is_the_one_the_parser_refuses(
    tmp_path: Path,
    server: Any,  # noqa: F811
    size: int,
) -> None:
    """Read apart from the parser, so held to it: what it refuses is what is declared here."""
    whole = tmp_path / f"basketdata-{DAY}.csv.gz"
    whole.write_bytes(server.served[DAY])
    assert declared_trial_size(whole) == 200 and load_raw_day(whole).trial_sums.size
    whole.write_bytes(redeclared(server.served[DAY], size))
    assert declared_trial_size(whole) == size
    with pytest.raises(ValueError):
        load_raw_day(whole)
    text = gzip.decompress(server.served[DAY]).replace(b"\n10,4,200,", b"\n10,9,200,")
    whole.write_bytes(gzip.compress(text, mtime=0))
    with pytest.raises(ValueError):
        declared_trial_size(whole)


def test_the_registered_functions_are_put_back() -> None:
    def held() -> list[Callable[..., Any]]:
        return [
            phase1_run.read_manifest,
            era_freeze.read_manifest,  # type: ignore[attr-defined]
            phase1_run._missing_why,
            pseudorandom_clone._source_files,
        ]

    before = held()
    with pytest.raises(KeyError), listed_days_left_out():
        assert not any(a is b for a, b in zip(before, held(), strict=True))
        raise KeyError
    assert all(a is b for a, b in zip(before, held(), strict=True))
