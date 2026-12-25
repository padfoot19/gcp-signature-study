"""Call registered functions on many processes, ahead of the run that reads their answers.

A registered run calls one costly function hundreds of times in turn, and the calls do not depend
on one another. :func:`run_ahead` runs it in three steps:

1. **Note.** The run is made once with that function replaced by one that notes its input and
   returns a stand-in. Nothing it returns is kept.
2. **Compute.** A pool calls **the registered function itself** on every noted input.
3. **Read.** The run is made again, whole, and that function reads its answers from step 2.

**An answer is stored under the very bytes its worker was sent**, so it is read only for the input
it was computed from. An input that was not noted, or whose call raised, is computed in place by
the registered function, which then returns or raises what it always does. So the noted list
decides how long the run takes and cannot change a number: a wrong list costs time.

A few large objects (an archive index, a registry) are not sent with every call. They are
**shared**: sent once, and named in each call's bytes (:class:`Shared`).
"""

from __future__ import annotations

import contextlib
import io
import multiprocessing
import os
import pickle
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from types import ModuleType, TracebackType
from typing import Any, Final, TypeVar

import numpy as np

T = TypeVar("T")

#: One thread a process: a pool whose processes each start a thread a core is slower than none,
#: and a sum split over threads can differ in its last bit from the same sum on one.
_ONE_THREAD: Final[tuple[str, ...]] = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS")
_PROTOCOL: Final[int] = 5


@contextlib.contextmanager
def bound(module: ModuleType, name: str, value: Any) -> Iterator[None]:
    """Let ``module.name`` be ``value`` inside the block, and what it was after it.

    Raises
    ------
    AttributeError
        If ``module`` has no ``name``: a binding nothing reads would leave the registered function
        running in its place, unsaid.
    """
    before = getattr(module, name)
    setattr(module, name, value)
    try:
        yield
    finally:
        setattr(module, name, before)


class UnlikeRegisteredError(RuntimeError):
    """Something read ahead is not what the registered function gives: the run stops.

    Unlike any other error in a process, this one is never answered by making the call again.
    """


@contextlib.contextmanager
def left_to_the_run() -> Iterator[None]:
    """Drop an error met ahead of the registered run, which meets it in its own place.

    :class:`UnlikeRegisteredError` is not dropped.
    """
    try:
        yield
    except UnlikeRegisteredError:
        raise
    except Exception:
        return


class Shared:
    """The large objects every call of a run reads, sent to each process once.

    :meth:`token` returns the name an object goes by in a call's bytes, or ``None`` if the object
    is sent whole; :meth:`load` returns the object of that name in a worker. This one shares
    nothing.
    """

    def token(self, obj: object) -> object | None:
        """Return the name ``obj`` goes by, or ``None``."""
        return None

    def load(self, token: Any) -> object:
        """Return the object a name stands for."""
        raise KeyError(token)

    def start(self) -> None:
        """Set a worker up before its first call."""


class _Out(pickle.Pickler):
    def __init__(self, file: io.BytesIO, shared: Shared) -> None:
        super().__init__(file, _PROTOCOL)
        self._shared = shared

    def persistent_id(self, obj: object) -> object | None:
        return self._shared.token(obj)


class _In(pickle.Unpickler):
    def __init__(self, file: io.BytesIO, shared: Shared) -> None:
        super().__init__(file)
        self._shared = shared

    def persistent_load(self, token: Any) -> object:
        return self._shared.load(token)


def written(args: tuple[Any, ...], kwargs: Mapping[str, Any], shared: Shared) -> bytes | None:
    """Return the bytes a call is sent as, or ``None`` if its input cannot be written."""
    file = io.BytesIO()
    try:
        _Out(file, shared).dump((args, dict(kwargs)))
    except (pickle.PicklingError, TypeError, AttributeError):  # a closure, an open file
        return None
    return file.getvalue()


def _read(sent: bytes, shared: Shared) -> Any:
    """Return the arguments :func:`written` wrote."""
    return _In(io.BytesIO(sent), shared).load()


