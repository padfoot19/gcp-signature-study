"""Tests for ``scripts/study1_shuffled_event_study.py`` — §6.8.2's replicate-scheme study.

Oracles: production's ``build_window`` and ``build_archive_index`` on parquet written from the
synthetic archive's own trials; a roster change written out by hand; Newcombe's (1998) worked
example for the interval; the exact binomial behind production's arm reader for the composition.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.controls.synthetic import PseudoArchiveEmitter
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.network.phase5 import NullTable, build_null_table
from gcpsig.paths.window import build_window
from gcpsig.supervised.period_rule import combined_p

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

_PATH = Path(__file__).parents[3] / "scripts" / "study1_shuffled_event_study.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_shuffled_event_study", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_shuffled_event_study"] = module
    spec.loader.exec_module(module)
    return module


driver = _load()

FIVE, SIX = (1, 2, 3, 4, 5), (1, 2, 3, 4, 5, 6)
CHANGE = date(1999, 4, 1)


def _rosters() -> dict[date, tuple[int, ...]]:
    """1999-01-01 to 06-30 held: eggs 1 to 5, and egg 6 too from 1 April."""
    out: dict[date, tuple[int, ...]] = {}
    day = date(1999, 1, 1)
    while day <= date(1999, 6, 30):
        out[day] = SIX if day >= CHANGE else FIVE
        day += timedelta(days=1)
    return out


@pytest.fixture(scope="module")
def index() -> Any:
    return driver.archive_index(_rosters(), [])


class TestTheSyntheticArchive:
    def test_its_windows_and_index_are_production_s_on_parquet_of_its_trials(
        self, index: Any, tmp_path: Path
    ) -> None:
        archive = driver.SyntheticArchive(index, (1, 2, 3))
        days = [date(1999, 3, 25) + timedelta(days=k) for k in range(5)]

        class FromArchive:
            def __init__(self) -> None:
                self.days = iter(days)

            def generate(
                self, n_seconds: int, n_eggs: int, *, seed: int = 0
            ) -> npt.NDArray[np.float32]:
                return np.asarray(archive.day(next(self.days)), dtype=np.float32)

        PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=FIVE).emit(days[0], days[-1], FromArchive())
        for start, seconds in [
            (datetime(1999, 3, 25, 0, 0, tzinfo=UTC), 900),
            (datetime(1999, 3, 26, 23, 50, 7, tzinfo=UTC), 900),  # across a midnight
            (datetime(1999, 3, 28, 13, 0, tzinfo=UTC), 3_600),
        ]:
            got, want = archive.window(start, seconds), build_window(tmp_path, start, seconds)
            assert got.egg_ids == want.egg_ids
            np.testing.assert_array_equal(got.trial_sums, want.trial_sums)
            np.testing.assert_array_equal(got.valid_mask, want.valid_mask)
        built = build_archive_index(tmp_path, days[0], days[-1])
        for d in days:
            assert built.days[d].egg_ids == index.days[d].egg_ids
            np.testing.assert_array_equal(built.days[d].packed, index.days[d].packed)

    def test_a_window_across_a_roster_change_holds_the_new_egg_for_its_part(
        self, index: Any
    ) -> None:
        archive = driver.SyntheticArchive(index, (4,))
        start = datetime(1999, 3, 31, 23, 55, tzinfo=UTC)
        w = archive.window(start, 600)
        assert w.egg_ids == SIX
        assert not w.valid_mask[:300, 5].any() and w.valid_mask[300:, 5].all()
        assert w.valid_mask[:, :5].all()
        np.testing.assert_array_equal(w.trial_sums[300:, :], archive.day(CHANGE)[:300])

    def test_a_day_is_its_archives_and_another_archive_draws_its_own(self, index: Any) -> None:
        a, again, other = (driver.SyntheticArchive(index, s) for s in ((7,), (7,), (8,)))
        d = date(1999, 2, 2)
        np.testing.assert_array_equal(a.day(d), again.day(d))
        assert not np.array_equal(a.day(d), other.day(d))
        assert not np.array_equal(a.hour(d, 5), a.hour(d + timedelta(days=1), 5))
        assert not np.array_equal(a.hour(d, 5), a.hour(d, 6))
        assert a.day(d).shape == (86_400, 5) and a.day(d).max() <= 200


def _event(i: int, start: datetime, hours: int) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, start + timedelta(hours=hours) - timedelta(seconds=1)),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def _small() -> tuple[EventRegistry, list[PlannedWindow]]:
    events = [
        _event(1, datetime(1999, 2, 10, 9, tzinfo=UTC), 1),
        _event(2, datetime(1999, 3, 17, 20, tzinfo=UTC), 1),
        _event(3, datetime(1999, 5, 5, 3, tzinfo=UTC), 2),
    ]
    planned = [
        PlannedWindow(
            event_id=e.id,
            duration_seconds=900,
            t_start=e.windows[0][0] + timedelta(minutes=22, seconds=30),
            sample_set="tuning",
            sub_duration=False,
            include_rejected=False,
        )
        for e in events
    ]
    return EventRegistry(events=tuple(events)), planned


def _table() -> NullTable:
    built = build_null_table([5, 6], 900, draws=200, seed=3)
    return NullTable(draws=200, moments=built.moments, fallback_draws=200)


class TestAPlacement:
    def test_it_reads_every_stream_and_combines_them_as_the_period_rule_does(
        self, index: Any
    ) -> None:
        registry, planned = _small()
        row = driver.read_placement(
            driver.SyntheticArchive(index, (9,)), registry, planned, _table(), (11, 0, 0)
        )
        streams = ("central", "keep", "flip", "p5_central", "p5_period", "d2")
        assert all(0.0 < row[k] <= 1.0 for k in streams)
        pair = min(1.0, 2 * min(row["keep"], row["flip"]))
        assert row["combined_a"] == combined_p(row["central"], pair)[0]
        assert row["combined_5"] == combined_p(row["p5_central"], row["p5_period"])[0]
        assert set(row["redraws"]) == {"registered", "placement", "admission", "unmatched"}
        assert row["redraws"]["admission"] > 0  # the index holds half a year of 518 days
        assert row["blocks"] + row["central_only"] <= 3

    def test_a_placement_is_its_seeds_and_another_is_its_own(self, index: Any) -> None:
        registry, planned = _small()

        def row(archive_seed: int, parts: tuple[int, ...]) -> dict[str, Any]:
            archive = driver.SyntheticArchive(index, (archive_seed,))
            return dict(driver.read_placement(archive, registry, planned, _table(), parts))

        a, again, other = row(9, (11, 0, 1)), row(9, (11, 0, 1)), row(9, (11, 0, 2))
        assert a == again
        assert (a["central"], a["keep"], a["p5_central"]) != (
            other["central"],
            other["keep"],
            other["p5_central"],
        )


class TestTheTasks:
    def test_each_part_s_table(self) -> None:
        design = {"archives": 100, "table_keys": [7, 8, 30]}
        assert [t.number for t in driver.tasks(design, "table")] == [7, 8, 30]
        overlap = driver.tasks(design, "overlap")
        assert [t.number for t in overlap] == list(range(100))
        assert len({t.name for t in overlap}) == 100
        with pytest.raises(ValueError):
            driver.tasks(design, "independent")

    def test_a_table_task_s_records_load_as_the_null_table(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(driver, "TABLE_DRAWS", 60)
        design = {"seed": driver.SEED, "archives": 1, "table_keys": [5, 6]}
        for t in driver.tasks(design, "table"):
            body = driver.run_task(design, t, registry=EventRegistry(events=()), tables=None)
            doc = {"task": {"part": t.part, "number": t.number}}
            doc |= {"design_sha256": driver.design_digest(design), **body}
            (tmp_path / f"{t.name}.json").write_text(json.dumps(doc))
        table = driver.load_table(design, tmp_path)
        assert set(table.moments) == {(5, 900), (6, 900)} and table.fallback_draws == 1_000
        (tmp_path / "table_n006.json").unlink()
        with pytest.raises(ValueError):
            driver.load_table(design, tmp_path)


def _archives(rho: float, seed: int, a: int = 100) -> list[list[dict[str, Any]]]:
    """The sizing's random-effect model: each stream's p is Φ(√ρ·archive + √(1−ρ)·placement),
    on B = 1,000's permutation grid as a permutation p is."""
    from scipy.stats import norm

    rng = np.random.default_rng(seed)
    out = []
    for _ in range(a):
        effect = rng.standard_normal(len(driver.STREAMS))
        z = np.sqrt(rho) * effect + np.sqrt(1 - rho) * rng.standard_normal((200, len(effect)))
        grid = driver.B + 1
        p = np.ceil(norm.cdf(z) * grid) / grid
        redraws = {"registered": 1, "placement": 0, "admission": 2, "unmatched": 0}
        out.append(
            [
                {k: float(p[j, i]) for i, k in enumerate(driver.STREAMS)}
                | {"redraws": redraws, "central_only": 1, "fell_back": 0}
                for j in range(200)
            ]
        )
    return out


