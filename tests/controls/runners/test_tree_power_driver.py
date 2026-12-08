"""The tree-under-effect measurement's driver: its placement, draws, gate, reading and records.

Oracles, by part:

- **Placement and profiles**: §6.4's and §5.3's arithmetic, worked by hand here.
- **Draws and features**: production's generator and the set-level engine on the same seeds.
- **A replicate**: production's public Test A on windows rebuilt from the seed layout, and
  constructions whose answer is known (an effect inside the analysed window reads null once the
  window is shifted off it).
- **The gate**: §6.8.6's rule on constructions whose answer is known.
- **The reading**: §7.2's table and §7.4's outcomes, worked by hand on hand-built rows.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.config import RNG_SEED
from gcpsig.controls.genuineness import (
    GateVerdict,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
)
from gcpsig.controls.runners import event_set_calibration as esc
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.controls.runners.power_sweep import (
    _generate_window_trial_sums,
    _windows_from_trial_sums,
)
from gcpsig.controls.synthetic import InterEggCorrelationGenerator
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.features import stack_window_features
from gcpsig.paths.transforms import z_score
from gcpsig.paths.window import Window
from gcpsig.supervised import test_d as production_test_d
from gcpsig.supervised.test_a import run_test_a_on_features

_ROOT = Path(__file__).parents[3]
_PATH = _ROOT / "scripts" / "study1_tree_power.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("study1_tree_power", _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_tree_power"] = module  # dataclass annotations are read through it
    spec.loader.exec_module(module)
    return module


driver = _load()

#: Twelve eggs make a single egg admissible (1/12 ≤ 10%); depth 5 is the one §7.6 reads.
TINY = driver.Geometry(m_events=12, n_baseline_per_event=3, n_eggs=12, T_seconds=60, B=300)
#: Effects strong enough that Test A rejects at this size, one cell a shape.
STRONG = (
    ("null", "null", 0.0),
    ("window", "window", 30.0),
    ("event", "event", 60.0),
    ("span", "span", 30.0),
)
T0 = pd.Timestamp("2003-06-01T12:00:00", tz="UTC")
FLOOR_P = 1.0 / (TINY.B + 1)


def _calendar(n: int = 14) -> list[EventWindow]:
    """Events 200 days apart, registered for 30 s, 10 min, 2 h and 24 h in turn."""
    lengths = (30, 600, 7_200, 86_400)
    return [
        EventWindow(
            event_id=i,
            start=T0 + pd.Timedelta(days=200 * i),
            end=T0 + pd.Timedelta(days=200 * i, seconds=lengths[i % 4]),
        )
        for i in range(n)
    ]


PROFILES = driver.event_profiles(_calendar(), TINY)


@pytest.fixture
def no_test_c(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    """Stand a recorder in for Test C, whose nested CV costs seconds a call."""
    calls: list[tuple[int, int]] = []

    def fake(x: Any, y: Any, *, depth: int, seed: int) -> SimpleNamespace:
        calls.append((x.shape[0], y.shape[0]))
        return SimpleNamespace(full_signature_auc=0.75)

    monkeypatch.setattr(driver, "run_test_c_on_features", fake)
    return calls


# --- placement -----------------------------------------------------------------------------------


def test_the_perturbed_windows_sit_where_section_6_4_puts_them() -> None:
    """Oracle: §6.4 by hand. A start shift moves the 900-s window, which starts 1,800 s into the
    span; a duration change keeps the centre, starting ⌊900/2⌋ − ⌊T′/2⌋ after the window does."""
    assert driver.perturbed_spans(driver.REGISTERED) == {
        "start-1800s": (0, 900),
        "start-900s": (900, 900),
        "start-300s": (1_500, 900),
        "start-60s": (1_740, 900),
        "start+60s": (1_860, 900),
        "start+300s": (2_100, 900),
        "start+900s": (2_700, 900),
        "start+1800s": (3_600, 900),
        "duration*0.5": (1_800 + 450 - 225, 450),
        "duration*0.75": (1_800 + 450 - 337, 675),
        "duration*1.25": (1_800 + 450 - 562, 1_125),
        "duration*1.5": (1_800 + 450 - 675, 1_350),
    }


def test_the_perturbations_are_production_s_twelve_and_stay_inside_the_span() -> None:
    spans = driver.perturbed_spans(driver.REGISTERED)
    assert tuple(spans) == production_test_d.PERTURBATION_LABELS
    assert len(spans) == 12
    assert driver.REGISTERED.span_seconds == 4_500
    assert all(0 <= first and first + n <= 4_500 for first, n in spans.values())


def test_a_duration_the_sub_path_scale_does_not_divide_is_refused() -> None:
    """T = 70 s halves to 35 s, which τ_s = 3 does not divide."""
    with pytest.raises(ValueError):
        driver.perturbed_spans(replace(TINY, T_seconds=70))


# --- profiles ------------------------------------------------------------------------------------


def _one(windows: list[tuple[int, int]], geometry: Any = driver.REGISTERED) -> Any:
    """The profile of one event whose windows are ``(offset from T0, length)`` in seconds."""
    calendar = [
        EventWindow(
            event_id=7,
            start=T0 + pd.Timedelta(seconds=a),
            end=T0 + pd.Timedelta(seconds=a + n),
        )
        for a, n in windows
    ]
    (profile,) = driver.event_profiles(calendar, replace(geometry, m_events=1))
    return profile


def test_a_long_event_fills_the_span() -> None:
    """Six hours: the 900-s window is its central 900 s, and the span lies inside it."""
    profile = _one([(0, 21_600)])
    assert profile.registered_seconds == 21_600
    assert profile.segments == ((0, 4_500),)
    assert profile.year == 2003


def test_a_short_event_sits_at_the_centre_of_its_window() -> None:
    """Sixty seconds: §5.3 starts the T-window ⌊60/2⌋ − 450 s after the event, 1,800 s into the
    span, so the event runs from second 1,800 + 450 − 30."""
    assert _one([(0, 60)]).segments == ((2_220, 2_280),)


def test_an_event_with_two_windows_is_centred_on_the_one_holding_its_median_second() -> None:
    """A 100-s window, then a 1,000-s window 1,500 s after the first starts: S = 1,100, and the
    550th second is in the second. Its T-window starts 500 − 450 s into it, the span 1,800 s
    earlier, so the second window is [1,750, 2,750) and the first [250, 350)."""
    profile = _one([(0, 100), (1_500, 1_000)])
    assert profile.registered_seconds == 1_100
    assert profile.segments == ((250, 350), (1_750, 2_750))


def test_the_year_is_the_t_window_s() -> None:
    """A 30-s event at midnight on 1 January has a 900-s window starting in the old year."""
    start = pd.Timestamp("2004-01-01T00:00:00", tz="UTC")
    calendar = [EventWindow(event_id=1, start=start, end=start + pd.Timedelta(seconds=30))]
    (profile,) = driver.event_profiles(calendar, replace(driver.REGISTERED, m_events=1))
    assert profile.year == 2003


def test_the_events_are_a_seeded_draw_without_replacement_in_calendar_order() -> None:
    ids = [p.event_id for p in PROFILES]
    assert len(ids) == len(set(ids)) == TINY.m_events
    assert ids == sorted(ids) and set(ids) < set(range(14))
    assert [p.event_id for p in driver.event_profiles(_calendar(), TINY)] == ids
    assert [p.event_id for p in driver.event_profiles(_calendar(), TINY, seed=5)] != ids


def test_a_calendar_short_of_the_geometry_is_refused() -> None:
    with pytest.raises(ValueError):
        driver.event_profiles(_calendar(11), TINY)


# --- the correlation at each second --------------------------------------------------------------


def test_the_window_shape_is_rho_w_in_the_analysed_window_and_nothing_elsewhere() -> None:
    """Oracle: §6.8.7, ρ_w = Z₀ / ((N − 1)·√(T/2)) = 0.334 / (29·√450) at N = 30, T = 900 s."""
    rho = driver.rho_profile("window", 2.0, _one([(0, 21_600)]), driver.REGISTERED)
    assert rho.shape == (4_500,)
    assert rho[1_800:2_700] == pytest.approx(2.0 * 0.334 / (29 * 450**0.5), rel=1e-12)
    assert not rho[:1_800].any() and not rho[2_700:].any()


def test_the_span_shape_is_rho_w_at_every_second_and_the_null_is_zero() -> None:
    profile = _one([(0, 21_600)])
    assert driver.rho_profile("span", 1.5, profile, driver.REGISTERED) == pytest.approx(
        1.5 * 0.334 / (29 * 450**0.5), rel=1e-12
    )
    assert not driver.rho_profile("null", 0.0, profile, driver.REGISTERED).any()


@pytest.mark.parametrize("seconds", [60, 900, 21_600, 86_400])
def test_the_event_shape_spreads_the_claimed_z_over_the_registered_seconds(seconds: int) -> None:
    """Purpose, by §6.8.7's relation Z_E ≈ (N − 1)·r̄·√(T₀/2): the event's own Z is Z₀ = 0.334
    whatever its length, and nothing is injected outside its registered seconds."""
    profile = _one([(0, seconds)])
    rho = driver.rho_profile("event", 1.0, profile, driver.REGISTERED)
    inside = np.zeros(4_500, dtype=bool)
    for first, end in profile.segments:
        inside[first:end] = True
    assert not rho[~inside].any()
    assert 29 * rho[inside] * (seconds / 2) ** 0.5 == pytest.approx(0.334, rel=1e-12)


def test_an_unknown_shape_is_refused() -> None:
    with pytest.raises(ValueError):
        driver.rho_profile("burst", 1.0, PROFILES[0], TINY)


def test_the_edge_shape_packs_the_window_shape_s_total_into_the_window_s_first_minute() -> None:
    """Oracle: by hand. At T = 900 s, ρ_w·900/60 = 15 ρ_w on seconds 1,800 to 1,859 of the span,
    the analysed window's first minute, and nothing elsewhere: the window shape's total."""
    profile = _one([(0, 21_600)])
    rho = driver.rho_profile("edge", 3.0, profile, driver.REGISTERED)
    assert rho[1_800:1_860] == pytest.approx(3.0 * 15 * 0.334 / (29 * 450**0.5), rel=1e-12)
    assert not rho[:1_800].any() and not rho[1_860:].any()
    window = driver.rho_profile("window", 3.0, profile, driver.REGISTERED)
    assert rho.sum() == pytest.approx(window.sum(), rel=1e-12)


def test_an_edge_longer_than_the_window_is_refused() -> None:
    with pytest.raises(ValueError):
        driver.rho_profile("edge", 1.0, PROFILES[0], replace(TINY, T_seconds=30))
    with pytest.raises(ValueError):
        driver.rho_profile("lead_300", 1.0, PROFILES[0], replace(TINY, T_seconds=180))


def test_the_trail_shape_packs_the_total_into_the_window_s_last_minute() -> None:
    """Oracle: by hand. At T = 900 s the window is seconds 1,800 to 2,699 of the span, so its last
    minute is 2,640 to 2,699, at 15 ρ_w a multiple, and nothing elsewhere."""
    profile = _one([(0, 21_600)])
    rho = driver.rho_profile("trail", 3.0, profile, driver.REGISTERED)
    assert rho[2_640:2_700] == pytest.approx(3.0 * 15 * 0.334 / (29 * 450**0.5), rel=1e-12)
    assert not rho[:2_640].any() and not rho[2_700:].any()
    window = driver.rho_profile("window", 3.0, profile, driver.REGISTERED)
    assert rho.sum() == pytest.approx(window.sum(), rel=1e-12)


@pytest.mark.parametrize(
    ("shape", "seconds"), [("lead_120", 120), ("lead_180", 180), ("lead_300", 300)]
)
def test_a_wider_lead_fills_the_window_s_first_seconds_at_the_window_shape_s_total(
    shape: str, seconds: int
) -> None:
    """Oracle: by hand. The first ``seconds`` of the window, 1,800 onward, at ρ_w·900/seconds a
    multiple: 7.5, 5 and 3 ρ_w."""
    profile = _one([(0, 21_600)])
    rho = driver.rho_profile(shape, 2.0, profile, driver.REGISTERED)
    level = 2.0 * (900 / seconds) * 0.334 / (29 * 450**0.5)
    assert rho[1_800 : 1_800 + seconds] == pytest.approx(level, rel=1e-12)
    assert not rho[:1_800].any() and not rho[1_800 + seconds :].any()
    window = driver.rho_profile("window", 2.0, profile, driver.REGISTERED)
    assert rho.sum() == pytest.approx(window.sum(), rel=1e-12)


# --- draws ---------------------------------------------------------------------------------------


def test_at_a_constant_rho_the_draw_is_generator_ii_s_bit_for_bit() -> None:
    """Oracle: production's ``InterEggCorrelationGenerator`` at the same seed."""
    ours = driver.event_span(np.full(500, 0.3), 7, seed=11)
    theirs = InterEggCorrelationGenerator(rho=0.3).generate(500, 7, seed=11)
    assert ours.dtype == theirs.dtype
    np.testing.assert_array_equal(ours, theirs)


