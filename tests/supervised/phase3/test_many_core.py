"""Phase 3 on many processes is the registered run: the same objects, float for float.

The oracle everywhere is the registered function, run in this process with nothing replaced, on
the made-up archive of ``test_driver.py``. The pool's own tallies say whether its answers were
read: a run whose every call fell back to the registered function would be equal too, and slow.
"""

from __future__ import annotations

import dataclasses
import json
import os
from collections.abc import Iterator, Mapping
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pytest

from gcpsig.eventset.index import build_archive_index
from gcpsig.many_core import ManyCore, UnlikeRegisteredError
from gcpsig.paths.day_reader import DayReader
from gcpsig.paths.window import Window
from gcpsig.supervised.phase3 import driver as driver_module
from gcpsig.supervised.phase3 import features as features_module
from gcpsig.supervised.phase3 import gate as gate_module
from gcpsig.supervised.phase3 import many_core as mc
from gcpsig.supervised.phase3 import period as period_module
from gcpsig.supervised.phase3 import run as run_module
from gcpsig.supervised.phase3.features import ArmLeftNoSubpathError
from gcpsig.supervised.phase3.record import LabelPermutationRead
from gcpsig.supervised.phase3.run import read_two_rules
from tests.supervised.phase3.test_driver import CONFIG, FIRST, LAST, setting  # noqa: F401
from tests.supervised.phase3.test_record_step import drv

WORKERS = int(os.environ.get("GCPSIG_TEST_WORKERS", "3"))


def differences(a: Any, b: Any, at: str = "") -> list[str]:
    """Every place two results differ, an array by dtype, shape, memory order and bytes."""
    if type(a) is not type(b):
        return [f"{at}: {type(a).__name__} against {type(b).__name__}"]
    if isinstance(a, np.ndarray):
        same = (a.dtype, a.shape, a.strides) == (b.dtype, b.shape, b.strides)
        return [] if same and a.tobytes() == b.tobytes() else [at]
    if dataclasses.is_dataclass(a):
        names = [f.name for f in dataclasses.fields(a)]
        return [d for n in names for d in differences(getattr(a, n), getattr(b, n), f"{at}.{n}")]
    if isinstance(a, Mapping):
        if list(a) != list(b):
            return [f"{at}: keys {list(a)} against {list(b)}"]
        return [d for k in a for d in differences(a[k], b[k], f"{at}[{k!r}]")]
    if isinstance(a, tuple | list):
        if len(a) != len(b):
            return [f"{at}: length {len(a)} against {len(b)}"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in differences(x, y, f"{at}[{i}]")
        ]
    return [] if a == b or (a != a and b != b) else [at]


@pytest.fixture(scope="module")
def pool(setting: dict[str, Any]) -> Iterator[Any]:  # noqa: F811
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("OMP_NUM_THREADS", "1")
        mp.setenv("OPENBLAS_NUM_THREADS", "1")
        with mc.phase3_pool(WORKERS, setting["index"], setting["registry"]) as opened:
            yield opened


def _new(pool: Any, before: int) -> dict[str, tuple[int, int, int]]:
    """What the pool did since ``before``: noted, read and computed in place, by function."""
    out: dict[str, tuple[int, int, int]] = {}
    for t in pool.tallies[before:]:
        n = out.get(t.function.rsplit(".", 1)[1], (0, 0, 0))
        out[t.function.rsplit(".", 1)[1]] = (n[0] + t.noted, n[1] + t.read, n[2] + t.in_place)
    return out


def test_differences_sees_a_last_bit() -> None:
    a = np.array([1.0, 2.0])
    assert differences({"x": (a, 1.5)}, {"x": (a.copy(), 1.5)}) == []
    assert differences({"x": (a, 1.5)}, {"x": (np.nextafter(a, 3.0), 1.5)}) == ["['x'][0]"]
    assert differences({"x": (a, 1.5)}, {"x": (a.astype(np.float32), 1.5)}) == ["['x'][0]"]
    assert differences(np.zeros((2, 3)), np.zeros((3, 2)).T) == [""]


