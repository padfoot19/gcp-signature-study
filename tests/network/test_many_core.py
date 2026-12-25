"""Phase 5 on many processes is the registered run: the same record, float for float.

The oracle is :func:`gcpsig.network.phase5_run.run_phase5_on_archive` in this process with nothing
replaced, on ``test_phase5_run.py``'s made-up archive.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.many_core import ManyCore
from gcpsig.network import inputs as inputs_module
from gcpsig.network import many_core as mc
from gcpsig.network import phase5 as phase5_module
from gcpsig.network import phase5_run as run
from tests.network.test_phase5_run import (  # noqa: F401
    archive,
    error_list_archive,
    setup,
)
from tests.supervised.phase3.test_many_core import differences

WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))


@pytest.fixture(scope="module")
def pool() -> Iterator[ManyCore]:
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("OMP_NUM_THREADS", "1")
        mp.setenv("OPENBLAS_NUM_THREADS", "1")
        with ManyCore(WORKERS) as opened:
            yield opened


@pytest.fixture(scope="module")
def short_archive(archive: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:  # noqa: F811
    """The archive with eggs 1 to 3 stuck at 100 on 2010-01-25: they report in events 1 and 2, as
    the match read them to, and §6.7 leaves a flat series out, so one Phase-5 egg is left."""
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq

    out = tmp_path_factory.mktemp("short")
    source = archive / "2010.parquet"
    frame = pd.read_parquet(source)
    hit = (frame["timestamp"].dt.date == date(2010, 1, 25)) & frame["egg_id"].isin([1, 2, 3])
    frame.loc[hit, "trial_sum"] = np.float32(100.0)
    table = pa.Table.from_pandas(frame, schema=pq.read_schema(source), preserve_index=False)
    pq.write_table(table, out / "2010.parquet")
    return out


@pytest.mark.parametrize("case", ["arms read", "arm refused", "primary short"])
def test_the_run_is_the_registered_one(
    setup: dict[str, Any],  # noqa: F811
    archive: Path,  # noqa: F811
    error_list_archive: Path,  # noqa: F811
    short_archive: Path,
    pool: ManyCore,
    case: str,
) -> None:
    primary, error_list = {
        "arms read": (archive, error_list_archive),
        "arm refused": (archive, short_archive),
        "primary short": (short_archive, None),
    }[case]

    def registered() -> run.Phase5Run:
        return run.run_phase5_on_archive(
            setup["prepared"], setup["config"], primary, error_list_dir=error_list
        )

    want = registered()
    before = len(pool.tallies)
    with mc.on_many_cores(pool):
        got = registered()
    assert differences(want, got) == []
    assert run.phase5_record(want, setup["prepared"]) == run.phase5_record(got, setup["prepared"])
    # Each case is the case it is named for.
    assert set(want.refusals) == ({"error_list"} if case == "arm refused" else set())
    assert bool(want.primary.period_tiles_left_out) is (case == "primary short")
    assert bool(want.primary.events_left_out) is (case == "primary short")
    # The answers were read, and none of these calls was made here (a refused arm notes none).
    did: dict[str, int] = {}
    for t in pool.tallies[before:]:
        assert t.noted == t.read and not t.in_place, t
        did[t.function.rsplit(".", 1)[1]] = did.get(t.function.rsplit(".", 1)[1], 0) + t.read
    assert set(did) == {"_read_windows", "_read_tiles", "_summarise_window"}
    assert min(did.values()) > 0


def test_a_tile_read_ahead_is_the_one_the_run_reads(
    setup: dict[str, Any],  # noqa: F811
    archive: Path,  # noqa: F811
    pool: ManyCore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The run reads the pool's triples: changed there, one changes in the run's."""
    source = mc.ArchiveWindows(archive)
    options: dict[str, Any] = {
        "null_draws": 30,
        "exploratory_reason": "a unit test",
        "window_of": source,
    }
    period = setup["prepared"].period
    want = inputs_module.period_tiles(None, period, **options)
    assert differences(want, mc.period_ahead(pool, None, period, **options)) == []
    real = pool.map

    def moved(function: Any, inputs: Any) -> Any:
        answers = real(function, inputs)
        answers[0][0][0][:] += 1.0
        return answers

    monkeypatch.setattr(pool, "map", moved)
    assert differences(want, mc.period_ahead(pool, None, period, **options)) == [".triples[0]"]


def test_the_names_are_the_registered_functions_again_afterwards(pool: ManyCore) -> None:
    before = [dict(vars(m)) for m in (run, inputs_module, phase5_module)]
    with pytest.raises(ZeroDivisionError), mc.on_many_cores(pool):
        assert run.window_source is mc.ArchiveWindows
        raise ZeroDivisionError
    assert [dict(vars(m)) for m in (run, inputs_module, phase5_module)] == before


def test_one_worker_replaces_nothing() -> None:
    before = dict(vars(run))
    with ManyCore(1) as single, mc.on_many_cores(single):
        assert dict(vars(run)) == before
