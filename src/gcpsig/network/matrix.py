r"""Phase-5 signature depth — the one export left of the retired signature-Gram module.

**Status.** The Phase-5 primary object was changed from a raw signature Gram to the
per-second cross-egg correlation matrix **M_b** by the ``docs/amendments.md``
2026-06-24 amendment (the Gram's spectrum is pegged by the shared deterministic
time-augmentation + cumulative-drift channels, λ_max ≈ N for every window,
blinding the spectral summaries to inter-egg correlation). This module's builder,
``build_kernel_matrices``, and its result class, ``KernelMatrices``, were kept for
provenance after that amendment, exercised only by their own tests, and were
**removed on 2026-12-06** (the owner's decision, unused-code census), with the
``Window.per_egg_paths`` that fed them. The one **live** export is
:data:`PHASE5_DEPTH`, still imported by :mod:`gcpsig.network.phase5`.

Historically this built the cross-egg kernel matrix of §6.7 from a window's
per-egg paths: for active eggs ``i, j`` with depth-5 truncated signatures
``S^{≤5}(X_i)``, the **raw linear-kernel** Gram

.. math::

   K_{ij} = \langle S^{≤5}(X_i), S^{≤5}(X_j) \rangle

and the additive per-level decomposition ``K = Σ_{n=1}^{5} K^{(n)}`` with
``K^{(n)}_{ij} = ⟨S^{(n)}(X_i), S^{(n)}(X_j)⟩``. The kernel was the **standard
unscaled** signature — no φ-scaling (§6.7 and the 2026-06-01 amendment item 5) — and
raw, not cosine-normalised (``docs/preregistration_design_notes.md`` 2026-06-14). The
last version is in the repository's history before 2026-12-06.

References
----------
- ``docs/amendments.md`` 2026-06-24 (M_b primary; this signature Gram retired).
- ``docs/pre_registration.md`` §6.7 (pairwise matrix — now M_b), §5.1, §6.1 (L* = 5).
- ``docs/amendments.md`` 2026-06-01 item 5 (unscaled kernel).
- ``docs/preregistration_design_notes.md`` 2026-06-14 (RAW kernel freeze).
"""

from __future__ import annotations

from typing import Final

from gcpsig.paths.signature import HEADLINE_DEPTH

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
