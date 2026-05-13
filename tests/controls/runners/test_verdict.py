"""Tests for :mod:`gcpsig.controls.runners._verdict`."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from gcpsig.controls.runners._verdict import (
    GIT_COMMIT_UNAVAILABLE,
    REQUIRED_VERDICT_FIELDS,
    VERDICT_SCHEMA_VERSION,
    VerdictPayload,
    write_verdict,
)
from gcpsig.controls.runners.block_length import calibrate_block_length


@dataclass(frozen=True)
class _ToyResult:
    """Minimal dataclass used as a stand-in result in schema tests."""

    block_length_seconds: int
    passed: bool


def _toy_result() -> _ToyResult:
    return _ToyResult(block_length_seconds=4, passed=True)


def _fixed_timestamp() -> datetime:
    return datetime(2026, 5, 13, 12, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Overwrite refusal & allow_overwrite=True
# ---------------------------------------------------------------------------


class TestOverwriteRefusal:
    def test_refuses_to_overwrite_by_default(self, tmp_path: Path) -> None:
        path = tmp_path / "verdict.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="deadbeef",
            timestamp=_fixed_timestamp(),
        )
        with pytest.raises(FileExistsError, match="--rerun"):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="deadbeef",
                timestamp=_fixed_timestamp(),
            )

    def test_allow_overwrite_replaces_file(self, tmp_path: Path) -> None:
        path = tmp_path / "verdict.json"
        write_verdict(
            _ToyResult(block_length_seconds=4, passed=True),
            path,
            control_id="§9.3",
            git_commit="aaa111",
            timestamp=_fixed_timestamp(),
            notes="first run",
        )
        first = json.loads(path.read_text())
        write_verdict(
            _ToyResult(block_length_seconds=7, passed=False),
            path,
            control_id="§9.3",
            git_commit="bbb222",
            timestamp=_fixed_timestamp(),
            notes="re-run after seeing more data",
            allow_overwrite=True,
        )
        second = json.loads(path.read_text())
        # The re-run shows up as a visible diff in the verdict file —
        # which is precisely the structural deterrent against silent
        # recalibration once the file is under git.
        assert first != second
        assert second["result"]["block_length_seconds"] == 7
        assert second["result"]["passed"] is False
        assert second["notes"] == "re-run after seeing more data"


# ---------------------------------------------------------------------------
# JSON schema
# ---------------------------------------------------------------------------


class TestVerdictSchema:
    def test_required_fields_present(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
            notes="hello",
        )
        loaded = json.loads(path.read_text())
        assert set(loaded.keys()) >= REQUIRED_VERDICT_FIELDS
        assert loaded["schema_version"] == VERDICT_SCHEMA_VERSION
        assert loaded["control_id"] == "§9.3"
        assert loaded["timestamp"] == "2026-05-13T12:00:00+00:00"
        assert loaded["git_commit"] == "abc123"
        assert loaded["notes"] == "hello"
        assert loaded["result"] == {"block_length_seconds": 4, "passed": True}

    def test_payload_round_trips(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        payload = write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="abc123",
            timestamp=_fixed_timestamp(),
            notes="r/t",
        )
        loaded = json.loads(path.read_text())
        rebuilt = VerdictPayload(
            schema_version=loaded["schema_version"],
            control_id=loaded["control_id"],
            timestamp=loaded["timestamp"],
            git_commit=loaded["git_commit"],
            notes=loaded["notes"],
            result=loaded["result"],
        )
        assert rebuilt == payload

    def test_real_block_length_result_serialises(self, tmp_path: Path) -> None:
        rng = np.random.default_rng(0)
        series = rng.standard_normal(2_000)
        result = calibrate_block_length(series)
        path = tmp_path / "v.json"
        write_verdict(
            result,
            path,
            control_id="§9.3",
            git_commit="deadbeef",
            timestamp=_fixed_timestamp(),
        )
        loaded = json.loads(path.read_text())
        assert loaded["result"]["block_length_seconds"] == result.block_length_seconds
        assert loaded["result"]["passed"] is result.passed
        assert loaded["result"]["series_length"] == 2_000
        # The criterion dict is nested verbatim — auditors can read the
        # decision rule out of the file without re-running anything.
        assert loaded["result"]["criterion"]["name"] == "§9.3 block-bootstrap block length"


# ---------------------------------------------------------------------------
# Git commit resolution
# ---------------------------------------------------------------------------


class TestGitCommitResolution:
    def test_override_takes_precedence(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            git_commit="injected-sha",
            timestamp=_fixed_timestamp(),
        )
        loaded = json.loads(path.read_text())
        assert loaded["git_commit"] == "injected-sha"

    def test_unavailable_when_outside_repo(self, tmp_path: Path) -> None:
        # tmp_path is not inside the project git repo — running
        # `git rev-parse HEAD` there returns non-zero, and the resolver
        # falls back to the sentinel.
        path = tmp_path / "v.json"
        write_verdict(
            _toy_result(),
            path,
            control_id="§9.3",
            timestamp=_fixed_timestamp(),
            repo_root=tmp_path,
        )
        loaded = json.loads(path.read_text())
        assert loaded["git_commit"] == GIT_COMMIT_UNAVAILABLE


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


class TestInputValidation:
    def test_non_dataclass_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        with pytest.raises(TypeError, match="dataclass"):
            write_verdict(
                {"not": "a dataclass"},  # type: ignore[arg-type]
                path,
                control_id="§9.3",
            )

    def test_dataclass_class_object_rejected(self, tmp_path: Path) -> None:
        # Passing the class itself rather than an instance is the
        # most likely user mistake; `is_dataclass` returns True for
        # both, so the writer must explicitly reject the class form.
        path = tmp_path / "v.json"
        with pytest.raises(TypeError, match="dataclass"):
            write_verdict(
                _ToyResult,  # type: ignore[arg-type]
                path,
                control_id="§9.3",
            )

    def test_missing_parent_directory_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "does_not_exist" / "v.json"
        with pytest.raises(FileNotFoundError, match="parent directory"):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="abc",
                timestamp=_fixed_timestamp(),
            )

    def test_naive_timestamp_rejected(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        with pytest.raises(ValueError, match="timezone-aware"):
            write_verdict(
                _toy_result(),
                path,
                control_id="§9.3",
                git_commit="abc",
                timestamp=datetime(2026, 5, 13, 12, 0, 0),
            )
