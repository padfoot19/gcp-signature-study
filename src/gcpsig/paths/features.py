r"""§5.1 per-window feature map: τ_s-scale sub-path expected signatures.

Implements the amended §5.1 feature construction
(``docs/pre_registration.md``, amendment 2026-07-11): the per-window
feature vector is the **mean truncated signature over m = ⌊T/τ_s⌋
disjoint τ_s-second sub-paths** of the window's network z-series — an
m-sample estimate of the τ_s-scale *expected signature* (Chevyrev &
Oberhauser) of the network increment law. Each sub-path is built by the
same §5.1 steps 2–4: cumulative sum **restarted at each sub-window's
origin**, time augmentation over the sub-window, lead-lag. Restarting at
the origin rather than at the segment's first value is what makes all
τ_s seconds enter the feature — a signature is translation-invariant, so
a sub-path beginning at z₁ carries only its τ_s − 1 later increments
(amendment 2026-08-19). The pre-amendment
whole-window construction is the m = 1 case (retained by §5.1 only as a
descriptive supplementary echo).

Only a **complete** sub-window contributes: one in which at least one egg reports in every
second (amendment 2026-11-11, fourth entry). A second no egg reports has no network value;
the series carries ``0.0`` there, and a sub-path holding one had a shrunken second moment,
so a network outage in one arm of a contrast read as an effect. The feature is the mean over
the complete sub-paths, so missing seconds cost replication and leave the scale alone.

The whole-window echo follows the same rule at m = 1 (:func:`whole_window_echo`; amendment
2026-11-13, fourth entry): it reads only windows with every second reported, so it is this
feature map at τ_s = T for every window it reads.

This module is the **single canonical implementation**: the §9
event-set calibration engine
(``gcpsig.controls.runners.event_set_calibration``), the Phase-4
anomaly scan (``gcpsig.anomaly.scan``, per §6.6 item 1) and — at its
first build — the Study-2 per-bin signature provider all import it, so
the project carries exactly one §5.1 feature definition.

Why this construction (measured, not assumed): at the corrected §6.8.7
anchor the whole-window signature has α-level set-level power at every
level and every φ-scaling c — each window is one draw of
window-integrated functionals, discarding the within-window √(T/2τ_s)
aggregation — while the τ_s\\* = 3 s construction reaches set-level
power 0.88–0.96 at ρ_w with detection carried by levels 2 and 4
(the σ² and σ⁴ images of the variance signal) and clean Type-I.
See ``docs/phase6_diagnostics.md`` 2026-07-10/11.

References
----------
- ``docs/pre_registration.md`` §5.1, §6.6 (amendment 2026-07-11);
  §7.8-A5 (the disclosed lag-band scope).
- Chevyrev & Oberhauser (2022), "Signature Moments to Characterize
  Laws of Stochastic Processes", JMLR 23 (the expected signature as
  the moment sequence of a path law).
- Morrill et al. (2021) — lead-lag augmentation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Final

import numpy as np
import numpy.typing as npt

from gcpsig.paths.signature import (
    _level_offsets,
    truncated_signature_dim,
    truncated_signatures,
)
from gcpsig.paths.transforms import lift_to_paths

if TYPE_CHECKING:
    from gcpsig.paths.window import Window

#: Channel count of the §5.1 4-channel lead-lag path (τ_lead, S_lead,
#: τ_lag, S_lag).
N_CHANNELS: Final[int] = 4

#: The two channels of the §5.1 lift that carry the path itself (``S_lead``, ``S_lag``), as
#: 0-based column indices of :func:`gcpsig.paths.transforms.lift_to_path`. The other two are
#: time, which negating the z-series leaves unchanged — the fact
#: :func:`sign_flip_odd_mask` is built on.
PATH_CHANNELS: Final[tuple[int, int]] = (1, 3)

#: §5.1 headline sub-path scale τ_s\* (seconds). Fixed by the 2026-07-11
#: amendment, not tuning-selected: the smallest scale whose sub-paths
#: carry both lag-1 and lag-2 dependence (three increments — minimal
#: nontrivial temporal geometry) at maximal within-window replication.
#: True of the construction only since the 2026-08-19 origin-restart
#: amendment: before it a τ_s = 3 sub-path carried two increments and so
#: spanned lag 1 alone (measured: lag-2 detection p = 0.79 → 0.0005).
SUBPATH_TAU_HEADLINE: Final[int] = 3

#: §5.1 robustness sub-path scale (seconds).
SUBPATH_TAU_ROBUSTNESS: Final[int] = 15


class NoCompleteSubpathError(ValueError):
    """No ``tau``-second sub-window has a reporting egg in every second: the feature has no value.

    A :class:`ValueError`, so a caller that refuses bad input refuses this too. It is its own
    type because two consumers act on it instead: §6.4 leaves the event out of that run, and
    §6.6's scan leaves the window unscored (amendment 2026-11-11, fourth entry).
    """


def complete_subpaths(reported: npt.NDArray[np.bool_], *, tau: int) -> npt.NDArray[np.bool_]:
    """Flag each disjoint ``tau``-second sub-window in which every second is reported.

    Parameters
    ----------
    reported
        Per-second flags, shape ``(T,)``: ``True`` where at least one egg reported
        (:meth:`gcpsig.paths.window.Window.reported_seconds`).
    tau
        Sub-path scale τ_s in seconds, ≥ 2.

    Returns
    -------
    np.ndarray of bool, shape ``(T // tau,)``
        ``True`` for a complete sub-window. The trailing ``T mod tau`` seconds belong to none,
        as in :func:`subpath_expected_signature`.

    Raises
    ------
    ValueError
        If ``reported`` is not a one-dimensional boolean array, or ``tau < 2``.
    """
    flags = np.asarray(reported)
    if flags.ndim != 1 or flags.dtype != np.bool_:
        raise ValueError(
            f"reported must be a 1-D boolean array; got ndim={flags.ndim}, dtype={flags.dtype}"
        )
    if tau < 2:
        raise ValueError(f"tau must be ≥ 2 (a 1-second slice is not a path); got {tau}")
    m = int(flags.shape[0]) // tau
    return np.asarray(flags[: m * tau].reshape(m, tau).all(axis=1), dtype=np.bool_)


def subpath_expected_signature(
    net_z: npt.NDArray[np.float64],
    *,
    tau: int,
    depth: int,
    reported: npt.NDArray[np.bool_] | None = None,
) -> npt.NDArray[np.float64]:
    """Mean truncated signature over the complete disjoint ``tau``-second sub-paths.

    Parameters
    ----------
    net_z
        The window's network z-increment series, shape ``(T,)`` — the
        §5.1 steps-1–2 output (:meth:`gcpsig.paths.window.Window.network_z_series`
        for real windows).
    tau
        Sub-path scale τ_s in seconds. Must be ≥ 2 (a 1-second slice is
        not a path) and ≤ ``T``. Per §5.1, when ``tau`` does not divide
        ``T`` the trailing ``T mod tau`` seconds are dropped (never
        arising on the locked §5.3 grid or the §6.4 duration
        perturbations, all multiples of 15 s).
    depth
        Truncation depth ``L`` (locked set {4, 5, 6}; validated by
        :func:`gcpsig.paths.signature.truncated_signatures`).
    reported
        Per-second flags, shape ``(T,)``: ``True`` where at least one egg reported. A
        sub-window holding an unreported second is left out of the mean (amendment 2026-11-11,
        fourth entry). ``None`` reads every second as reported, which is what a series with no
        missing second is; a :class:`~gcpsig.paths.window.Window` goes through
        :func:`window_feature`, which passes its own.

    Returns
    -------
    np.ndarray of float64, shape ``(Σ_{n=1}^{L} 4ⁿ,)``
        The mean signature of the complete sub-paths — same dimension as the
        whole-window signature (1364 at L = 5). With every second reported it is the mean over
        all ``m``, to the byte what it was before ``reported`` existed.

    Notes
    -----
    Each sub-path is ``[0, z₁, z₁+z₂, …]`` — ``tau + 1`` points and
    **``tau`` increments**, so it spans lags 1…``tau``−1 and every second
    of the sub-window contributes. Starting the cumulative sum at ``z₁``
    instead (the pre-2026-08-19 form) left ``tau − 1`` increments and made
    the feature exactly invariant to the sub-window's first second.

    The mean is over the complete sub-paths and not over all ``m`` with the unreported seconds
    at zero, because a zero is not a draw of the network increment: with 8% of each baseline's
    seconds unreported in one block, a null Test A rejected at p < 0.05 in every one of 400
    replicates, against 0.062 with every second reported. Left out, the block gave 0.062
    (``docs/phase3_diagnostics.md`` 2026-11-11). What is left is precision: a window with
    fewer complete sub-paths is a noisier estimate at the same scale.

    The complete sub-paths are lifted together (:func:`gcpsig.paths.transforms.lift_to_paths`)
    and signed in one call (:func:`gcpsig.paths.signature.truncated_signatures`), and their
    signatures summed row by row in sub-path order: the per-sub-path loop of 2026-08-19 to
    2026-12-10, to the byte.

    Raises
    ------
    ValueError
        If ``tau < 2``, no sub-window fits (``tau > T``), ``reported`` is not a boolean
        array of ``net_z``'s shape, or ``net_z`` is not one-dimensional where a sub-window is
        complete.
    NoCompleteSubpathError
        If every sub-window holds an unreported second.

    References
    ----------
    - ``docs/pre_registration.md`` §5.1 (amendments 2026-07-11, 2026-08-19, 2026-11-11 fourth
      entry).
    - ``docs/phase2_diagnostics.md`` 2026-12-10, second entry (one signature call a window: its
      byte-identity evidence and its speed); ``docs/optimization_ledger.md`` row 28.
    """
    n_seconds = int(net_z.shape[0])
    if tau < 2:
        raise ValueError(f"tau must be ≥ 2 (a 1-second slice is not a path); got {tau}")
    m = n_seconds // tau
    if m < 1:
        raise ValueError(f"no complete sub-window fits: tau={tau} > T={n_seconds}")
    keep: npt.NDArray[np.bool_] | None = None
    if reported is not None:
        if np.shape(reported) != (n_seconds,):
            raise ValueError(
                f"reported has shape {np.shape(reported)}; the series has {n_seconds} seconds"
            )
        keep = complete_subpaths(reported, tau=tau)
    kept = m if keep is None else int(np.count_nonzero(keep))
    if kept == 0:
        raise NoCompleteSubpathError(
            f"none of the {m} sub-windows of {tau} s has a reporting egg in every second"
        )
    series = np.asarray(net_z[: m * tau], dtype=np.float64)
    if series.ndim != 1:
        raise ValueError(f"net_z must be 1-D (n_seconds,); got ndim={np.ndim(net_z)}")
    segments = series.reshape(m, tau)
    if keep is not None:
        segments = segments[keep]
    # Cumulative sum restarted **at the origin**, not at the segment's first value: a
    # signature is translation-invariant, so starting at z_1 would make the sub-path depend
    # only on its tau-1 later increments and discard the sub-window's first second entirely
    # (amendment 2026-08-19). `lift_to_paths` is the one place that restart lives, and
    # `lift_to_path` (`Window.network_path`'s) routes through it. Before 2026-08-24 each call
    # site carried its own copy, which is how the 2026-08-19 fix reached only this one for
    # five days (amendment 2026-08-24).
    paths = lift_to_paths(segments, T=float(tau))
    # One signature call over every complete sub-path, then their sum row by row in sub-path
    # order, as the per-sub-path loop summed them until 2026-12-10, so the mean is that loop's
    # to the byte (``docs/phase2_diagnostics.md`` 2026-12-10, second entry). Not `sum(axis=0)`,
    # whose order numpy does not promise.
    sigs = truncated_signatures(paths, depth)
    total = sigs[0].copy()
    for i in range(1, kept):
        total += sigs[i]
    return np.asarray(total / kept, dtype=np.float64)


def window_feature(window: Window, *, tau: int, depth: int) -> npt.NDArray[np.float64]:
    """Return one window's §5.1 feature: the mean signature of its complete sub-paths.

    The one route from a :class:`~gcpsig.paths.window.Window` to its feature. Phase 3
    (:func:`stack_window_features`), §6.6's scan and Study 2's per-bin provider all take it, so
    the window's unreported seconds reach the feature in every one of them (amendment
    2026-11-11, fourth entry).

    Raises
    ------
    NoCompleteSubpathError
        If no sub-window of ``window`` has a reporting egg in every second.
    """
    try:
        return subpath_expected_signature(
            window.network_z_series(),
            tau=tau,
            depth=depth,
            reported=window.reported_seconds(),
        )
    except NoCompleteSubpathError as exc:
        raise NoCompleteSubpathError(
            f"window at {window.t_start.isoformat()} ({window.duration_seconds} s): {exc}"
        ) from exc


def stack_window_features(
    windows: Sequence[Window],
    *,
    tau: int,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Stack the §5.1 sub-path expected-signature feature of each window.

    The ``Window`` → feature-matrix bridge for the supervised Phase-3
    tests (amendment 2026-07-11): one **raw (c = 1)** feature row per
    window, ``feature(w) = window_feature(w, tau, depth)``, the mean over the
    window's complete sub-paths. The φ level-weighting is applied downstream by the
    consuming test (via :func:`phi_weight` / :func:`phi_weight_levels`),
    so this returns the unscaled features and every test shares one
    construction.

    Parameters
    ----------
    windows
        Event or baseline :class:`gcpsig.paths.window.Window` objects
        (at least one).
    tau, depth
        Sub-path scale τ_s and truncation depth (see
        :func:`subpath_expected_signature`).

    Returns
    -------
    np.ndarray of float64, shape ``(len(windows), Σ_{n=1}^{depth} 4ⁿ)``.
    """
    if not windows:
        raise ValueError("windows must contain at least one window")
    feats = [window_feature(w, tau=tau, depth=depth) for w in windows]
    return np.asarray(np.vstack([f[None, :] for f in feats]), dtype=np.float64)


