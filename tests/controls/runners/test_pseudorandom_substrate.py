"""§6.8.1 on its real substrate (``gcpsig.controls.runners.pseudorandom_substrate``).

The raw days are written in GCP's daily-file format by the clone tests' own writer's rules, four
eggs over the first four hours of each event's weekday for the weeks around it, in 1999, the tuning
set. Oracles: the exact binomial for the split-level conjunct; the period rule's own combination
for the pair and the decision p; a replicate drawn twice, and two replicates drawn once.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.runners import pseudorandom_substrate as ps
from gcpsig.supervised.period_rule import combined_p

EGGS = (1, 28, 37, 100)
HOURS = 4
REASON = "unit test of §6.8.1's real-substrate replicate"
EVENT_DAYS = (date(1999, 6, 2), date(1999, 6, 9), date(1999, 6, 16))


def _write_day(directory: Path, day: date, rng: np.random.Generator) -> None:
    start = int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())
    n = HOURS * 3_600
    values = rng.binomial(200, 0.5, size=(n, len(EGGS)))
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(EGGS)},"Eggs reporting"',
        f'11,2,{start},"Start time"',
        f'11,3,{start + n - 1},"End time"',
        f'11,4,{n},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(egg) for egg in EGGS),
        *[f"13,{start + k},," + ",".join(str(v) for v in row) for k, row in enumerate(values)],
    ]
    (directory / f"basketdata-{day.isoformat()}.csv").write_text("\n".join(lines) + "\n")


def _event(i: int, day: date) -> EventRecord:
    start = datetime(day.year, day.month, day.day, 1, tzinfo=UTC)
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(seconds=1_799)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


@pytest.fixture(scope="module")
def raw(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("raw")
    rng = np.random.default_rng(7)
    days = sorted({e + timedelta(weeks=k) for e in EVENT_DAYS for k in range(-7, 8)})
    for day in days:
        _write_day(d, day, rng)
    registry = EventRegistry(events=tuple(_event(i + 1, day) for i, day in enumerate(EVENT_DAYS)))
    return {"dir": d, "registry": registry}


def _replicate(raw: dict[str, Any], work: Path, replicate: int, **kw: Any) -> ps.SubstrateReplicate:
    return ps.pseudorandom_replicate(
        raw["dir"],
        work,
        raw["registry"],
        replicate=replicate,
        c_phi=0.5,
        n_permutations=99,
        rotten_egg_spec=None,
        exploratory_reason=REASON,
        **kw,
    )


class TestAReplicate:
    def test_its_combinations_are_the_period_rules(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        r = _replicate(raw, tmp_path, 0)
        assert r.pair_p == min(1.0, 2.0 * min(r.keep_p, r.flip_p))
        assert r.combined_p == combined_p(r.central_p, r.pair_p)[0]
        assert all(0.0 < p <= 1.0 for p in (r.central_p, r.keep_p, r.flip_p))
        assert r.n_events == 3 and r.n_baselines > 0 and r.n_blocks == 3
        assert r.clone["files"] == len(list(raw["dir"].iterdir()))

    def test_a_replicate_is_reproducible_and_another_is_its_own_clone(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        a = _replicate(raw, tmp_path / "a", 1)
        again = _replicate(raw, tmp_path / "b", 1)
        other = _replicate(raw, tmp_path / "c", 2)
        assert a == again
        assert (a.central_p, a.keep_p, a.flip_p) != (other.central_p, other.keep_p, other.flip_p)
        assert a.clone["chi2"] != other.clone["chi2"]

    def test_the_clone_replaces_every_trial_and_its_files_are_removed(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        _replicate(raw, tmp_path, 3, keep_files=True)
        clone = pq.read_table(tmp_path / "processed_0003" / "1999.parquet").to_pandas()
        assert set(clone["egg_id"]) == set(EGGS)
        source = Path(raw["dir"]) / "basketdata-1999-06-02.csv"
        first = next(ln for ln in source.read_text().splitlines() if ln.startswith("13,"))
        start = datetime(1999, 6, 2, tzinfo=UTC)
        cloned = clone[clone["timestamp"] == start].sort_values("egg_id")["trial_sum"].tolist()
        assert cloned != [float(v) for v in first.split(",")[3:]]
        _replicate(raw, tmp_path / "gone", 4)
        assert not any((tmp_path / "gone").iterdir())

    def test_too_few_permutations_need_a_reason(self, raw: dict[str, Any], tmp_path: Path) -> None:
        from gcpsig.mmd.permutation import ProtocolViolationError

        with pytest.raises(ProtocolViolationError):
            ps.pseudorandom_replicate(
                raw["dir"], tmp_path, raw["registry"], replicate=0, c_phi=0.5, n_permutations=99
            )
        assert not any(tmp_path.iterdir())

    def test_a_replicates_directories_are_never_written_over(
        self, raw: dict[str, Any], tmp_path: Path
    ) -> None:
        (tmp_path / "clone_0005").mkdir()
        with pytest.raises(ValueError):
            _replicate(raw, tmp_path, 5)


def _stream(n_below: int, n: int = 200, seed: int = 0) -> np.ndarray:
    """A stream with exactly ``n_below`` values under 0.05, the rest uniform above it."""
    rng = np.random.default_rng(seed)
    low = rng.uniform(0.0, 0.05, n_below)
    high = rng.uniform(0.05, 1.0, n - n_below)
    return np.concatenate([low, high])


class TestTheArm:
    def test_the_level_is_split_over_the_streams(self) -> None:
        arm = ps.split_level_arm(
            {"a": _stream(10), "b": _stream(10, seed=1), "c": _stream(10, seed=2)}
        )
        assert arm.level == pytest.approx(0.05 / 3)
        assert all(v.ks.alpha == pytest.approx(0.05 / 3) for v in arm.streams.values())
        assert arm.passed

    def test_eighteen_of_200_fail_a_third_of_the_level_and_seventeen_do_not(self) -> None:
        streams = {"a": _stream(10), "b": _stream(10, seed=1)}
        at_third = ps.split_level_arm({**streams, "c": _stream(17, seed=2)})
        assert at_third.streams["c"].rate.passed
        failed = ps.split_level_arm({**streams, "c": _stream(18, seed=2)})
        assert not failed.streams["c"].rate.passed and not failed.passed
        # At the full level, 16 already fails: the split is what admits 16 and 17.
        assert not ps.split_level_arm({"c": _stream(16, seed=2)}).streams["c"].rate.passed

    def test_seventeen_of_200_fail_half_the_level_and_sixteen_do_not(self) -> None:
        two = {"a": _stream(10)}
        assert ps.split_level_arm({**two, "b": _stream(16, seed=3)}).passed
        assert not ps.split_level_arm({**two, "b": _stream(17, seed=3)}).passed

    def test_the_combined_rate_is_reported_and_bad_streams_refused(self) -> None:
        arm = ps.split_level_arm({"a": _stream(10)}, combined=[0.01, 0.5, 0.04, 0.9])
        assert arm.combined_rejection_rate == 0.5
        with pytest.raises(ValueError):
            ps.split_level_arm({})
        with pytest.raises(ValueError):
            ps.split_level_arm({"a": _stream(10), "b": _stream(10, n=100)})

    def test_the_test_a_arm_reads_its_three_streams(self) -> None:
        rows = [
            ps.SubstrateReplicate(r, c, k, f, min(1.0, 2 * min(k, f)), 1.0, 3, 30, 3, {})
            for r, (c, k, f) in enumerate(
                zip(_stream(5), _stream(6, seed=1), _stream(7, seed=2), strict=True)
            )
        ]
        arm = ps.read_test_a_arm(rows)
        assert set(arm.streams) == {"central", "keep", "flip"}
        assert arm.streams["flip"].rate.count == 7
        assert arm.combined_rejection_rate == 0.0