_SHARED: Shared = Shared()


def _start(shared: Shared) -> None:
    global _SHARED
    _SHARED = shared
    shared.start()


def _streams(args: tuple[Any, ...], kwargs: Mapping[str, Any]) -> list[np.random.Generator]:
    return [v for v in (*args, *kwargs.values()) if isinstance(v, np.random.Generator)]


def _call(function: Callable[..., Any], sent: bytes) -> bytes | None:
    """Return the function's answer with where it left each stream, or ``None`` if it raised."""
    args, kwargs = _read(sent, _SHARED)
    try:
        value = function(*args, **kwargs)
    except UnlikeRegisteredError:
        raise
    except Exception:  # the registered run meets it in its own place, and raises it there
        return None
    left = [rng.bit_generator.state for rng in _streams(args, kwargs)]
    return pickle.dumps((value, left), _PROTOCOL)


@dataclass
class Tally:
    """What the pool did for one function, for the run's log."""

    function: str
    #: Inputs noted, calls that read an answer, and calls the registered function made in place.
    noted: int = 0
    read: int = 0
    in_place: int = 0
    #: Seconds the pool took over the noted inputs.
    seconds: float = 0.0


@dataclass
class ManyCore:
    """A pool of processes for one run, and what each :func:`run_ahead` on it did.

    With one worker there is no pool: every registered function runs as it is registered.

    Raises
    ------
    ValueError
        If ``workers`` is not positive, or is more than one while a process may start threads of
        its own (:data:`_ONE_THREAD` must each be ``1``).
    """

    workers: int
    shared: Shared = field(default_factory=Shared)
    tallies: list[Tally] = field(default_factory=list)
    _pool: ProcessPoolExecutor | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        """Refuse a pool that cannot run as asked."""
        if self.workers < 1:
            raise ValueError(f"workers must be positive; got {self.workers}")
        loose = [name for name in _ONE_THREAD if os.environ.get(name) != "1"]
        if self.workers > 1 and loose:
            raise ValueError(f"set {' and '.join(loose)} to 1 to run on {self.workers} processes")

    def __enter__(self) -> ManyCore:
        """Start the processes."""
        if self.workers > 1:
            self._pool = ProcessPoolExecutor(
                self.workers,
                multiprocessing.get_context("spawn"),
                initializer=_start,
                initargs=(self.shared,),
            )
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        raised: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Stop them, dropping what has not begun."""
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)
            self._pool = None

    def log(self) -> str:
        """Return one line saying what each function's calls came to, for the job's log."""
        done: dict[str, Tally] = {}
        for t in self.tallies:
            all_of = done.setdefault(t.function, Tally(t.function))
            all_of.noted += t.noted
            all_of.read += t.read
            all_of.in_place += t.in_place
            all_of.seconds = round(all_of.seconds + t.seconds, 1)
        each = [
            f"{t.function} noted {t.noted}, read {t.read}, in place {t.in_place}, {t.seconds} s"
            for t in done.values()
        ]
        return f"{self.workers} process(es): " + ("; ".join(each) or "every call made here")

    @property
    def on(self) -> bool:
        """Whether there is a pool to compute on."""
        return self._pool is not None

    def compute(
        self, function: Callable[..., Any], sent: Sequence[bytes], tally: Tally
    ) -> list[bytes | None]:
        """Return ``function``'s answer to each input, in order, ``None`` where it raised."""
        if self._pool is None:
            raise RuntimeError("the pool is not open")
        begun = time.monotonic()
        answers = list(self._pool.map(_call, [function] * len(sent), sent))
        tally.noted, tally.seconds = len(sent), round(time.monotonic() - begun, 1)
        self.tallies.append(tally)
        return answers

    def map_or_none(
        self, function: Callable[..., Any], inputs: Sequence[tuple[Any, ...]]
    ) -> list[Any]:
        """Return ``function(*input)`` for each input, in order, ``None`` where it raised."""
        sent = [written(args, {}, self.shared) for args in inputs]
        if any(s is None for s in sent):
            raise ValueError(f"an input of {function.__name__} cannot be sent to a process")
        tally = Tally(f"{function.__module__}.{function.__qualname__}")
        answers = self.compute(function, [s for s in sent if s is not None], tally)
        tally.in_place = sum(a is None for a in answers)
        tally.read = len(answers) - tally.in_place
        return [None if a is None else pickle.loads(a)[0] for a in answers]

    def map(self, function: Callable[..., Any], inputs: Sequence[tuple[Any, ...]]) -> list[Any]:
        """Return ``function(*input)`` for each input, in order, or raise the first that raises.

        The call that raised is made again here, so its exception is the function's own.
        ``function`` returns no ``None``.
        """
        answers = self.map_or_none(function, inputs)
        return [
            function(*args) if answer is None else answer
            for args, answer in zip(inputs, answers, strict=True)
        ]


