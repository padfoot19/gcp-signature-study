"""Phase 3 end to end on a synthetic archive: prepare, Test C's blocks, run, and the record.

Oracles: a second ``prepare_phase3`` on the same inputs (Test C's blocks are composed against a
recomputed contrast, so preparing must be deterministic); ``compose_label_permutation_p`` (the
record's Test C p must be the blocks' own); ``phase3_verdict`` on the record's own zones; and the
record's provenance as ``write_phase3_record`` states it.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.index import build_archive_index
from gcpsig.supervised.combination import Zone
from gcpsig.supervised.phase3 import record as rec
from gcpsig.supervised.phase3.driver import prepare_phase3, run_phase3
from gcpsig.supervised.phase3.run import Phase3Config, headline_test_c, phase3_verdict

#: About 17 minutes: Test C's nested CV and Test D's twelve contrasts on a synthetic archive.
pytestmark = pytest.mark.slow

UTC = timezone.utc
FIRST, LAST = date(2007, 3, 1), date(2007, 3, 28)
CONFIG = Phase3Config(
    c_phi=0.5, effect_threshold=1e-3, auc_floor=0.54, B=20, exploratory_reason="unit test"
)
#: Seven weekdays and one repeat (Mondays 5 and 19 March), so each event has free days of its own
#: weekday to match on, and the two Mondays compete for theirs.
EVENT_DAYS = tuple(date(2007, 3, d) for d in (5, 6, 7, 8, 9, 10, 11, 19))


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
def setting(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    d = tmp_path_factory.mktemp("archive")
    rng = np.random.default_rng(2)
    writer = pq.ParquetWriter(d / "2007.parquet", PARQUET_SCHEMA)
    day = FIRST
    while day <= LAST:
        valid = rng.random((86_400, 3)) < 0.98
        t, e = np.nonzero(valid)
        seconds = pd.date_range(pd.Timestamp(day, tz="UTC"), periods=86_400, freq="s")
        writer.write_table(
            pa.table(
                {
                    "timestamp": pa.array(seconds[t]),
                    "egg_id": np.asarray((1, 2, 3), dtype=np.int32)[e],
                    "trial_sum": rng.binomial(200, 0.5, size=t.size).astype(np.float32),
                    "out_of_bound": np.zeros(t.size, dtype=bool),
                    "rotten": np.zeros(t.size, dtype=bool),
                },
                schema=PARQUET_SCHEMA,
            )
        )
        day += timedelta(days=1)
    writer.close()
    registry = _registry()
    index = build_archive_index(d, FIRST, LAST)
    common: dict[str, Any] = {
        "index": index,
        "first_day": FIRST,
        "last_day": LAST,
        "config": CONFIG,
    }
    prepared = prepare_phase3(d, registry, **common)
    return {"dir": d, "registry": registry, "index": index, "prepared": prepared, "common": common}


def test_preparing_twice_gives_the_same_contrasts(setting: dict[str, Any]) -> None:
    again = prepare_phase3(setting["dir"], setting["registry"], **setting["common"])
    first = setting["prepared"]
    assert {t: rec.contrast_fingerprint(c) for t, c in first.contrasts.items()} == {
        t: rec.contrast_fingerprint(c) for t, c in again.contrasts.items()
    }
    assert rec.contrast_fingerprint(
        first.arms["out_of_bound_excluded"]
    ) == rec.contrast_fingerprint(again.arms["out_of_bound_excluded"])
    assert set(first.contrasts) == {60, 300, 900, 3600}
    assert first.refused_arms == {"error_list": first.refused_arms["error_list"]}


def test_the_run_reads_the_blocks_p_and_its_own_zones(
    setting: dict[str, Any], tmp_path: Path
) -> None:
    prepared = setting["prepared"]
    headline = prepared.contrasts[900]
    blocks = [
        rec.run_permutation_block(headline, CONFIG, b) for b in rec.permutation_blocks(20, 10)
    ]
    observed = headline_test_c(headline, CONFIG).full_signature_auc
    p = rec.compose_label_permutation_p(
        blocks, contrast=headline, observed_auc=observed, config=CONFIG
    )
    body = run_phase3(
        prepared,
        CONFIG,
        processed_dir=setting["dir"],
        index=setting["index"],
        registry=setting["registry"],
        first_day=FIRST,
        last_day=LAST,
        test_c_p={"primary": p},
    )
    assert body["test_c"]["label_permutation_p"] == p
    # An event no candidate matches leaves the contrast and is reported (§4.5, the design's step 5).
    unmatched = [
        e for e in body["exclusions"]["900"]["excluded"] if e["rule"] == "no_matched_baseline"
    ]
    assert all(e["event"] not in headline.event_ids for e in unmatched)
    assert len(headline.event_ids) + len(unmatched) == 8
    zones = [Zone(body["zones"][k]) for k in "ABC"]
    assert len(body["test_a_grid"]) == 24
    assert body["arms"]["count"] == len(body["arms"]["rows"])
    assert "error_list" in body["arms"]["not_run"]
    assert {r["arm"] for r in body["arms"]["rows"]} >= {"out_of_bound_excluded"}
    assert body["tau_rung"]["test_a"]["T_seconds"] == 900
    path = tmp_path / "phase3.json"
    doc = rec.write_phase3_record(body, path, config=CONFIG)
    assert json.loads(path.read_text())["verdict"] == body["verdict"]
    assert doc["provenance"]["streams"] == rec.STREAMS
    assert "files" in doc["provenance"]["import_manifest"]
    with pytest.raises(FileExistsError):
        rec.write_phase3_record(body, path, config=CONFIG)
    # The verdict is §7.2's reading of the record's own zones and Test D's robustness.
    from gcpsig.supervised.phase3.run import LOCUS_C, headline_test_b

    again = phase3_verdict(
        *zones,
        window_robust=body["window_robust"],
        locus_result=headline_test_b(headline, CONFIG, c_phi=LOCUS_C),
    )
    assert again.verdict.value == body["verdict"]


def test_blocks_from_another_contrast_or_with_a_gap_are_refused(setting: dict[str, Any]) -> None:
    headline = setting["prepared"].contrasts[900]
    blocks = [
        rec.run_permutation_block(headline, CONFIG, b) for b in rec.permutation_blocks(20, 10)
    ]
    other = replace(headline, events=headline.events + 1e-9)
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(blocks, contrast=other, observed_auc=0.5, config=CONFIG)
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(
            blocks[:1], contrast=headline, observed_auc=0.5, config=CONFIG
        )
    with pytest.raises(ValueError):
        rec.compose_label_permutation_p(
            blocks + blocks[:1], contrast=headline, observed_auc=0.5, config=CONFIG
        )


def test_a_contrast_round_trips_through_its_file(setting: dict[str, Any], tmp_path: Path) -> None:
    headline = setting["prepared"].contrasts[900]
    rec.save_contrast(headline, tmp_path / "c.npz")
    back = rec.load_contrast(tmp_path / "c.npz")
    assert rec.contrast_fingerprint(back) == rec.contrast_fingerprint(headline)
    assert back.echo_event_rows == headline.echo_event_rows
    np.testing.assert_array_equal(back.echo_baselines, headline.echo_baselines)
    with pytest.raises(FileExistsError):
        rec.save_contrast(headline, tmp_path / "c.npz")


def test_the_replication_set_reads_the_headline_tests_alone(setting: dict[str, Any]) -> None:
    """§7.3 reads the replication set on the headline tests only (the design's step 10)."""
    from gcpsig.supervised.phase3.driver import run_replication

    prepared = prepare_phase3(
        setting["dir"], setting["registry"], headline_only=True, **setting["common"]
    )
    assert set(prepared.contrasts) == {900} and prepared.tau_rung is None and prepared.arms == {}
    assert rec.contrast_fingerprint(prepared.contrasts[900]) == rec.contrast_fingerprint(
        setting["prepared"].contrasts[900]
    )
    with pytest.raises(ValueError):
        run_phase3(
            prepared,
            CONFIG,
            processed_dir=setting["dir"],
            index=setting["index"],
            registry=setting["registry"],
            first_day=FIRST,
            last_day=LAST,
            test_c_p={"primary": 0.5},
        )
    body = run_replication(prepared, CONFIG, test_c_p=0.5)
    assert set(body["zones"]) == {"A", "B", "C"}
    assert body["test_c"]["label_permutation_p"] == 0.5