@dataclass(frozen=True, eq=False)
class WholeWindowEcho:
    """The windows §5.1's whole-window echo reads, and the ones it leaves out."""

    #: Each read window's whole-window path (:meth:`~gcpsig.paths.window.Window.network_path`),
    #: in the order of :attr:`read`.
    paths: tuple[npt.NDArray[np.float64], ...]
    #: Positions in the input of the windows read, ascending.
    read: tuple[int, ...]
    #: Positions in the input of the windows holding a second no egg reports, ascending. Their
    #: count is reported beside the echo (§5.1).
    left_out: tuple[int, ...]


def whole_window_echo(windows: Sequence[Window]) -> WholeWindowEcho:
    """Return the whole-window paths §5.1's descriptive echo reads, and the windows it leaves out.

    The echo is the whole-window (``m = 1``) signature, and reads only a window in which at least
    one egg reports in every second. At τ_s = T a window is one sub-path, and the feature's own
    rule (:func:`window_feature`) gives a window holding an unreported second no feature at that
    scale; the echo follows it, so it is this module's feature map at τ_s = T for every window it
    reads (amendment 2026-11-13, fourth entry; the owner's decision on lock-in reminder 28). It
    kept such a second as a zero increment until then. The paths go to the echo's path entries,
    ``gcpsig.supervised.test_a.run_test_a`` and ``gcpsig.supervised.test_b.run_test_b``, which
    cannot see a second's flag in a path.

    Parameters
    ----------
    windows
        The windows of one arm, in any order.

    Returns
    -------
    WholeWindowEcho

    Raises
    ------
    ValueError
        If a window is shorter than two seconds, which is not a path
        (:func:`complete_subpaths`).
    """
    paths: list[npt.NDArray[np.float64]] = []
    read: list[int] = []
    left_out: list[int] = []
    for position, window in enumerate(windows):
        (complete,) = complete_subpaths(window.reported_seconds(), tau=window.duration_seconds)
        if complete:
            paths.append(window.network_path())
            read.append(position)
        else:
            left_out.append(position)
    return WholeWindowEcho(paths=tuple(paths), read=tuple(read), left_out=tuple(left_out))