def test_the_correlation_follows_the_second() -> None:
    """ρ = 0.8 in the first half and 0 in the second: the eggs' mean pairwise correlation is 0.8
    there and 0 here (20,000 seconds a half; a draw that ignored the profile reads one value)."""
    rho = np.r_[np.full(20_000, 0.8), np.zeros(20_000)]
    sums = driver.event_span(rho, 6, seed=3).astype(np.float64)

    def mean_pairwise(block: Any) -> float:
        c = np.corrcoef(block.T)
        return float(c[np.triu_indices(6, 1)].mean())

    assert mean_pairwise(sums[:20_000]) == pytest.approx(0.8, abs=0.02)
    assert mean_pairwise(sums[20_000:]) == pytest.approx(0.0, abs=0.02)


def test_the_null_cell_s_events_are_the_engine_s_binomial_null() -> None:
    """Oracle: the engine's null draw of one 3,660-s window on each event's child seed."""
    seq = np.random.SeedSequence(5)
    ours = driver.event_spans("null", 0.0, PROFILES, TINY, seq)
    children = np.random.SeedSequence(5).spawn(len(PROFILES))
    for i, child in enumerate(children):
        theirs = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=0.0,
            n_paths=1,
            T_seconds=TINY.span_seconds,
            n_eggs_per_window=TINY.n_eggs,
            seed_seq=child,
        )[:, 0, :]
        np.testing.assert_array_equal(ours[i], theirs)
    assert np.array_equal(ours, np.round(ours))  # binomial counts


def test_an_effect_cell_s_events_follow_the_seed() -> None:
    a = driver.event_spans("span", 30.0, PROFILES, TINY, np.random.SeedSequence(5))
    b = driver.event_spans("span", 30.0, PROFILES, TINY, np.random.SeedSequence(5))
    c = driver.event_spans("span", 30.0, PROFILES, TINY, np.random.SeedSequence(6))
    assert a.shape == (TINY.m_events, TINY.span_seconds, TINY.n_eggs)
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a, c)


def test_the_features_are_the_engine_s_on_the_same_windows() -> None:
    """Oracle: ``_simulate_group``, which draws each window on its child seed and reads the §5.1
    feature and the Phase-5 triple. Seven windows in chunks of three exercise the chunking."""
    geometry = replace(TINY, chunk_size=3)
    theirs_x, theirs_t, _ = esc._simulate_group(
        rho=0.2,
        n_windows=7,
        T_seconds=60,
        n_eggs=12,
        depth=5,
        seed_seq=np.random.SeedSequence(9),
        chunk_size=500,
        with_triples=True,
        sub_window_tau=3,
    )
    sums = np.stack(
        [
            _generate_window_trial_sums(
                injection="inter_egg_correlation",
                magnitude=0.2,
                n_paths=1,
                T_seconds=60,
                n_eggs_per_window=12,
                seed_seq=child,
            )[:, 0, :]
            for child in np.random.SeedSequence(9).spawn(7)
        ]
    )
    ours_x, ours_t = driver.window_features(sums, geometry, with_triples=True)
    np.testing.assert_array_equal(ours_x, theirs_x)
    assert ours_t is not None and theirs_t is not None
    np.testing.assert_array_equal(ours_t, theirs_t)
    assert driver.window_features(sums, geometry, with_triples=False)[1] is None


# --- a replicate ---------------------------------------------------------------------------------


def _row(cell: int, replicate: int = 0) -> dict[str, Any]:
    row: dict[str, Any] = driver.run_replicate(
        cell, replicate, profiles=PROFILES, geometry=TINY, cells=STRONG
    )
    return row


def _children(cell: int, replicate: int = 0) -> list[np.random.SeedSequence]:
    """The seed layout the module documents: six fixed children, then two a perturbation."""
    return np.random.SeedSequence([driver.SEED, cell, replicate]).spawn(6 + 2 * 12)


