"""Window construction over the cleaned-parquet archive.

A ``Window`` is a half-open ``[t_start, t_start + duration_seconds)``
slice of the cleaned per-year parquet, materialised as a dense
``(duration_seconds, n_eggs)`` matrix of trial sums plus a boolean
``valid_mask`` recording which entries were non-null pre-imputation.

The path entry point is ``Window.network_path()`` — the §5.1
whole-window (``m = 1``) echo, which Phases 3 and 4 report descriptively
alongside the sub-path feature map. It produces a ``float64``
piecewise-linear path ready for ``iisignature``.

``Window.per_egg_paths()``, one such path per egg, was removed on
2026-12-06 (the owner's decision, unused-code census). It had fed the
Phase-5 signature Gram until the 2026-06-24 amendment moved Phase 5 to
``M_b`` and ``D⁽²⁾``, built from the per-second z-increments directly
(``gcpsig.network.phase5``), and nothing called it after that. Its
docstring said it was kept for the §6.7 exploratory coupling
decomposition and the lagged-kernel supplementary, which
``proposal_v2.tex`` §5.1 assigns to the per-egg paths; neither called
it. One egg's path is :func:`gcpsig.paths.transforms.lift_to_path` of
that egg's z-scored column.

References
----------
- ``docs/pre_registration.md`` §5.1 (path construction).
- ``docs/phase2_diagnostics.md`` (NaN imputation, active-egg policy,
  pipeline ordering for the network path).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from typing import Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.paths.transforms import (
    lift_to_path,
    network_average,
    z_score,
)


def _flags_equal(left: npt.NDArray[np.bool_] | None, right: npt.NDArray[np.bool_] | None) -> bool:
    """Compare two optional flag arrays, treating ``None`` as distinct from every array.

    ``None`` means *the flag was never read*, which is a different state from *no trial was
    flagged* — a window built before the column was carried cannot be said to agree with one
    that read it and found nothing.
    """
    if left is None or right is None:
        return left is None and right is None
    return bool(np.array_equal(left, right))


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
    out_of_bound
        Boolean array of the same shape as ``trial_sums``, ``True`` where
        the cleaned archive flagged the trial as out-of-bound
        (``|sum − 100| ≥ 45``). ``None`` for windows built without the
        flag — hand-constructed ones, and every window built before
        2026-08-25, when ``build_window`` did not read the column at all.
        Out-of-bound trials are **retained** in the primary analysis
        (``docs/pre_registration.md`` §5, as amended 2026-08-21); this
        field exists so the §8 fixed-robustness arm that excludes them is
        runnable — see :meth:`without_out_of_bound`.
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
    out_of_bound: npt.NDArray[np.bool_] | None = None
    #: Every egg carrying rows in the cleaned archive for this window's span, whether or
    #: not it delivered a trial — as distinct from :attr:`egg_ids`, which keeps only the
    #: eggs that delivered one. ``None`` on hand-built windows, which have no archive to
    #: read a roster from.
    #:
    #: The two differ exactly when an egg is present but silent, and that difference is
    #: the whole of §6.9.4's missing-trial coordinate: measured 2026-09-02, a perfect
    #: 10-egg window and one where 5 of 10 eggs delivered *nothing* returned a
    #: byte-identical `[0, 0, 0]` data-handling vector, because the silent eggs left the
    #: column axis and shrank numerator and denominator together. `build_window` already
    #: computed this set one expression before discarding it. Amendment 2026-09-02.
    roster_egg_ids: tuple[int, ...] | None = None
    #: True when :meth:`without_out_of_bound` produced this window — the §8 sensitivity
    #: arm. Consumers whose statistic depends on the out-of-bound flags must refuse it:
    #: the flags are retained but no longer intersect :attr:`valid_mask`, so a rate
    #: computed over valid cells is identically zero by construction rather than by
    #: measurement. Amendment 2026-09-02.
    out_of_bound_excluded: bool = False
    #: The eggs :func:`build_window` read this window without: §4.2's unsynchronised eggs by
    #: default, empty for a hand-built window or a caller that opts out. Carried so that
    #: :meth:`with_start_offset` and :meth:`with_duration_scale` re-slice under the same rule. If
    #: they did not, a Test D perturbation of a Study 2 window would lose eggs its parent has, and
    #: the perturbation would compare two different networks. Amendment 2026-11-05.
    excluded_eggs: frozenset[int] = frozenset()

    def __post_init__(self) -> None:
        """Enforce the shape contract this docstring states.

        Unenforced until 2026-08-25, and a violation was silent on one consumer and cryptic
        on the other: with fewer rows than ``duration_seconds``, :meth:`network_path` hands
        ``time_augment`` a ``T`` that does not match the series length, so the τ channel —
        a real signature coordinate — is rescaled and every level of every feature moves
        (measured: 30 rows against ``duration_seconds=60`` put τ at 0 → 0.483 instead of
        0 → 1). With ``egg_ids`` longer than the array is wide, ``per_egg_paths`` (removed
        2026-12-06) raised a bare ``IndexError`` from a NumPy column index rather than a
        contract error.
        Hand-constructed windows are a documented path (``parquet_dir=None``) used by the §9
        Phase-5 calibration, so nothing upstream validates these for them.
        """
        if self.t_start.tzinfo is None:
            raise ValueError("t_start must be timezone-aware (use timezone.utc)")
        if self.duration_seconds < 1:
            raise ValueError(f"duration_seconds must be ≥ 1; got {self.duration_seconds}")
        if self.trial_sums.ndim != 2 or self.valid_mask.ndim != 2:
            raise ValueError(
                f"trial_sums and valid_mask must be 2-D (n_seconds, n_eggs); got "
                f"ndim={self.trial_sums.ndim} and {self.valid_mask.ndim}"
            )
        if self.trial_sums.shape != self.valid_mask.shape:
            raise ValueError(
                f"trial_sums shape {self.trial_sums.shape} does not match valid_mask shape "
                f"{self.valid_mask.shape}"
            )
        if self.out_of_bound is not None and self.out_of_bound.shape != self.trial_sums.shape:
            raise ValueError(
                f"out_of_bound shape {self.out_of_bound.shape} does not match trial_sums "
                f"shape {self.trial_sums.shape}"
            )
        expected = (self.duration_seconds, len(self.egg_ids))
        if self.trial_sums.shape != expected:
            raise ValueError(
                f"trial_sums shape {self.trial_sums.shape} does not match "
                f"(duration_seconds, len(egg_ids)) = {expected}"
            )
        carried = set(self.egg_ids) | set(self.roster_egg_ids or ())
        if carried & self.excluded_eggs:
            raise ValueError(
                f"eggs {sorted(carried & self.excluded_eggs)} are both carried by this window "
                "and named as excluded from it"
            )

    def __eq__(self, other: object) -> bool:
        """Compare by content, which ``eq=False`` alone does not do.

        ``eq=False`` was set because the dataclass-generated ``__eq__`` returns an array for
        the two array fields and then raises on its truth value. It stopped the exception —
        and left ``object.__eq__`` in place, so ``==``, ``hash`` and ``in`` all fell back to
        **identity**: two windows built from byte-identical fields compared unequal, and
        ``supervised/test_d.py``'s ``with_start_offset`` copies would have read as a genuine
        content mismatch (``assert w0.with_start_offset(0) == w0`` unconditionally False,
        while its negation passed vacuously). A loud error had been traded for a silently
        wrong answer.

        ``equal_nan=True`` because a null trial is part of a window's identity: two windows
        with ``NaN`` in the same cells are the same window.

        **All ten fields are compared** (``excluded_eggs`` added 2026-11-05: two windows over
        an interval holding no excluded egg have equal content under different rules, and only
        one of them re-slices to the same thing). Two were missing until 2026-09-08 — both added by
        `40d38a7`, after this method was written — and each made a window indistinguishable
        from one it is not:

        * ``roster_egg_ids`` is §6.9.4's missing-trial **denominator**. A window whose roster
          is two eggs compared equal to one whose roster is ten, and ``None`` (*the roster was
          never read*) compared equal to a roster that was. That is verbatim the argument
          :func:`_flags_equal` already makes for ``out_of_bound`` — "a window built before the
          column was carried cannot be said to agree with one that read it and found nothing"
          — applied to the field it was never applied to.
        * ``out_of_bound_excluded`` marks the **§8 sensitivity arm**. Whenever no trial is
          flagged — the expected case, since out-of-bound is a ~6.4σ event —
          ``w.without_out_of_bound() == w`` was True and the two hashed alike, so the fixed
          robustness arm and the primary analysis were the same object by value.

        Nothing in `src/` compares windows today, so no reported number moved; what was broken
        was the contract, and `tests/audit/test_numpy_dataclass_equality.py` certifies it.
        That gate varied exactly one field, so neither addition failed on arrival — it now
        asserts field coverage. Found by the seams lens.
        """
        if not isinstance(other, Window):
            return NotImplemented
        return (
            self.t_start == other.t_start
            and self.duration_seconds == other.duration_seconds
            and self.egg_ids == other.egg_ids
            and self.parquet_dir == other.parquet_dir
            and self.roster_egg_ids == other.roster_egg_ids
            and self.out_of_bound_excluded == other.out_of_bound_excluded
            and self.excluded_eggs == other.excluded_eggs
            and np.array_equal(self.trial_sums, other.trial_sums, equal_nan=True)
            and np.array_equal(self.valid_mask, other.valid_mask)
            and _flags_equal(self.out_of_bound, other.out_of_bound)
        )

    def __hash__(self) -> int:
        """Hash the immutable metadata only.

        Equal windows necessarily agree on all four fields hashed here, so the hash contract
        holds; unequal windows may collide, which is permitted and cheap to resolve. The
        arrays are deliberately excluded: hashing them means ``tobytes()`` on ~100 kB per
        window, and ``NaN`` has no single bit pattern, so a content hash could disagree with
        an ``equal_nan=True`` ``__eq__`` on two windows this class considers identical.
        """
        return hash((self.t_start, self.duration_seconds, self.egg_ids, self.parquet_dir))

    @property
    def coverage(self) -> float:
        """Fraction of ``(second, egg)`` cells carrying a real measurement.

        ``0.0`` when there are no active eggs. This is a *fact about the window*, not a
        policy. §4.2's admissibility bar is :func:`exceeds_null_bar`, applied so far only to
        Test D's perturbed windows (amendment 2026-11-10, second entry); two other consumers
        gate on ``egg_ids`` being non-empty
        (:mod:`gcpsig.anomaly.scan` skips and counts, Study 2's sweep provider refuses).

        **Corrected 2026-09-08.** This said choosing a minimum coverage "would be a §5.3
        pre-registration matter". §5.3 is *Window sizes for Test A* and does not discuss
        coverage. The relevant section is **§4.2**, which already pre-registers one —
        "events with > 30% null trials in their window are flagged and excluded from the
        formal analysis but reported as a separate stratum", i.e. a minimum coverage of 0.70
        under the §4.5 cell definition. The headline exclusion is still unbuilt
        (``s1-high-null-event-exclusion``, `absent`); the bar it will read is
        :func:`exceeds_null_bar`. Applying a threshold here is still not an
        implementation choice — but the reason is that §4.2's threshold is scoped to *event
        admissibility for the formal analysis*, not to every consumer of this property. It exists so a caller can ask, and so the zero-coverage
        invariant in :func:`build_window` can report what it found.
        """
        if self.valid_mask.size == 0:
            return 0.0
        return float(self.valid_mask.mean())

    def reported_seconds(self) -> npt.NDArray[np.bool_]:
        """Flag the seconds in which at least one egg reports, shape ``(duration_seconds,)``.

        A second no egg reports has no network value: :meth:`network_z_series` carries ``0.0``
        there, which is a placeholder and not a measurement. The §5.1 feature leaves out every
        sub-path holding one (:func:`gcpsig.paths.features.window_feature`; amendment
        2026-11-11, fourth entry). One egg reporting is enough: the network average divides the
        sum of the reporting eggs' z by √N(t), the square root of their count
        (:func:`gcpsig.paths.transforms.network_average`), so a second with few of them keeps
        its unit variance. (Until round 1 this said it divides by the count, which would not.)
        All ``False`` for a window with no active egg.
        """
        return np.asarray(self.valid_mask.any(axis=1), dtype=np.bool_)

    def network_z_series(self) -> npt.NDArray[np.float64]:
        """Masked network-average z-series (§5.1 steps 1-2).

        The pre-signature front half of the §5.1 pipeline: z-score with
        NaN→0 imputation, then network-average using the pre-imputation
        measurement count. The §5.1 sub-path expected-signature feature
        map (:func:`gcpsig.paths.features.window_feature`,
        amendment 2026-07-11) consumes this series with :meth:`reported_seconds`, since a
        second no egg reports is ``0.0`` here and is no draw of the network;
        :meth:`network_path` builds the whole-window path from the series alone.
        """
        z = z_score(self.trial_sums)
        return network_average(z, self.valid_mask)

    def network_path(self) -> npt.NDArray[np.float64]:
        """Construct the network path used by Phases 3 and 4.

        Pipeline (per ``docs/pre_registration.md`` §5.1):

        1. Z-score each ``(second, egg)`` cell, imputing ``NaN`` as 0.
        2. Network-average across eggs using the *pre-imputation*
           measurement count for normalisation.
        3. Cumulative sum **restarted at the origin** (amendment 2026-08-19,
           extended here 2026-08-24), so all ``duration_seconds``
           increments enter the path rather than
           ``duration_seconds − 1``.
        4. Time-augment with ``τ(k) = k / duration_seconds``.
        5. Apply Morrill et al. 2021 lead-lag.

        Steps 3-5 are :func:`gcpsig.paths.transforms.lift_to_path`, shared
        with the §5.1 sub-path feature map —
        the whole-window path is then *exactly* the ``m = 1`` case of
        :func:`gcpsig.paths.features.subpath_expected_signature`, which
        ``docs/pre_registration.md`` §5.1 already calls it and which was
        false by 7.8 % until the origin restart reached here.

        Returns
        -------
        np.ndarray of float64, shape ``(2 · duration_seconds + 1, 4)``
            The lead-lag path with columns
            ``(τ_lead, S_lead, τ_lag, S_lag)`` (lead block then lag block).
        """
        return lift_to_path(self.network_z_series(), T=float(self.duration_seconds))

    def without_out_of_bound(self) -> Window:
        """Return a copy with out-of-bound trials excluded — the §8 sensitivity arm.

        ``docs/pre_registration.md`` §5 (as amended 2026-08-21) retains out-of-bound trials
        in the primary analysis and names their exclusion as a **fixed** robustness report:
        ``proposal_v2.tex`` §9 lists "out-of-bound trials — the primary analysis with them
        retained (default) and excluded" among the six sensitivity analyses that "accompany
        the primary results whatever they show".

        Until 2026-08-25 that report had no implementation path on any Phase 3-5 window:
        ``_read_window_rows`` selected three columns and dropped the flag, so a window could
        not tell which of its trials were out-of-bound. The evidence that the gap was real
        rather than theoretical is that ``alternatives/timing_archive.py`` (§6.9.4) needed
        the column and built its **own** window type to carry it.

        Excluded trials become ``NaN`` and drop out of ``valid_mask``, so they are treated
        exactly as a rotten-masked or missing trial is: §5.1 imputes them to z = 0 and the
        network average's ``N(t)`` no longer counts them. That is GCP's own handling
        ("removed and replaced by nulls"), which is why this arm and not the primary is the
        one that matches GCP.

        Raises
        ------
        ValueError
            If :attr:`out_of_bound` is ``None`` — the flag was never read, so the exclusion
            cannot be performed and silently returning ``self`` would report the primary
            analysis as the sensitivity arm.
        """
        if self.out_of_bound is None:
            raise ValueError(
                "this window carries no out_of_bound flags, so the §8 exclusion arm cannot "
                "be run on it; build it with build_window() from a cleaned archive"
            )
        trial_sums = self.trial_sums.copy()
        trial_sums[self.out_of_bound] = np.nan
        return Window(
            t_start=self.t_start,
            duration_seconds=self.duration_seconds,
            egg_ids=self.egg_ids,
            trial_sums=trial_sums,
            valid_mask=self.valid_mask & ~self.out_of_bound,
            parquet_dir=self.parquet_dir,
            out_of_bound=self.out_of_bound,
            roster_egg_ids=self.roster_egg_ids,
            out_of_bound_excluded=True,
            excluded_eggs=self.excluded_eggs,
        )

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
            shifted start, keeping ``self``'s excluded eggs and, when ``self`` is the §8
            out-of-bound exclusion arm, that arm.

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
        new_start, duration = self.start_offset_span(offset_seconds)
        return self._keep_arm(
            build_window(self.parquet_dir, new_start, duration, excluded_eggs=self.excluded_eggs)
        )

    def start_offset_span(self, offset_seconds: int) -> tuple[datetime, int]:
        """Return the ``(t_start, duration_seconds)`` :meth:`with_start_offset` reads, unread.

        One derivation for the re-slice and for a caller that must decide whether to read the
        window at all: §6.4's perturbations check §4.3's sets on the span first, because the
        replication set is held out completely (amendment 2026-11-10, second entry).
        """
        return offset_span(self.t_start, self.duration_seconds, offset_seconds)

    def with_duration_scale(
        self, scale: float, *, anchor: Literal["start", "centre"] = "start"
    ) -> Window:
        """Return a new window with duration scaled by ``scale``.

        The new duration ``T′`` is ``round(self.duration_seconds * scale)`` and must be strictly
        positive. With ``anchor="start"`` ``t_start`` is preserved and the end moves. With
        ``anchor="centre"`` the window keeps its centre: it starts ``⌊T/2⌋ − ⌊T′/2⌋`` seconds
        later than ``self``, so a window of odd length has its extra second after the centre.
        §6.4's duration perturbations use ``"centre"`` (amendment 2026-10-07, third entry): §5.3
        centres every window on the registered midpoint, and a start-anchored ×1.5 also moved
        the centre by ``T/4``, a start shift §6.4 tests separately.

        Parameters
        ----------
        scale
            Positive multiplicative factor. ``scale = 1.0``
            returns a fresh slice equivalent to ``self``.
        anchor
            ``"start"`` (the default) or ``"centre"``.

        Returns
        -------
        Window
            New window built via :func:`build_window` at the
            scaled duration, keeping ``self``'s excluded eggs and, when ``self`` is the §8
            out-of-bound exclusion arm, that arm.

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
        new_start, new_duration = self.duration_scale_span(scale, anchor=anchor)
        return self._keep_arm(
            build_window(
                self.parquet_dir, new_start, new_duration, excluded_eggs=self.excluded_eggs
            )
        )

    def duration_scale_span(
        self, scale: float, *, anchor: Literal["start", "centre"] = "start"
    ) -> tuple[datetime, int]:
        """Return the ``(t_start, duration_seconds)`` :meth:`with_duration_scale` reads, unread.

        One derivation for the re-slice and for a caller that must decide whether to read the
        window at all (see :meth:`start_offset_span`).

        Raises
        ------
        ValueError
            If ``scale`` is not a positive finite float, the rounded duration is non-positive, or
            ``anchor`` is neither ``"start"`` nor ``"centre"``.
        """
        return scaled_span(self.t_start, self.duration_seconds, scale, anchor=anchor)

    def _keep_arm(self, child: Window) -> Window:
        """Give a re-slice its parent's §8 arm, as ``excluded_eggs`` gives it the parent's rule.

        ``build_window`` reads the primary analysis, out-of-bound trials retained, so a re-slice
        of the exclusion arm came back as the primary: Test D's twelve perturbations of a §8
        sensitivity run read the trials the arm removes, and compared them with an unperturbed
        run that did not (review, ``supervised/`` chunk 1, K4).
        """
        return child.without_out_of_bound() if self.out_of_bound_excluded else child


def offset_span(
    t_start: datetime, duration_seconds: int, offset_seconds: int
) -> tuple[datetime, int]:
    """Return the span of a ``duration_seconds`` window at ``t_start`` moved ``offset_seconds``.

    :meth:`Window.start_offset_span`'s arithmetic, for a caller with a span and no window (the
    period rule's tiles, through :func:`gcpsig.supervised.test_d.perturbed_span`).
    """
    return t_start + timedelta(seconds=int(offset_seconds)), duration_seconds


def scaled_span(
    t_start: datetime,
    duration_seconds: int,
    scale: float,
    *,
    anchor: Literal["start", "centre"] = "start",
) -> tuple[datetime, int]:
    """Return the span of a ``duration_seconds`` window at ``t_start`` with its duration scaled.

    :meth:`Window.duration_scale_span`'s arithmetic, for a caller with a span and no window: the
    new duration is ``round(duration_seconds * scale)``; ``"centre"`` starts it
    ``⌊T/2⌋ − ⌊T′/2⌋`` seconds later.

    Raises
    ------
    ValueError
        If ``scale`` is not a positive finite float, the rounded duration is non-positive, or
        ``anchor`` is neither ``"start"`` nor ``"centre"``.
    """
    if not np.isfinite(scale) or scale <= 0.0:
        raise ValueError(f"scale must be a positive finite float; got {scale}")
    new_duration = round(duration_seconds * scale)
    if new_duration <= 0:
        raise ValueError(
            f"scaled duration rounds to {new_duration} seconds, which is non-positive; "
            f"original duration={duration_seconds}, scale={scale}"
        )
    if anchor == "start":
        new_start = t_start
    elif anchor == "centre":
        new_start = t_start + timedelta(seconds=duration_seconds // 2 - new_duration // 2)
    else:
        raise ValueError(f"anchor must be 'start' or 'centre'; got {anchor!r}")
    return new_start, new_duration


#: §4.2's bar: an event whose window has more than 30% null cells, over the window's (second ×
#: delivering egg) cells, is excluded from the formal analysis (amendment 2026-10-08, sixth entry).
#: Exact, because ``1 − coverage`` is not: 210 valid cells of 300 give a null fraction that reads
#: 0.30000000000000004 in float64, over a bar it sits on.
NULL_FRACTION_BAR: Final[Fraction] = Fraction(3, 10)


def exceeds_null_bar(window: Window) -> bool:
    """Whether §4.2 excludes ``window``: more than 30% of its ``(second, egg)`` cells are null.

    The cells are :attr:`Window.coverage`'s, so a window with no delivering egg, all of whose
    cells are null, exceeds it. Counted in integers against :data:`NULL_FRACTION_BAR`, so a window
    exactly at 30% is admitted, as "> 30%" says. Read by §6.4's perturbed windows (amendment
    2026-11-10, second entry). The headline's exclusion (``s1-high-null-event-exclusion``) reads
    the same bar on the archive index's cells (:func:`gcpsig.eventset.admission.exceeds_null_bar`),
    held to agree with this one by ``tests/eventset/test_admission.py``; until round 1 this said it
    was unbuilt.
    """
    total = int(window.valid_mask.size)
    if total == 0:
        return True
    null = total - int(np.count_nonzero(window.valid_mask))
    return Fraction(null, total) > NULL_FRACTION_BAR


def build_window(
    parquet_dir: Path | str,
    t_start: datetime,
    duration_seconds: int,
    *,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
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
    excluded_eggs
        Eggs read as if the archive did not hold them. The default is §4.2's exclusion from
        Phases 3-5 (amendment 2026-11-05), so a Study 1 caller cannot forget it. Study 2's sweep
        opts out explicitly, with ``frozenset()``.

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
        If ``t_start`` is naive, is not on the whole-second grid, or
        ``duration_seconds <= 0``; or if the window reports active
        eggs while holding no valid measurement (see the invariant
        below).
    FileNotFoundError
        If no ``{YYYY}.parquet`` file exists for any year the
        window touches. This was the documented contract before it
        was the implemented one: until 2026-08-24 a window
        straddling a year boundary with one file absent returned
        half a window of imputed zeros and raised nothing.

    Notes
    -----
    Active-egg policy: an egg appears in ``Window.egg_ids`` iff it
    has at least one non-null measurement in the window. Eggs
    whose every second is null in the window are excluded
    entirely. Per-second null measurements are kept and surfaced
    via ``valid_mask`` so ``network_average`` can normalise
    correctly.

    An excluded egg is dropped when the rows are read, before either egg set is computed, so it
    is in neither ``egg_ids`` nor ``roster_egg_ids``. Dropping it from the column axis alone
    would leave it on the roster with every cell null, and §6.9.4's missing-trial rate would
    read a decision of this protocol as a data-handling outage.
    """
    if t_start.tzinfo is None:
        raise ValueError("t_start must be timezone-aware (use timezone.utc)")
    if duration_seconds <= 0:
        raise ValueError(f"duration_seconds must be positive; got {duration_seconds}")
    # The window is reindexed onto a whole-second grid below, so a sub-second start matches
    # no archive row: every value is dropped and the window comes back fully imputed while
    # still reporting its eggs as active. Measured: a **one-microsecond** shift turns a
    # coverage-1.00 window into coverage 0.00, and neither of the two live zero-data guards
    # fires, because both test `egg_ids` (computed before the reindex). `pd.Timestamp`
    # subclasses `datetime` and carries nanoseconds that `.microsecond` truncates, so it is
    # checked too. See `docs/phase2_diagnostics.md` 2026-08-24.
    sub_second = t_start.microsecond * 1000 + int(getattr(t_start, "nanosecond", 0))
    if sub_second:
        raise ValueError(
            f"t_start must lie on the whole-second grid; got {t_start.isoformat()} "
            f"(+{sub_second} ns). The window is reindexed per second, so a sub-second start "
            "silently matches no row and yields a fully-imputed window."
        )

    t_start_utc = t_start.astimezone(timezone.utc)
    t_end_utc = t_start_utc + timedelta(seconds=duration_seconds)

    parquet_path = Path(parquet_dir)
    # The interval is half-open, so the last second the window samples is `end - 1s`. Using
    # `t_end_utc.year` would demand a {YYYY}.parquet for a year the window never reads —
    # e.g. a window ending exactly at 2016-01-01T00:00:00Z would require 2016.parquet.
    last_second = t_start_utc + timedelta(seconds=duration_seconds - 1)
    years = range(t_start_utc.year, last_second.year + 1)
    tables: list[pa.Table] = []
    missing: list[int] = []
    for year in years:
        year_path = parquet_path / f"{year}.parquet"
        if not year_path.exists():
            missing.append(year)
            continue
        tables.append(_read_window_rows(year_path, t_start_utc, t_end_utc, excluded_eggs))
    # Any missing year is fatal, not just all of them. A window straddling a year boundary
    # with one file absent used to return half a window of imputed zeros and no error, while
    # this function's own docstring promised FileNotFoundError "if no {YYYY}.parquet file
    # exists for any year the window touches". Measured: a 120 s window over the 2020/2021
    # boundary against a 2020-only archive returned valid_mask.mean() == 0.50 silently. The
    # z = 0 imputation is justified for *genuine* null trials (module docstring); absorbing a
    # missing archive file into it is a different claim, and not one §5.1 makes. Missing
    # *rows* inside a year that is present remain an outage and are still imputed.
    if missing:
        raise FileNotFoundError(
            f"window [{t_start_utc.isoformat()}, {t_end_utc.isoformat()}) touches "
            f"year(s) {missing} with no {{YYYY}}.parquet in {parquet_path}; "
            "a partially-covered window would be silently filled with imputed zeros"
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
            out_of_bound=np.zeros((duration_seconds, 0), dtype=bool),
            # No rows in the span at all, so the roster is empty by measurement rather
            # than unknown — distinct from a hand-built window's `None`.
            roster_egg_ids=(),
            excluded_eggs=excluded_eggs,
        )

    has_value = df.groupby("egg_id")["trial_sum"].apply(lambda s: s.notna().any())
    # `has_value.index` is every egg with rows in the span; `has_value[has_value]` keeps
    # only those that delivered a trial. Both are needed: the delivering set is the column
    # axis, the full index is §6.9.4's roster. Until 2026-09-02 the roster was discarded
    # here, which is what made whole-egg outage invisible to a primary test.
    roster_egg_ids = tuple(int(e) for e in sorted(has_value.index.tolist()))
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
        out_of_bound = np.zeros((duration_seconds, 0), dtype=bool)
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
        # Pivoted through int8 rather than bool: `reindex` introduces NaN for cells with no
        # row, which a bool column cannot hold. A missing cell is not a flagged trial, so
        # the fill is False.
        flags = df.assign(_oob=df["out_of_bound"].astype("int8")).pivot_table(
            index="timestamp", columns="egg_id", values="_oob", aggfunc="first"
        )
        flags = flags.reindex(index=full_index, columns=list(active_egg_ids))
        out_of_bound = flags.fillna(0).to_numpy(dtype=np.int8, copy=True).astype(bool)
        # `active_egg_ids` is computed from `df`, BEFORE the reindex onto the second grid;
        # `valid_mask` comes from after it. The two can disagree, and when they do the
        # window reports active eggs while holding no measurement at all — the one state in
        # which both live zero-data guards (`if not window.egg_ids`) pass on an empty
        # window, so the outage enters the analysis as an observation carrying the
        # deterministic straight-line-in-tau signature. The sub-second `t_start` route is
        # closed above; this catches any other route to the same disagreement rather than
        # trusting that there is none.
        if not valid_mask.any():
            raise ValueError(
                f"window [{t_start_utc.isoformat()}, {t_end_utc.isoformat()}) reports "
                f"{len(active_egg_ids)} active egg(s) but holds no valid measurement after "
                f"reindexing onto the whole-second grid ({df.shape[0]} row(s) read). "
                "egg_ids is derived before the reindex, so the two disagree — the archive's "
                "timestamps are not on the grid this window samples."
            )

    return Window(
        t_start=t_start_utc,
        duration_seconds=duration_seconds,
        egg_ids=active_egg_ids,
        trial_sums=trial_sums,
        valid_mask=valid_mask,
        parquet_dir=parquet_path,
        out_of_bound=out_of_bound,
        roster_egg_ids=roster_egg_ids,
        excluded_eggs=excluded_eggs,
    )


def _read_window_rows(
    year_path: Path,
    t_start_utc: datetime,
    t_end_utc: datetime,
    excluded_eggs: frozenset[int],
) -> pa.Table:
    """Load rows in ``[t_start_utc, t_end_utc)`` from a single year file.

    Uses pyarrow's ``filters`` argument so day-level row groups
    written by ``clean.py`` and ``PseudoArchiveEmitter`` are
    skipped via parquet statistics. Returns columns
    ``(timestamp, egg_id, trial_sum, out_of_bound)``.

    The remaining cleaning flags are not needed downstream;
    ``out_of_bound`` is, because the §8 fixed-robustness set reports
    the primary analysis with out-of-bound trials retained **and**
    excluded, and that arm cannot run on a window that does not know
    which trials they were. Added 2026-08-25; this docstring
    previously asserted that no cleaning flag was needed.

    Rows of ``excluded_eggs`` are not returned.
    """
    filters: list[tuple[str, str, object]] = [
        ("timestamp", ">=", t_start_utc),
        ("timestamp", "<", t_end_utc),
    ]
    if excluded_eggs:
        filters.append(("egg_id", "not in", sorted(excluded_eggs)))
    return pq.read_table(
        year_path,
        columns=["timestamp", "egg_id", "trial_sum", "out_of_bound"],
        filters=filters,
    )


def centred_window_start(
    registered: Sequence[tuple[datetime, datetime]], duration_seconds: int
) -> datetime:
    """Return where §5.3 starts an event's T-window of ``duration_seconds``.

    Implements ``docs/pre_registration.md`` §5.3 as amended 2026-10-08 (seventh entry): every
    T-window is centred on the midpoint of the registered window holding the event's **median
    registered second**, the ``⌈S/2⌉``-th of its ``S`` registered seconds with the windows taken
    in start order. For an event with one registered window that is its midpoint, the rule §5.3
    always stated; for one with several it stays inside registered time, which the midpoint of
    the overall span did not for 13 of the snapshot's 15 multi-window main-set events.

    The centre follows the integer convention :meth:`Window.with_duration_scale` uses for
    Test D: a registered window of ``L`` seconds puts the T-window's start ``⌊L/2⌋ − ⌊T/2⌋``
    seconds after its own. When ``T`` exceeds ``L`` that offset is negative and the T-window
    extends into the surrounding archive, as §5.3 specifies.

    Parameters
    ----------
    registered
        The event's registered windows as the registry gives them: ``(start, end)`` with the
        end **inclusive** at one-second resolution (``EventRecord.windows``). Overlapping windows
        count with multiplicity.
    duration_seconds
        ``T``, positive.

    Raises
    ------
    ValueError
        If ``registered`` is empty, a window ends before it starts, or ``T`` is not positive.

    References
    ----------
    - ``docs/pre_registration.md`` §5.3; registry entry ``s1-t-window-midpoint-placement``.
    """
    if duration_seconds <= 0:
        raise ValueError(f"duration_seconds must be positive, got {duration_seconds}")
    start, length = centred_registered_window(registered)
    return start + timedelta(seconds=length // 2 - duration_seconds // 2)


def centred_registered_window(
    registered: Sequence[tuple[datetime, datetime]],
) -> tuple[datetime, int]:
    """Return the registered window §5.3 centres an event's T-windows on: its start and length.

    The window holding the event's median registered second (:func:`centred_window_start`). Its
    length is what §5.3's sub-duration case compares T with: a T-window longer than it extends
    into the surrounding archive, and that is reported.

    Raises
    ------
    ValueError
        If ``registered`` is empty or a window ends before it starts.
    """
    if not registered:
        raise ValueError("an event needs at least one registered window")
    windows = sorted(registered)
    lengths = [int((end - start).total_seconds()) + 1 for start, end in windows]
    if min(lengths) < 1:
        raise ValueError("a registered window ends before it starts")
    median_second = (sum(lengths) + 1) // 2
    seen = 0
    for (start, _), length in zip(windows, lengths, strict=True):
        seen += length
        if seen >= median_second:
            return start, length
    raise AssertionError("unreachable: the median second lies inside the registered seconds")