def _level_weight_vector(c: float, *, n_channels: int, depth: int) -> npt.NDArray[np.float64]:
    """Per-coordinate φ weight ``c^n`` (level n) for a flat feature vector."""
    offsets = _level_offsets(n_channels, depth)
    weights = np.empty(truncated_signature_dim(n_channels, depth), dtype=np.float64)
    for level, (start, end) in enumerate(offsets, start=1):
        weights[start:end] = float(c) ** level
    return weights


def _validate_feature_dim(
    features: npt.NDArray[np.floating],
    *,
    n_channels: int,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Validate a ``(n, D)`` raw feature matrix against ``n_channels``/``depth``.

    ``depth`` is checked for being a *describable* depth (``≥ 1``, in
    :func:`~gcpsig.paths.signature._level_offsets`) but deliberately **not** against the
    pre-registered ``{4, 5, 6}``, for the reason :data:`~gcpsig.paths.signature.LOCKED_DEPTHS`
    gives about ``c``: this function re-weights an already-computed feature matrix rather
    than computing a pre-registered object, and unit tests legitimately exercise it at
    ``depth = 1`` to keep a fixture small. Enforcement belongs where the §6.1 depth is
    *chosen* — :func:`~gcpsig.paths.signature.truncated_signature`, which every real feature
    passes through.

    What was wrong before: ``depth = 0`` raised ``IndexError: list index out of range`` from
    an empty offset list rather than a shape-contract error, and ``_level_offsets(4, -3)``
    silently returned ``[]``.
    """
    arr = np.asarray(features, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError(f"feature matrix must be 2-D (n, D); got shape {arr.shape}")
    expected = truncated_signature_dim(n_channels, depth)
    if arr.shape[1] != expected:
        raise ValueError(
            f"feature dim {arr.shape[1]} does not match n_channels={n_channels}, depth={depth} "
            f"(expected {expected})"
        )
    return arr


def phi_weight(
    features: npt.NDArray[np.floating],
    *,
    c: float,
    n_channels: int = N_CHANNELS,
    depth: int,
) -> npt.NDArray[np.float64]:
    """Apply φ level-weighting (level n × ``c^n``) to raw stacked features.

    Row-for-row identical to
    :func:`gcpsig.paths.signature.phi_scaled_signature` applied per row, at every depth
    where both are defined — that function additionally restricts ``depth`` to the
    pre-registered ``{4, 5, 6}`` because it *computes* the signature, while this one only
    re-weights one already computed.
    The shared weighting primitive for the supervised tests' features
    entries; ``c = 1`` returns the input unchanged.
    """
    arr = _validate_feature_dim(features, n_channels=n_channels, depth=depth)
    return arr * _level_weight_vector(c, n_channels=n_channels, depth=depth)[None, :]


def phi_weight_levels(
    features: npt.NDArray[np.floating],
    *,
    c: float,
    n_channels: int = N_CHANNELS,
    depth: int,
) -> list[npt.NDArray[np.float64]]:
    """Split raw features into φ-scaled per-level blocks ``[E_1, …, E_L]``.

    ``E_n`` has shape ``(n_rows, n_channels**n)`` and is scaled by
    ``c^n`` — the Test-B level decomposition's input, matching
    :func:`gcpsig.paths.signature.signature_levels` × ``c^n``.
    """
    arr = _validate_feature_dim(features, n_channels=n_channels, depth=depth)
    offsets = _level_offsets(n_channels, depth)
    return [
        np.ascontiguousarray(arr[:, start:end]) * (float(c) ** level)
        for level, (start, end) in enumerate(offsets, start=1)
    ]


def sign_flip_odd_mask(
    *,
    depth: int,
    n_channels: int = N_CHANNELS,
    path_channels: tuple[int, ...] = PATH_CHANNELS,
) -> npt.NDArray[np.bool_]:
    r"""Mark the signature coordinates that flip sign when the z-series is negated.

    A level-``n`` coordinate is an iterated integral over a word of ``n`` channel letters, and
    it is multilinear in the increments of the channels it names. Negating the z-series
    negates the two path channels of the §5.1 lift and leaves the two time channels
    unchanged, so a word with ``k`` path letters picks up ``(−1)^k``:

    .. math::

       S^{w}(\mathrm{lift}(-z)) = (-1)^{k(w)}\, S^{w}(\mathrm{lift}(z)).

    Hence ``f(−z) = D·f(z)`` for the whole feature map, with ``D = diag(±1)`` and ``−1``
    exactly where this mask is ``True``. The consequence §7.6 uses (amendment 2026-09-17):
    if the law of the network z-series is unchanged by negation — any effect with no
    preferred direction, such as inter-egg correlation, variance inflation, temporal
    correlation, or a push whose sign is an independent fair coin for each event — then every
    ``True`` coordinate has expectation zero in event and baseline windows alike, and so
    contributes **exactly zero** to the expected linear-kernel MMD² of identically distributed
    windows. An exactly balanced half-up, half-down set is not identically distributed: the
    unbiased estimator's odd part then has expectation −‖a‖²/(n − 1) (this said "a push whose
    sign varies evenly across events"; amendment 2026-10-01, third entry; review, chunk 5,
    linear L4). Only a direction-preferring effect can put positive expected MMD² on these
    coordinates.

    Parameters
    ----------
    depth
        Truncation depth. Levels ``1..depth`` are concatenated in the order
        :func:`gcpsig.paths.signature.truncated_signature` uses.
    n_channels
        Channel count of the lifted path (the §5.1 lift has 4).
    path_channels
        0-based channels negated by ``z → −z`` (the §5.1 lift's ``S_lead`` and ``S_lag``).

    Returns
    -------
    np.ndarray of bool, shape ``(Σ_{n=1}^{depth} n_channels**n,)``
        ``True`` where the word has an odd number of path letters. With 4 channels, 2 of them
        path channels, exactly half of every level is ``True``.

    References
    ----------
    - ``docs/phase6_diagnostics.md`` 2026-09-17 — the identity checked on the real feature
      map (all 1,364 coordinates at L = 5 exactly ±1 under negation), and what it separates.
    - ``docs/amendments.md`` 2026-09-18 — the §7.6 directional rule re-based on this identity,
      adopted after the verification recorded in ``docs/phase6_diagnostics.md`` 2026-09-18.
    """
    counts = _path_letter_counts(depth=depth, n_channels=n_channels, path_channels=path_channels)
    return np.asarray(counts % 2 == 1, dtype=np.bool_)


def _path_letter_counts(
    *,
    depth: int,
    n_channels: int,
    path_channels: tuple[int, ...],
) -> npt.NDArray[np.int64]:
    """Return, per flat signature coordinate, how many letters of its word are path channels.

    The one place the word → letter-count decoding lives: :func:`sign_flip_odd_mask` reads its
    parity, :func:`quadratic_word_mask` reads its value. Words are enumerated in the
    lexicographic order :func:`gcpsig.paths.signature.truncated_signature` uses, so the digit
    extraction below is that order's base-``n_channels`` decoding.
    """
    if not path_channels or any(not 0 <= ch < n_channels for ch in path_channels):
        raise ValueError(f"path_channels must lie in 0..{n_channels - 1}; got {path_channels}")
    if len(set(path_channels)) != len(path_channels):
        raise ValueError(f"path_channels must be distinct; got {path_channels}")
    is_path = np.zeros(n_channels, dtype=bool)
    is_path[list(path_channels)] = True
    blocks = []
    for level, (start, end) in enumerate(_level_offsets(n_channels, depth), start=1):
        index = np.arange(end - start)
        counts = np.zeros(end - start, dtype=np.int64)
        for _ in range(level):
            counts += is_path[index % n_channels]
            index //= n_channels
        blocks.append(counts)
    return np.concatenate(blocks)


def quadratic_word_mask(
    *,
    depth: int,
    n_channels: int = N_CHANNELS,
    path_channels: tuple[int, ...] = PATH_CHANNELS,
) -> npt.NDArray[np.bool_]:
    r"""Mark the signature coordinates that are exactly quadratic in the z-steps.

    A word with ``k`` path letters is a homogeneous polynomial of degree exactly ``k`` in the
    sub-path's one-second steps ``x_1 … x_τ``, because each path channel of the §5.1 lift has
    increments linear in ``x`` and each time channel has increments independent of it. The
    ``k = 2`` words are therefore **quadratic forms** in ``x``:

    .. math::

       S^{w}(\mathrm{lift}(x)) = \sum_{i \le j} c^{w}_{ij}\, x_i x_j ,

    with coefficients fixed by the construction alone. They carry the sub-path's second-moment
    structure — and nothing else, since the coefficients do not depend on the data — which is
    what :func:`pair_moment_readout` inverts.

    Parameters
    ----------
    depth
        Truncation depth; levels ``1..depth`` concatenated in signature order.
    n_channels
        Channel count of the lifted path (4 for §5.1).
    path_channels
        0-based channels carrying the path (``S_lead``, ``S_lag`` for §5.1).

    Returns
    -------
    np.ndarray of bool, shape ``(Σ_{n=1}^{depth} n_channels**n,)``
        ``True`` where the word has exactly two path letters: none at level 1, then
        ``C(n,2)·2^n`` per level ``n`` — 4, 24, 96 and 320 at levels 2–5 of the §5.1 lift.

    References
    ----------
    - ``docs/phase6_diagnostics.md`` 2026-09-18 (third entry) — the degree identity checked on
      the real feature map, and what each level of these coordinates can and cannot resolve.
    """
    counts = _path_letter_counts(depth=depth, n_channels=n_channels, path_channels=path_channels)
    return np.asarray(counts == 2, dtype=np.bool_)


def pair_moment_readout(
    *,
    tau: int,
    depth: int,
) -> tuple[npt.NDArray[np.float64], tuple[tuple[int, int], ...]]:
    r"""Return the exact linear map from §5.1 features back to a sub-path's second moments.

    The quadratic coordinates (:func:`quadratic_word_mask`) are an exact linear image of the
    ``τ(τ+1)/2`` products ``x_i x_j``, ``i ≤ j``. When that image is injective the map inverts,
    and the inverse is an **identity, not a fit**: applied to any §5.1 feature vector it returns
    the sub-path's second moments — averaged over the window's sub-paths, since the feature map
    averages and the moment map is linear — to machine precision, for any distribution of ``x``.

    At the headline ``τ_s = 3`` the image is injective from depth 4 up; levels 2 and 3 alone are
    one dimension short, blind exactly to ``m_22 − (m_11 + m_33)/2`` — a *within*-sub-path
    variance profile, which stationarity sets to zero, so the stationary triple (mean square,
    lag-1, lag-2) is already identified there. Level 2 alone sees only two combinations, the
    total of the squares and the total of the cross products, which is why §7.6's persistence
    share cannot separate lag 1 from lag 2 and this readout can.

    Parameters
    ----------
    tau
        Sub-path scale the features were built at (§5.1 ``τ_s``).
    depth
        Truncation depth of the features.

    Returns
    -------
    readout : np.ndarray of float64, shape ``(τ(τ+1)/2, Σ_n 4**n)``
        Row ``p`` maps a full §5.1 feature vector to moment ``pairs[p]``; zero off the quadratic
        coordinates.
    pairs : tuple of (int, int)
        ``(i, j)`` with ``0 ≤ i ≤ j < τ``, in row order: the diagonal ``(i, i)`` first, then the
        off-diagonals by increasing ``i`` then ``j``.

    Raises
    ------
    ValueError
        If the moments are not recoverable at this ``(tau, depth)`` — the map is not injective,
        or is too ill-conditioned to invert. Refused rather than returned approximately: at
        ``τ_s = 15`` the 444 quadratic coordinates of ``L = 5`` span only 14 of the 120 moments,
        so a silently returned pseudo-inverse would be a biased projection wearing the name of
        a moment.

    References
    ----------
    - ``docs/pre_registration.md`` §5.1 (the construction), §7.8-A5 (that τ_s = 3 carries lags
      1 and 2 — this readout is what extracts them separately).
    - ``docs/phase6_diagnostics.md`` 2026-09-18 (third entry) — ranks per level, the blind
      direction, the recovery error, and the τ_s = 15 refusal.
    """
    readout, pairs = _pair_moment_readout_cached(tau=int(tau), depth=int(depth))
    return readout, pairs


@lru_cache(maxsize=8)
def _pair_moment_readout_cached(
    *, tau: int, depth: int
) -> tuple[npt.NDArray[np.float64], tuple[tuple[int, int], ...]]:
    """Build and invert the quadratic design. Cached: the result depends on nothing else."""
    if tau < 2:
        raise ValueError(f"tau must be ≥ 2 (a 1-second slice is not a path); got {tau}")
    mask = quadratic_word_mask(depth=depth)
    pairs = tuple(
        [(i, i) for i in range(tau)] + [(i, j) for i in range(tau) for j in range(i + 1, tau)]
    )

    def feature(x: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
        return subpath_expected_signature(x, tau=tau, depth=depth)[mask]

    basis = np.eye(tau, dtype=np.float64)
    # Polarisation, exact because these coordinates are homogeneous of degree 2: the (i,i)
    # column is the form at e_i, and the (i,j) column its mixed part, x_i x_j's coefficient.
    single = [feature(basis[i]) for i in range(tau)]
    columns = [single[i] for i in range(tau)] + [
        feature(basis[i] + basis[j]) - single[i] - single[j]
        for i in range(tau)
        for j in range(i + 1, tau)
    ]
    design = np.stack(columns, axis=1)
    inverse = np.linalg.pinv(design)
    round_trip = float(np.abs(inverse @ design - np.eye(len(pairs))).max())
    if round_trip > 1e-8:
        raise ValueError(
            f"sub-path second moments are not recoverable at tau={tau}, depth={depth}: "
            f"the {int(mask.sum())} quadratic coordinates span {np.linalg.matrix_rank(design)} "
            f"of the {len(pairs)} moments (inversion error {round_trip:.2e}, condition number "
            f"{np.linalg.cond(design):.2e})"
        )
    readout = np.zeros((len(pairs), mask.shape[0]), dtype=np.float64)
    readout[:, mask] = inverse
    readout.flags.writeable = False
    return readout, pairs


def lag_moment_readout(*, tau: int, depth: int) -> npt.NDArray[np.float64]:
    r"""Return the exact map from §5.1 features to a sub-path's per-lag mean second moments.

    Row ``k`` averages the moments of :func:`pair_moment_readout` over the ``τ − k`` pairs at
    separation ``k``, so applied to a feature vector it gives ``(1/(τ−k)) Σ_i x_i x_{i+k}`` — an
    unbiased estimate of the network series' lag-``k`` autocovariance under stationarity, and
    for ``k = 0`` of its variance. Differencing event against baseline gives the excesses the
    §7.8-C2 disambiguation reads: an effect that is constant across the sub-path (a window-long
    push, of one sign or of mixed sign) puts the **same** excess on every lag, while temporal
    correlation with per-second decay ``φ`` puts ``φ^k`` times the lag-0 excess on lag ``k``.

    Parameters
    ----------
    tau
        Sub-path scale the features were built at. Lags ``0 … τ−1`` are returned; the
        construction carries no information about longer ones (§7.8-A5).
    depth
        Truncation depth of the features.

    Returns
    -------
    np.ndarray of float64, shape ``(tau, Σ_n 4**n)``
        Read-only. Row ``k`` is the lag-``k`` functional.

    Raises
    ------
    ValueError
        As :func:`pair_moment_readout`.

    References
    ----------
    - ``docs/phase6_diagnostics.md`` 2026-09-18 (third entry) — the recovery, its production
      standard errors, and the decay each mechanism predicts.
    """
    readout, pairs = pair_moment_readout(tau=tau, depth=depth)
    rows = np.zeros((tau, readout.shape[1]), dtype=np.float64)
    for lag in range(tau):
        members = [p for p, (i, j) in enumerate(pairs) if j - i == lag]
        rows[lag] = readout[members].mean(axis=0)
    rows.flags.writeable = False
    return rows


def level2_persistence_words(
    *,
    n_channels: int = N_CHANNELS,
    path_channels: tuple[int, int] = PATH_CHANNELS,
) -> tuple[int, int]:
    r"""Return the positions of ``S^{lead,lag}`` and ``S^{lag,lead}`` within the level-2 block.

    For a sub-path with one-second steps ``x_1 … x_τ`` the §5.1 lift satisfies, exactly and per
    path,

    .. math::

       S^{lead,lag} - S^{lag,lead} = \sum_i x_i^2, \qquad
       S^{lag,lead} = \sum_{i<j} x_i x_j,

    the first being the lead-lag area identity the construction exists for and the second its
    combination with the shuffle identity ``S^{lead,lag} + S^{lag,lead} = (\sum_i x_i)^2``. The
    event-minus-baseline difference of these two coordinates therefore splits the second-moment
    excess of the network series into the part that is fresh each second (the squared steps) and
    the part carried over between seconds (the cross products) — the split the §7.6 persistence
    share reads (``docs/amendments.md`` 2026-09-18, second entry).

    Parameters
    ----------
    n_channels
        Channel count of the lift (4 for §5.1).
    path_channels
        ``(lead, lag)`` 0-based path channels (``S_lead``, ``S_lag`` for §5.1).

    Returns
    -------
    tuple of int
        ``(lead_lag, lag_lead)``: offsets into the level-2 block (``n_channels**2`` entries in
        lexicographic word order), not into the flat signature.

    References
    ----------
    - ``docs/phase6_diagnostics.md`` 2026-09-17 (second entry) — the identities checked through
      the real feature map (error 3.6e-15 over 2,000 sub-paths) and the values they give.
    """
    lead, lag = path_channels
    if not (0 <= lead < n_channels and 0 <= lag < n_channels) or lead == lag:
        raise ValueError(f"path_channels must be two distinct channels in 0..{n_channels - 1}")
    return lead * n_channels + lag, lag * n_channels + lead
