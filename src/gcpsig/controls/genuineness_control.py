"""§6.8.6's own two-sided positive control: does the genuineness gate discriminate.

The gate (:mod:`.genuineness`) decides whether a rejection is *genuinely distributed* or
*carried by a ≤ 10 % subset*. The spec attaches its own validation:

    "a *uniform* generator-(ii) injection (all eggs / all windows) at **2ρ_w** must **survive**
    the gate (no admissible removal leaves less than a third of ES_full) in at least 190 of 200
    replicates, and a **single-egg marginal anomaly** (a generator-(i)-type mean shift of 0.1 SD
    on one carrier egg, all windows) must **trigger** it in at least 190 of 200, with the
    triggering subset required to be *that egg* rather than merely some admissible subset, and no
    other egg's removal leaving less than a third. This is the gate's own two-sided positive
    control."

*(Until amendment 2026-11-19 (second entry) both halves were read against the floor: "no
admissible removal drops ES below the floor", and "no other egg below the floor".)*

This module is that control's construction and its verdict rule, on a small synthetic geometry
with a self-scaling floor. The registered read at §9.2's geometry is
:mod:`gcpsig.controls.runners.genuineness_validation`. *(This quoted §6.8.6 before amendment 2026-07-29, with
a "subset-concentrated generator-(ii)" arm and the build "deferred", until 2026-10-30, when §6.8.6
took the amendment's text: the ``controls/`` round, chunk 1, lens 1, K2; and it took the seventh
entry's the same day. Below, "the spec" in the 2026-07-29 measurement means the paragraph as it
then read.)*

Two-sided is the point. A gate that never triggers passes the survive half trivially; a
gate that always triggers passes the trigger half trivially. Only the pair shows it
*discriminates* — which is exactly what the O6/O7 boundary is asked to do.

How it is assembled — composed, not reimplemented
--------------------------------------------------
Every piece but one already existed and is reused verbatim. The network aggregate is computed
here (:func:`_network_z`), not through ``Window.network_z_series`` as the floor's baselines are; a
test pins the two equal to 1e-12 on the same trial sums. *(This said every piece was reused, "rather
than a parallel one", until 2026-11-05: the ``controls/`` round, chunk 3, lens 8, L7.)*

- :class:`~gcpsig.controls.synthetic.InterEggCorrelationGenerator` — generator (ii), the
  equicorrelated-eggs substrate the §6.8 injections are built on.
- :class:`~gcpsig.controls.synthetic.BinomialNullGenerator` — the null marginal.
- :func:`~gcpsig.paths.features.subpath_expected_signature` — the §5.1 per-window feature
  (amendment 2026-07-11), applied to the network-aggregate z-series.
- :func:`~gcpsig.supervised.test_a.run_test_a_on_features` — the Test-A statistic whose
  MMD² *is* the gate's ES.

The leave-out then re-runs that same statistic on the reduced set, which is what §6.8.6
requires ("each leave-out re-runs the **identical** Phase-3 pipeline").

What this control does and does not establish
----------------------------------------------
It establishes that the gate **separates a uniform effect from a subset-concentrated one**
at a chosen magnitude, on synthetic null data, with the real feature and statistic path.

It does **not** establish the gate's operating characteristics at GCP scale: the injection
magnitude here is chosen to put the full-set ES clearly above the floor and the
concentrated leave-out clearly under a third of it, because the control's job is discrimination,
not sensitivity. The §9.2 floor, the §6.8.7 anchor and the real network geometry all set the
scale at which the gate would actually operate, and none of them is exercised here. A
sensitivity curve — how small a sliver, at what magnitude, still trips it — is a separate
measurement and is not attempted.

Baselines here are drawn from the same null generator rather than §4.5-matched to real
event windows; the control tests the gate, not the matching.

References
----------
- ``docs/pre_registration.md`` §6.8.6 (the gate and this control), §6.8 item 3 (the generator
  roster); ``docs/phase6_diagnostics.md`` 2026-10-30 (the design measured at §9.2's geometry, which
  this small control does not reach).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.config import RNG_SEED
from gcpsig.controls.genuineness import (
    N_INTEGRITY_METRICS,
    N_TERTILES,
    GateVerdict,
    GenuinenessReport,
    SubsetFamily,
    SubsetResult,
    genuineness_gate,
    integrity_subsets,
    leverage_decile,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    MeanShiftGenerator,
)
from gcpsig.paths.features import phi_weight, subpath_expected_signature
from gcpsig.supervised.test_a import run_test_a_on_features

#: Sub-path length τ_s for the §5.1 feature (the route-(c) headline).
CONTROL_TAU: Final[int] = 3

#: Signature depth — the locked headline L = 5.
CONTROL_DEPTH: Final[int] = 5

#: The φ-scaling c, provisional until §9 locks it (§6.8.6: "locked c").
PROVISIONAL_C: Final[float] = 0.5

#: The egg that carries the anomaly in the concentrated arm.
CARRIER_EGG: Final[int] = 0

#: Permutation count for the control's Test-A runs. Far below B_PREREG by design: this is a
#: calibration of the GATE's discrimination, not a reportable verdict, and the quantity it
#: reads is the effect size rather than the p-value.
CONTROL_PERMUTATIONS: Final[int] = 50


@dataclass(frozen=True, eq=False)
class InjectedArchive:
    """Synthetic event/baseline windows with a known injection layout."""

    #: ``(n_windows, T, n_eggs)`` event-window trial sums.
    events: npt.NDArray[np.float64]
    #: ``(n_windows, T, n_eggs)`` baseline-window trial sums.
    baselines: npt.NDArray[np.float64]
    #: Calendar year label per event window (for the LOYO axis).
    years: npt.NDArray[np.int64]
    #: The single egg carrying the anomaly when concentrated, else ``None``.
    carrier_egg: int | None
    #: ``(n_windows, 3)`` §6.9.4 metrics, independent of the injection, as they are of a uniform
    #: effect.
    integrity: npt.NDArray[np.float64]


def _network_z(
    window: npt.NDArray[np.float64], *, eggs: npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    """Network-aggregate z-series over the given eggs — the §5.1 step-1/2 output.

    Per-egg z is standardised against the Binomial(200, ½) null moments, then averaged
    across eggs and re-scaled by ``√n`` so the aggregate has unit variance under the null.
    """
    z = (window[:, eggs] - 100.0) / np.sqrt(50.0)
    return np.asarray(z.mean(axis=1) * np.sqrt(eggs.size), dtype=np.float64)


def _features(
    windows: npt.NDArray[np.float64], *, eggs: npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    """Stack per-window §5.1 sub-path expected signatures over a chosen egg support."""
    return np.stack(
        [
            subpath_expected_signature(
                _network_z(w, eggs=eggs), tau=CONTROL_TAU, depth=CONTROL_DEPTH
            )
            for w in windows
        ]
    )


def effect_size(
    archive: InjectedArchive,
    *,
    keep_windows: npt.NDArray[np.bool_] | None = None,
    keep_eggs: npt.NDArray[np.int64] | None = None,
    c_phi: float = PROVISIONAL_C,
    seed: int = RNG_SEED,
) -> float:
    """Test-A MMD² over a window/egg subset — the gate's ES, re-measured after a leave-out.

    Dropping *eggs* re-derives the network aggregate over the reduced support, which is the
    point of the LOEO axis: an effect carried by one egg should not survive its removal.
    """
    eggs = np.arange(archive.events.shape[2], dtype=np.int64) if keep_eggs is None else keep_eggs
    mask = np.ones(archive.events.shape[0], dtype=bool) if keep_windows is None else keep_windows
    result = run_test_a_on_features(
        _features(archive.events[mask], eggs=eggs),
        _features(archive.baselines[mask], eggs=eggs),
        depth=CONTROL_DEPTH,
        T_seconds=archive.events.shape[1],
        c_phi=c_phi,
        kernel="linear",
        B=CONTROL_PERMUTATIONS,
        seed=seed,
        # §6.8.6 genuineness gate: a CONTROL comparing MMD² across leave-one-egg-out and
        # leave-out-a-window-subset refits. It reads an effect size, never a p-value, so the
        # permutation floor does not apply — and CONTROL_PERMUTATIONS is small by design because
        # the gate re-runs it once per egg and per year.
        exploratory_reason="§6.8.6 genuineness control — effect-size gate, no p-value",
    )
    return float(result.mmd_squared)


def build_injected_archive(
    *,
    concentrated: bool,
    rho: float = 0.30,
    concentrated_delta_sigma: float = 6.0,
    n_windows: int = 24,
    n_seconds: int = 60,
    n_eggs: int = 12,
    n_years: int = 4,
    seed: int = RNG_SEED,
) -> InjectedArchive:
    """Build the uniform generator-(ii) injection or the single-egg mean shift.

    ``concentrated=False`` — the **uniform** arm: every egg, every event window carries the
    equicorrelation ρ. The effect is distributed, so no ≤ 10 % removal should reach it.

    ``concentrated=True`` — the **carrier** arm: one egg carries a mean shift in every window;
    the remaining eggs are independent null.

    Why a single-egg marginal anomaly, and NOT generator (ii)
    ---------------------------------------------------------
    The spec calls for a "subset-concentrated **generator-(ii)** injection". Measured
    2026-07-29, that construction **cannot exercise this gate on the aggregate path**, in
    two distinct ways:

    - **Concentrated by window** (one year, or a leverage-decile): the event sample becomes a
      heterogeneous mixture and the *unbiased* MMD² goes **negative** — ES = −6.1e2 / −1.5e3
      / −1.6e3 at ρ = 0.60 / 0.75 / 0.90, more negative as the injection strengthens. There
      is no rejection to gate.
    - **Concentrated by egg** (a correlated pair, the minimal genuine generator-(ii)
      structure): the aggregate barely moves — full ES ≈ −0.4 at ρ = 0.95 against +2.9e3 for
      the uniform arm. A pair contributes ~2ρ/N to the aggregate's variance, so the network
      average is **structurally blind** to it.

    That second result is not a defect of the control; it is the study's own thesis. The
    aggregate path cannot see concentrated inter-egg structure — the XOR-cancellation
    critique and "what the aggregate analysis cannot see" say exactly this. So a
    generator-(ii) effect confined to ≤ 10 % of the network is aggregate-invisible **by
    construction**, and the gate's Outcome-7 trigger on the egg axis must in practice be
    driven by a **single-egg marginal anomaly** — generator (i)/(iii) territory — which the
    aggregate *is* sensitive to.

    So the concentrated arm injects a mean shift into one carrier egg. Removing the carrier
    collapses the full ES and removing an uninvolved egg leaves it, which is the discrimination
    the gate needs (at §9.2's geometry, ``docs/phase6_diagnostics.md`` 2026-10-30).

    §6.8.6 was amended accordingly (amendment 2026-07-29, carried into the section 2026-10-30).

    ``concentrated_delta_sigma`` sizes the carrier anomaly so the full-set ES sits above the
    floor and the carrier's removal leaves under a third of it (the counts that follow were read
    against the floor and are the same against a third, re-read 2026-11-19: where the rule does
    not hold the full-set ES is under the floor): at this module's default geometry the rule
    :attr:`TwoSidedControlResult.discriminates` reads held on 10 of 10 seeds at 6, and 0 of 10 at
    3. The second count is sensitive to the geometry: at 11 eggs it reads 5 of 10, and at 59 s a
    window 1 of 10 (measured, the ``controls/`` round, chunk 3, lens 8, L3). It was 0.9, where the full-set ES never reached the floor (the ``controls/`` round, chunk 3,
    lens 1, K4).
    """
    if n_eggs < 3:
        raise ValueError("need at least 3 eggs so a correlated pair is a proper subset")
    if n_years < 1:
        raise ValueError(f"need a calendar year; got {n_years}")
    rng = np.random.default_rng(seed)
    null = BinomialNullGenerator()
    correlated = InterEggCorrelationGenerator(rho=rho)
    carrier = MeanShiftGenerator(delta_sigma=concentrated_delta_sigma)
    years = np.arange(n_windows, dtype=np.int64) * n_years // n_windows
    carried_by = CARRIER_EGG if concentrated else None

    def _draw() -> int:
        return int(rng.integers(1 << 30))

    events: list[npt.NDArray[np.float64]] = []
    baselines: list[npt.NDArray[np.float64]] = []
    for _ in range(n_windows):
        baselines.append(
            np.asarray(null.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
        )
        if not concentrated:
            events.append(
                np.asarray(correlated.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
            )
            continue
        # Null everywhere, with the anomaly written into the carrier egg alone.
        window = np.asarray(null.generate(n_seconds, n_eggs, seed=_draw()), dtype=np.float64)
        window[:, [CARRIER_EGG]] = np.asarray(
            carrier.generate(n_seconds, 1, seed=_draw()), dtype=np.float64
        )
        events.append(window)

    return InjectedArchive(
        events=np.stack(events),
        baselines=np.stack(baselines),
        years=years,
        carrier_egg=carried_by,
        integrity=rng.random((n_windows, N_INTEGRITY_METRICS)),
    )


def egg_name(egg: int) -> str:
    """Return the name the egg axis gives an egg."""
    return f"egg-{egg}"


def run_gate_on_archive(
    archive: InjectedArchive, *, es_floor: float, c_phi: float = PROVISIONAL_C
) -> GenuinenessReport:
    """Assemble the four §6.8.6 axes over an injected archive and run the gate."""
    n_windows, _, n_eggs = archive.events.shape
    all_eggs = np.arange(n_eggs, dtype=np.int64)
    es_full = effect_size(archive, c_phi=c_phi)
    subsets: list[SubsetResult] = []

    def without(ids: npt.NDArray[np.int64]) -> tuple[float, float]:
        keep = np.ones(n_windows, dtype=bool)
        keep[ids] = False
        return float((~keep).mean()), effect_size(archive, keep_windows=keep, c_phi=c_phi)

    def add(family: SubsetFamily, name: str, ids: npt.NDArray[np.int64]) -> None:
        share, es_without = without(ids)
        subsets.append(SubsetResult(family, name, share, es_without))

    # Axis 2 — leave-one-egg-out. A single egg holds 1/N of the evidence, so N < 10 leaves the
    # axis non-triggering by construction.
    for egg in range(n_eggs):
        subsets.append(
            SubsetResult(
                family=SubsetFamily.SINGLE_EGG,
                name=egg_name(egg),
                event_window_share=1.0 / n_eggs,
                es_without=effect_size(archive, keep_eggs=all_eggs[all_eggs != egg], c_phi=c_phi),
            )
        )

    # Axis 3 — leave-one-calendar-year-out, and the global leverage decile, reported only.
    years = [f"year-{int(y)}" for y in np.unique(archive.years)]
    for year, name in zip(np.unique(archive.years), years, strict=True):
        add(SubsetFamily.CALENDAR_YEAR, name, np.flatnonzero(archive.years == year))
    add(
        SubsetFamily.LEVERAGE_DECILE,
        "leverage-decile",
        leverage_decile(
            phi_weight(_features(archive.events, eggs=all_eggs), c=c_phi, depth=CONTROL_DEPTH),
            phi_weight(_features(archive.baselines, eggs=all_eggs), c=c_phi, depth=CONTROL_DEPTH),
        ),
    )

    # Axes 1 and 4 — tertiles, diagnostic context only (inadmissible by family; the sliver below
    # can trigger). A
    # synthetic network has one active-egg count, so its count tertiles are the windows' order.
    for i, ids in enumerate(np.array_split(np.arange(n_windows, dtype=np.int64), N_TERTILES), 1):
        add(SubsetFamily.COUNT_TERTILE, f"count-tertile-{i}", ids)
    tertiles, sliver = integrity_subsets(archive.integrity)
    for i, ids in enumerate(tertiles, 1):
        add(SubsetFamily.INTEGRITY_TERTILE, f"integrity-tertile-{i}", ids)
    add(SubsetFamily.INTEGRITY_SLIVER, "integrity-sliver", sliver)

    return genuineness_gate(
        tuple(subsets),
        es_full=es_full,
        es_floor=es_floor,
        eggs=[egg_name(e) for e in range(n_eggs)],
        years=years,
    )


def carrier_triggered(report: GenuinenessReport) -> bool:
    """§6.8.6's trigger half: the carrier egg triggers, and no other egg carries the effect.

    "The triggering subset required to be *that egg* rather than merely some admissible subset."
    This read the verdict alone, which an archive with no anomaly passed (the ``controls/`` round,
    chunk 3, lens 1, K4). An egg carries the effect when its removal leaves under a third of it;
    the other eggs were read against the floor until amendment 2026-11-19, second entry.
    """
    trigger = report.triggering_subset
    if trigger is None:
        return False
    others = [
        s
        for s in report.subsets
        if s.family is SubsetFamily.SINGLE_EGG and s.name != egg_name(CARRIER_EGG)
    ]
    return trigger.name == egg_name(CARRIER_EGG) and not any(
        s.carries(report.es_full) for s in others
    )


@dataclass(frozen=True)
class TwoSidedControlResult:
    """The control's verdict: the gate must survive uniform AND trigger concentrated."""

    uniform: GenuinenessReport
    concentrated: GenuinenessReport

    @property
    def discriminates(self) -> bool:
        """§6.8.6's two halves: the uniform arm survives, and :func:`carrier_triggered` holds."""
        return self.uniform.verdict is GateVerdict.SURVIVED and carrier_triggered(self.concentrated)


def two_sided_control(
    *,
    es_floor_fraction: float = 0.5,
    seed: int = RNG_SEED,
    c_phi: float = PROVISIONAL_C,
    **archive_kwargs: object,
) -> TwoSidedControlResult:
    """Run both arms and report whether the gate discriminates.

    ``es_floor_fraction`` sets the floor as a fraction of the **uniform** arm's full-set
    ES. In production the floor is the §9.2 threshold (anchor-gated); here it is derived
    from the uniform arm so the control is self-scaling and does not smuggle in a magnitude
    the synthetic geometry cannot support — stated plainly because it means this control
    validates *discrimination*, not calibration against the real floor.
    """
    uniform_archive = build_injected_archive(concentrated=False, seed=seed, **archive_kwargs)  # type: ignore[arg-type]
    floor = effect_size(uniform_archive, c_phi=c_phi) * es_floor_fraction
    concentrated_archive = build_injected_archive(concentrated=True, seed=seed, **archive_kwargs)  # type: ignore[arg-type]
    return TwoSidedControlResult(
        uniform=run_gate_on_archive(uniform_archive, es_floor=floor, c_phi=c_phi),
        concentrated=run_gate_on_archive(concentrated_archive, es_floor=floor, c_phi=c_phi),
    )