@dataclass(frozen=True)
class Ahead:
    """One registered function to compute ahead, by the name its caller's module calls it by.

    ``stand_in`` is what a call returns while the inputs are noted, given the call's own arguments.
    It need only let the noting run reach its next call.
    """

    module: ModuleType
    name: str
    stand_in: Callable[..., Any]
    #: How the pool answers the noted calls, where not each by one process: given the pool, the
    #: calls' arguments and the tally, it returns their answers as :meth:`ManyCore.compute` does.
    by: Callable[[ManyCore, Sequence[tuple[Any, Any]], Tally], list[bytes | None]] | None = None


def run_ahead(
    pool: ManyCore,
    run: Callable[[], T],
    ahead: Sequence[Ahead],
    *,
    while_noting: Iterable[tuple[ModuleType, str, Any]] = (),
) -> T:
    """Return ``run()``, the calls it makes of the ``ahead`` functions answered by ``pool``.

    Parameters
    ----------
    run
        The registered run. It is made twice, so it must do nothing but compute and return.
    ahead
        The functions to compute ahead. No input of one may depend on another's answer, or it is
        noted wrong and computed in place.
    while_noting
        Other names to bind while the inputs are noted, so that run computes nothing.
    """
    if not pool.on:
        return run()
    registered = [getattr(a.module, a.name) for a in ahead]
    tallies = [Tally(f"{a.module.__name__}.{a.name}") for a in ahead]
    noted: list[dict[bytes, None]] = [{} for _ in ahead]

    def noting(i: int) -> Callable[..., Any]:
        def note(*args: Any, **kwargs: Any) -> Any:
            sent = written(args, kwargs, pool.shared)
            if sent is not None:
                noted[i][sent] = None
            return ahead[i].stand_in(*args, **kwargs)

        return note

    with contextlib.ExitStack() as held:
        for module, name, value in while_noting:
            held.enter_context(bound(module, name, value))
        for i, a in enumerate(ahead):
            held.enter_context(bound(a.module, a.name, noting(i)))
        # A stand-in can stop the run part-way; what was noted by then is computed.
        with left_to_the_run():
            run()
    answers: list[dict[bytes, bytes | None]] = []
    for i, function in enumerate(registered):
        sent = list(noted[i])
        by = ahead[i].by
        answered = (
            pool.compute(function, sent, tallies[i])
            if by is None
            else by(pool, [_read(s, pool.shared) for s in sent], tallies[i])
        )
        answers.append(dict(zip(sent, answered, strict=True)))

    def reading(i: int) -> Callable[..., Any]:
        def read(*args: Any, **kwargs: Any) -> Any:
            key = written(args, kwargs, pool.shared)
            answer = None if key is None else answers[i].get(key)
            if answer is None:
                tallies[i].in_place += 1
                return registered[i](*args, **kwargs)
            tallies[i].read += 1
            value, left = pickle.loads(answer)
            for rng, state in zip(_streams(args, kwargs), left, strict=True):
                rng.bit_generator.state = state
            return value

        return read

    with contextlib.ExitStack() as held:
        for i, a in enumerate(ahead):
            held.enter_context(bound(a.module, a.name, reading(i)))
        return run()