def test_the_preparation_is_the_registered_one(setting: dict[str, Any], pool: Any) -> None:  # noqa: F811
    before = len(pool.tallies)
    got = mc.prepare_on_many_cores(
        pool,
        lambda: driver_module.prepare_phase3(
            setting["dir"],
            setting["registry"],
            error_list_dir=setting["error_list"],
            **setting["common"],
        ),
    )
    assert differences(setting["prepared"], got) == []
    # §8's error-list arm is refused, as the registered run refuses it, at the same window.
    assert set(got.refused_arms) == {"error_list"}
    did = _new(pool, before)
    noted, read, in_place = did["match_contrast"]
    assert noted == read > 0 == in_place
    noted, read, in_place = did["_block"]
    assert noted == read > 0 == in_place
    # Event 1's error-list window is the one call that raised.
    assert did["_one_event"][2] == 1 < did["_one_event"][1]


@pytest.fixture(scope="module")
def reads() -> dict[str, Any]:
    """Each Test C contrast's p and interval, typed here: the run reads them and no more."""
    arm = "out_of_bound_excluded"
    read = LabelPermutationRead(p=0.4, interval=(0.45, 0.55))
    return dict.fromkeys(("primary", "period", arm, run_module.period_arm_name(arm)), read)


@pytest.mark.parametrize("carrier", ["central", "period"])
def test_the_run_is_the_registered_one(
    setting: dict[str, Any],  # noqa: F811
    pool: Any,
    reads: dict[str, Any],
    carrier: Literal["central", "period"],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The record's body, under each window rule carrying Test A, so both of §6.8.6's gates run."""
    real = read_two_rules

    def forced(*args: Any, **kwargs: Any) -> Any:
        two = real(*args, **kwargs)
        return replace(two, reading=replace(two.reading, carrier=carrier))

    monkeypatch.setattr(driver_module, "read_two_rules", forced)

    def run() -> dict[str, Any]:
        return driver_module.run_phase3(
            setting["prepared"],
            CONFIG,
            processed_dir=setting["dir"],
            index=setting["index"],
            registry=setting["registry"],
            first_day=FIRST,
            last_day=LAST,
            test_c_reads=reads,
        )

    want = run()
    before = len(pool.tallies)
    with mc.on_many_cores(pool):
        got = run()
    assert differences(want, got) == []
    assert json.dumps(want, default=str) == json.dumps(got, default=str)
    assert want["gate"]["rule"] == carrier
    did = _new(pool, before)
    assert did["_one_perturbation"] == (13, 13, 0)
    gate = "match_contrast" if carrier == "central" else "prepare_period_blocks"
    for name in ("_block", gate):
        noted, read, in_place = did[name]
        assert noted == read > 0 == in_place, name


class _ReadsWrong(mc.SharedArchive):
    """The run's shared objects, with a reader that gives one trial more in each process."""

    def start(self) -> None:
        super().start()
        cut = DayReader._cut

        def wrong(self: DayReader, *args: Any) -> Window | None:
            window = cut(self, *args)
            return None if window is None else replace(window, trial_sums=window.trial_sums + 1)

        setattr(DayReader, "_cut", wrong)  # noqa: B010


def test_a_reader_that_is_not_the_registered_one_stops_the_run(
    setting: dict[str, Any],  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    shared = _ReadsWrong(setting["index"], setting["registry"], tmp_path)
    with ManyCore(2, shared) as wrong, pytest.raises(UnlikeRegisteredError):
        mc.prepare_on_many_cores(
            wrong,
            lambda: driver_module.prepare_phase3(
                setting["dir"], setting["registry"], **setting["common"]
            ),
        )


def test_the_names_are_the_registered_functions_again_afterwards(pool: Any) -> None:
    modules = (driver_module, features_module, gate_module, period_module, run_module)
    before = [dict(vars(m)) for m in modules]
    with pytest.raises(ZeroDivisionError), mc.on_many_cores(pool):
        assert vars(driver_module)["central_gate"] is not before[0]["central_gate"]
        raise ZeroDivisionError
    assert [dict(vars(m)) for m in modules] == before


def test_one_worker_replaces_nothing(setting: dict[str, Any]) -> None:  # noqa: F811
    with mc.phase3_pool(1, setting["index"], setting["registry"]) as single:
        gate = vars(driver_module)["central_gate"]
        with mc.on_many_cores(single):
            assert vars(driver_module)["central_gate"] is gate
        assert not single.tallies


def test_a_refused_arm_raises_what_the_registered_function_raises(
    setting: dict[str, Any],  # noqa: F811
    pool: Any,
) -> None:
    call = (setting["error_list"], setting["prepared"].headline_matched)
    raised = []
    for function in (
        features_module.contrast_features,
        lambda *a, **k: mc.contrast_by_event(pool, *a, **k),
    ):
        with pytest.raises(ArmLeftNoSubpathError) as refused:
            function(*call, tau=3, arm="error_list")
        raised.append(refused.value.record())
    assert raised[0] == raised[1]


def test_the_index_is_the_registered_one(
    tmp_path: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Over two years' files, and over one whose rows are another year's."""
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    _two_years(tmp_path / "plain", stray=False)
    _two_years(tmp_path / "stray", stray=True)
    span = (date(2007, 12, 30), date(2008, 1, 2))
    for name, by_year in (("plain", True), ("stray", False)):
        made: list[int] = []
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(
                mc,
                "ManyCore",
                lambda n, _real=ManyCore, _made=made: (_made.append(n), _real(n))[1],
            )
            got = mc.index_by_year(tmp_path / name, *span, workers=2)
        assert bool(made) is by_year, name
        want = build_archive_index(tmp_path / name, *span)
        assert differences(want, got) == [], name
        assert len(want.days) == 4, name


def _two_years(directory: Any, *, stray: bool) -> None:
    """Four days, two in each year's file; with ``stray``, one day of 2008 is in 2007's file."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    from gcpsig.acquisition.clean import PARQUET_SCHEMA

    directory.mkdir()
    rng = np.random.default_rng(5)
    days = {2007: ["2007-12-30", "2007-12-31"], 2008: ["2008-01-01", "2008-01-02"]}
    if stray:
        days = {2007: ["2007-12-30", "2007-12-31", "2008-01-01"], 2008: ["2008-01-02"]}
    for year, held in days.items():
        with pq.ParquetWriter(directory / f"{year}.parquet", PARQUET_SCHEMA) as writer:
            for day in held:
                second = np.sort(rng.integers(0, 86_400, 500))
                second = np.unique(second)
                stamp = np.datetime64(day, "ns").astype("int64") + second * 10**9
                writer.write_table(
                    pa.table(
                        {
                            "timestamp": pa.array(stamp).cast(pa.timestamp("ns", tz="UTC")),
                            "egg_id": rng.integers(1, 4, second.size).astype(np.int32),
                            "trial_sum": rng.binomial(200, 0.5, second.size).astype(np.float32),
                            "out_of_bound": np.zeros(second.size, dtype=bool),
                            "rotten": np.zeros(second.size, dtype=bool),
                        },
                        schema=PARQUET_SCHEMA,
                    )
                )


def test_the_script_writes_the_same_files_at_any_workers(
    setting: dict[str, Any],  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``scripts/study1_phase3_run.py``'s three steps, a dry run: every file's bytes.

    Test C's AUCs are typed here: they are read from the contrasts ``prepare`` saves, by a step
    that takes no workers.
    """
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setattr(drv, "_config", lambda _path: CONFIG)
    monkeypatch.setattr(drv, "load_event_registry", lambda _path: setting["registry"])
    monkeypatch.setattr(
        drv.rec,
        "label_permutation_aucs",
        lambda *_a, permutations, **_k: np.linspace(0.4, 0.6, len(permutations)),
    )
    registry = tmp_path / "registry.html"
    registry.write_bytes(b"a planted registry")
    values = {
        "--processed": setting["dir"],
        "--registry": registry,
        "--first": FIRST.isoformat(),
        "--last": LAST.isoformat(),
    }
    argv = [str(x) for pair in values.items() for x in pair]
    written: list[dict[str, bytes]] = []
    for workers in (1, WORKERS):
        out = tmp_path / f"w{workers}"
        more = [*argv, "--workers", str(workers), "--out", str(out), "--synthetic-stand-in"]
        assert drv.main(["prepare", *more]) == 0
        saved = json.loads((out / "contrasts" / "fingerprints.json").read_text(encoding="utf-8"))
        for name in saved["fingerprints"]:
            block = ["--contrast", name, "--index", "0", "--out", str(out)]
            assert drv.main(["test-c-block", *block]) == 0
        assert drv.main(["record", *more]) == 0
        files = sorted(p for p in out.rglob("*") if p.is_file())
        written.append({str(p.relative_to(out)): p.read_bytes() for p in files})
    assert "phase3_record.json" in written[0] and set(written[0]) == set(written[1])
    assert [name for name in written[0] if written[0][name] != written[1][name]] == []
    pooled = [x for x in capsys.readouterr().out.splitlines() if "match_contrast noted" in x]
    assert len(pooled) == 2, "prepare and record both ran on the pool"
