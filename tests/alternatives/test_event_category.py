"""§6.9.3 event-category stratification: the coding, its agreement, the split and the verdict.

Oracles, by part:

- **κ**: Cohen's own worked form on a two-by-two table computed by hand, and scikit-learn's
  ``cohen_kappa_score`` on a random coding.
- **The locked coding**: §6.9.3's rule, agreement or ``unclassifiable``, on hand-built codings.
- **The split**: each category's rows picked out by hand from a contrast whose rows name their
  event.
- **The verdict**: the shared statistic's, under §6.9.3's control id.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import cohen_kappa_score

from gcpsig.alternatives import event_category as ec

B, D, S, U = "broadcast_synchronous", "diffuse_onset", "scheduled_low_broadcast", "unclassifiable"


def test_the_categories_and_the_kappa_bar_are_section_6_9_3_s() -> None:
    assert ec.CONTROL_ID == "§6.9.3"
    assert ec.CATEGORIES == (B, D, S) and ec.UNCLASSIFIABLE == U
    assert ec.KAPPA_MIN == 0.6


def test_the_locked_coding_keeps_agreement_and_defaults_disagreement_to_unclassifiable() -> None:
    first = {1: B, 2: D, 3: S, 4: U, 5: B}
    second = {1: B, 2: S, 3: S, 4: U, 5: U}
    assert ec.reconcile(first, second) == {1: B, 2: U, 3: S, 4: U, 5: U}


def test_kappa_is_cohen_s_on_a_table_worked_by_hand() -> None:
    # Of 10 events both say B on 4 and D on 3; the first says B and the second D on 2, the
    # reverse on 1. p_o = 0.7; the first says B 6 times and the second 5, so
    # p_e = 0.6 * 0.5 + 0.4 * 0.5 = 0.5, and κ = (0.7 − 0.5) / 0.5 = 0.4.
    first = dict(enumerate([B] * 4 + [D] * 3 + [B] * 2 + [D]))
    second = dict(enumerate([B] * 4 + [D] * 3 + [D] * 2 + [B]))
    assert ec.cohens_kappa(first, second) == pytest.approx(0.4)
    assert ec.cohens_kappa(first, first) == 1.0


def test_kappa_is_scikit_learn_s_on_a_random_coding() -> None:
    rng = np.random.default_rng(1)
    labels = [B, D, S, U]
    first = {i: labels[k] for i, k in enumerate(rng.integers(0, 4, size=200))}
    second = {i: first[i] if rng.random() < 0.7 else labels[rng.integers(0, 4)] for i in first}
    expected = cohen_kappa_score([first[i] for i in first], [second[i] for i in first])
    assert ec.cohens_kappa(first, second) == pytest.approx(float(expected), rel=1e-12)


def test_codings_that_cannot_be_compared_are_refused() -> None:
    with pytest.raises(ValueError):
        ec.cohens_kappa({1: B, 2: D}, {1: B})
    with pytest.raises(ValueError):
        ec.cohens_kappa({}, {})
    with pytest.raises(ValueError):
        ec.cohens_kappa({1: B, 2: "sport"}, {1: B, 2: D})
    with pytest.raises(ValueError):
        ec.cohens_kappa({1: B, 2: B}, {1: B, 2: B})  # one category each: κ is 0 / 0
    with pytest.raises(ValueError):
        ec.reconcile({1: B}, {2: B})
    with pytest.raises(ValueError):
        ec.reconcile({1: B}, {1: "sport"})


def _contrast() -> tuple[list[int], list[int], np.ndarray, np.ndarray, dict[int, str]]:
    event_ids = [11, 12, 13, 14, 15, 16]
    owners = [11, 11, 12, 13, 13, 14, 15, 16, 16]
    # Each row's first coordinate names its event, so a split can be read back.
    events = np.asarray([[float(e), 1.0] for e in event_ids])
    baselines = np.asarray([[float(e), 2.0] for e in owners])
    coding = {11: B, 12: D, 13: B, 14: U, 15: S, 16: D, 99: B}
    return event_ids, owners, events, baselines, coding


def test_each_category_s_contrast_holds_its_events_rows_and_their_baselines() -> None:
    event_ids, owners, events, baselines, coding = _contrast()
    contrasts, counts = ec.category_contrasts(event_ids, owners, events, baselines, coding)
    assert [c.name for c in contrasts] == [B, D, S]
    broadcast, diffuse, scheduled = contrasts
    assert broadcast.event_ids == (11, 13) and broadcast.baseline_event_ids == (11, 11, 13, 13)
    assert broadcast.events[:, 0].tolist() == [11.0, 13.0]
    assert broadcast.baselines[:, 0].tolist() == [11.0, 11.0, 13.0, 13.0]
    assert diffuse.event_ids == (12, 16) and diffuse.baseline_event_ids == (12, 16, 16)
    assert scheduled.event_ids == (15,) and scheduled.baseline_event_ids == (15,)
    # Event 14 is unclassifiable: in no contrast, and counted. Event 99 is not in the contrast.
    assert counts == {B: 2, D: 2, S: 1, U: 1}
    assert 14 not in {e for c in contrasts for e in c.event_ids + c.baseline_event_ids}


def test_an_event_with_no_category_or_a_category_section_6_9_3_lacks_is_refused() -> None:
    event_ids, owners, events, baselines, coding = _contrast()
    with pytest.raises(ValueError):
        ec.category_contrasts(
            event_ids, owners, events, baselines, {k: v for k, v in coding.items() if k != 12}
        )
    with pytest.raises(ValueError):
        ec.category_contrasts(event_ids, owners, events, baselines, {**coding, 12: "sport"})


def test_the_test_reads_the_shared_statistic_under_section_6_9_3_s_name(tmp_path: Path) -> None:
    rng = np.random.default_rng(5)
    event_ids = list(range(120))
    owners = [e for e in event_ids for _ in range(2)]
    coding = {e: (B, D, S, U)[e % 4] for e in event_ids}
    events = rng.standard_normal((120, 20))
    events[[e for e in event_ids if coding[e] == B]] += 1.0
    baselines = rng.standard_normal((240, 20))
    contrasts, counts = ec.category_contrasts(event_ids, owners, events, baselines, coding)
    assert counts == {B: 30, D: 30, S: 30, U: 30}
    result = ec.run_event_category_test(
        contrasts, event_ids, depth=2, c_phi=0.5, seed=2, n_boot=300
    )
    assert result.control_id == "§6.9.3" and result.verdict == "consistent"
    assert {(p.first, p.second): p.status for p in result.pairs} == {
        (B, D): "consistent",
        (B, S): "consistent",
        (D, S): "not_supported",
    }
    path = tmp_path / "event_category.json"
    ec.write_event_category_verdict(
        result, path, git_commit="abcd", timestamp=datetime(2026, 11, 20, tzinfo=timezone.utc)
    )
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert loaded["control_id"] == "§6.9.3" and loaded["result"]["rejected"] is True
    with pytest.raises(ValueError):
        ec.write_event_category_verdict(replace(result, control_id="§6.9.1"), tmp_path / "v.json")