class TestTheComposition:
    def test_the_anova_is_scipy_s_one_way_f_test(self) -> None:
        from scipy.stats import f_oneway

        z = np.random.default_rng(1).standard_normal((12, 30)) + np.linspace(0, 0.3, 12)[:, None]
        got = driver.anova(z)
        want = f_oneway(*z)
        assert got["F"] == pytest.approx(want.statistic, rel=1e-12)
        assert got["p"] == pytest.approx(want.pvalue, rel=1e-9)

    def test_the_correlation_estimate_recovers_a_known_one(self) -> None:
        archives = _archives(0.02, seed=2)
        z = driver.probit(np.asarray([[r["central"] for r in rows] for rows in archives]))
        est = driver.anova(z)
        lo, hi = est["rho_interval_95"]
        assert lo < 0.02 < hi and abs(est["rho"] - 0.02) < 0.01

    def test_the_probit_keeps_a_p_of_one_finite_and_its_order(self) -> None:
        grid = np.arange(1, driver.B + 2) / (driver.B + 1)
        z = driver.probit(grid)
        assert np.isfinite(z).all() and (np.diff(z) > 0).all()

    @pytest.mark.parametrize("bad", [0.0, 0.0004, 1.01, float("nan")])
    def test_a_value_off_the_permutation_range_is_refused(self, bad: float) -> None:
        with pytest.raises(ValueError):
            driver.probit([0.5, bad])

    def test_no_archive_effect_stands_and_a_large_one_fails(self) -> None:
        assert driver.compose(_archives(0.0, seed=3))["reading"] == "stands"
        failing = driver.compose(_archives(0.01, seed=4))
        assert failing["reading"] == "fails"
        assert all(v["rejects"] for v in failing["streams"].values())

    def test_the_false_blocks_are_production_s_reader_s(self) -> None:
        from gcpsig.controls.runners.pseudorandom_substrate import split_level_arm

        archives = _archives(0.004, seed=5, a=30)
        out = driver.compose(archives)
        for arm, streams in (("test_a", driver.TEST_A_STREAMS), ("phase5", driver.PHASE5_STREAMS)):
            counted = np.mean(
                [
                    not split_level_arm({k: [r[k] for r in rows] for k in streams}).passed
                    for rows in archives
                ]
            )
            assert out["false_blocks"][arm]["rate"] == counted
        assert out["false_blocks"]["test_a"]["reference"] == 0.097
        assert out["false_blocks"]["phase5"]["reference"] == 0.093
        assert out["redraws"]["admission"] == 2.0 and out["archives"] == 30

    def test_a_missing_foreign_or_short_record_is_refused(self, tmp_path: Path) -> None:
        design = {"seed": driver.SEED, "archives": 2, "table_keys": [5]}
        digest = driver.design_digest(design)
        rows = _archives(0.0, seed=6, a=2)
        for k in range(2):
            doc = {
                "task": {"part": "overlap", "number": k},
                "design_sha256": digest,
                "rows": rows[k],
            }
            (tmp_path / f"overlap_a{k:04d}.json").write_text(json.dumps(doc))
        assert len(driver.read_archives(design, tmp_path)) == 2
        bad = json.loads((tmp_path / "overlap_a0001.json").read_text())
        for broken in (
            {**bad, "design_sha256": "other"},
            {**bad, "rows": bad["rows"][:-1]},
        ):
            (tmp_path / "overlap_a0001.json").write_text(json.dumps(broken))
            with pytest.raises(ValueError):
                driver.read_archives(design, tmp_path)
        (tmp_path / "overlap_a0001.json").unlink()
        with pytest.raises(ValueError):
            driver.read_archives(design, tmp_path)


