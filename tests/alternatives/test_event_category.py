"""§6.9.3 event-category stratification: the coding, its agreement, the split and the verdict.

Oracles, by part:

- **κ**: Cohen's own worked form on a two-by-two table computed by hand, and scikit-learn's
  ``cohen_kappa_score`` on a random coding; exactly, on the 42-event tables whose κ is 3/5 by the
  count identity worked by hand (review round 10, I4).
- **The locked coding**: §6.9.3's rule, agreement or ``unclassifiable``, on hand-built codings.
- **The split**: each category's rows picked out by hand from a contrast whose rows name their
  event.
- **The verdict**: the shared statistic's, under §6.9.3's control id.
- **The second rater and its limit**: §6.9.3's own text in ``docs/pre_registration.md``, read from
  the document.
- **The sheets' events**: the registry fixture's dates against the tuning set's span,
  1998-08-01 to 1999-12-31 (``gcpsig.config.TUNING_SET``).
"""

from __future__ import annotations

import importlib.util
import re
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from sklearn.metrics import cohen_kappa_score

from gcpsig.acquisition.registry import EventRecord, load_event_registry
from gcpsig.alternatives import event_category as ec

_REPO = Path(__file__).resolve().parents[2]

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
    assert ec.cohens_kappa(first, second) == Fraction(2, 5)
    assert ec.cohens_kappa(first, first) == 1


def test_kappa_is_scikit_learn_s_on_a_random_coding() -> None:
    rng = np.random.default_rng(1)
    labels = [B, D, S, U]
    first = {i: labels[k] for i, k in enumerate(rng.integers(0, 4, size=200))}
    second = {i: first[i] if rng.random() < 0.7 else labels[rng.integers(0, 4)] for i in first}
    expected = cohen_kappa_score([first[i] for i in first], [second[i] for i in first])
    assert ec.cohens_kappa(first, second) == pytest.approx(float(expected), rel=1e-12)


#: Review round 10, I4: two codings of 42 events, as rater-by-rater tables over (B, D, S, U), rows
#: the first rater's, by their agreements a. At n = 42, κ = (n·a − b)/(n² − b) with b = Σ n₁n₂ is
#: 3/5 exactly when 5(42a − b) = 3(1764 − b), that is b = 105a − 2646 (worked by hand). The lens's
#: 16 cells are a = 26 … 41; these 11 are the ones an exhaustive search over the four labels'
#: margins found two codings reaching (2026-12-09); for the other five it found none. Each table
#: is checked here against the identity, not taken from the search.
KAPPA_THREE_FIFTHS: dict[int, list[list[int]]] = {
    29: [[16, 0, 0, 0], [0, 9, 0, 0], [0, 0, 3, 0], [0, 0, 13, 1]],
    30: [[20, 0, 0, 0], [0, 8, 0, 0], [0, 0, 2, 0], [0, 2, 10, 0]],
    31: [[23, 0, 0, 0], [0, 8, 0, 0], [0, 0, 0, 0], [0, 2, 9, 0]],
    32: [[26, 0, 0, 0], [0, 4, 0, 0], [0, 0, 1, 0], [0, 0, 10, 1]],
    33: [[28, 0, 0, 0], [0, 5, 0, 0], [0, 0, 0, 0], [0, 2, 7, 0]],
    34: [[30, 0, 0, 0], [0, 4, 0, 0], [0, 0, 0, 0], [0, 2, 6, 0]],
    35: [[31, 0, 0, 0], [0, 4, 0, 0], [1, 0, 0, 0], [0, 5, 1, 0]],
    36: [[33, 0, 0, 0], [0, 3, 0, 0], [0, 0, 0, 0], [1, 1, 4, 0]],
    37: [[35, 0, 0, 0], [0, 2, 0, 0], [0, 0, 0, 0], [0, 5, 0, 0]],
    38: [[36, 0, 0, 0], [0, 2, 0, 1], [0, 0, 0, 0], [1, 1, 1, 0]],
    39: [[38, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 2, 0]],
}


def codings_of(table: list[list[int]]) -> tuple[dict[int, str], dict[int, str]]:
    """The two raters' codings a rater-by-rater table over (B, D, S, U) counts, events from 1."""
    pairs = [
        (row, col)
        for i, row in enumerate((B, D, S, U))
        for j, col in enumerate((B, D, S, U))
        for _ in range(table[i][j])
    ]
    first = {k: row for k, (row, _) in enumerate(pairs, start=1)}
    second = {k: col for k, (_, col) in enumerate(pairs, start=1)}
    return first, second


def _float_kappa(first: dict[int, str], second: dict[int, str]) -> float:
    """The float formula ``cohens_kappa`` computed until 2026-12-09, transcribed: the before."""
    n = len(first)
    observed = sum(first[e] == second[e] for e in first) / n
    a = {c: sum(v == c for v in first.values()) for c in (B, D, S, U)}
    b = {c: sum(v == c for v in second.values()) for c in (B, D, S, U)}
    expected = sum(a[c] * b[c] for c in a) / n**2
    return (observed - expected) / (1.0 - expected)


