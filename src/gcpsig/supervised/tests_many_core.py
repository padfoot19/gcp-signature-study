"""Run Tests A, B and C on many processes: the registered functions, a share of the work to each.

At the main set's size each of Test A's cells rebuilds its samples' Gram matrices on every one of
10,000 shuffles, and Test B gathers five levels' on each. Here (:mod:`gcpsig.mmd.
permutations_ahead`) every process runs the registered test and computes the statistic on its own
share of the shuffles, and the registered test then runs here, reading them. **No statistic, shuffle
or p is computed by this module.** What it replaces, in memory and for the length of
:func:`tests_on_many_cores` alone, is:

- ``_test_a_from_scaled_features`` in :mod:`gcpsig.supervised.test_a`, by :func:`test_a_ahead`;
- ``_test_b_from_levels`` in :mod:`gcpsig.supervised.test_b`, by :func:`test_b_ahead`.

Test C's fits of several contrasts are made a contrast to a process (:func:`fits_ahead`).
"""

from __future__ import annotations

import contextlib
import functools
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.many_core import ManyCore, bound, written
from gcpsig.mmd.permutations_ahead import (
    F64,
    Statistic,
    answered,
    require_same_observed,
    share_of_values,
)
from gcpsig.supervised import test_a as test_a_module
from gcpsig.supervised import test_b as test_b_module
from gcpsig.supervised.test_a import TestAResult
from gcpsig.supervised.test_b import TestBResult

_TEST_A: Final = test_a_module._test_a_from_scaled_features
_TEST_B: Final = test_b_module._test_b_from_levels
_LEVEL_MMD: Final = test_b_module._level_mmd_from_pooled_gram


class _HasItsShareError(Exception):
    """A process has computed its share, and what is left of the test is not its own."""


@contextlib.contextmanager
def _held(samples: Mapping[str, F64]) -> Iterator[str]:
    """Write arrays where every process can map them, for the length of the block."""
    with tempfile.TemporaryDirectory(prefix="gcpsig_samples_") as directory:
        for name, sample in samples.items():
            np.save(Path(directory) / f"{name}.npy", sample)
        yield directory


def _load(directory: str, name: str) -> F64:
    held: F64 = np.load(Path(directory) / f"{name}.npy", mmap_mode="r")
    return held


# ------------------------------------------------------------------------------------ Test A


def _test_a_share(directory: str, options: Mapping[str, Any], share: int, of: int) -> list[float]:
    """Run the registered Test A as far as its permutation test, and compute a share of that."""
    values: list[float] = []

    def collect(
        x: F64,
        y: F64,
        statistic: Statistic,
        B: int,
        *,
        seed: int | None = None,
    ) -> Any:
        values.extend(share_of_values(x, y, statistic, B, seed, share, of))
        raise _HasItsShareError

    with (
        bound(test_a_module, "permutation_test", collect),
        contextlib.suppress(_HasItsShareError),
    ):
        _TEST_A(_load(directory, "events"), _load(directory, "baselines"), **options)
    return values


def test_a_ahead(
    pool: ManyCore,
    X: F64,
    Y: F64,
    **options: Any,
) -> TestAResult:
    """Return Test A's result on φ-weighted samples, its shuffles' statistics by the pool."""
    of = pool.workers
    with _held({"events": X, "baselines": Y}) as directory:
        read = pool.map_or_none(
            _test_a_share, [(directory, options, share, of) for share in range(of)]
        )
    with bound(test_a_module, "permutation_test", functools.partial(answered, read)):
        return _TEST_A(X, Y, **options)


# ------------------------------------------------------------------------------------ Test B


def _test_b_share(directory: str, options: Mapping[str, Any], share: int, of: int) -> list[float]:
    """Run the registered Test B through its shuffles, computing a share of them.

    Returned are the observed level statistics, then each of the share's shuffles', level by level.
    """
    depth, last = options["depth"], options["depth"] * (options["B"] + 1)
    values: list[float] = []
    asked = 0

    def shared_out(gram: F64, ix: Any, iy: Any) -> float:
        nonlocal asked
        draw = asked // depth - 1  # the first ``depth`` values asked for are the observed ones
        asked += 1
        if draw < 0 or draw % of == share:
            values.append(_LEVEL_MMD(gram, ix, iy))
        if asked == last:
            raise _HasItsShareError
        return values[-1] if draw < 0 else 0.0

    levels = [
        [_load(directory, f"{side}{n}") for n in range(depth)] for side in ("events", "baselines")
    ]
    with (
        bound(test_b_module, "_level_mmd_from_pooled_gram", shared_out),
        contextlib.suppress(_HasItsShareError),
    ):
        _TEST_B(*levels, **options)
    return values


def test_b_ahead(
    pool: ManyCore, event_levels: Sequence[F64], baseline_levels: Sequence[F64], **options: Any
) -> TestBResult:
    """Return Test B's result on φ-weighted levels, its shuffles' statistics by the pool."""
    of, depth, shuffles = pool.workers, options["depth"], options["B"]
    samples = {
        f"{side}{n}": level
        for side, levels in (("events", event_levels), ("baselines", baseline_levels))
        for n, level in enumerate(levels)
    }
    with _held(samples) as directory:
        read = pool.map_or_none(
            _test_b_share, [(directory, options, share, of) for share in range(of)]
        )
    shares = [values for values in read if values is not None]
    if len(shares) < of:
        return _TEST_B(event_levels, baseline_levels, **options)
    if sum(map(len, shares)) != depth * (shuffles + of):
        raise RuntimeError("the processes did not compute every shuffle's level statistics")
    observed: list[float] = []
    asked = 0

    def value_of(gram: F64, ix: Any, iy: Any) -> float:
        nonlocal asked
        draw, level = asked // depth - 1, asked % depth
        asked += 1
        if 0 <= draw < shuffles:
            read_there: float = shares[draw % of][depth * (1 + draw // of) + level]
            return read_there
        value: float = _LEVEL_MMD(
            gram, ix, iy
        )  # the observed levels, and their sign-odd parts after
        if draw < 0:
            observed.append(value)
            if len(observed) == depth:
                require_same_observed(observed, [values[:depth] for values in shares])
        return value

    with bound(test_b_module, "_level_mmd_from_pooled_gram", value_of):
        return _TEST_B(event_levels, baseline_levels, **options)


# ------------------------------------------------------------------------------------ Test C


def fits_ahead(
    pool: ManyCore, fit: Callable[..., Any], inputs: Sequence[tuple[Any, ...]]
) -> Callable[..., Any]:
    """Return ``fit`` with its answers to ``inputs`` computed by the pool, an input to a process.

    An answer is read under the bytes of its input. Any other input, or one whose call raised, is
    fitted here.
    """
    if not pool.on:
        return fit
    answers = dict(
        zip(
            [written(args, {}, pool.shared) for args in inputs],
            pool.map_or_none(fit, inputs),
            strict=True,
        )
    )

    def fitted(*args: Any) -> Any:
        answer = answers.get(written(args, {}, pool.shared))
        return fit(*args) if answer is None else answer

    return fitted


@contextlib.contextmanager
def tests_on_many_cores(pool: ManyCore) -> Iterator[None]:
    """Let every Test A and Test B run inside the block compute its shuffles on ``pool``."""
    if not pool.on:
        yield
        return
    with (
        bound(test_a_module, "_test_a_from_scaled_features", functools.partial(test_a_ahead, pool)),
        bound(test_b_module, "_test_b_from_levels", functools.partial(test_b_ahead, pool)),
    ):
        yield