def test_the_reading_rejects_a_stream_below_its_level_and_fails_on_any_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each stream's ANOVA p set at the call site: 0.009 rejects at 0.01 and 0.011 does not, and
    one stream's rejection is enough to fail the line."""
    archives = _archives(0.0, seed=7, a=4)
    for ps, reading in (
        ([0.011] * 5, "stands"),
        ([0.5, 0.5, 0.009, 0.5, 0.5], "fails"),
        ([0.0099, 0.011, 0.011, 0.011, 0.011], "fails"),
    ):
        it = iter(ps)
        monkeypatch.setattr(driver, "anova", lambda z, it=it: {"F": 1.0, "p": next(it)})
        out = driver.compose(archives)
        assert out["reading"] == reading
        assert [v["rejects"] for v in out["streams"].values()] == [p < 0.01 for p in ps]


def test_the_replication_reads_the_central_stream_alone_on_the_same_placement(index: Any) -> None:
    """A replication's row is the full reading's central p on the same archive and seeds."""
    registry, planned = _small()
    archive = driver.SyntheticArchive(index, (9,))
    central = driver.read_central(archive, registry, planned, (21, 0, 0))
    full = driver.read_placement(archive, registry, planned, _table(), (21, 0, 0))
    assert set(central) == {"central", "central_only", "redraws"}
    assert central["central"] == full["central"] and central["redraws"] == full["redraws"]


