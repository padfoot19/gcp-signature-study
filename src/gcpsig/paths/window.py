"""Window construction over the cleaned-parquet archive.

A ``Window`` is a half-open ``[t_start, t_start + duration_seconds)``
slice of the cleaned per-year parquet, materialised as a dense
``(duration_seconds, n_eggs)`` matrix of trial sums plus a boolean
``valid_mask`` recording which entries were non-null pre-imputation.

The two consumer entry points are ``Window.network_path()`` (used by
Phases 3 and 4) and ``Window.per_egg_paths()`` (used by Phase 5).
Both produce ``float64`` piecewise-linear paths ready for
``iisignature``.

References
----------
- ``docs/pre_registration.md`` §5.1 (path construction).
- ``docs/phase2_diagnostics.md`` (NaN imputation, active-egg policy,
  pipeline ordering for the network path).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.paths.transforms import (
    cumulative_sum,
    lead_lag,
    network_average,
    time_augment,
    z_score,
)


@dataclass(frozen=True)
class Window:
    """A windowed slice of cleaned trial sums.

    Attributes
    ----------
    t_start
        Inclusive UTC start of the window. Always tz-aware.
    duration_seconds
        Length of the window in seconds. The window covers the
        half-open interval ``[t_start, t_start + duration_seconds)``
        and contains exactly one row per second per egg.
    egg_ids
        Sorted tuple of *active* egg identifiers — eggs with at
        least one non-null measurement somewhere in the window.
        Eggs that are entirely null in the window are excluded.
    trial_sums
        Float32 array of shape ``(duration_seconds, n_eggs)``.
        ``NaN`` entries indicate null measurements (network outage
        or rotten-mask).
    valid_mask
        Boolean array of the same shape; ``True`` where the
        corresponding ``trial_sums`` value is non-null.
    """

    t_start: datetime
    duration_seconds: int
    egg_ids: tuple[int, ...]
    trial_sums: npt.NDArray[np.float32]
    valid_mask: npt.NDArray[np.bool_]

    def network_path(self) -> npt.NDArray[np.float64]:
        """Construct the network path used by Phases 3 and 4.

        Pipeline (per ``docs/pre_registration.md`` §5.1):

        1. Z-score each ``(second, egg)`` cell, imputing ``NaN`` as 0.
        2. Network-average across eggs using the *pre-imputation*
           measurement count for normalisation.
        3. Cumulative sum along the time axis.
        4. Time-augment with ``τ(k) = k / duration_seconds``.
        5. Apply Morrill et al. 2021 lead-lag.

        Returns
        -------
        np.ndarray of float64, shape ``(2 · duration_seconds − 1, 4)``
            The lead-lag path with columns
            ``(τ_lead, τ_lag, S_lead, S_lag)``.
        """
        z = z_score(self.trial_sums)
        net = network_average(z, self.valid_mask)
        cumsum = cumulative_sum(net)
        augmented = time_augment(cumsum, T=float(self.duration_seconds))
        return lead_lag(augmented)

    def per_egg_paths(self) -> dict[int, npt.NDArray[np.float64]]:
        """Construct one lead-lag path per active egg, used by Phase 5.

        Pipeline (per egg):

        1. Z-score the egg's trial sums, imputing ``NaN`` as 0.
        2. Cumulative sum along time.
        3. Time-augment with ``τ(k) = k / duration_seconds``.
        4. Apply Morrill et al. 2021 lead-lag.

        Returns
        -------
        dict[int, np.ndarray]
            Mapping from ``egg_id`` to a float64 path of shape
            ``(2 · duration_seconds − 1, 4)`` with columns
            ``(τ_lead, τ_lag, S_lead, S_lag)``.
        """
        z = z_score(self.trial_sums)
        cumsum = cumulative_sum(z)
        t_total = float(self.duration_seconds)
        return {
            int(egg_id): lead_lag(time_augment(cumsum[:, j], T=t_total))
            for j, egg_id in enumerate(self.egg_ids)
        }


def build_window(
    parquet_dir: Path | str,
    t_start: datetime,
    duration_seconds: int,
) -> Window:
    """Slice the cleaned parquet archive to a single time window.

    Parameters
    ----------
    parquet_dir
        Directory containing ``{YYYY}.parquet`` written by
        ``gcpsig.acquisition.clean.clean_archive`` or
        ``gcpsig.controls.synthetic.PseudoArchiveEmitter``.
    t_start
        Inclusive UTC start of the window. Must be timezone-aware.
    duration_seconds
        Window length in seconds. Must be strictly positive.

    Returns
    -------
    Window
        Filled with active eggs, dense trial sums, and a boolean
        valid-mask. Missing seconds (no parquet rows for that
        second) are represented as ``NaN`` with ``valid_mask =
        False``, just like rotten-masked rows.

    Raises
    ------
    ValueError
        If ``t_start`` is naive or ``duration_seconds <= 0``.
    FileNotFoundError
        If no ``{YYYY}.parquet`` file exists for any year the
        window touches.

    Notes
    -----
    Active-egg policy: an egg appears in ``Window.egg_ids`` iff it
    has at least one non-null measurement in the window. Eggs
    whose every second is null in the window are excluded
    entirely. Per-second null measurements are kept and surfaced
    via ``valid_mask`` so ``network_average`` can normalise
    correctly.
    """
    if t_start.tzinfo is None:
        raise ValueError("t_start must be timezone-aware (use timezone.utc)")
    if duration_seconds <= 0:
        raise ValueError(f"duration_seconds must be positive; got {duration_seconds}")

    t_start_utc = t_start.astimezone(timezone.utc)
    t_end_utc = t_start_utc + timedelta(seconds=duration_seconds)

    parquet_path = Path(parquet_dir)
    years = range(t_start_utc.year, t_end_utc.year + 1)
    tables: list[pa.Table] = []
    missing: list[int] = []
    for year in years:
        year_path = parquet_path / f"{year}.parquet"
        if not year_path.exists():
            missing.append(year)
            continue
        tables.append(_read_window_rows(year_path, t_start_utc, t_end_utc))
    if not tables:
        raise FileNotFoundError(
            f"No parquet files cover the window "
            f"[{t_start_utc.isoformat()}, {t_end_utc.isoformat()}); "
            f"missing year files: {missing} in {parquet_path}"
        )

    table = tables[0] if len(tables) == 1 else pa.concat_tables(tables)
    df = table.to_pandas()

    if df.empty:
        active_egg_ids: tuple[int, ...] = ()
        trial_sums = np.empty((duration_seconds, 0), dtype=np.float32)
        valid_mask = np.zeros((duration_seconds, 0), dtype=bool)
        return Window(
            t_start=t_start_utc,
            duration_seconds=duration_seconds,
            egg_ids=active_egg_ids,
            trial_sums=trial_sums,
            valid_mask=valid_mask,
        )

    has_value = df.groupby("egg_id")["trial_sum"].apply(lambda s: s.notna().any())
    active_egg_ids = tuple(int(e) for e in sorted(has_value[has_value].index.tolist()))

    full_index = pd.date_range(
        start=t_start_utc,
        periods=duration_seconds,
        freq="s",
        tz="UTC",
    )

    if not active_egg_ids:
        trial_sums = np.empty((duration_seconds, 0), dtype=np.float32)
        valid_mask = np.zeros((duration_seconds, 0), dtype=bool)
    else:
        pivot = df.pivot_table(
            index="timestamp",
            columns="egg_id",
            values="trial_sum",
            aggfunc="first",
        )
        pivot = pivot.reindex(index=full_index, columns=list(active_egg_ids))
        trial_sums = pivot.to_numpy(dtype=np.float32, copy=True)
        valid_mask = ~np.isnan(trial_sums)

    return Window(
        t_start=t_start_utc,
        duration_seconds=duration_seconds,
        egg_ids=active_egg_ids,
        trial_sums=trial_sums,
        valid_mask=valid_mask,
    )


def _read_window_rows(
    year_path: Path,
    t_start_utc: datetime,
    t_end_utc: datetime,
) -> pa.Table:
    """Load rows in ``[t_start_utc, t_end_utc)`` from a single year file.

    Uses pyarrow's ``filters`` argument so day-level row groups
    written by ``clean.py`` and ``PseudoArchiveEmitter`` are
    skipped via parquet statistics. Returns columns
    ``(timestamp, egg_id, trial_sum)`` only — the cleaning flags
    are not needed downstream.
    """
    return pq.read_table(  # type: ignore[no-untyped-call]
        year_path,
        columns=["timestamp", "egg_id", "trial_sum"],
        filters=[
            ("timestamp", ">=", t_start_utc),
            ("timestamp", "<", t_end_utc),
        ],
    )
