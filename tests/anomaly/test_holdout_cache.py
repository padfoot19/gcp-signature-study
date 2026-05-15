"""Tests for ``gcpsig.anomaly._holdout_cache``.

Cover:

- Cache-key determinism and sensitivity to every input parameter.
- Round-trip: ``write_cache`` then ``read_cache`` returns the same
  holdout list (timestamps and parameters).
- Cache miss: nonexistent file returns ``None``.
- Schema upgrade: a stale ``schema`` version is treated as a miss
  (transparent forward upgrade).
- Malformed cache: missing required fields raises ``ValueError``.
- Naive timestamps rejected at write time.
- File-format invariants: 16-hex key, JSON-readable contents.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from gcpsig.anomaly._holdout_cache import (
    CACHE_SCHEMA_VERSION,
    HoldoutCacheEntry,
    cache_key,
    cache_path,
    read_cache,
    write_cache,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Typed ``dict[str, Any]`` so it splats cleanly into ``cache_key``'s
# heterogeneously-typed signature (datetimes, ints, floats).
_BASE_KWARGS: dict[str, Any] = {
    "start_date": datetime(2000, 1, 1, tzinfo=timezone.utc),
    "end_date": datetime(2000, 1, 8, tzinfo=timezone.utc),
    "seed": 12345,
    "window_seconds": 900,
    "stride_seconds": 300,
    "holdout_fraction": 0.10,
}


def _holdout_sample() -> list[datetime]:
    """Three representative holdout timestamps."""
    return [
        datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
        datetime(2000, 1, 3, 12, 30, 0, tzinfo=timezone.utc),
        datetime(2000, 1, 7, 23, 45, 0, tzinfo=timezone.utc),
    ]


# ---------------------------------------------------------------------------
# Cache-key determinism and sensitivity
# ---------------------------------------------------------------------------


class TestCacheKeyDeterminism:
    def test_key_is_16_hex_characters(self) -> None:
        key = cache_key(**_BASE_KWARGS)
        assert len(key) == 16
        assert all(c in "0123456789abcdef" for c in key)

    def test_same_parameters_same_key(self) -> None:
        a = cache_key(**_BASE_KWARGS)
        b = cache_key(**_BASE_KWARGS)
        assert a == b

    @pytest.mark.parametrize(
        ("field", "new_value"),
        [
            ("start_date", datetime(2000, 1, 2, tzinfo=timezone.utc)),
            ("end_date", datetime(2000, 1, 9, tzinfo=timezone.utc)),
            ("seed", 99999),
            ("window_seconds", 600),
            ("stride_seconds", 150),
            ("holdout_fraction", 0.20),
        ],
    )
    def test_any_parameter_change_changes_key(self, field: str, new_value: object) -> None:
        kwargs = dict(_BASE_KWARGS)
        kwargs[field] = new_value
        baseline = cache_key(**_BASE_KWARGS)
        altered = cache_key(**kwargs)
        assert altered != baseline, (
            f"changing {field} from {_BASE_KWARGS[field]!r} to {new_value!r} "
            f"did not change the cache key; key insensitivity would silently "
            f"reuse a stale holdout draw"
        )


# ---------------------------------------------------------------------------
# Write / read round-trip
# ---------------------------------------------------------------------------


class TestRoundTrip:
    def test_write_then_read_returns_same_timestamps(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        holdout = _holdout_sample()
        params = {"unit_test": True, "n_windows_total": 2014, "n_holdout": 3}
        write_cache(tmp_path, key, holdout_window_starts=holdout, parameters=params)

        entry = read_cache(tmp_path, key)
        assert entry is not None
        assert isinstance(entry, HoldoutCacheEntry)
        assert entry.key == key
        assert list(entry.holdout_window_starts) == holdout
        assert entry.parameters == params

    def test_file_lives_under_key_named_path(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        out_path = write_cache(
            tmp_path,
            key,
            holdout_window_starts=_holdout_sample(),
            parameters={"x": 1},
        )
        assert out_path == cache_path(tmp_path, key)
        assert out_path.name == f"{key}.json"

    def test_file_contents_are_json_readable(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        out_path = write_cache(
            tmp_path,
            key,
            holdout_window_starts=_holdout_sample(),
            parameters={"x": 1},
        )
        payload = json.loads(out_path.read_text(encoding="utf-8"))
        assert payload["key"] == key
        assert payload["schema"] == CACHE_SCHEMA_VERSION
        assert "holdout_window_starts" in payload
        assert "parameters" in payload
        # Timestamps are ISO strings, not numpy / pandas types.
        assert all(isinstance(s, str) for s in payload["holdout_window_starts"])


# ---------------------------------------------------------------------------
# Cache miss and schema upgrades
# ---------------------------------------------------------------------------


class TestCacheMiss:
    def test_nonexistent_key_returns_none(self, tmp_path: Path) -> None:
        assert read_cache(tmp_path, "deadbeef00000000") is None

    def test_stale_schema_version_returns_none(self, tmp_path: Path) -> None:
        # Manually write a cache file with an old schema version.
        key = cache_key(**_BASE_KWARGS)
        p = cache_path(tmp_path, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(
                {
                    "key": key,
                    "schema": CACHE_SCHEMA_VERSION + 1000,  # future / unknown schema
                    "parameters": {},
                    "holdout_window_starts": [],
                }
            ),
            encoding="utf-8",
        )
        # Bumped schema should be treated as a miss (caller overwrites).
        # Strictly we test a *future* schema; an older schema (e.g. 0)
        # is the more common case in practice — same handling.
        assert read_cache(tmp_path, key) is None

    def test_malformed_cache_raises(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        p = cache_path(tmp_path, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        # Schema matches, but required field is absent — programming error.
        p.write_text(
            json.dumps({"schema": CACHE_SCHEMA_VERSION, "key": key}),
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="malformed"):
            read_cache(tmp_path, key)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


class TestValidation:
    def test_naive_timestamp_rejected(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        naive = [datetime(2000, 1, 1, 0, 0, 0)]  # no tzinfo
        with pytest.raises(ValueError, match="tz-aware"):
            write_cache(
                tmp_path,
                key,
                holdout_window_starts=naive,
                parameters={},
            )

    def test_write_creates_parent_directory(self, tmp_path: Path) -> None:
        key = cache_key(**_BASE_KWARGS)
        nested = tmp_path / "deep" / "nested" / "cache"
        # The parent does not exist yet; ``write_cache`` should create it.
        out_path = write_cache(
            nested,
            key,
            holdout_window_starts=_holdout_sample(),
            parameters={},
        )
        assert out_path.exists()