def test_a_replication_composes_on_its_one_stream() -> None:
    archives = [
        [{"central": r["central"], "redraws": r["redraws"], "central_only": 0} for r in rows]
        for rows in _archives(0.0, seed=8, a=20)
    ]
    out = driver.compose(archives)
    assert set(out["streams"]) == {"central"} and "false_blocks" not in out
    assert out["reading"] in ("stands", "fails")


class TestTheLockInReaderIsTheStudy:
    """The lock-in runner reads a placement as the study did (amendment 2026-11-29, tenth entry):
    production's :func:`gcpsig.controls.runners.shuffled_event.read_placement`, given the study's
    seeds, B, null table and archive, returns the study's record field for field."""

    def test_the_study_s_record_is_the_reader_s_at_the_study_s_seeds(self, index: Any) -> None:
        from gcpsig.controls.runners import shuffled_event as se

        registry, planned = _small()
        archive = driver.SyntheticArchive(index, (9,))
        parts = (11, 0, 3)
        study = driver.read_placement(archive, registry, planned, _table(), parts)
        got = se.read_placement(
            registry,
            planned,
            index=archive.index,
            processed_dir=None,
            seed_of=lambda code: driver._seq(*parts, code),
            c_phi=driver.C_PHI,
            n_permutations=driver.B,
            exploratory_reason=driver.REASON,
            null_table=_table(),
            window_of=archive.window,
        )
        assert study == {
            "central": got.central_p,
            "keep": got.keep_p,
            "flip": got.flip_p,
            "combined_a": got.combined_p,
            "p5_central": got.p5_central_p,
            "p5_period": got.p5_period_p,
            "combined_5": got.p5_combined_p,
            "d2": got.p5_d2_p,
            "blocks": got.n_blocks,
            "central_only": got.central_only,
            "fell_back": got.fell_back,
            "redraws": got.redraws,
        }

    def test_the_reader_states_the_tiles_its_blocks_read_once(
        self, index: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Amendment 2026-12-09, seventh entry: the replicate names each position its blocks'
        read-once pass took out and each partial overlap of their kept tiles, as the blocks state
        them. The blocks are the real builder's, handed on with one of each stated, so what is
        checked is that the replicate carries its blocks' own record (the record itself is
        ``read_once``'s, tested in ``tests/supervised/test_period_rule.py``)."""
        from dataclasses import replace
        from datetime import UTC, datetime

        from gcpsig.controls.runners import shuffled_event as se
        from gcpsig.supervised.period_rule import TakenOut, TileOverlap

        taken = TakenOut(
            event=2,
            position=0,
            start=datetime(2001, 3, 5, 12, tzinfo=UTC),
            read_by=(1,),
            event_tile=True,
            shadow_tiles=5,
        )
        overlap = TileOverlap(event=3, other=1, tile_pairs=6, seconds=3_600)
        from gcpsig.supervised.phase3.period import prepare_period_blocks as real

        monkeypatch.setattr(
            se,
            "prepare_period_blocks",
            lambda *a, **kw: replace(real(*a, **kw), taken_out=(taken,), overlaps=(overlap,)),
        )
        registry, planned = _small()
        archive = driver.SyntheticArchive(index, (9,))
        got = se.read_placement(
            registry,
            planned,
            index=archive.index,
            processed_dir=None,
            seed_of=lambda code: driver._seq(11, 0, 3, code),
            c_phi=driver.C_PHI,
            n_permutations=driver.B,
            exploratory_reason=driver.REASON,
            null_table=_table(),
            window_of=archive.window,
        )
        assert got.period_tiles == {
            "read_once": [taken.record()],
            "partial_overlaps": [overlap.record()],
        }

    def test_a_placement_drawn_again_is_read_as_its_drawing_seed_s_and_counts_its_draws(
        self, index: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.8 item 2 as amended 2026-12-18 (first entry): "The placement read is the first that
        holds every event, and the number of fresh draws is recorded and reported." Its seed is
        the placement's third, the second child ``SeedSequence.spawn`` gives the placement's own;
        every other draw (Test A's, the period rule's, Phase 5's) is the placement's own code,
        whichever draw held. Oracle: the reader on a ``seed_of`` whose PLACE seed is that child,
        with nothing planted, which draws once; here the first two draws are planted give-ups
        before the real draw. The records agree in every field but ``placement_draws``."""
        from dataclasses import replace

        from gcpsig.controls.runners import shuffled_event as se

        registry, planned = _small()
        archive = driver.SyntheticArchive(index, (9,))

        def own(code: int) -> np.random.SeedSequence:
            seed: np.random.SeedSequence = driver._seq(11, 0, 3, code)
            return seed

        third = own(se.PLACE).spawn(2)[-1]
        kw: dict[str, Any] = {
            "index": archive.index,
            "processed_dir": None,
            "c_phi": driver.C_PHI,
            "n_permutations": driver.B,
            "exploratory_reason": driver.REASON,
            "null_table": _table(),
            "window_of": archive.window,
        }
        reference = se.read_placement(
            registry, planned, seed_of=lambda code: third if code == se.PLACE else own(code), **kw
        )
        real, calls = se.draw_placement, []

        def draw(*args: Any, **kwargs: Any) -> Any:
            calls.append(1)
            if len(calls) <= 2:
                raise se.PlacementNotDrawnError("planted: this draw gives up")
            return real(*args, **kwargs)

        monkeypatch.setattr(se, "draw_placement", draw)
        got = se.read_placement(registry, planned, seed_of=own, **kw)
        assert (reference.placement_draws, got.placement_draws) == (1, 3)
        assert replace(got, placement_draws=1) == reference

    def test_an_event_short_of_five_shadow_weeks_is_read_centrally_and_counted(self) -> None:
        """§5.3 as amended 2026-11-25, and the module's rule: an event with fewer than five
        admissible shadow weeks leaves the period rule, is read on the central rule only and is
        counted, never refused; the Raises clause refuses only blocks that disagree with the
        placement. ``_small()``'s placements never leave an event out (its blocks' ``left`` is
        empty), so the reader's check of ``left`` could refuse every such event with every test
        green (end mutation campaign, batch C, ``shuffled_event.py`` 572).

        The archive holds two bands of days. 1 January to 15 March is 74 days, so an event there
        has at least six candidate weeks inside it within the six-week reach. 1 to 21 May is three
        weeks, 47 days after the first band, beyond the reach, so an event there has at most two.
        Oracle: that geometry, read off the placement's dates: the events placed in May, and only
        they, are read centrally. At these seeds the draw places one of the three there."""
        from gcpsig.config import TUNING_SET
        from gcpsig.controls.runners import shuffled_event as se
        from gcpsig.paths.features import SUBPATH_TAU_HEADLINE

        may = (date(1999, 5, 1), date(1999, 5, 21))
        held = [
            first + timedelta(days=k)
            for first, last in ((date(1999, 1, 1), date(1999, 3, 15)), may)
            for k in range((last - first).days + 1)
        ]
        archive = driver.SyntheticArchive(driver.archive_index(dict.fromkeys(held, FIVE), []), (9,))
        registry, planned = _small()

        def seed_of(code: int) -> np.random.SeedSequence:
            seq: np.random.SeedSequence = driver._seq(11, 0, 0, code)
            return seq

        placement = se.draw_placement(
            registry,
            planned,
            index=archive.index,
            first_day=TUNING_SET[0],
            last_day=TUNING_SET[1],
            tau=SUBPATH_TAU_HEADLINE,
            rng=np.random.default_rng(seed_of(se.PLACE)),
        )
        in_may = sum(may[0] <= e.t_window.t_start.date() <= may[1] for e in placement.events)
        assert 0 < in_may < len(placement.events)  # the read meets both kinds of event
        got = se.read_placement(
            registry,
            planned,
            index=archive.index,
            processed_dir=None,
            seed_of=seed_of,
            c_phi=driver.C_PHI,
            n_permutations=driver.B,
            exploratory_reason=driver.REASON,
            null_table=_table(),
            window_of=archive.window,
        )
        assert (got.n_events, got.central_only, got.n_blocks) == (3, in_may, 3 - in_may)

    @pytest.mark.parametrize("disagreement", ["weeks", "left"])
    def test_blocks_that_disagree_with_the_placement_are_refused(
        self, index: Any, monkeypatch: pytest.MonkeyPatch, disagreement: str
    ) -> None:
        """Oracle: the Raises clause, ``RuntimeError`` "if the period rule's blocks are not the
        placement's own events and shadow weeks": either disagreement alone refuses. The two
        derivations, the placement's shadow weeks and the period rule's, agree when both producers
        are right, so the real blocks are handed on with one disagreement: the first block's weeks
        reversed, or the first block's event said to have left for fewer than five weeks, which
        the placement gave five (end mutation campaign, batch C, ``shuffled_event.py`` 571)."""
        from dataclasses import replace

        from gcpsig.controls.runners import shuffled_event as se
        from gcpsig.supervised.phase3.period import prepare_period_blocks as real

        def wrong(*a: Any, **kw: Any) -> Any:
            b = real(*a, **kw)
            if disagreement == "weeks":
                return replace(b, weeks=(tuple(reversed(b.weeks[0])), *b.weeks[1:]))
            return replace(b, left={**b.left, b.event_ids[0]: "fewer_than_five_weeks"})

        monkeypatch.setattr(se, "prepare_period_blocks", wrong)
        registry, planned = _small()
        archive = driver.SyntheticArchive(index, (9,))
        with pytest.raises(RuntimeError):
            se.read_placement(
                registry,
                planned,
                index=archive.index,
                processed_dir=None,
                seed_of=lambda code: driver._seq(11, 0, 3, code),
                c_phi=driver.C_PHI,
                n_permutations=driver.B,
                exploratory_reason=driver.REASON,
                null_table=_table(),
                window_of=archive.window,
            )
