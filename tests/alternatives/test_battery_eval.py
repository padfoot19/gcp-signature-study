"""The shared battery (``gcpsig.alternatives.battery_eval``), on windows built here.

The harnesses' records through it are pinned byte for byte against their own before the move
(48 records, sorted and in key order; the commit that moved it records the measurement). Here, the
paths the archive runner relies on and the calibration never takes, each against its rule:

- §6.9.4's p is the caller's: never asked for where every window is artefact-free (p = 1, every
  permutation ties), asked for once otherwise, and read at both levels against that one p.
- A target stratum's reader runs on that stratum only.
- :func:`add_event` gathers the views it is told to, and no other.
- §6.9.2 sites every window's eggs at the window's own start, a baseline years from its event
  included (round 8, K7).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pytest
from scipy.stats import linregress

import gcpsig.alternatives.battery_eval as be
from gcpsig.alternatives.device_family import FAMILIES
from gcpsig.alternatives.event_category import CATEGORIES
from gcpsig.paths.window import Window

EGGS = tuple(range(1, 13))
FAMILY = {e: FAMILIES[(e - 1) // 4] for e in EGGS}
T0 = datetime(2005, 1, 1, tzinfo=UTC)


def _window(rng: np.random.Generator, t: datetime, *, gap: bool = False) -> Window:
    sums = rng.binomial(200, 0.5, size=(60, len(EGGS))).astype(np.float32)
    valid = np.ones(sums.shape, dtype=bool)
    if gap:
        valid[5, 0] = False
    return Window(
        t_start=t,
        duration_seconds=60,
        egg_ids=EGGS,
        trial_sums=sums,
        valid_mask=valid,
        out_of_bound=np.zeros_like(valid),
        roster_egg_ids=EGGS,
    )


def _data(*, gap: bool = False, views: frozenset[str] = be.ALL_VIEWS) -> be.BatteryData:
    rng = np.random.default_rng(1)
    data = be.new_battery_data()
    for k in range(40):
        t = T0 + timedelta(days=k)
        event = _window(rng, t, gap=gap and k == 0)
        baselines = [_window(rng, t + timedelta(hours=h)) for h in (1, 2)]
        be.add_event(
            data, k, event, baselines, lambda egg, when: FAMILY[egg], tau=3, depth=5, views=views
        )
    return data


def _evaluate(data: be.BatteryData, timing_p: Any, **kw: Any) -> dict[str, Any]:
    return be.evaluate_central(
        data,
        coding={k: CATEGORIES[k % 3] for k in range(40)},
        site_of=lambda egg, when: None,
        log_population={100.0: {}},
        c_phi=0.5,
        boot_seed=3,
        timing_p=timing_p,
        depth=5,
        n_boot=200,
        **kw,
    )


class TestSection694sP:
    def test_it_is_never_asked_for_where_every_window_is_artefact_free(self) -> None:
        def never(data: be.BatteryData) -> float:
            raise AssertionError("asked for a p every permutation would tie")

        record = _evaluate(_data(), never)
        assert (record["timing_archive"], record["timing_p"]) == ("not_supported", 1.0)

    def test_it_is_asked_for_once_and_read_at_both_levels(self) -> None:
        asked: list[be.BatteryData] = []

        def p(data: be.BatteryData) -> float:
            asked.append(data)
            return 0.03

        data = _data(gap=True)
        record = _evaluate(data, p)
        assert asked == [data]
        assert record["timing_p"] == 0.03
        assert record["levels"]["0.05"]["timing_archive"] == "consistent"
        assert record["levels"]["0.0125"]["timing_archive"] == "not_supported"


def test_the_fallback_level_reads_the_registered_bootstrap_through_evaluate_central(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """§7.7's α/4 entry for §6.9.1 and §6.9.3 is the verdict read at the fallback level on the
    reading the verdict reads. Oracle: ``docs/pre_registration.md`` §6.9, "What §6.9.1 and §6.9.3
    read" (amendment 2026-12-08, twenty-fourth entry): the paired bootstrap with matched
    baselines and no tie correction, typed here as ``("matched", False)`` rather than read from
    :data:`be.READINGS`. A pass-through spy on the real test records each call made at α/4 and
    the verdict it returned, which is what ``levels["0.0125"]`` must carry (end mutation
    campaign, ``battery_eval.py:594``: mutants sending the α/4 calls to the corrected bootstrap
    survived, no fixture's verdict moving). A transcription check on the arguments, with the
    record read off the same calls; it does not show the two readings' verdicts differ here."""
    import gcpsig.alternatives.device_family as df
    import gcpsig.alternatives.event_category as ec
    from gcpsig.alternatives.stratified import run_stratified_test as real

    calls: list[dict[str, Any]] = []

    def spy(*args: Any, **kw: Any) -> Any:
        result = real(*args, **kw)
        calls.append({**kw, "verdict": result.verdict})
        return result

    monkeypatch.setattr(be, "run_stratified_test", spy)
    record = _evaluate(_data(gap=True), lambda d: 1.0)
    fallback = [call for call in calls if call.get("alpha") == 0.0125]
    assert [call["control_id"] for call in fallback] == [df.CONTROL_ID, ec.CONTROL_ID]
    for call in fallback:
        assert call["baselines"] == "matched" and call["tie_corrected"] is False
    assert record["levels"]["0.0125"]["device_family"] == fallback[0]["verdict"]
    assert record["levels"]["0.0125"]["event_category"] == fallback[1]["verdict"]


def test_a_target_s_reader_runs_on_that_stratum_only() -> None:
    seen: list[str] = []

    def read(stratum: Any) -> dict[str, float]:
        seen.append(stratum.name)
        return {"p": 0.5, "mmd2": 0.0}

    record = _evaluate(_data(), lambda d: 1.0, target=be.Target("device_family", "Orion", read))
    assert seen == ["Orion"] and record["target"] == {"stratum": "Orion", "p": 0.5, "mmd2": 0.0}
    assert "target" not in _evaluate(_data(), lambda d: 1.0)


def test_add_event_gathers_the_views_it_is_told_to_and_no_other() -> None:
    data = _data(views=frozenset({"squares"}))
    assert len(data.event_ids) == 40 and len(data.baseline_owners) == 80
    assert len(data.squares) == 40 * 3
    assert data.network_events == [] and data.artefact_events == []
    assert all(not v["ids"] for v in data.families.values())
    full = _data()
    assert len(full.network_events) == 40 and len(full.network_baselines) == 80
    assert len(full.artefact_events) == 40 and len(full.artefact_baselines) == 80
    assert sum(len(v["ids"]) for v in full.families.values()) == 40 * len(FAMILIES)


def test_section_6_9_2_sites_each_window_at_its_own_start_through_evaluate_central() -> None:
    """§6.9.2 on the central route sites each window's eggs at that window's start (round 8, K7).

    Oracle, §6.9.2's text: Δ is "aggregated over all windows in which the egg was active at that
    site", an egg that moved being "one unit at each site", and an egg's period in a window is
    "its period's at the window's start" (§6.9.1, whose file §6.9.2 reads). Each event is in 2004
    and its two baselines six and eight years later, as §4.5 matches them in any year of the set.
    Egg 1 moves from site A to site B on 2008-01-01, so its 2004 windows are A's and its baselines
    B's: neither unit has both arms, and egg 1 is in no regression. Egg 2 is installed at site C in
    2006 (absent from every event window, unsited before then): its baselines are C's, not unsited,
    and C has no event window. The other ten eggs never move. ⟨z²⟩ is taken here from its
    definition on the trial sums, (x − 100)²/50 over the seconds reported, and the slope by
    ``scipy.stats.linregress``. Tagging each baseline with its event's start, as the route did
    until 2026-12-08, makes eleven units (egg 1 at A, its 2004 windows against its later B
    baselines) and counts egg 2's 80 baseline windows unsited.
    """
    rng = np.random.default_rng(7)
    moved, installed = datetime(2008, 1, 1, tzinfo=UTC), datetime(2006, 1, 1, tzinfo=UTC)
    site_a, site_b, site_c = (1, 10.0, 20.0), (1, 50.0, 60.0), (2, -30.0, 120.0)

    def site_of(egg: int, when: datetime) -> tuple[int, float, float] | None:
        if egg == 1:
            return site_a if when < moved else site_b
        if egg == 2:
            return None if when < installed else site_c
        return (egg, float(egg), float(-egg))

    def window(t: datetime, eggs: tuple[int, ...]) -> Window:
        sums = rng.binomial(200, 0.5, size=(60, len(eggs))).astype(np.float32)
        valid = np.ones(sums.shape, dtype=bool)
        return Window(
            t_start=t,
            duration_seconds=60,
            egg_ids=eggs,
            trial_sums=sums,
            valid_mask=valid,
            out_of_bound=np.zeros_like(valid),
            roster_egg_ids=eggs,
        )

    def mean_z2(w: Window, egg: int) -> float:
        column = w.trial_sums[:, w.egg_ids.index(egg)].astype(np.float64)
        return float(np.mean((column - 100.0) ** 2 / 50.0))

    data = be.new_battery_data()
    events: list[Window] = []
    baselines: list[Window] = []
    t0 = datetime(2004, 1, 1, tzinfo=UTC)
    for k in range(40):
        t = t0 + timedelta(days=k)
        event = window(t, tuple(e for e in EGGS if e != 2))
        own = [window(t.replace(year=y), EGGS) for y in (2010, 2012)]
        events.append(event)
        baselines.extend(own)
        be.add_event(data, k, event, own, lambda egg, when: FAMILY[egg], tau=3, depth=5)
    fixed = [e for e in EGGS if e not in (1, 2)]
    units = {e: site_of(e, t0) for e in fixed}
    log_population = {
        100.0: {
            **{units[e]: 1.0 + 0.25 * e for e in fixed},
            site_a: 2.0,
            site_b: 3.0,
            site_c: 4.0,
        }
    }
    record = be.evaluate_central(
        data,
        coding={k: CATEGORIES[k % 3] for k in range(40)},
        site_of=site_of,
        log_population=log_population,
        c_phi=0.5,
        boot_seed=3,
        timing_p=lambda d: 1.0,
        depth=5,
        n_boot=200,
    )
    deltas = [
        float(np.mean([mean_z2(w, e) for w in events]))
        - float(np.mean([mean_z2(w, e) for w in baselines]))
        for e in fixed
    ]
    want = linregress([1.0 + 0.25 * e for e in fixed], deltas)
    assert (record["population_units"], record["population_unsited"]) == (10, 0)
    assert record["population_slope"] == pytest.approx(want.slope, rel=1e-9, abs=1e-12)


def test_the_central_record_keeps_each_interval_its_reporting_names_through_evaluate_central() -> (
    None
):
    """Round 8, K3 and K4, where every figure is read: the driver's world leaves its strata and
    §6.9.2 under K's minimums, so the values are held here. Oracles: §6.9.1's and §6.9.3's
    Reporting (each stratum's bootstrap interval) and §6.9.2's (β with its HC3 95% interval at α
    and at the fallback's α/4, robustness across 50, 100 and 200 km, the units left out, and the
    scatter of Δ against log-population with its fitted line), each
    from production's test run apart on contrasts and Δ built from the windows themselves
    (``family_contrasts``, ``category_contrasts``, ``egg_site_effects``), not from the streamed
    battery data. Twelve eggs, each at its own site, the population rising with the egg's number
    and differently at each radius; minimums low enough for every figure to be estimable."""
    import gcpsig.alternatives.device_family as df
    import gcpsig.alternatives.event_category as ec
    import gcpsig.alternatives.population_density as pd_
    from gcpsig.paths.features import stack_window_features

    rng = np.random.default_rng(11)
    data = be.new_battery_data()
    events: list[tuple[int, Window]] = []
    baselines: list[tuple[int, Window]] = []
    for k in range(40):
        t = T0 + timedelta(days=k)
        event = _window(rng, t)
        own = [_window(rng, t + timedelta(hours=h)) for h in (1, 2)]
        events.append((k, event))
        baselines.extend((k, b) for b in own)
        be.add_event(data, k, event, own, lambda egg, when: FAMILY[egg], tau=3, depth=5)

    def site_of(egg: int, when: datetime) -> tuple[int, float, float]:
        return (egg, float(egg), float(-egg))

    log_population = {
        r: {site_of(e, T0): 1.0 + 0.25 * e + (e % 3) * r / 400.0 for e in EGGS}
        for r in pd_.ROBUSTNESS_RADII_KM
    }
    coding = {k: CATEGORIES[k % 3] for k in range(40)}
    mins = {
        "eggs_per_family_per_event": 4,
        "events_per_family": 30,
        "events_per_egg": 30,
        "contributing_eggs": 10,
        "events_per_category": 10,
    }
    record = be.evaluate_central(
        data,
        coding=coding,
        site_of=site_of,
        log_population=log_population,
        c_phi=0.5,
        boot_seed=5,
        timing_p=lambda d: 1.0,
        depth=5,
        n_boot=200,
        minimums=mins,
    )
    effects, _ = pd_.egg_site_effects([w for _, w in events], [w for _, w in baselines], site_of)

    def population(alpha: float) -> pd_.PopulationDensityResult:
        return pd_.run_population_density_test(
            effects,
            log_population,
            min_events=mins["events_per_egg"],
            min_eggs=mins["contributing_eggs"],
            alpha=alpha,
        )

    at_alpha, at_fallback = population(0.05), population(0.0125)
    assert at_alpha.slope is not None and at_fallback.slope is not None
    assert record["population_interval"] == {
        "0.05": pytest.approx(list(at_alpha.slope.interval), rel=1e-9),
        "0.0125": pytest.approx(list(at_fallback.slope.interval), rel=1e-9),
    }
    # The fallback's interval is the wider: the two are not one number written twice.
    assert at_fallback.slope.interval[0] < at_alpha.slope.interval[0]
    assert set(record["population_robustness"]) == {"50", "100", "200"}
    for radius, fit in at_alpha.robustness.items():
        assert fit is not None
        assert record["population_robustness"][radius] == {
            "beta": pytest.approx(fit.beta, rel=1e-9),
            "interval": pytest.approx(list(fit.interval), rel=1e-9),
        }
    assert record["population_excluded"] == {
        why: [list(u) if isinstance(u, tuple) else u for u in units]
        for why, units in at_alpha.excluded_eggs.items()
    }
    # §6.9.2's 'scatter of Δ_egg against log-population with fitted line' (review round 9's fixer,
    # 2026-12-10): each unit's regressor is the one given at 100 km and its Δ the one taken from
    # the windows apart; a line fitted to the record's points by numpy.polyfit, not the test's
    # estimator, is the slope and fitted line the record keeps.
    scatter = record["population_scatter"]
    units = [tuple(u) for u in scatter["units"]]
    assert units == list(at_alpha.contributing_eggs) and len(units) >= 10
    assert scatter["log_population"] == [log_population[100.0][u] for u in units]
    assert scatter["delta"] == pytest.approx([effects[u].delta for u in units], rel=1e-9)
    beta, intercept = np.polyfit(scatter["log_population"], scatter["delta"], 1)
    assert scatter["fitted_line"] == {
        "beta": pytest.approx(beta, rel=1e-9),
        "intercept": pytest.approx(intercept, rel=1e-9),
    }
    contrasts, exclusions = df.family_contrasts(
        events, baselines, lambda egg, when: FAMILY[egg], tau=3, depth=5
    )
    ids = [k for k, _ in events]
    by_family = df.run_device_family_test(
        contrasts, ids, depth=5, c_phi=0.5, seed=5, n_boot=200, min_events=30
    )
    assert record["device_family_mmd2_interval"] == {
        f: None if ci is None else pytest.approx(list(ci), rel=1e-9)
        for f, ci in by_family.mmd2_interval.items()
    }
    assert any(ci is not None for ci in record["device_family_mmd2_interval"].values())
    assert record["device_family_exclusions"] == {
        f: {
            "events_under_minimum": len(left.events_under_minimum),
            "events_without_subpath": len(left.events_without_subpath),
            "baselines_left_out": left.baselines_left_out,
        }
        for f, left in exclusions.items()
    }
    features = stack_window_features(
        [w for _, w in events] + [w for _, w in baselines], tau=3, depth=5
    )
    categories, _ = ec.category_contrasts(
        ids, [k for k, _ in baselines], features[: len(ids)], features[len(ids) :], coding
    )
    by_category = ec.run_event_category_test(
        categories, ids, depth=5, c_phi=0.5, seed=5, n_boot=200, min_events=10
    )
    assert record["event_category_mmd2_interval"] == {
        c: None if ci is None else pytest.approx(list(ci), rel=1e-9)
        for c, ci in by_category.mmd2_interval.items()
    }
    assert any(ci is not None for ci in record["event_category_mmd2_interval"].values())
