"""§9.3's block bootstrap and the top-``k`` enrichment test are retired, and their code is gone.

Amendment 2026-09-25 (fifth entry) replaced §6.6's top-500 count with the event-aggregated test and
retired §9.3's block bootstrap with it. The code survived as an exported, tested API: the module said
it would stay until its last callers moved to the aggregate test. Once they had, nothing in `src/`
called it, and it was removed on 2026-10-08 (amendment 2026-10-08, fifth entry). Test E took the same
shape after its own removal (``tests/supervised/test_no_experimenter_statistic.py``).

These tests pin that neither the names nor the retired rule's configuration hook come back, so
restoring either fails here and has to be argued against the amendment (registry:
``s1-topk-enrichment-retired``).
"""

from __future__ import annotations

from pathlib import Path

import gcpsig.anomaly
import gcpsig.anomaly.enrichment as enrichment

#: The removed public API, under the names it was exported by until 2026-10-08.
_RETIRED = (
    "BLOCK_LENGTH_CAP_SECONDS",
    "BOOTSTRAP_P_THRESHOLD",
    "EVENT_ODDS_RATIO_THRESHOLD",
    "N_BOOTSTRAP_RESAMPLES",
    "TOP_K_WINDOWS",
    "CalibrationPendingError",
    "EnrichmentObservation",
    "EnrichmentVerdict",
    "VerdictZone",
    "bootstrap_enrichment_null",
    "compute_base_rate",
    "compute_enrichment_observation",
    "compute_enrichment_verdict",
    "count_event_overlaps",
    "event_odds_ratio",
    "select_top_k",
    "write_enrichment_verdict",
)

_SRC = Path(__file__).resolve().parents[2] / "src" / "gcpsig"


def test_the_retired_names_are_gone_from_the_module_and_the_package() -> None:
    for name in _RETIRED:
        assert not hasattr(enrichment, name), name
        assert name not in enrichment.__all__, name
        assert name not in gcpsig.anomaly.__all__, name
        assert not hasattr(gcpsig.anomaly, name), name


def test_the_live_test_is_still_there() -> None:
    """Positive control: the module still exports the §6.6 test that replaced the retired one."""
    assert callable(enrichment.aggregate_enrichment)
    assert "aggregate_enrichment" in enrichment.__all__


def test_nothing_reads_the_retired_block_length_key() -> None:
    """§9.3's block length was read from ``registered.yaml`` under ``block_length_seconds``.

    With §9.3 retired that key is never written, so any reader of it guards against nothing. The
    removed reader held the key as a string in a tuple, which is what this scan looks for.
    """
    files = sorted(_SRC.rglob("*.py"))
    assert files, f"no Python sources under {_SRC}: the scan would pass vacuously"
    readers = [p for p in files if "block_length_seconds" in p.read_text(encoding="utf-8")]
    assert readers == []
