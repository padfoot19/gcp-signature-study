"""Content-addressed cache for the Phase 4 variance-norm holdout window list.

The Phase 4 sliding-window scan draws a 10 % random subset of the full
window index as the variance-norm fitting corpus (pre-reg §6.6). The
draw is **deterministic** given ``(start_date, end_date, seed,
window_seconds, stride_seconds, holdout_fraction)``, but recomputing
the draw on every re-run still requires materialising the window
index — a quick operation, but redrawing breaks the chunk-2
score-scale-stability invariant ("the corpus is drawn once and
preserved across all scan runs") if anything in the sampling pipeline
ever diverges (NumPy SeedSequence semantics, rounding rule for
``n_holdout``, the ordering of the index, etc.).

The cache stores the resolved holdout list on disk under a content-
addressed filename so:

- Two runs with the same parameters see the same cache file and load
  the same list byte-for-byte; the sampling code is bypassed entirely
  on the second run.
- Any change in the sampling parameters changes the cache key and
  produces a fresh draw — invalidation is automatic.
- The cache file is human-inspectable JSON: a reviewer auditing the
  pre-registration lock-in can verify which windows entered the
  variance-norm corpus by reading the file directly.

The module is intentionally stdlib-only (``hashlib``, ``json``,
``pathlib``) — no NumPy, no PyArrow — so it can run on its own
without pulling in the scan driver's heavier dependencies.

References
----------
- ``docs/pre_registration.md`` §6.6 (10 % uniform holdout).
- ``docs/phase4_diagnostics.md`` chunk-3 entry ("Holdout-cache
  discipline" paragraph).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

__all__ = [
    "CACHE_SCHEMA_VERSION",
    "HoldoutCacheEntry",
    "cache_key",
    "cache_path",
    "read_cache",
    "write_cache",
]

#: Cache-schema version. Bump when the on-disk JSON layout changes in a
#: way that would invalidate older entries; the version is included in
#: the hashed payload so a schema change automatically produces fresh
#: cache keys.
CACHE_SCHEMA_VERSION: Final[int] = 1


@dataclass(frozen=True)
class HoldoutCacheEntry:
    """In-memory view of a single on-disk cache entry.

    Attributes
    ----------
    key
        The 16-hex-character content-addressed cache key.
    holdout_window_starts
        ISO-formatted UTC timestamps of the windows in the holdout, in
        ascending order. Round-tripped through :func:`datetime.fromisoformat`
        on read; stored as strings for human-inspectable JSON.
    parameters
        Verbatim mapping of the sampling parameters that produced this
        draw, written to disk alongside the holdout for audit
        provenance.
    """

    key: str
    holdout_window_starts: tuple[datetime, ...]
    parameters: dict[str, Any]


def cache_key(
    *,
    start_date: datetime,
    end_date: datetime,
    seed: int,
    window_seconds: int,
    stride_seconds: int,
    holdout_fraction: float,
) -> str:
    """Compute the 16-hex-character cache key for a sampling configuration.

    Truncated SHA-256 over a JSON-canonicalised payload. 16 hex
    characters give 64 bits of namespace — comfortably enough that no
    realistic project configuration produces a collision, while
    keeping the file name short. The truncation is deterministic.

    Parameters
    ----------
    start_date, end_date
        UTC-aware datetimes bounding the scan's date range.
    seed
        Sampling RNG seed (project-wide ``gcpsig.config.RNG_SEED`` in
        production).
    window_seconds, stride_seconds
        Sliding-window geometry.
    holdout_fraction
        Fraction of windows reserved for the variance-norm corpus.

    Returns
    -------
    str
        Lowercase hex digest, length 16.
    """
    payload = {
        "schema": CACHE_SCHEMA_VERSION,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "seed": int(seed),
        "window_seconds": int(window_seconds),
        "stride_seconds": int(stride_seconds),
        "holdout_fraction": float(holdout_fraction),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def cache_path(cache_dir: Path | str, key: str) -> Path:
    """Path on disk for the cache entry with the given key."""
    return Path(cache_dir) / f"{key}.json"


def write_cache(
    cache_dir: Path | str,
    key: str,
    *,
    holdout_window_starts: list[datetime] | tuple[datetime, ...],
    parameters: dict[str, Any],
) -> Path:
    """Write a cache entry to disk; create the cache directory if absent.

    Parameters
    ----------
    cache_dir
        Cache directory. Created with ``mkdir(parents=True,
        exist_ok=True)`` if missing.
    key
        Cache key from :func:`cache_key`.
    holdout_window_starts
        UTC-aware timestamps of the holdout windows. Written in the
        order provided.
    parameters
        Sampling parameters dictionary; round-tripped verbatim into the
        ``parameters`` field of the on-disk JSON for audit.

    Returns
    -------
    pathlib.Path
        Path of the written file.

    Raises
    ------
    ValueError
        If any timestamp is naive (no tzinfo).
    """
    for t in holdout_window_starts:
        if t.tzinfo is None:
            raise ValueError(f"holdout_window_starts must be tz-aware; got naive {t.isoformat()}")
    out = cache_path(cache_dir, key)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "key": key,
        "schema": CACHE_SCHEMA_VERSION,
        "parameters": parameters,
        "holdout_window_starts": [t.isoformat() for t in holdout_window_starts],
    }
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return out


def read_cache(cache_dir: Path | str, key: str) -> HoldoutCacheEntry | None:
    """Read a cache entry from disk; return ``None`` on miss.

    Parameters
    ----------
    cache_dir
        Cache directory.
    key
        Cache key from :func:`cache_key`.

    Returns
    -------
    HoldoutCacheEntry or None
        ``None`` iff the cache file does not exist or has a stale
        :data:`CACHE_SCHEMA_VERSION`.

    Raises
    ------
    ValueError
        If the cache file exists but is missing required fields. A
        malformed cache file is a programming error, not a normal miss.
    """
    p = cache_path(cache_dir, key)
    if not p.is_file():
        return None
    payload = json.loads(p.read_text(encoding="utf-8"))
    if payload.get("schema") != CACHE_SCHEMA_VERSION:
        # Treat a stale schema as a miss; the caller will overwrite with
        # a fresh draw. This keeps schema upgrades transparent.
        return None
    if "holdout_window_starts" not in payload or "parameters" not in payload:
        raise ValueError(
            f"cache file {p} is malformed: missing required field "
            f"'holdout_window_starts' or 'parameters'"
        )
    timestamps = tuple(datetime.fromisoformat(s) for s in payload["holdout_window_starts"])
    return HoldoutCacheEntry(
        key=key,
        holdout_window_starts=timestamps,
        parameters=payload["parameters"],
    )