def test_the_unperturbed_contrast_is_test_a_on_the_analysed_window(
    no_test_c: list[tuple[int, int]],
) -> None:
    """Oracle: production's public Test A on windows rebuilt here. The events' analysed window is
    seconds 1,800 to 1,860 of their spans, and the baselines are the engine's null group."""
    row = _row(3)
    seqs = _children(3)
    events = driver.event_spans("span", 30.0, PROFILES, TINY, seqs[0])
    windows = _windows_from_trial_sums(
        np.ascontiguousarray(events[:, 1_800:1_860].transpose(1, 0, 2))
    )
    x = stack_window_features(windows, tau=3, depth=5)
    y, _, _ = esc._simulate_group(
        rho=0.0,
        n_windows=36,
        T_seconds=60,
        n_eggs=12,
        depth=5,
        seed_seq=seqs[1],
        chunk_size=500,
        with_triples=False,
        sub_window_tau=3,
    )
    reference = run_test_a_on_features(
        x,
        y,
        depth=5,
        T_seconds=60,
        c_phi=0.5,
        kernel="linear",
        B=TINY.B,
        seed=int(seqs[2].generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason="a unit test's small geometry",
    )
    assert row["test_a_mmd"] == pytest.approx(reference.mmd_squared, rel=1e-9)
    assert row["test_a_p"] == pytest.approx(reference.p_value, abs=2.0 / (TINY.B + 1))


def test_an_effect_inside_the_analysed_window_is_gone_once_the_window_is_shifted_off_it(
    no_test_c: list[tuple[int, int]],
) -> None:
    """The construction's answer is known. At T = 60 s every start shift moves the window wholly
    off the analysed one, where the ``window`` shape injects nothing; the four duration changes
    keep its centre. A slice cut from the wrong seconds fails one half or the other."""
    row = _row(1)
    assert row["test_a_p"] == FLOOR_P
    shifts = [p for label, (p, _) in row["test_d"].items() if label.startswith("start")]
    durations = [p for label, (p, _) in row["test_d"].items() if label.startswith("duration")]
    assert len(shifts) == 8 and len(durations) == 4
    assert min(shifts) > 0.05
    assert durations == [FLOOR_P] * 4
    assert not driver.is_robust(row)


def test_an_effect_at_every_second_holds_under_all_twelve(
    no_test_c: list[tuple[int, int]],
) -> None:
    row = _row(3)
    assert [p for p, _ in row["test_d"].values()] == [FLOOR_P] * 12
    assert driver.is_robust(row)


def test_a_one_minute_shift_removes_the_edge_and_only_a_third_of_the_window_shape(
    no_test_c: list[tuple[int, int]],
) -> None:
    """The construction's answer is known. At T = 180 s the edge is the window's first 60 s: a
    start 60 s earlier keeps all of it, and one 60 s later, or any larger shift, none. The window
    shape at the same total loses a third of its seconds to the same shift, so its MMD² keeps
    about (2/3)². An edge drawn at the window's end, or over all of it, fails one line or other."""
    geometry = replace(TINY, T_seconds=180)
    profiles = driver.event_profiles(_calendar(), geometry)
    cells = (("edge", "edge", 30.0), ("window", "window", 30.0))
    edge, window = (
        driver.run_replicate(cell, 0, profiles=profiles, geometry=geometry, cells=cells)
        for cell in (0, 1)
    )
    assert edge["test_a_p"] == window["test_a_p"] == FLOOR_P
    kept = {label: mmd / edge["test_a_mmd"] for label, (_, mmd) in edge["test_d"].items()}
    assert kept["start-60s"] > 0.5
    gone = [label for label in kept if label.startswith("start") and label != "start-60s"]
    assert len(gone) == 7 and max(abs(kept[label]) for label in gone) < 0.15
    assert 0.2 < window["test_d"]["start+60s"][1] / window["test_a_mmd"] < 0.8


def test_a_one_minute_shift_removes_the_trailing_edge_the_other_way(
    no_test_c: list[tuple[int, int]],
) -> None:
    """The mirror of the test above. At T = 180 s the trailing edge is the window's last 60 s: a
    start 60 s later keeps all of it, and one 60 s earlier, or any larger shift, none. An edge
    drawn at the window's start fails both lines."""
    geometry = replace(TINY, T_seconds=180)
    profiles = driver.event_profiles(_calendar(), geometry)
    cells = (("trail", "trail", 30.0),)
    trail = driver.run_replicate(0, 0, profiles=profiles, geometry=geometry, cells=cells)
    assert trail["test_a_p"] == FLOOR_P
    kept = {label: mmd / trail["test_a_mmd"] for label, (_, mmd) in trail["test_d"].items()}
    assert kept["start+60s"] > 0.5
    gone = [label for label in kept if label.startswith("start") and label != "start+60s"]
    assert len(gone) == 7 and max(abs(kept[label]) for label in gone) < 0.15


def test_every_contrast_draws_baselines_of_its_own_and_of_its_own_duration(
    no_test_c: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """§6.4: a perturbed window's baselines are freshly matched and share its duration. Oracle:
    the durations §6.4 gives at T = 60 s, by hand, and thirteen distinct seed children."""
    calls: list[tuple[int, tuple[int, ...]]] = []
    real = driver.baselines

    def spy(geometry: Any, duration: int, seed_seq: Any, *, with_triples: bool) -> Any:
        calls.append((duration, tuple(seed_seq.spawn_key)))
        return real(geometry, duration, seed_seq, with_triples=with_triples)

    monkeypatch.setattr(driver, "baselines", spy)
    _row(3)
    assert [duration for duration, _ in calls] == [60] + [60] * 8 + [30, 45, 75, 90]
    assert len({key for _, key in calls}) == 13


def test_the_replicate_s_gate_reads_section_9_2_s_floor(
    no_test_c: list[tuple[int, int]],
) -> None:
    assert _row(3)["gate"]["es_floor"] == driver.EFFECT_THRESHOLD == 2.587e-4


def test_the_locus_readout_does_not_depend_on_the_permutation_count() -> None:
    """The driver reads §7.6 from Test B at 20 permutations. Oracle: production Test B at 200 on
    the same features, whose observed shares must be the same numbers."""
    x, y, _ = _gate_inputs(rho=0.5)
    reads = [
        driver.run_test_b_on_features(
            x,
            y,
            depth=5,
            T_seconds=60,
            c_phi=0.5,
            B=count,
            seed=3,
            tau=3,
            exploratory_reason="a unit test reading observed shares",
        )
        for count in (driver.LOCUS_B, 200)
    ]
    few, many = reads
    assert few.level_share == many.level_share
    assert (few.odd_share, few.persistence_share) == (many.odd_share, many.persistence_share)
    assert driver.classify_level_locus(few) is driver.classify_level_locus(many)


def test_test_d_the_gate_and_the_locus_run_exactly_where_test_a_rejects(
    no_test_c: list[tuple[int, int]],
) -> None:
    null, effect = _row(0), _row(3)
    assert null["test_a_p"] >= driver.ALPHA
    assert (null["test_d"], null["gate"], null["locus"]) == (None, None, None)
    assert effect["test_a_p"] < driver.ALPHA
    assert set(effect["test_d"]) == set(production_test_d.PERTURBATION_LABELS)
    assert effect["gate"]["verdict"] in {v.value for v in GateVerdict}
    assert effect["locus"]["locus"] in {"correlation", "directional", "neither"}


def test_the_gate_s_effect_size_is_the_headline_s(no_test_c: list[tuple[int, int]]) -> None:
    """§6.8.6: ES is Test A's headline MMD². Oracle: the engine's own statistic on the row."""
    row = _row(3)
    assert row["gate"]["es_full"] == pytest.approx(row["test_a_mmd"], rel=1e-9)


def test_test_c_runs_on_the_null_cell_on_the_first_replicates_and_where_it_decides(
    no_test_c: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _row(0)["test_c_reason"] == "null_cell"
    assert _row(3)["test_c_reason"] == "unconditional"
    assert no_test_c == [(12, 36), (12, 36)]
    assert _row(3)["test_c_auc"] == 0.75

    monkeypatch.setattr(driver, "C_UNCONDITIONAL", 0)
    quiet = _row(3)  # Tests A and B both clean: §7.2's class is P whatever Test C reads
    assert (quiet["test_c_auc"], quiet["test_c_reason"]) == (None, None)
    monkeypatch.setattr(driver, "EFFECT_THRESHOLD", 1e9)  # both now marginal: Test C decides
    assert _row(3)["test_c_reason"] == "decides"
    assert _row(0)["test_c_reason"] == "null_cell"


def test_with_its_unconditional_runs_off_test_c_runs_only_where_it_decides(
    no_test_c: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The null cell and an effect cell's first replicate, the two places it runs unasked."""

    def row(cell: int) -> dict[str, Any]:
        read: dict[str, Any] = driver.run_replicate(
            cell, 0, profiles=PROFILES, geometry=TINY, cells=STRONG, unconditional_c=False
        )
        return read

    null, effect = row(0), row(3)
    assert (null["test_c_auc"], null["test_c_reason"]) == (None, None)
    assert (effect["test_c_auc"], effect["test_c_reason"]) == (None, None)
    assert no_test_c == []
    monkeypatch.setattr(driver, "EFFECT_THRESHOLD", 1e9)  # Tests A and B marginal: it decides
    assert row(3)["test_c_reason"] == "decides"
    assert no_test_c == [(12, 36)]


def test_test_c_s_auc_is_production_s() -> None:
    """One real call: the row's AUC is in (0, 1] and a strong effect separates."""
    row = _row(3)
    assert 0.9 < row["test_c_auc"] <= 1.0


# --- the gate ------------------------------------------------------------------------------------


def test_the_effect_size_is_the_unbiased_linear_mmd() -> None:
    """Oracle: production Test A's statistic at c = 1 on the same matrices."""
    rng = np.random.default_rng(0)
    x, y = rng.normal(0.3, 1.0, (9, 1_364)), rng.normal(0.0, 1.0, (40, 1_364))
    reference = run_test_a_on_features(
        x,
        y,
        depth=5,
        T_seconds=60,
        c_phi=1.0,
        kernel="linear",
        B=20,
        seed=1,
        exploratory_reason="a unit test reading the statistic only",
    )
    assert driver.linear_mmd2(x, y) == pytest.approx(reference.mmd_squared, rel=1e-10)


def _gate_inputs(*, carrier_shift: float = 0.0, rho: float = 0.0) -> tuple[Any, Any, Any]:
    seqs = np.random.SeedSequence(21).spawn(2)
    profile = np.full(TINY.T_seconds, rho)
    sums = np.stack(
        [
            driver.event_span(profile, TINY.n_eggs, int(s.generate_state(1)[0]))
            for s in seqs[0].spawn(TINY.m_events)
        ]
    )
    sums[:, :, 0] += np.float32(carrier_shift * 50.0**0.5)
    x, _ = driver.window_features(sums, TINY, with_triples=False)
    y, _ = driver.baselines(TINY, TINY.T_seconds, seqs[1], with_triples=False)
    return x, y, sums


def _run_gate(x: Any, y: Any, sums: Any, floor: float, years: list[int] | None = None) -> Any:
    return driver.gate(
        x,
        y,
        sums,
        years=years or [2000 + i for i in range(TINY.m_events)],
        geometry=TINY,
        rng=np.random.default_rng(4),
        floor=floor,
    )


def test_the_gate_reads_the_whole_pre_named_roster() -> None:
    """§6.8.6: every egg at 1/N, every calendar year at its share of the events, three count and
    three integrity tertiles, the leverage decile and the sliver."""
    x, y, sums = _gate_inputs(rho=0.5)
    years = [2001] * 5 + [2002] * 6 + [2003]
    report = _run_gate(x, y, sums, 1e-9, years)
    by_family: dict[SubsetFamily, list[Any]] = {}
    for subset in report.subsets:
        by_family.setdefault(subset.family, []).append(subset)
    assert {s.event_window_share for s in by_family[SubsetFamily.SINGLE_EGG]} == {1 / 12}
    assert len(by_family[SubsetFamily.SINGLE_EGG]) == 12
    assert {s.name: s.event_window_share for s in by_family[SubsetFamily.CALENDAR_YEAR]} == {
        "year-2001": 5 / 12,
        "year-2002": 6 / 12,
        "year-2003": 1 / 12,
    }
    assert len(by_family[SubsetFamily.COUNT_TERTILE]) == 3
    assert len(by_family[SubsetFamily.INTEGRITY_TERTILE]) == 3
    assert len(by_family[SubsetFamily.LEVERAGE_DECILE]) == 1
    assert len(by_family[SubsetFamily.INTEGRITY_SLIVER]) == 1


def test_a_uniform_effect_far_above_the_floor_survives_and_one_below_it_does_not_apply() -> None:
    x, y, sums = _gate_inputs(rho=0.5)
    es = driver.linear_mmd2(
        esc.scale_levels(x, 0.5, d=4, depth=5), esc.scale_levels(y, 0.5, d=4, depth=5)
    )
    assert es > 0.0
    assert _run_gate(x, y, sums, es / 1e3).verdict is GateVerdict.SURVIVED
    assert _run_gate(x, y, sums, es * 2.0).verdict is GateVerdict.NOT_APPLICABLE


def test_an_effect_carried_by_one_egg_triggers_on_that_egg() -> None:
    """§6.8.6's own carrier construction: a mean shift on egg 0 in every event window. Without egg
    0 nothing is left, so a floor between the two effect sizes triggers on it and no other."""
    x, y, sums = _gate_inputs(carrier_shift=3.0)
    probe = _run_gate(x, y, sums, 1e-12)
    eggs = {s.name: s.es_without for s in probe.subsets if s.family is SubsetFamily.SINGLE_EGG}
    others = [v for name, v in eggs.items() if name != "egg-0"]
    assert eggs["egg-0"] < 0.05 * probe.es_full < min(others)
    report = _run_gate(x, y, sums, 0.05 * probe.es_full)
    assert report.verdict is GateVerdict.TRIGGERED
    assert report.triggering_subset is not None and report.triggering_subset.name == "egg-0"


def test_a_year_leaves_with_its_events_baselines() -> None:
    """The construction's answer is known: the only difference between the groups is an offset on
    the baselines of the events of 2001. Without that year, baselines included, nothing is left;
    had its baselines stayed, most of the effect would."""
    rng = np.random.default_rng(2)
    x = rng.normal(0.0, 1e-3, (12, 1_364))
    y = rng.normal(0.0, 1e-3, (36, 1_364))
    years = [2001] * 4 + [2002] * 8
    y[: 4 * 3] += 1.0
    _, _, sums = _gate_inputs()
    report = _run_gate(x, y, sums, 1e-12, years)
    without = {s.name: s.es_without for s in report.subsets}
    assert report.es_full > 0.1
    assert abs(without["year-2001"]) < 1e-3 * report.es_full
    assert without["year-2002"] > report.es_full


def _hand_report(
    *, es_full: float, floor: float, egg: float, year: float | None = None, share: float = 0.05
) -> Any:
    """A gate read with one egg's and one year's removal set by hand; every other removal leaves
    the whole effect."""
    kept = es_full
    subsets = (
        *(SubsetResult(SubsetFamily.COUNT_TERTILE, f"count-{i}", 1 / 3, kept) for i in range(3)),
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-0", share, egg),
        SubsetResult(SubsetFamily.SINGLE_EGG, "egg-1", share, kept),
        SubsetResult(
            SubsetFamily.CALENDAR_YEAR, "year-2001", share, kept if year is None else year
        ),
        SubsetResult(SubsetFamily.LEVERAGE_DECILE, "leverage-decile", 0.1, kept),
        *(SubsetResult(SubsetFamily.INTEGRITY_TERTILE, f"int-{i}", 1 / 3, kept) for i in range(3)),
        SubsetResult(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", share, kept),
    )
    return genuineness_gate(
        subsets, es_full=es_full, es_floor=floor, eggs=["egg-0", "egg-1"], years=["year-2001"]
    )


_EGG = ["single_egg", "egg-0"]


@pytest.mark.parametrize(
    ("report", "production", "stored", "trigger"),
    [
        pytest.param(
            {"es_full": 10.0, "floor": 1.0, "egg": 2.0},
            GateVerdict.TRIGGERED,
            "survived",
            None,
            id="2 floors left of 10: over the floor, under a third",
        ),
        pytest.param(
            {"es_full": 1.5, "floor": 1.0, "egg": 0.9},
            GateVerdict.SURVIVED,
            "triggered",
            _EGG,
            id="0.9 floors left of 1.5: under the floor, over a third",
        ),
        pytest.param(
            {"es_full": 1.5, "floor": 1.0, "egg": 0.9, "year": 0.8},
            GateVerdict.SURVIVED,
            "triggered",
            ["calendar_year", "year-2001"],
            id="two under the floor: the lower is named",
        ),
        pytest.param(
            {"es_full": 10.0, "floor": 1.0, "egg": 0.5},
            GateVerdict.TRIGGERED,
            "triggered",
            _EGG,
            id="under both",
        ),
        pytest.param(
            {"es_full": 10.0, "floor": 1.0, "egg": 5.0},
            GateVerdict.SURVIVED,
            "survived",
            None,
            id="over both",
        ),
        pytest.param(
            {"es_full": 1.5, "floor": 1.0, "egg": 1.0},
            GateVerdict.SURVIVED,
            "survived",
            None,
            id="exactly at the floor is not under it",
        ),
        pytest.param(
            {"es_full": 1.5, "floor": 1.0, "egg": float(np.nextafter(1.0, 0.0))},
            GateVerdict.SURVIVED,
            "triggered",
            _EGG,
            id="one ulp under the floor",
        ),
        pytest.param(
            {"es_full": 0.9, "floor": 1.0, "egg": 0.1},
            GateVerdict.NOT_APPLICABLE,
            "not_applicable",
            None,
            id="an effect under the floor",
        ),
        pytest.param(
            {"es_full": 10.0, "floor": 1.0, "egg": 0.5, "share": 0.5},
            GateVerdict.NOT_APPLICABLE,
            "not_applicable",
            None,
            id="no subset small enough to trigger",
        ),
    ],
)
def test_a_row_keeps_the_gate_s_reading_against_the_floor(
    report: dict[str, float], production: GateVerdict, stored: str, trigger: list[str] | None
) -> None:
    """Oracle: §6.8.6 as it stood until amendment 2026-11-19, second entry, "ES_without_s < the §9.2
    clean-rejection threshold", by hand on each cell of the rule. The recorded runs were made
    under it, so a row holds it whatever production's verdict has become, and the first three
    cells are the ones on which the two differ."""
    read = _hand_report(**report)
    assert read.verdict is production
    row = driver._gate_row(read)
    assert (row["verdict"], row["trigger"]) == (stored, trigger)


def test_the_gate_s_row_is_the_floor_reading_through_the_gate_itself() -> None:
    """The same through ``gate``, on drawn windows. A floor midway between the full effect and what
    the worst removal leaves: that removal leaves over a third, so production survives, and it
    leaves the effect under the floor, which the row records with the subset's name."""
    x, y, sums = _gate_inputs(rho=0.5)
    probe = _run_gate(x, y, sums, 1e-12)
    worst = probe.weakest_admissible
    assert worst is not None and worst.es_without > probe.es_full / 3.0
    report = _run_gate(x, y, sums, 0.5 * (worst.es_without + probe.es_full))
    assert report.verdict is GateVerdict.SURVIVED
    row = driver._gate_row(report)
    assert (row["verdict"], row["trigger"]) == ("triggered", [worst.family.value, worst.name])


# --- the reading ---------------------------------------------------------------------------------

BIG = 10 * driver.EFFECT_THRESHOLD
LABELS = production_test_d.PERTURBATION_LABELS


def _hand(
    *,
    a_p: float = 0.001,
    a_mmd: float = BIG,
    b_p: float = 0.001,
    d_p: float | dict[str, float] | None = 0.001,
    gate: str = "survived",
    locus: str = "correlation",
    p5: tuple[float, float] = (0.001, 10 * driver.P5_FLOOR),
    auc: float | None = None,
    replicate: int = 0,
) -> dict[str, Any]:
    """One replicate's row, by hand. ``d_p`` is one p for all 12, or overrides by label."""
    rejects = a_p < driver.ALPHA
    perturbed = None
    if rejects and d_p is not None:
        base = d_p if isinstance(d_p, float) else a_p
        perturbed = {label: [base, a_mmd] for label in LABELS}
        if isinstance(d_p, dict):
            for label, p in d_p.items():
                perturbed[label] = [p, a_mmd]
    return {
        "replicate": replicate,
        "test_a_p": a_p,
        "test_a_mmd": a_mmd,
        "test_b_p": b_p,
        "p5_joint_p": p5[0],
        "p5_joint_mmd": p5[1],
        "test_d": perturbed,
        "gate": {"verdict": gate, "trigger": ["calendar_year", "year-2001"]} if rejects else None,
        "locus": {"locus": locus} if rejects else None,
        "test_c_auc": auc,
        "test_c_reason": None if auc is None else "decides",
        "seconds": {"base": 1.0, **({"test_d": 12.0} if rejects else {})},
    }


NULL_AUCS = [0.40 + 0.001 * i for i in range(200)]  # 0.400 to 0.599


def _read(row: dict[str, Any]) -> dict[str, Any]:
    read: dict[str, Any] = driver.classify(row, NULL_AUCS, leave_out=None)
    return read


def test_everything_clean_is_a_strong_rejection_and_outcome_1_or_4_by_phase_4() -> None:
    """§7.2: A clean, B clean, D robust. §7.4: correlation locus, gate survived, Phase 5 clean is
    Outcome 1 with §6.6's enrichment and Outcome 4 without."""
    read = _read(_hand())
    assert (read["zone_a"], read["zone_b"], read["robust"]) == (
        "clean_rejection",
        "clean_rejection",
        True,
    )
    assert read["verdict"] == "strong_rejection"
    assert read["outcomes"] == {"enriched": "outcome_1", "not_enriched": "outcome_4"}


def test_one_perturbation_out_of_band_caps_it_at_the_fragile_signal() -> None:
    """§7.2: D fragile caps any rejection at Outcome 3."""
    read = _read(_hand(d_p={"start+900s": 0.30}))
    assert read["robust"] is False
    assert read["verdict"] == "fragile_signal"
    assert read["outcomes"] == {"enriched": "outcome_3", "not_enriched": "outcome_3"}


def test_the_band_rule_is_section_6_4_s() -> None:
    """A p on a cut takes the upper band, and a perturbation reading *stronger* than a marginal
    unperturbed result changes band too: the rule is the same band, not at least as strong."""
    assert driver.is_robust(_hand(a_p=0.004, d_p=0.0049))
    assert not driver.is_robust(_hand(a_p=0.004, d_p={"duration*0.5": 0.005}))
    assert driver.is_robust(_hand(a_p=0.02, d_p=0.049))
    assert not driver.is_robust(_hand(a_p=0.02, d_p={"duration*1.5": 0.001}))


def test_a_triggered_gate_is_outcome_7() -> None:
    read = _read(_hand(gate="triggered"))
    assert read["verdict"] == "strong_rejection"
    assert read["outcomes"] == {"enriched": "outcome_7", "not_enriched": "outcome_7"}


def test_a_rejection_with_no_phase_5_verdict_goes_to_section_7_5() -> None:
    """§7.4: with no Phase-5 verdict none of Outcomes 1, 4 and 6 is satisfied."""
    read = _read(_hand(p5=(0.03, 10 * driver.P5_FLOOR)))
    assert read["outcomes"] == {"enriched": "section_7_5", "not_enriched": "section_7_5"}
    below_floor = _read(_hand(p5=(0.001, 0.5 * driver.P5_FLOOR)))
    assert below_floor["outcomes"] == {"enriched": "section_7_5", "not_enriched": "section_7_5"}


def test_a_clean_test_a_alone_is_a_suggestive_confirmation_and_test_c_can_make_it_strong() -> None:
    """§7.2: A clean with class Z or Q is suggestive confirmation; with a clean C it is class P.
    An AUC of 0.70 beats all 200 null AUCs, p = 1/201 < 0.005, and clears the 0.540 floor; 0.45
    is beaten by 150 of them."""
    assert _read(_hand(b_p=0.30, auc=0.45))["verdict"] == "suggestive_confirmation"
    strong = _read(_hand(b_p=0.30, auc=0.70))
    assert strong["zone_c"] == "clean_rejection"
    assert strong["verdict"] == "strong_rejection"


def test_test_c_is_clean_only_above_its_auc_floor() -> None:
    """§7.1 on AUC: p < 0.005 with the AUC under the 0.540 floor is marginal. An AUC of 0.50 beats
    a null pool that stops at 0.45, so only the floor separates it from 0.60."""
    low_pool = [0.30 + 0.00075 * i for i in range(200)]
    under = driver.classify(_hand(b_p=0.30, auc=0.50), low_pool, leave_out=None)
    over = driver.classify(_hand(b_p=0.30, auc=0.60), low_pool, leave_out=None)
    assert (under["zone_c"], under["verdict"]) == ("marginal", "suggestive_confirmation")
    assert (over["zone_c"], over["verdict"]) == ("clean_rejection", "strong_rejection")


def test_a_marginal_test_a_needs_a_clean_companion() -> None:
    """§7.2: A marginal is suggestive confirmation with class P and inconclusive without."""
    companion = _read(_hand(a_p=0.02, b_p=0.02, d_p=0.02, auc=0.70))
    assert companion["verdict"] == "suggestive_confirmation"
    lone = _read(_hand(a_p=0.02, b_p=0.02, d_p=0.02, auc=0.45))
    assert lone["verdict"] == "no_rejection"
    assert lone["outcomes"] == {"enriched": None, "not_enriched": None}


def test_an_effect_below_the_threshold_is_marginal_whatever_its_p() -> None:
    """§7.1: p < 0.005 with the effect below the threshold is the marginal zone."""
    read = _read(_hand(a_mmd=0.5 * driver.EFFECT_THRESHOLD, auc=0.45))
    assert (read["zone_a"], read["zone_b"]) == ("marginal", "marginal")
    assert read["verdict"] == "no_rejection"


def test_no_rejection_takes_no_test_d() -> None:
    read = _read(_hand(a_p=0.30))
    assert (read["rejects"], read["robust"], read["verdict"]) == (False, None, "no_rejection")


def test_a_row_missing_what_its_zone_needs_is_refused() -> None:
    with pytest.raises(ValueError):  # Test C decides here, and was not run
        _read(_hand(a_p=0.02, b_p=0.02, d_p=0.02))
    with pytest.raises(ValueError):  # Test A rejects, and Test D was not run
        _read(_hand(d_p=None))
    stray = _hand(a_p=0.30)
    stray["test_d"] = {label: [0.3, 0.0] for label in LABELS}
    with pytest.raises(ValueError):  # Test D where Test A does not reject
        _read(stray)


def test_test_c_s_p_counts_the_null_aucs_at_least_as_high() -> None:
    assert driver.auc_p(0.55, [0.4, 0.5, 0.6]) == (1 + 1) / 4
    assert driver.auc_p(0.60, [0.4, 0.5, 0.6]) == (1 + 1) / 4
    assert driver.auc_p(0.70, [0.4, 0.5, 0.6]) == 1 / 4


def test_a_null_cell_replicate_is_read_against_the_others_by_position() -> None:
    """A null cell of 201 whose last replicate holds the top AUC, 0.70. Against the other 200 it
    reads p = 1/201, under 0.005 and clean; counting itself it would read 2/202 and marginal.
    Position, not value, leaves it out: a second replicate at 0.70 stays in the pool. A replicate
    placed beyond the pool is none of its AUCs and is read against all of them: a null cell longer
    than the replicates Test C ran on (``c_leading``) has such rows."""
    aucs = [*NULL_AUCS, 0.70]
    row = _hand(b_p=0.30, auc=0.70)
    assert driver.classify(row, aucs, leave_out=200)["zone_c"] == "clean_rejection"
    assert driver.classify(row, aucs, leave_out=None)["zone_c"] == "marginal"
    assert driver.classify(row, aucs, leave_out=201)["zone_c"] == "marginal"
    tied = [*NULL_AUCS[:-1], 0.70, 0.70]
    assert driver.classify(row, tied, leave_out=200)["zone_c"] == "marginal"


def test_a_cell_s_shares_are_counted_over_the_right_denominators() -> None:
    """Five rows by hand: two strong, one fragile on the +900-s shift, one triggered, one null.
    Verdict shares are of the five; Test D's and the gate's are of the four rejections."""
    rows = [
        _hand(replicate=0),
        _hand(replicate=1),
        _hand(replicate=2, d_p={"start+900s": 0.30}),
        _hand(replicate=3, gate="triggered"),
        _hand(replicate=4, a_p=0.30),
    ]
    summary = driver.cell_summary(rows, NULL_AUCS, null_cell=False)
    assert summary["n"] == 5
    assert summary["verdicts"]["strong_rejection"]["count"] == 3
    assert summary["verdicts"]["fragile_signal"]["count"] == 1
    assert summary["verdicts"]["no_rejection"]["count"] == 1
    assert summary["positive"] == {
        "count": 3,
        "n": 5,
        "rate": 0.6,
        "wilson": list(wilson_ci(3, 5)),
    }
    assert summary["reaches_target"] is False
    assert summary["test_a"]["rejects_at_alpha"]["count"] == 4
    assert summary["test_d"]["robust_given_rejection"] == {
        "count": 3,
        "n": 4,
        "rate": 0.75,
        "wilson": list(wilson_ci(3, 4)),
    }
    changes = summary["test_d"]["band_changes"]
    assert changes["start+900s"]["count"] == 1 and changes["start-900s"]["count"] == 0
    assert summary["gate_given_rejection"]["triggered"] == {
        "count": 1,
        "n": 4,
        "rate": 0.25,
        "wilson": list(wilson_ci(1, 4)),
    }
    assert summary["outcomes_enriched"]["outcome_1"]["count"] == 2
    assert summary["outcomes_not_enriched"]["outcome_4"]["count"] == 2
    assert summary["outcomes_enriched"]["outcome_3"]["count"] == 1
    assert summary["outcomes_enriched"]["outcome_7"]["count"] == 1
    assert summary["outcomes_enriched"]["no_rejection"]["count"] == 1
    assert summary["core_seconds_per_replicate"]["test_d"] == {
        "mean": 12.0,
        "max": 12.0,
        "run_on": 4,
    }


def test_the_target_is_four_in_five() -> None:
    """The protocol's 0.80, on strong rejection and suggestive confirmation together."""
    rows = [_hand(replicate=i) for i in range(4)] + [_hand(replicate=4, a_p=0.30)]
    assert driver.cell_summary(rows, NULL_AUCS, null_cell=False)["reaches_target"] is True


def test_another_reading_of_test_d_takes_section_6_4_s_place_in_the_verdict() -> None:
    """§7.2 by hand: a row §6.4 reads fragile is a strong rejection under a reading that calls it
    robust, and Outcome 1 or 4 with it. The reading is asked only where Test A rejects."""
    row = _hand(d_p={"start+900s": 0.30})
    assert _read(row)["verdict"] == "fragile_signal"
    read = driver.classify(row, NULL_AUCS, leave_out=None, robust=lambda _row: True)
    assert (read["robust"], read["verdict"]) == (True, "strong_rejection")
    assert read["outcomes"] == {"enriched": "outcome_1", "not_enriched": "outcome_4"}
    capped = driver.classify(_hand(), NULL_AUCS, leave_out=None, robust=lambda _row: False)
    assert (capped["robust"], capped["verdict"]) == (False, "fragile_signal")

    def unasked(_row: Any) -> bool:
        raise AssertionError("Test D is not read where Test A does not reject")

    quiet = driver.classify(_hand(a_p=0.30), NULL_AUCS, leave_out=None, robust=unasked)
    assert (quiet["robust"], quiet["verdict"]) == (None, "no_rejection")


def test_a_cell_is_summarised_under_the_reading_it_is_given() -> None:
    """Three rejections, one out of band on one shift. §6.4 reads two robust; a reading that
    tolerates one change reads three, and the band changes stay §6.4's count."""
    rows = [_hand(replicate=0), _hand(replicate=1), _hand(replicate=2, d_p={"start+900s": 0.30})]

    def at_most_one_change(row: Any) -> bool:
        band = production_test_d._p_value_band(row["test_a_p"])
        return (
            sum(production_test_d._p_value_band(p) != band for p, _ in row["test_d"].values()) < 2
        )

    registered = driver.cell_summary(rows, NULL_AUCS, null_cell=False)
    tolerant = driver.cell_summary(rows, NULL_AUCS, null_cell=False, robust=at_most_one_change)
    assert registered["test_d"]["robust_given_rejection"]["count"] == 2
    assert tolerant["test_d"]["robust_given_rejection"]["count"] == 3
    assert (registered["positive"]["count"], tolerant["positive"]["count"]) == (2, 3)
    assert tolerant["test_d"]["band_changes"]["start+900s"]["count"] == 1
    assert driver.TARGET == 0.80


# --- the design, the records and the steps -------------------------------------------------------


def test_the_design_is_the_one_the_owner_approved() -> None:
    """Typed by hand from the sizing of 2026-11-15: ten cells of 400 at §9.2's geometry."""
    assert driver.CELLS == (
        ("null", "null", 0.0),
        ("window_1", "window", 1.0),
        ("window_2", "window", 2.0),
        ("event_1", "event", 1.0),
        ("event_2", "event", 2.0),
        ("event_4", "event", 4.0),
        ("span_1", "span", 1.0),
        ("span_1.5", "span", 1.5),
        ("span_2", "span", 2.0),
        ("span_3", "span", 3.0),
    )
    assert driver.REPLICATES == 400
    assert asdict(driver.REGISTERED) == {
        # §9.2's geometry is the registered M, 467 since the owner's decision of 2026-12-08 (item
        # 20 (a)), 465 from amendment 2026-11-30 (third entry). The sizing of 2026-11-15 read the
        # nominal 450, and the recorded runs drew at it at their own commits. The calendar holds
        # 465 events, so a re-run at 467 is refused until the owner settles the period geometry.
        "m_events": 467,
        "n_baseline_per_event": 10,
        "n_eggs": 30,
        "T_seconds": 900,
        "depth": 5,
        "B": 10_000,
        "tau": 3,
        "chunk_size": 500,
    }
    assert driver.SEED == 2026111501 != RNG_SEED


def test_the_floors_are_the_ones_the_pre_registration_quotes() -> None:
    """Read against the document itself: §6.8.6's threshold, §6.3's AUC floor, §6.7's floor."""
    text = (_ROOT / "docs" / "pre_registration.md").read_text(encoding="utf-8")
    assert (driver.EFFECT_THRESHOLD, driver.AUC_FLOOR, driver.P5_FLOOR) == (
        2.587e-4,
        0.540,
        2.239e-3,
    )
    for quoted in ("2.59×10⁻⁴", "AUC = 0.540", "2.239×10⁻³"):  # noqa: RUF001
        assert quoted in text


def test_the_task_table_covers_each_cell_s_replicates_once() -> None:
    table = driver.tasks(12)
    assert len({t.name for t in table}) == len(table) == 10 * 3
    for name, _, _ in driver.CELLS:
        covered = [r for t in table if t.cell == name for r in range(t.first, t.first + t.count)]
        assert covered == list(range(12))
    assert max(t.count for t in table) == driver.BLOCK
    assert sum(t.count for t in driver.tasks()) == 4_000


def _design(n_replicates: int = 1) -> dict[str, Any]:
    design: dict[str, Any] = driver.design_record(
        PROFILES, TINY, n_replicates=n_replicates, calendar_sha256=None
    )
    return design


def test_a_plan_reads_back_and_an_edited_one_is_refused() -> None:
    design = _design(3)
    profiles, geometry, n = driver.read_design(json.loads(json.dumps(design)))
    assert (profiles, geometry, n) == (PROFILES, TINY, 3)
    edits: list[dict[str, Any]] = [
        {"effect_threshold": 1e-4},
        {"seed": 7},
        {"cells": [["null", "null", 0.0]]},
        {"perturbations": {}},
        {"geometry": {**design["geometry"], "m_events": 11}},
    ]
    for edit in edits:
        with pytest.raises(ValueError):
            driver.read_design({**design, **edit})
    with pytest.raises(ValueError):
        driver.read_design({k: v for k, v in design.items() if k != "profiles"})


def _fake_replicate(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
    """A cheap row: the null cell does not reject, every other cell reads everything clean."""
    return (
        _hand(a_p=0.30, auc=0.5, replicate=replicate) if cell == 0 else _hand(replicate=replicate)
    )


def _write_records(tmp_path: Path, design: dict[str, Any], *, commit: str = "c0ffee") -> Path:
    records = tmp_path / "records"
    records.mkdir()
    for task in driver.tasks(design["replicates"]):
        record = driver.run_task(task, design, git_head=commit)
        (records / f"{task.name}.json").write_text(json.dumps(record), encoding="utf-8")
    return records


def test_the_records_compose_and_name_one_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "run_replicate", _fake_replicate)
    design = _design(6)
    doc = driver.compose(_write_records(tmp_path, design), design)
    assert doc["commit"] == "c0ffee"
    assert doc["design_sha256"] == driver.design_digest(design)
    assert set(doc["cells"]) == {name for name, _, _ in driver.CELLS}
    assert doc["null_auc_count"] == 6
    assert doc["cells"]["null"]["verdicts"]["no_rejection"]["count"] == 6
    assert doc["cells"]["span_1"]["verdicts"]["strong_rejection"]["count"] == 6


def test_incomplete_or_foreign_records_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(driver, "run_replicate", _fake_replicate)
    design = _design(6)
    records = _write_records(tmp_path, design)
    first = records / "null_r0000.json"
    original = first.read_text(encoding="utf-8")

    def refused() -> None:
        with pytest.raises(ValueError):
            driver.read_records(records, design)

    first.unlink()
    refused()  # a task with no record
    first.write_text(original, encoding="utf-8")
    driver.read_records(records, design)
    (records / "stray.json").write_text("{}", encoding="utf-8")
    refused()  # a record off the table
    (records / "stray.json").unlink()
    doc = json.loads(original)
    for edit in (
        {"design_sha256": "0" * 64},
        {"replicates": doc["replicates"][:-1]},
        {"replicates": doc["replicates"][::-1]},
        {"provenance": {**doc["provenance"], "git_head": "other"}},
        {"provenance": {**doc["provenance"], "git_head": None}},
    ):
        first.write_text(json.dumps({**doc, **edit}), encoding="utf-8")
        refused()
    first.write_text(original, encoding="utf-8")
    driver.read_records(records, design)


def test_the_records_are_read_against_the_table_and_digest_they_are_given(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second driver reads its own table through the same checks."""
    monkeypatch.setattr(driver, "run_replicate", _fake_replicate)
    design = _design(6)
    records = _write_records(tmp_path, design)
    table, digest = driver.tasks(6), driver.design_digest(design)
    rows, commit, _ = driver.read_table(records, table, digest)
    assert commit == "c0ffee" and [row["replicate"] for row in rows["span_1"]] == list(range(6))
    with pytest.raises(ValueError):
        driver.read_table(records, table, "0" * 64)  # another design
    with pytest.raises(ValueError):
        driver.read_table(records, table[:-1], digest)  # a record off the table
    with pytest.raises(ValueError):
        driver.read_table(records, [*table, driver.TreeTask("null", 6, 1)], digest)  # none for it


def test_a_null_cell_off_its_level_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: a null cell whose Test A rejects every time is not at 0.05."""

    def rejecting(cell: int, replicate: int, **_: Any) -> dict[str, Any]:
        return _hand(replicate=replicate, auc=0.5 + 0.001 * replicate)

    monkeypatch.setattr(driver, "run_replicate", rejecting)
    design = _design(40)
    with pytest.raises(ValueError):
        driver.compose(_write_records(tmp_path, design), design)


def test_a_real_block_runs_and_records_what_it_ran_under(
    no_test_c: list[tuple[int, int]],
) -> None:
    """One real replicate through ``run_task`` at the tiny geometry."""
    design = _design(1)
    (task,) = [t for t in driver.tasks(1) if t.cell == "span_3"]
    record = driver.run_task(task, design, git_head="abc")
    assert record["task"] == {"cell": "span_3", "first": 0, "count": 1}
    assert record["design_sha256"] == driver.design_digest(design)
    assert record["provenance"]["git_head"] == "abc"
    (row,) = record["replicates"]
    assert row["replicate"] == 0 and 0.0 < row["test_a_p"] <= 1.0
    assert json.loads(json.dumps(record)) == record


def _main(monkeypatch: pytest.MonkeyPatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["study1_tree_power.py", *argv])
    code: int = driver.main()
    return code


def test_the_task_step_writes_once_and_refuses_an_index_off_the_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")
    monkeypatch.setattr(driver, "run_replicate", _fake_replicate)
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", lambda _commit, _driver: None)
    out = tmp_path / "records"
    args = ("task", "--plan", str(plan), "--out", str(out))
    assert _main(monkeypatch, *args, "--index", "0") == 0
    written = json.loads((out / "null_r0000.json").read_text(encoding="utf-8"))
    assert written["provenance"]["git_head"] == "c0ffee"
    assert _main(monkeypatch, *args, "--index", "0") == 0
    assert "already recorded" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        _main(monkeypatch, *args, "--index", "10")


def test_the_count_step_prints_the_plan_s_tasks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Twelve replicates a cell in blocks of five: three tasks a cell, thirty in all."""
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(12)), encoding="utf-8")
    assert _main(monkeypatch, "count", "--plan", str(plan)) == 0
    assert capsys.readouterr().out.split() == ["30"]


def test_a_task_whose_code_moved_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")

    def moved(_commit: str, _driver: Path) -> None:
        raise RuntimeError("the code moved")

    monkeypatch.setattr(driver, "run_replicate", _fake_replicate)
    monkeypatch.setattr(driver, "start_state", lambda _driver: "c0ffee")
    monkeypatch.setattr(driver, "unmoved", moved)
    out = tmp_path / "records"
    with pytest.raises(SystemExit):
        _main(monkeypatch, "task", "--plan", str(plan), "--out", str(out), "--index", "0")
    assert not out.exists()


def test_the_steps_refuse_a_foreign_plan_and_an_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    foreign = tmp_path / "foreign.json"
    foreign.write_text(json.dumps({**_design(1), "alpha": 0.10}), encoding="utf-8")
    with pytest.raises(SystemExit):
        _main(monkeypatch, "task", "--plan", str(foreign), "--out", str(tmp_path), "--index", "0")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(_design(1)), encoding="utf-8")
    taken = tmp_path / "tree.json"
    taken.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit):
        _main(
            monkeypatch,
            "compose",
            "--plan",
            str(plan),
            "--records",
            str(tmp_path),
            "--out",
            str(taken),
        )
    with pytest.raises(SystemExit):
        _main(monkeypatch, "plan", "--calendar", str(plan), "--out", str(taken))
    assert taken.read_text(encoding="utf-8") == "{}"


# --- worlds the stress run draws -----------------------------------------------------------------


def test_an_event_pattern_puts_the_set_s_total_in_the_events_it_names() -> None:
    """Oracle: by hand, on five events. Every second is events 0, 2 and 4, each at 5/3; every
    fourth is events 0 and 4, each at 5/2; the total is five either way. With no pattern every
    event is at 1."""
    five = PROFILES[:5]
    np.testing.assert_array_equal(driver.event_weights(None, five), np.ones(5))
    np.testing.assert_allclose(driver.event_weights("every_2", five), [5 / 3, 0, 5 / 3, 0, 5 / 3])
    np.testing.assert_allclose(driver.event_weights("every_4", five), [2.5, 0, 0, 0, 2.5])
    assert driver.event_weights("every_2", PROFILES).sum() == pytest.approx(len(PROFILES))


def test_a_year_pattern_names_that_year_s_events_and_no_others() -> None:
    """Oracle: the calendar by hand. Its events are 200 days apart from 2003-06-01, and the third
    and fourth of the twelve are 2005's."""
    assert [profile.year for profile in PROFILES[:5]] == [2003, 2003, 2005, 2005, 2006]
    weights = driver.event_weights("year_2005", PROFILES)
    assert weights.tolist() == [0.0, 0.0, 1.0, 1.0] + [0.0] * 8


@pytest.mark.parametrize(
    "pattern", ["every_1", "every_x", "some_2", "month_2009", "year_1990", "year"]
)
def test_a_pattern_that_names_no_events_is_refused(pattern: str) -> None:
    with pytest.raises(ValueError):
        driver.event_weights(pattern, PROFILES)


def test_a_patterned_shape_draws_its_effect_in_the_named_events_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Oracle: the correlation each event is drawn at, by hand. At 12 eggs and T = 60 s, ρ_w is
    0.334 / (11·√30). ``window@every_2`` at a multiple of 1 gives the even events twice that in
    the T-window, the odd events nothing, and no event anything outside it."""
    drawn: list[Any] = []
    real = driver.event_span

    def spy(rho: Any, n_eggs: int, seed: int) -> Any:
        drawn.append(rho.copy())
        return real(rho, n_eggs, seed)

    monkeypatch.setattr(driver, "event_span", spy)
    driver.event_spans("window@every_2", 1.0, PROFILES, TINY, np.random.SeedSequence(3))
    rho_w = 0.334 / (11 * 30**0.5)
    assert len(drawn) == 12
    for i, rho in enumerate(drawn):
        inside = rho[driver.REACH : driver.REACH + 60]
        assert inside == pytest.approx(2 * rho_w if i % 2 == 0 else 0.0, rel=1e-12)
        assert not rho[: driver.REACH].any() and not rho[driver.REACH + 60 :].any()


def test_the_carrier_shape_shifts_one_egg_in_the_window_and_leaves_the_rest_the_null() -> None:
    """Oracle: generator (i)'s conversion by hand, δ·√50 counts on the carrier's mean, and the
    null cell's own draw. At δ = 2 the carrier's window mean is 100 + 2·√50 = 114.1, in integer
    counts, and every other trial is the null draw's at the same seed, value for value."""
    null = driver.event_spans("null", 0.0, PROFILES, TINY, np.random.SeedSequence(5))
    carrier = driver.event_spans("carrier", 2.0, PROFILES, TINY, np.random.SeedSequence(5))
    untouched = np.ones(null.shape, dtype=bool)
    untouched[:, driver.REACH : driver.REACH + 60, 0] = False
    np.testing.assert_array_equal(carrier[untouched], null[untouched])
    shifted = carrier[:, driver.REACH : driver.REACH + 60, 0]
    assert shifted.mean() == pytest.approx(100 + 2 * 50**0.5, abs=4 * (50 / shifted.size) ** 0.5)
    np.testing.assert_array_equal(shifted, np.round(shifted))


def test_missing_seconds_are_whole_seconds_of_every_egg_and_leave_the_other_draws_alone() -> None:
    """Oracle: counts by hand, and the complete draw. 8% of the 3,660-s span is 293 seconds an
    event (292.8, rounded). Each is missing for all twelve eggs, each event has seconds of its
    own, and every trial that is reported is the complete draw's at the same seed. The seconds
    follow the seed: the same again under it, others under another."""
    complete = driver.event_spans("window", 30.0, PROFILES, TINY, np.random.SeedSequence(5))
    gapped = driver.event_spans(
        "window", 30.0, PROFILES, TINY, np.random.SeedSequence(5), missing=0.08
    )
    assert not np.isnan(complete).any()
    gone = np.isnan(gapped)
    assert (gone.all(axis=2) | ~gone.any(axis=2)).all()
    assert gone.all(axis=2).sum(axis=1).tolist() == [293] * 12
    np.testing.assert_array_equal(gapped[~gone], complete[~gone])
    assert len({tuple(np.flatnonzero(event.all(axis=1))) for event in gone}) == 12
    again = driver.event_spans(
        "window", 30.0, PROFILES, TINY, np.random.SeedSequence(5), missing=0.08
    )
    other = driver.event_spans(
        "window", 30.0, PROFILES, TINY, np.random.SeedSequence(6), missing=0.08
    )
    np.testing.assert_array_equal(np.isnan(again), gone)
    assert not np.array_equal(np.isnan(other), gone)


def test_a_share_of_missing_seconds_outside_zero_to_one_and_a_pattern_on_no_effect_are_refused() -> (
    None
):
    for missing in (-0.1, 1.0):
        with pytest.raises(ValueError):
            driver.event_spans(
                "null", 0.0, PROFILES, TINY, np.random.SeedSequence(5), missing=missing
            )
    for shape in ("null@every_2", "carrier@every_2"):
        with pytest.raises(ValueError):
            driver.event_spans(shape, 1.0, PROFILES, TINY, np.random.SeedSequence(5))


def test_a_window_with_missing_trials_is_read_as_production_reads_it() -> None:
    """Oracle: production's feature on Windows built here by hand, and production's ``z_score``
    for the Phase-5 triples. Window 1 loses three whole seconds and window 2 one egg's trial. A
    window with nothing missing reads as it does through the engine's route, to the bit, and a
    window with a second missing does not."""
    rng = np.random.default_rng(2)
    sums = rng.binomial(200, 0.5, size=(4, 60, 12)).astype(np.float32)
    gapped = sums.copy()
    gapped[1, [3, 4, 30], :] = np.nan
    gapped[2, 10, 5] = np.nan
    features, triples = driver.window_features(gapped, TINY, with_triples=True)
    by_hand = [
        Window(
            t_start=T0.to_pydatetime(),
            duration_seconds=60,
            egg_ids=tuple(range(1, 13)),
            trial_sums=window,
            valid_mask=~np.isnan(window),
        )
        for window in gapped
    ]
    np.testing.assert_array_equal(
        features, stack_window_features(by_hand, tau=TINY.tau, depth=TINY.depth)
    )
    assert triples is not None
    for j in range(4):
        expected = matrix_summary_triple(correlation_matrix(z_score(gapped[j]).T))
        np.testing.assert_array_equal(triples[j], np.asarray(expected, dtype=np.float64))
    whole, _ = driver.window_features(sums, TINY, with_triples=False)
    np.testing.assert_array_equal(features[0], whole[0])
    np.testing.assert_array_equal(features[3], whole[3])
    assert not np.array_equal(features[1], whole[1])


def test_test_c_runs_on_a_cell_s_leading_replicates_when_asked(
    no_test_c: list[tuple[int, int]],
) -> None:
    """A run that reads a cell against a null of its own needs that null's AUCs. With the
    unconditional schedule off, Test C still runs on a cell's replicates under ``c_leading``, and
    is not run for that reason on a later one."""

    def row(replicate: int, leading: int) -> dict[str, Any]:
        read: dict[str, Any] = driver.run_replicate(
            0,
            replicate,
            profiles=PROFILES,
            geometry=TINY,
            cells=STRONG,
            unconditional_c=False,
            c_leading=leading,
        )
        return read

    assert row(0, 0)["test_c_reason"] is None
    assert no_test_c == []
    assert [row(replicate, 2)["test_c_reason"] for replicate in (0, 1)] == ["leading", "leading"]
    assert no_test_c == [(12, 36), (12, 36)]
    assert row(2, 2)["test_c_reason"] != "leading"


def test_a_replicate_with_missing_seconds_reads_the_gapped_events_at_every_step(
    no_test_c: list[tuple[int, int]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The events hold NaN where no egg reports, and every step that reads them reads them so:
    the unperturbed contrast, Test D's twelve windows and the gate's twelve egg leave-outs, 25
    calls in all. The baselines are drawn elsewhere and are complete. The gaps reach the
    statistic: it is not the complete replicate's."""
    seen: list[bool] = []
    real = driver.window_features

    def spy(trial_sums: Any, geometry: Any, *, with_triples: bool) -> Any:
        seen.append(bool(np.isnan(trial_sums).any()))
        return real(trial_sums, geometry, with_triples=with_triples)

    monkeypatch.setattr(driver, "window_features", spy)
    gapped = driver.run_replicate(
        1, 0, profiles=PROFILES, geometry=TINY, cells=STRONG, missing=0.08
    )
    assert seen == [True] * 25
    assert gapped["test_a_p"] == FLOOR_P and len(gapped["test_d"]) == 12
    assert gapped["gate"] is not None and gapped["locus"] is not None
    seen.clear()
    complete = driver.run_replicate(1, 0, profiles=PROFILES, geometry=TINY, cells=STRONG)
    assert seen == [False] * 25
    assert gapped["test_a_mmd"] != complete["test_a_mmd"]


def test_a_single_egg_can_trigger_at_ten_eggs_and_not_at_eight(
    no_test_c: list[tuple[int, int]],
) -> None:
    """§6.8.6: a single egg holds 1/N of the evidence, and only a subset of 10% or less can
    trigger. Oracle: by hand, 1/10 against 1/8, read off the gate's own admissible minimum."""
    for n_eggs, admissible in ((10, True), (8, False)):
        row = driver.run_replicate(
            1, 0, profiles=PROFILES, geometry=replace(TINY, n_eggs=n_eggs), cells=STRONG
        )
        assert row["gate"] is not None
        assert ("single_egg" in row["gate"]["lowest_admissible"]) is admissible