@pytest.mark.parametrize("agreements", sorted(KAPPA_THREE_FIFTHS))
def test_kappa_on_each_42_event_table_at_three_fifths_is_three_fifths_exactly(
    agreements: int,
) -> None:
    first, second = codings_of(KAPPA_THREE_FIFTHS[agreements])
    assert len(first) == 42 and sum(first[e] == second[e] for e in first) == agreements
    kappa = ec.cohens_kappa(first, second)
    assert isinstance(kappa, Fraction) and kappa == Fraction(3, 5) == ec.KAPPA_MIN_EXACT
    assert ec.tuning_kappa(first, second, sorted(first)) == Fraction(3, 5)
    # scikit-learn's float agrees to rounding; it is the exact value that decides (§10).
    expected = cohen_kappa_score([first[e] for e in first], [second[e] for e in first])
    assert float(kappa) == pytest.approx(float(expected), rel=1e-12)


def test_the_float_formula_read_a_reachable_three_fifths_below_the_floor() -> None:
    """Review round 10, I4, the before: the float formula put κ = 3/5 below 0.6 on the 36-agreement
    table, which two codings reach, and on the lens's (40, 1554) and (41, 1659), for which the
    search found no coding over four labels; every other table it read at 0.6 or above."""
    first, second = codings_of(KAPPA_THREE_FIFTHS[36])
    assert _float_kappa(first, second) < ec.KAPPA_MIN
    assert all(
        _float_kappa(*codings_of(t)) >= ec.KAPPA_MIN
        for a, t in KAPPA_THREE_FIFTHS.items()
        if a != 36
    )
    for a in (40, 41):
        n, b = 42, 105 * a - 2646
        assert ec.kappa_from_counts(n, a, b) == Fraction(3, 5)
        assert (a / n - b / n**2) / (1.0 - b / n**2) < ec.KAPPA_MIN


def test_kappa_from_counts_is_the_ratio_of_counts_and_refuses_one_category() -> None:
    # By hand: 10 events, 7 alike, Σ n₁n₂ = 6·5 + 4·5 = 50: (70 − 50)/(100 − 50) = 2/5.
    assert ec.kappa_from_counts(10, 7, 50) == Fraction(2, 5)
    with pytest.raises(ValueError):
        ec.kappa_from_counts(10, 10, 100)


@pytest.mark.parametrize(
    ("n", "agreements", "chance"),
    [(0, 0, 0), (-5, 3, 10), (10, -1, 50), (10, 11, 50), (10, 7, -1), (10, 7, 101)],
)
def test_kappa_from_counts_refuses_counts_no_table_gives(
    n: int, agreements: int, chance: int
) -> None:
    """Σ n₁n₂ lies in 0 to n², and the agreements in 0 to n. Until 2026-12-15 (10, 11, 50) read
    κ = 6/5 and (10, 7, 101) read 31, both above §10's floor of 0.6."""
    with pytest.raises(ValueError):
        ec.kappa_from_counts(n, agreements, chance)


def test_kappa_from_counts_reads_each_edge_of_what_a_table_gives() -> None:
    # By hand, n = 10. All alike, five in each of two categories: Σ = 50, (100 − 50)/50 = 1. None
    # alike, the same margins crossed: (0 − 50)/50 = −1. No category shared by both: Σ = 0, κ = 0.
    assert ec.kappa_from_counts(10, 10, 50) == 1
    assert ec.kappa_from_counts(10, 0, 50) == -1
    assert ec.kappa_from_counts(10, 0, 0) == 0


def test_the_exact_floor_is_the_decimal_appendix_a_writes() -> None:
    """Appendix A's inter-rater κ floor, 0.6, read as the decimal it is written as: 3/5. The float
    0.6 is below it, so the float is not the floor the comparison reads."""
    assert ec.KAPPA_MIN_EXACT == Fraction(3, 5)
    assert Fraction(ec.KAPPA_MIN) < ec.KAPPA_MIN_EXACT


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


def test_the_test_reads_the_shared_statistic_under_section_6_9_3_s_name() -> None:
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
    assert result.rejected is True


def _record(number: int, description: str, *windows: tuple[datetime, datetime]) -> EventRecord:
    return EventRecord(
        id=number,
        asterisk=False,
        description=description,
        windows=windows,
        resolution="1 sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="rejected",
        include_note="a note a rater must not see",
        include_hedged=False,
        is_excluded=True,
    )


def _utc(*parts: int) -> datetime:
    return datetime(parts[0], parts[1], parts[2], parts[3], tzinfo=timezone.utc)


