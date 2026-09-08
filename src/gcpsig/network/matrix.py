r"""Phase-5 signature-Gram kernel matrix — **retired** (kept for provenance).

**Status.** The Phase-5 primary object was changed from this raw signature
Gram to the per-second cross-egg correlation matrix **M_b** by the
``docs/amendments.md`` 2026-06-24 amendment (the Gram's spectrum is pegged by
the shared deterministic time-augmentation + cumulative-drift channels,
λ_max ≈ N for every window, blinding the spectral summaries to inter-egg
correlation). :func:`build_kernel_matrices` and :class:`KernelMatrices` are
therefore **no longer on any analysis path** — they are exercised only by
``tests/network/test_matrix.py`` (the ``Σ_n K^{(n)} = K`` level-sum identity
check) and retained for provenance. The one **live** export is
:data:`PHASE5_DEPTH`, still imported by :mod:`gcpsig.network.phase5`.

Historically this built the cross-egg kernel matrix of §6.7 from a window's
per-egg paths: for active eggs ``i, j`` with depth-5 truncated signatures
``S^{≤5}(X_i)``, the **raw linear-kernel** Gram

.. math::

   K_{ij} = \langle S^{≤5}(X_i), S^{≤5}(X_j) \rangle

and the additive per-level decomposition ``K = Σ_{n=1}^{5} K^{(n)}`` with
``K^{(n)}_{ij} = ⟨S^{(n)}(X_i), S^{(n)}(X_j)⟩``. ``K`` is a Gram matrix and
therefore symmetric positive-semidefinite; so is each ``K^{(n)}`` (the Gram
of the level-``n`` signature blocks).

The kernel was the **standard unscaled** signature — no φ-scaling (§6.7 and
the 2026-06-01 amendment item 5) — and raw, not cosine-normalised
(``docs/preregistration_design_notes.md`` 2026-06-14). The full ``K`` is
built from :func:`gcpsig.paths.signature.truncated_signature`, and the
per-level ``K^{(n)}`` from the separate
:func:`gcpsig.paths.signature.signature_levels` API; the test checks
``Σ_n K^{(n)} = K`` to numerical tolerance. That check pins the **level-block
partition** and nothing more: ``signature_levels`` is ``truncated_signature``
plus a ``_level_offsets`` slice, one ``iisignature.sig`` call rather than two,
so the identity holds for whatever that call returns. Measured 2026-09-08 —
replacing ``truncated_signature`` with a reversed-vector version leaves the
assertion passing at ``2.2e-11``.

This module is Phase-5-specific (it knows about signatures); it has no
event/window/baseline logic. The scalar summaries live in the study-agnostic
``gcpsig.network.statistics``.

References
----------
- ``docs/amendments.md`` 2026-06-24 (M_b primary; this signature Gram retired).
- ``docs/pre_registration.md`` §6.7 (pairwise matrix — now M_b), §5.1.
- ``docs/amendments.md`` 2026-06-01 item 5 (unscaled kernel).
- ``docs/preregistration_design_notes.md`` 2026-06-14 (RAW kernel freeze).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.mmd.kernels import linear_gram
from gcpsig.paths.signature import HEADLINE_DEPTH, signature_levels, truncated_signature

#: Phase-5 truncation depth — the headline ``L* = 5`` of
#: ``docs/pre_registration.md`` §6.1. It was §6.7's ``S^{≤5}`` until the
#: 2026-06-24 amendment; §6.7 has carried no truncation depth since, because M_b
#: is a correlation matrix and "carries no signature levels". The constant's only
#: live consumer is :func:`gcpsig.network.phase5.run_phase5`, which documents the
#: value it echoes as **ignored**. Bound to
#: :data:`gcpsig.paths.signature.HEADLINE_DEPTH` rather than re-typing ``5``: that constant
#: exists to end exactly this class ("an unnamed pre-registered value cannot be tracked by
#: anything downstream, which is how Study 2's φ-grid once drifted onto Study 1's superseded
#: values and failed confidently rather than loudly"), and until 2026-09-08 it had **no**
#: consumer in ``src/`` while this literal sat beside a comment citing its justification.
PHASE5_DEPTH: Final[int] = HEADLINE_DEPTH


@dataclass(frozen=True, eq=False)
class KernelMatrices:
    """The Phase-5 kernel matrix and its per-level components for one window.

    Attributes
    ----------
    full
        The full kernel matrix ``K`` of shape ``(N, N)``, ``K_ij =
        ⟨S^{≤depth}(X_i), S^{≤depth}(X_j)⟩``. Symmetric PSD.
    per_level
        Tuple of ``depth`` matrices ``(K^{(1)}, …, K^{(depth)})``, each
        ``(N, N)`` and symmetric PSD, with ``K^{(n)}_ij =
        ⟨S^{(n)}(X_i), S^{(n)}(X_j)⟩``. Sums to :attr:`full`.
    egg_ids
        The active egg identifiers in ascending order; row/column ``k`` of
        every matrix corresponds to ``egg_ids[k]``. It named two consumers —
        the localisation diagnostic and the active-set baseline matching —
        until 2026-09-08; neither reads this class. Both work off a bare matrix
        or off :attr:`gcpsig.paths.window.Window.egg_ids`, and this class has no
        consumers at all (see the module docstring). The field is exercised only
        by ``tests/network/test_matrix.py``, which pins the ordering.
    depth
        The truncation depth used (``len(per_level) == depth``).
    """

    full: npt.NDArray[np.float64]
    per_level: tuple[npt.NDArray[np.float64], ...]
    egg_ids: tuple[int, ...]
    depth: int


def build_kernel_matrices(
    per_egg_paths: Mapping[int, npt.NDArray[np.floating]],
    *,
    depth: int = PHASE5_DEPTH,
) -> KernelMatrices:
    r"""Build the Phase-5 kernel matrix and per-level components for one window.

    Parameters
    ----------
    per_egg_paths
        Mapping ``egg_id -> path``, each path the ``(n_samples,
        n_channels)`` per-egg lead-lag path from
        :meth:`gcpsig.paths.window.Window.per_egg_paths`. All eggs in a
        window share ``n_channels`` (hence a common signature length), so
        the per-egg signatures stack into a dense ``(N, D)`` array. At
        least two eggs are required — Phase 5 is a pairwise analysis.
    depth
        Truncation depth, in ``{4, 5, 6}`` (validated by
        :func:`gcpsig.paths.signature.truncated_signature`). Defaults to
        :data:`PHASE5_DEPTH` (= 5), the §6.7 value.

    Returns
    -------
    KernelMatrices
        ``full`` (``K``), ``per_level`` (``K^{(1)} … K^{(depth)}``),
        ``egg_ids`` (ascending), and ``depth``.

    Raises
    ------
    ValueError
        If fewer than two eggs are supplied, or any path / depth is
        rejected by the signature layer.

    Notes
    -----
    ``full`` is computed from the flat truncated signature and each
    ``per_level[n]`` from :func:`signature_levels`. These are **not** independent
    code paths — ``signature_levels`` calls ``truncated_signature`` and slices its
    output — so the battery's ``Σ_n K^{(n)} = K`` assertion pins the level-block
    partition, not the signature itself.
    The eggs are ordered by ascending id so the construction is
    deterministic and the matrices are comparable across windows that share
    an active-egg set.
    """
    egg_ids = tuple(sorted(int(e) for e in per_egg_paths))
    if len(set(egg_ids)) != len(set(per_egg_paths)):
        # `int()` collapses e.g. {1, 1.5} to (1, 1), after which the lookup below reads one
        # path twice and returns a rank-1 Gram — "one dominant mode" from a key error.
        raise ValueError(
            f"per_egg_paths keys collapse under int(): {sorted(per_egg_paths)} -> {egg_ids}"
        )
    if len(egg_ids) < 2:
        raise ValueError(
            f"Phase 5 kernel matrix requires at least 2 active eggs; got {len(egg_ids)}"
        )

    # Full kernel: stack flat depth-≤L signatures and take the linear Gram.
    flat_signatures = np.vstack([truncated_signature(per_egg_paths[egg], depth) for egg in egg_ids])
    full = linear_gram(flat_signatures, flat_signatures)

    # Per-level kernels: stack the level-n blocks (signature_levels — the same
    # truncated_signature call, sliced; see Notes).
    per_egg_levels = [signature_levels(per_egg_paths[egg], depth) for egg in egg_ids]
    per_level: list[npt.NDArray[np.float64]] = []
    for level_index in range(depth):
        level_block = np.vstack([levels[level_index] for levels in per_egg_levels])
        per_level.append(linear_gram(level_block, level_block))

    return KernelMatrices(
        full=full,
        per_level=tuple(per_level),
        egg_ids=egg_ids,
        depth=depth,
    )
