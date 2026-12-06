"""Tests for ``gcpsig.network.matrix``.

Since 2026-12-06 the module holds one export, :data:`PHASE5_DEPTH`: the signature-Gram
builder it was named for left with ``Window.per_egg_paths`` (the owner's decision,
unused-code census), and with it this file's level-sum, PSD, ordering and validation tests
of that builder. The level-block partition those tests pinned through the builder is pinned
on the live API by ``tests/paths/test_signature.py``
(``test_levels_concatenate_to_flat``).
"""

from __future__ import annotations

import inspect

from gcpsig.network import phase5
from gcpsig.network.matrix import PHASE5_DEPTH
from gcpsig.paths.signature import HEADLINE_DEPTH


def test_phase5_depth_is_the_headline_depth() -> None:
    """Oracle: ``docs/pre_registration.md`` §6.1, the headline ``L* = 5``.

    Bound by name to :data:`HEADLINE_DEPTH`, not re-typed, and the depth
    :func:`gcpsig.network.phase5.run_phase5` echoes by default.
    """
    assert PHASE5_DEPTH == HEADLINE_DEPTH == 5
    assert inspect.signature(phase5.run_phase5).parameters["depth"].default == PHASE5_DEPTH