def test_a_coding_sheet_carries_what_the_rubric_lets_a_rater_read_and_nothing_else() -> None:
    rows = ec.coding_sheet_rows(
        [
            _record(
                351,
                "A series",
                (_utc(2009, 1, 1, 12), _utc(2009, 1, 1, 13)),
                (_utc(2009, 1, 2, 12), _utc(2009, 1, 2, 13)),
            ),
            _record(7, "One window", (_utc(1998, 9, 1, 0), _utc(1998, 9, 1, 6))),
        ]
    )
    assert [r["event_id"] for r in rows] == ["7", "351"]
    assert list(rows[0]) == [*ec.SHEET_READ, *ec.SHEET_WRITE]
    assert ec.SHEET_READ == ("event_id", "description", "windows_utc", "recipe", "statistic")
    assert rows[1]["windows_utc"] == (
        "2009-01-01 12:00:00 to 2009-01-01 13:00:00; 2009-01-02 12:00:00 to 2009-01-02 13:00:00"
    )
    assert (rows[0]["recipe"], rows[0]["statistic"]) == (
        "Stouffer Z Meanshift",
        "Chisquare 600 df weight",
    )
    assert all(r[k] == "" for r in rows for k in ec.SHEET_WRITE)
    assert all("must not see" not in value for r in rows for value in r.values())


def test_a_returned_sheet_reads_back_and_one_left_blank_twice_coded_or_off_rubric_is_refused(
    tmp_path: Path,
) -> None:
    rows = ec.coding_sheet_rows(
        [_record(n, f"Event {n}", (_utc(2005, 1, n, 0), _utc(2005, 1, n, 1))) for n in (1, 2, 3)]
    )
    path = tmp_path / "rater_a.csv"
    codes = ["broadcast_synchronous", "diffuse_onset", "unclassifiable"]
    ec.write_coding_sheet([r | {"category": c} for r, c in zip(rows, codes, strict=True)], path)
    assert ec.read_coding_sheet(path) == dict(zip((1, 2, 3), codes, strict=True))
    for broken in (
        [
            r | {"category": c}
            for r, c in zip(rows, ["", "diffuse_onset", "unclassifiable"], strict=True)
        ],
        [r | {"category": "diffuse_onset"} for r in (rows[0], rows[0])],
        [r | {"category": "spectacle"} for r in rows],
    ):
        ec.write_coding_sheet(broken, path)
        with pytest.raises(ValueError):
            ec.read_coding_sheet(path)


_SNAPSHOT = (
    Path(__file__).resolve().parents[2] / "data" / "registry" / "pred_formal_2026-09-26.html"
)


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_the_pinned_registry_gives_a_sheet_of_its_510_planned_events() -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "study1_category_sheets.py"
    spec = importlib.util.spec_from_file_location("study1_category_sheets", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    rows, key = module.sheets(_SNAPSHOT)
    # Amendment 2026-11-14: 42 tuning and 468 main events; 15 have more than one window. The
    # sheets code events, not windows: #44 and #116, whose windows #43 and #115 read since the
    # owner's decision of 2026-12-08 (item 25 (a)), are coded, and §9.4's κ reads them as before.
    assert len(rows) == len(key) == 510
    assert {44, 116} <= set(key)
    assert sorted(set(key.values())) == ["main", "tuning"]
    assert sum(v == "tuning" for v in key.values()) == 42
    assert sum(";" in r["windows_utc"] for r in rows) == 15


def _section_6_9_3() -> str:
    text = (_REPO / "docs" / "pre_registration.md").read_text(encoding="utf-8")
    start = text.index("#### 6.9.3 ")
    return text[start : text.index("#### 6.9.4 ", start)]


def test_the_second_rater_is_the_model_section_6_9_3_names() -> None:
    assert f"a language model, Claude (`{ec.SECOND_RATER_MODEL}`)" in _section_6_9_3()


def test_the_limit_stated_beside_kappa_is_section_6_9_3_s_own_two_sentences() -> None:
    """§6.9.3 has the report state the limit beside κ: that the second rater's blindness to
    outcomes cannot be established, and that a disagreement resolves to unclassifiable. Each of the
    statement's two sentences is §6.9.3's, read with the text's backticks dropped; the second
    stops where §6.9.3 goes on to say the report states it."""
    section = _section_6_9_3().replace("`", "")
    sentences = re.split(r"(?<=\.) ", ec.SECOND_RATER_LIMIT)
    assert len(sentences) == 2
    assert sentences[0].startswith("Its blindness to outcomes cannot be established")
    assert sentences[1].startswith("A disagreement resolves to unclassifiable")
    for sentence in sentences:
        assert sentence.removesuffix(".") in section


def test_the_sheets_list_every_planned_event_by_the_set_its_date_falls_in() -> None:
    """The fixture's events 1 to 18 are dated 1998, inside the tuning set; 48 on are 2000 or
    later. Every one is planned, so every one is on the sheet."""
    registry = load_event_registry(_REPO / "tests" / "fixtures" / "registry_sample.html")
    assert [e.id for e in registry.events] == [1, 2, 10, 17, 18, 48, 51, 149, 210, 251, 340]
    assert ec.sheet_sets(registry) == {
        **dict.fromkeys((1, 2, 10, 17, 18), "tuning"),
        **dict.fromkeys((48, 51, 149, 210, 251, 340), "main"),
    }
