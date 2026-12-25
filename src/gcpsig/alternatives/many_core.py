"""Run the §6.9 battery's archive run on many processes: the registered functions, called ahead.

As registered, ``scripts/study1_battery_run.py`` reads every window and tile in turn, and §6.9.4
evaluates each of its 50,000 permutations in turn. Here a pool makes the same calls
(:mod:`gcpsig.many_core`), and the registered run reads their answers. **No window, feature,
statistic or test is computed by this module.** What it replaces, in memory and for the length of
:func:`on_many_cores` alone, is:

- in :mod:`gcpsig.alternatives.battery_run`: ``_window`` and ``build_window`` where windows are
  read; ``headline_events``, ``central_battery_data``, ``central_facet_data``,
  ``period_accumulator`` and ``mask_family_excesses``, each by itself with the calls named below
  read ahead;
- in :mod:`gcpsig.alternatives.battery_eval`: ``stack_features``;
- in :mod:`gcpsig.alternatives.device_family`: ``family_contrasts``;
- in :mod:`gcpsig.alternatives.period_battery`: ``read_tile``;
- in :mod:`gcpsig.alternatives.mask_family`: ``pair_window``;
- in :mod:`gcpsig.alternatives.timing_archive`: ``permutation_test``, by itself with its
  statistic's values read ahead (:func:`permutations_ahead`).
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.alternatives import battery_eval as eval_module
from gcpsig.alternatives import battery_run as run_module
from gcpsig.alternatives import device_family as family_module
from gcpsig.alternatives import mask_family as mask_module
from gcpsig.alternatives import period_battery as period_module
from gcpsig.alternatives import timing_archive as timing_module
from gcpsig.alternatives.device_family import FAMILIES, FamilyOf
from gcpsig.alternatives.egghosts import Period, family_of
from gcpsig.many_core import Ahead, ManyCore, Shared, bound, run_ahead
from gcpsig.mmd.permutation import PermutationResult, permutation_test
from gcpsig.network.many_core import ArchiveWindows, central_ahead, tiles_ahead, unread
from gcpsig.network.phase5_run import PreparedPhase5
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3.many_core import read_window
from gcpsig.supervised.phase3.period import PERIOD_DEPTH, PeriodBlocks

F64 = npt.NDArray[np.float64]
Statistic = Callable[[F64, F64], float]


class EggHosts(Shared):
    """The run's family lookup, which a process builds from the locked egg-host periods."""

    def __init__(self, periods: Sequence[Period], lookup: FamilyOf) -> None:
        self._periods = list(periods)
        self._lookup: FamilyOf | None = lookup

    def __getstate__(self) -> dict[str, Any]:
        """Leave the lookup behind, a closure: a process builds its own."""
        return {**self.__dict__, "_lookup": None}

    def start(self) -> None:
        """Build the lookup, and read windows through this process's reader."""
        self._lookup = family_of(self._periods)
        setattr(run_module, "build_window", read_window)  # noqa: B010

    def token(self, obj: object) -> object | None:
        """Name the family lookup."""
        return "family_of" if obj is self._lookup else None

    def load(self, token: Any) -> object:
        """Return this process's family lookup."""
        if token != "family_of" or self._lookup is None:
            raise KeyError(token)
        return self._lookup


# ------------------------------------------------------------------------- the period rule's tiles

_WINDOW: Final = run_module._window


@dataclass(frozen=True)
class _BatteryWindows:
    """The battery's own read of a window, in a form a process can be sent."""

    processed_dir: Path

    def __call__(self, start: datetime, seconds: int) -> Window:
        """Read one window by the registered function, whatever its name is bound to by then."""
        return _WINDOW(self.processed_dir, start, seconds)


def period_ahead(
    pool: ManyCore,
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    lookup: FamilyOf,
    site_of: Any,
    *,
    min_family_eggs: int,
) -> period_module.PeriodAccumulator:
    """Return ``period_accumulator(...)``, each tile's reading computed by the pool."""
    registered = _PERIOD_ACCUMULATOR
    window_of = _BatteryWindows(Path(processed_dir))
    read_tile = tiles_ahead(
        pool,
        period_module.read_tile,
        window_of,
        blocks,
        lookup,
        tau=SUBPATH_TAU_HEADLINE,
        depth=PERIOD_DEPTH,
        families=FAMILIES,
        min_eggs=min_family_eggs,
    )
    tile = unread(window_of)
    with (
        bound(run_module, "_window", lambda _, start, seconds: tile(start, seconds)),
        bound(period_module, "read_tile", read_tile),
    ):
        return registered(processed_dir, blocks, lookup, site_of, min_family_eggs=min_family_eggs)


