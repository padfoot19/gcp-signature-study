"""Tests for ``gcpsig.supervised.phase3.run.run_headline_test_d`` — Test D through the driver.

The chain end to end on a synthetic archive: the plan, the index, admission, §4.5's matching, the
contrast's features, Test A's headline cell, then Test D. Oracles: Test D's own refusal when its
unperturbed run does not reproduce the headline (so a run that returns has reproduced it), and
§4.5 as amended 2026-11-14, read off the matcher's draws: each perturbation is its own contrast,
drawn from a pool of its own, no two of its baselines sharing a second or overlapping a
registered window.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset import matching as matching_module
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import build_archive_index
from gcpsig.eventset.matching import match_contrast
from gcpsig.eventset.plan import plan_event_windows
from gcpsig.supervised.phase3 import run as run_module
from gcpsig.supervised.phase3.driver import _NULL_STRATUM_CONTRAST
from gcpsig.supervised.phase3.features import contrast_features
from gcpsig.supervised.phase3.run import Phase3Config, matching_rng, run_headline_test_d
from gcpsig.supervised.test_a import run_test_a_on_features
from gcpsig.supervised.test_d import PERTURBATION_LABELS

UTC = timezone.utc
FIRST, LAST = date(2007, 3, 1), date(2007, 3, 28)
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=200,
    exploratory_reason="unit test",
)
EVENT_DAYS = (date(2007, 3, 10), date(2007, 3, 14), date(2007, 3, 15), date(2007, 3, 20))


def _registry() -> EventRegistry:
    events = []
    for i, day in enumerate(EVENT_DAYS, start=1):
        start = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
        events.append(
            EventRecord(
                id=i,
                asterisk=False,
                description=f"e{i}",
                windows=((start, start + timedelta(hours=2) - timedelta(seconds=1)),),
                resolution="1-sec",
                recipe="Stouffer Z Meanshift",
                statistic="Chisquare 600 df weight",
                include_status="accepted",
                include_note=None,
                include_hedged=False,
                is_excluded=False,
            )
        )
    return EventRegistry(events=tuple(events))


@pytest.fixture(scope="module")
def archive(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(1)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        valid = rng.random((86_400, 2)) < 0.97
        t, e = np.nonzero(valid)
        seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(seconds[t]),
                    "egg_id": np.asarray((1, 2), dtype=np.int32)[e],
                    "trial_sum": rng.binomial(200, 0.5, size=t.size).astype(np.float32),
                    "out_of_bound": np.zeros(t.size, dtype=bool),
                    "rotten": np.zeros(t.size, dtype=bool),
                },
                schema=PARQUET_SCHEMA,
            )
        )
        day += timedelta(days=1)
    writer.close()
    return d


def test_test_d_runs_each_perturbation_from_a_pool_of_its_own(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = _registry()
    index = build_archive_index(archive, FIRST, LAST)
    planned = plan_event_windows(registry, durations=(900,)).of("main", 900)
    formal = admit_windows(planned, index, tau=3).formal
    assert len(formal) == 4
    matches = match_contrast(
        [(w.t_start, 900) for w in formal],
        tau=3,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        registry=registry,
        rng=matching_rng(CONFIG, 900, 3, 0),
    )
    headline_matched = list(zip(formal, matches, strict=True))
    contrast = contrast_features(archive, headline_matched, tau=3)
    events, baselines = contrast.at_depth(5)
    headline = run_test_a_on_features(
        events,
        baselines,
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )

    draws: dict[int, list[tuple[int, int]]] = {}
    occupancies: list[Any] = []
    real_match = matching_module.match_window
    real_occupancy = matching_module.registered_occupancy

    def occupancy_spy(reg: EventRegistry) -> Any:
        occ = real_occupancy(reg)
        occupancies.append(occ)
        return occ

    def match_spy(*args: Any, **kwargs: Any) -> Any:
        matched = real_match(*args, **kwargs)
        draws.setdefault(id(kwargs["occupancy"]), []).extend(
            (int(b.timestamp()), matched.duration_seconds) for b in matched.baselines
        )
        return matched

    monkeypatch.setattr(run_module, "match_window", match_spy)
    monkeypatch.setattr(run_module, "registered_occupancy", occupancy_spy)
    result = run_headline_test_d(
        archive,
        headline_matched,
        headline=headline,
        index=index,
        registry=registry,
        first_day=FIRST,
        last_day=LAST,
        config=CONFIG,
    )

    # Returning at all means the unperturbed run reproduced the headline (Test D refuses otherwise).
    assert set(result.perturbation_results) == set(PERTURBATION_LABELS)
    assert len(occupancies) == len(PERTURBATION_LABELS), "one fresh pool per perturbation"
    assert len(draws) == len(PERTURBATION_LABELS)
    registered = [
        (int(a.timestamp()), int(b.timestamp()) + 1) for e in registry.events for a, b in e.windows
    ]
    for pool in draws.values():
        spans = sorted((s, s + d) for s, d in pool)
        assert spans, "each perturbation matched baselines"
        assert all(b0 >= a1 for (_, a1), (b0, _) in pairwise(spans))
        assert not any(s < r1 and r0 < e for s, e in spans for r0, r1 in registered)


def test_a_contrast_off_the_headline_t_is_refused(archive: Path) -> None:
    """Test D reads the headline contrast, T = 900 at tau_s = 3; a contrast holding another T is
    refused before any window is built."""
    registry = _registry()
    index = build_archive_index(archive, FIRST, LAST)
    planned = plan_event_windows(registry, durations=(600,)).of("main", 600)
    matches = match_contrast(
        [(w.t_start, 600) for w in planned],
        tau=3,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        registry=registry,
        rng=matching_rng(CONFIG, 600, 3, 0),
    )
    contrast = contrast_features(archive, list(zip(planned, matches, strict=True)), tau=3)
    events, baselines = contrast.at_depth(5)
    headline = run_test_a_on_features(
        events,
        baselines,
        depth=5,
        T_seconds=600,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )
    with pytest.raises(ValueError):
        run_headline_test_d(
            archive,
            list(zip(planned, matches, strict=True)),
            headline=headline,
            index=index,
            registry=registry,
            first_day=FIRST,
            last_day=LAST,
            config=CONFIG,
        )


def test_each_perturbation_draws_from_its_own_matching_stream(
    archive: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test D's i-th perturbation matches its baselines on contrast k = 1 + i's stream, as the
    record states the run (:data:`gcpsig.supervised.phase3.record.STREAMS`: "k = 0 the headline
    contrast, 1 + i Test D's i-th perturbation", i the perturbation's place in
    ``PERTURBATION_LABELS``), at the headline's T = 900 and tau_s = 3; no perturbation shares the
    headline's k = 0 or the null stratum's (the driver's ``_NULL_STRATUM_CONTRAST``, after Test D's
    twelve).

    Read off the factory ``run_headline_test_d`` hands Test D, each stream as a perturbation's
    factory is built, keyed by that perturbation's label. Test D itself is a stand-in here that
    builds the factory once for each label, as ``run_test_d`` does, so the twelve matchings are not
    run a second time (the test above runs them through the real ``run_test_d``)."""
    streams: dict[str | None, list[tuple[int, int, int]]] = {}
    building: list[str | None] = []
    real_rng = run_module.matching_rng

    def rng_spy(
        config: Phase3Config, duration_seconds: int, tau: int, contrast: int = 0
    ) -> np.random.Generator:
        streams.setdefault(building[-1], []).append((duration_seconds, tau, contrast))
        return real_rng(config, duration_seconds, tau, contrast)

    def test_d_stand_in(*_args: Any, baseline_factory_for: Any, **_kwargs: Any) -> None:
        for label in (None, *PERTURBATION_LABELS):
            building.append(label)
            baseline_factory_for(label)

    monkeypatch.setattr(run_module, "matching_rng", rng_spy)
    monkeypatch.setattr(run_module, "run_test_d", test_d_stand_in)
    run_headline_test_d(
        archive,
        [],
        headline=SimpleNamespace(),  # type: ignore[arg-type]
        index=build_archive_index(archive, FIRST, LAST),
        registry=_registry(),
        first_day=FIRST,
        last_day=LAST,
        config=CONFIG,
    )
    assert streams == {label: [(900, 3, 1 + i)] for i, label in enumerate(PERTURBATION_LABELS)}
    drawn = {k for drawn in streams.values() for _, _, k in drawn}
    assert drawn.isdisjoint({0, _NULL_STRATUM_CONTRAST})
