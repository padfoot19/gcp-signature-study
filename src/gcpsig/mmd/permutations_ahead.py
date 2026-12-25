"""Compute a permutation test's statistics on many processes; its shuffles and its p are its own.

A registered permutation test draws B shuffles in turn and computes one statistic on each, and at
the main set's size nearly all of its time is those statistics. Here every process runs **the
registered test** through all B shuffles and computes the registered statistic on its own share of
them; the registered test then runs once more, and reads each value where it would compute it.

A test's shuffles depend on its seed, its sample sizes and B, and not on its rows. So
:func:`gcpsig.mmd.permutation.permutation_test` is run on **row numbers** in place of rows: what it
hands the statistic says which rows each group holds, and only a share's own are gathered. The
rows gathered are the ones it would have gathered, in its order.

**The observed statistic is computed by the registered path in this process, and by every other
process too.** They must be the same bits, or the test is refused: a pool that does not reproduce
that value is not one whose other values can be read.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt

from gcpsig.many_core import ManyCore, UnlikeRegisteredError
from gcpsig.mmd.permutation import PermutationResult, permutation_test

F64 = npt.NDArray[np.float64]
Statistic = Callable[[F64, F64], float]


def require_same_observed(here: Sequence[float], there: Sequence[Sequence[float]]) -> None:
    """Refuse a pool whose processes did not compute the observed statistic this one did.

    Raises
    ------
    UnlikeRegisteredError
        If any process's value differs from this one's in any bit.
    """
    mine = np.asarray(here, dtype=np.float64).tobytes()
    unlike = sum(np.asarray(t, dtype=np.float64).tobytes() != mine for t in there)
    if unlike:
        raise UnlikeRegisteredError(
            f"{unlike} of {len(there)} processes computed another observed statistic than this one"
        )


def _by_row_number(
    n: int, m: int, value_of: Statistic, B: int, seed: int | None
) -> PermutationResult:
    rows = np.arange(n + m, dtype=np.float64)[:, None]
    return permutation_test(rows[:n], rows[n:], value_of, B, seed=seed)


def share_of_values(
    X: F64,
    Y: F64,
    statistic: Statistic,
    B: int,
    seed: int | None,
    share: int,
    of: int,
) -> list[float]:
    """Return the observed statistic, then every ``of``-th shuffle's from the ``share``-th on."""
    pooled = np.vstack([np.asarray(X, dtype=np.float64), np.asarray(Y, dtype=np.float64)])
    values = [float(statistic(X, Y))]
    draw = -1  # the first value the test asks for is the observed one

    def shared_out(x: F64, y: F64) -> float:
        nonlocal draw
        if draw >= 0 and draw % of == share:
            rows_x, rows_y = x[:, 0].astype(np.intp), y[:, 0].astype(np.intp)
            values.append(float(statistic(pooled[rows_x], pooled[rows_y])))
        draw += 1
        return 0.0

    _by_row_number(len(X), len(Y), shared_out, B, seed)
    return values


def answered(
    read: Sequence[list[float] | None],
    X: F64,
    Y: F64,
    statistic: Statistic,
    B: int,
    *,
    seed: int | None = None,
) -> PermutationResult:
    """Return ``permutation_test(...)``, its shuffles' statistics read from the shares.

    If a process raised, the registered test runs here on the rows themselves.
    """
    shares = [values for values in read if values is not None]
    if len(shares) < len(read):
        return permutation_test(X, Y, statistic, B, seed=seed)
    observed = float(statistic(X, Y))
    require_same_observed([observed], [values[:1] for values in shares])
    of = len(shares)
    draw = -1

    def value_of(_x: F64, _y: F64) -> float:
        nonlocal draw
        value = observed if draw < 0 else shares[draw % of][1 + draw // of]
        draw += 1
        return value

    result = _by_row_number(len(X), len(Y), value_of, B, seed)
    if sum(map(len, shares)) != B + of:
        raise RuntimeError(f"{sum(map(len, shares)) - of} shuffles were computed and {B} were read")
    return result


def permutations_ahead(
    pool: ManyCore,
    X: F64,
    Y: F64,
    statistic: Statistic,
    B: int,
    *,
    seed: int | None = None,
) -> PermutationResult:
    """Return ``permutation_test(...)``, its shuffles' statistics computed by the pool.

    ``statistic`` must be one a process can be sent: a module's own function.
    """
    of = pool.workers
    read = pool.map_or_none(
        share_of_values, [(X, Y, statistic, B, seed, share, of) for share in range(of)]
    )
    return answered(read, X, Y, statistic, B, seed=seed)