def mask_excesses_ahead(
    pool: ManyCore,
    carrier: str | None,
    prepared: PreparedPhase5,
    window_of: Any,
    lookup: FamilyOf,
) -> mask_module.PairExcesses:
    """Return ``mask_family_excesses(...)``, each window's or tile's pairs computed by the pool."""
    registered = _MASK_FAMILY_EXCESSES
    if not isinstance(window_of, ArchiveWindows):
        return registered(carrier, prepared, window_of, lookup)
    if carrier == "period":
        pair_window = tiles_ahead(pool, mask_module.pair_window, window_of, prepared.period, lookup)
        with bound(mask_module, "pair_window", pair_window):
            return registered(carrier, prepared, unread(window_of), lookup)
    with bound(run_module, "central_windows", lambda *a, **k: central_ahead(pool, *a, **k)):
        return registered(carrier, prepared, window_of, lookup)


# --------------------------------------------------------------------------- §6.9.4's permutations


def _share_of_values(
    X: F64,  # noqa: N803 -- the registered function's symbols
    Y: F64,  # noqa: N803
    statistic: Statistic,
    B: int,  # noqa: N803
    seed: int | None,
    share: int,
    of: int,
) -> list[float]:
    """Return every ``of``-th value of ``statistic`` that ``permutation_test`` asks for.

    The registered test is run whole, so its own shuffles give each value's two samples; the
    values that are another process's share are not computed here.
    """
    values: list[float] = []
    asked = 0

    def shared_out(x: F64, y: F64) -> float:
        nonlocal asked
        mine = asked % of == share
        asked += 1
        if mine:
            values.append(statistic(x, y))
        return 0.0

    permutation_test(X, Y, shared_out, B, seed=seed)
    return values


def permutations_ahead(
    pool: ManyCore,
    X: F64,  # noqa: N803
    Y: F64,  # noqa: N803
    statistic: Statistic,
    B: int,  # noqa: N803
    *,
    seed: int | None = None,
) -> PermutationResult:
    """Return ``permutation_test(...)``, its statistic's values computed by the pool.

    The registered test runs here as it always does, shuffles, comparison and p included, and
    where it would call ``statistic`` it reads the value a process computed on the same shuffle.
    If a process raises, the test is run without the pool.
    """
    of = pool.workers
    read = pool.map_or_none(
        _share_of_values, [(X, Y, statistic, B, seed, share, of) for share in range(of)]
    )
    if any(values is None for values in read):
        return permutation_test(X, Y, statistic, B, seed=seed)
    asked = 0

    def answered(_x: F64, _y: F64) -> float:
        nonlocal asked
        value: float = read[asked % of][asked // of]
        asked += 1
        return value

    result = permutation_test(X, Y, answered, B, seed=seed)
    if asked != sum(map(len, read)):
        raise RuntimeError(f"{sum(map(len, read))} values were computed and {asked} were read")
    return result


# ----------------------------------------------------------------------------- the whole battery


_HEADLINE_EVENTS: Final = run_module.headline_events
_CENTRAL_DATA: Final = run_module.central_battery_data
_CENTRAL_FACETS: Final = run_module.central_facet_data
_PERIOD_ACCUMULATOR: Final = run_module.period_accumulator
_MASK_FAMILY_EXCESSES: Final = run_module.mask_family_excesses


@contextlib.contextmanager
def on_many_cores(pool: ManyCore) -> Iterator[None]:
    """Let the battery's archive run call on ``pool``, in the block.

    With one worker nothing is replaced, and the run is the registered one.
    """
    if not pool.on:
        yield
        return

    def with_pool(function: Callable[..., Any]) -> Callable[..., Any]:
        return lambda *a, **k: function(pool, *a, **k)

    def ahead(function: Callable[..., Any], *names: Ahead) -> Callable[..., Any]:
        return lambda *a, **k: run_ahead(pool, lambda: function(*a, **k), names)

    # A stand-in's feature is never read: the noting run keeps nothing.
    features = Ahead(eval_module, "stack_features", lambda windows, **_: [None] * len(windows))
    families = Ahead(family_module, "family_contrasts", lambda *_, **__: ([], {}))
    with (
        bound(run_module, "build_window", read_window),
        bound(
            run_module,
            "headline_events",
            ahead(_HEADLINE_EVENTS, Ahead(run_module, "_window", lambda *_: None)),
        ),
        bound(run_module, "central_battery_data", ahead(_CENTRAL_DATA, features, families)),
        bound(run_module, "central_facet_data", ahead(_CENTRAL_FACETS, features, families)),
        bound(run_module, "period_accumulator", with_pool(period_ahead)),
        bound(run_module, "mask_family_excesses", with_pool(mask_excesses_ahead)),
        bound(timing_module, "permutation_test", with_pool(permutations_ahead)),
    ):
        yield
