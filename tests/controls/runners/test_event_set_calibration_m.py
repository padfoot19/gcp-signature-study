"""§6.8.7's M is the main set Test A reads: the typed constant, held to the planner.

The owner's decision of 2026-12-08 on item 20 (a) (amendment 2026-12-08, twenty-ninth entry):
"§6.8.7's M becomes 467, the main-set windows Test A reads at the headline T = 900 s: every event of
the 2026-09-26 snapshot that §4.3 places in the main set, whatever its Include column says; a window
two events register identically read once." ``DEFAULT_M_EVENTS`` is typed, so the lock-in gate can
audit a verdict's M without reading a file; this holds it to the windows Test A's own entry point
plans (``prepare_phase3`` reads ``plan_event_windows(registry).of("main", T)``) on the pinned
snapshot, so a change to the planner or to the snapshot that moves Test A's set moves this test, not
the constant silently. The oracle is the planner on the snapshot, not the constant; the typed 467 is
the decision's, checked against it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.controls.runners import aggregator
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
)
from gcpsig.eventset.plan import plan_event_windows
from gcpsig.supervised.phase3.run import HEADLINE_T

_SNAPSHOT = (
    Path(__file__).resolve().parents[3] / "data" / "registry" / "pred_formal_2026-09-26.html"
)


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_m_is_the_main_set_windows_test_a_reads_on_the_pinned_registry() -> None:
    plan = plan_event_windows(load_event_registry(_SNAPSHOT))
    read = plan.of("main", HEADLINE_T)
    assert DEFAULT_M_EVENTS == len(read) == 467
    # The Include column does not enter it: the two events GCP rejects whose windows Test A reads
    # are in it, and the 465 accepted events are Phase 4's calendar, not this.
    assert sum(w.include_rejected for w in read) == 2
    assert len(plan.event_ids("main", HEADLINE_T)) == 468


def test_the_gate_audits_a_calibration_verdict_at_this_m() -> None:
    """The gate's registered defaults for §6.8.7's verdict carry the constant, so a verdict at 465
    or 450 is refused (``test_aggregator.py``'s ``TestExactM`` drives the refusal)."""
    defaults = aggregator.PREREGISTERED_DEFAULTS[aggregator.EVENT_SET_CONTROL_ID]
    assert defaults["m_events"] == DEFAULT_M_EVENTS == 467
    assert DEFAULT_N_BASELINE_PER_EVENT == 10
