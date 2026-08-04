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


@dataclass(frozen=True, eq=False)
class Window:
    """A windowed slice of cleaned trial sums.

    ``eq=False`` because NumPy-array equality returns an array, which is incompatible
    with the dataclass-generated ``__eq__`` — the same reason the four sibling
    array-carrying dataclasses set it (``anomaly/variance_norm.py``, ``anomaly/scan.py``
    ×2, ``anomaly/score.py``). ``Window`` was the sole omission until 2026-08-04: the
    generated ``__eq__`` raised ``ValueError`` on ambiguous array truth and ``__hash__``
    raised ``TypeError``, so ``w1 == w2``, ``hash(w)`` and ``w in windows`` all failed.
    Latent — nothing compared or hashed a ``Window`` — but ``supervised/test_d.py``
    already builds perturbed copies via ``with_start_offset``, so the comparison was one
    ``assert`` away.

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
    parquet_dir
        Directory the window was sliced from. ``None`` for windows
        constructed by hand from in-memory arrays (e.g. some unit
        tests). Set by :func:`build_window`. Required by
        :meth:`with_start_offset` and :meth:`with_duration_scale`,
        which re-slice the same archive at perturbed bounds — the
        Test D window-robustness analysis (Phase 3 §6.4) is the
        only consumer.
    """

    t_start: datetime
    duration_seconds: int
    egg_ids: tuple[int, ...]
    trial_sums: npt.NDArray[np.float32]
    valid_mask: npt.NDArray[np.bool_]
    parquet_dir: Path | None = None

    def network_z_series(self) -> npt.NDArray[np.float64]:
        """Masked network-average z-series (§5.1 steps 1-2).

        The pre-signature front half of the §5.1 pipeline: z-score with
        NaN→0 imputation, then network-average using the pre-imputation
        measurement count. The §5.1 sub-path expected-signature feature
        map (:func:`gcpsig.paths.features.subpath_expected_signature`,
        amendment 2026-07-11) consumes this series; :meth:`network_path`
        builds the whole-window path from the same series.
        """
        z = z_score(self.trial_sums)
        return network_average(z, self.valid_mask)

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
            ``(τ_lead, S_lead, τ_lag, S_lag)`` (lead block then lag block).
        """
        net = self.network_z_series()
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
            ``(τ_lead, S_lead, τ_lag, S_lag)`` (lead block then lag block).
        """
        z = z_score(self.trial_sums)
        cumsum = cumulative_sum(z)
        t_total = float(self.duration_seconds)
        return {
            int(egg_id): lead_lag(time_augment(cumsum[:, j], T=t_total))
            for j, egg_id in enumerate(self.egg_ids)
        }

    def with_start_offset(self, offset_seconds: int) -> Window:
        """Return a new window starting ``offset_seconds`` later.

        The new window has the same duration as ``self`` and is
        re-sliced from the same parquet archive at
        ``self.t_start + offset_seconds``. The active-egg set may
        differ from ``self`` if eggs come online or drop off
        between the two windows.

        Parameters
        ----------
        offset_seconds
            Signed offset in seconds. Positive shifts the window
            forward in time; negative shifts it backward. Zero
            returns a fresh slice equivalent to ``self``.

        Returns
        -------
        Window
            New window built via :func:`build_window` at the
            shifted start.

        Raises
        ------
        ValueError
            If ``self`` was not built from a parquet archive
            (``self.parquet_dir is None``) — perturbation requires
            the original archive to re-slice.
        """
        if self.parquet_dir is None:
            raise ValueError(
                "Window.with_start_offset requires a parquet-backed window; "
                "this window was constructed without parquet_dir"
            )
        new_start = self.t_start + timedelta(seconds=int(offset_seconds))
        return build_window(self.parquet_dir, new_start, self.duration_seconds)

    def with_duration_scale(self, scale: float) -> Window:
        """Return a new window with duration scaled by ``scale``.

        ``t_start`` is preserved; the window's end time changes.
        The new duration is ``int(round(self.duration_seconds * scale))``
        and must be strictly positive.

        Parameters
        ----------
        scale
            Positive multiplicative factor. ``scale = 1.0``
            returns a fresh slice equivalent to ``self``.

        Returns
        -------
        Window
            New window built via :func:`build_window` at the
            scaled duration.

        Raises
        ------
        ValueError
            If ``scale`` is non-positive, the rounded new
            duration is non-positive, or ``self`` was not built
            from a parquet archive.
        """
        if self.parquet_dir is None:
            raise ValueError(
                "Window.with_duration_scale requires a parquet-backed window; "
                "this window was constructed without parquet_dir"
            )
        if not np.isfinite(scale) or scale <= 0.0:
            raise ValueError(f"scale must be a positive finite float; got {scale}")
        new_duration = round(self.duration_seconds * scale)
        if new_duration <= 0:
            raise ValueError(
                f"scaled duration rounds to {new_duration} seconds, which is non-positive; "
                f"original duration={self.duration_seconds}, scale={scale}"
            )
        return build_window(self.parquet_dir, self.t_start, new_duration)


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
            parquet_dir=parquet_path,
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
        parquet_dir=parquet_path,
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
    return pq.read_table(
        year_path,
        columns=["timestamp", "egg_id", "trial_sum"],
        filters=[
            ("timestamp", ">=", t_start_utc),
            ("timestamp", "<", t_end_utc),
        ],
    )
