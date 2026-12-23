# Phase 6 Diagnostics

Running notes on under-specified points, decisions, and open questions
encountered while implementing `src/gcpsig/controls/`. Items here are
*implementation-time* clarifications; pre-registered protocol decisions
live in `docs/amendments.md` if and only if they alter §6.8 or §9 of
the pre-registration.

A separate file from `phase1_diagnostics.md` because Phase 6 is a
distinct module with its own design questions. Both files use the same
date-tagged entry convention.

## 2026-05-07 — First chunk: generators + calibration utilities

### Scope of this commit

Per the user's Path A decision: build the synthetic-data substrate and
the calibration primitives now; defer the four control runners
(pseudorandom, shuffled-event, synthetic-injection, XOR-ablation) until
Phase 3 Test A and Test B exist. The runners are the only consumers of
these primitives that need Phase 3 in place; the primitives themselves
are stand-alone and exercisable today.

Files added:

- `src/gcpsig/config.py` — pinned `RNG_SEED`.
- `src/gcpsig/controls/synthetic.py` — four generators + `PseudoArchiveEmitter`.
- `src/gcpsig/controls/calibration_utils.py` — `ks_uniformity_test`,
  `power_curve`, `autocorrelation_block_length`.
- `tests/controls/test_synthetic.py`, `tests/controls/test_calibration_utils.py`.

### Decisions made on under-specified points

1. **`gcpsig.config.RNG_SEED` did not exist before this commit.**
   `CLAUDE.md` references it as the single source of truth for
   randomness, and `docs/pre_registration.md` Appendix A flags it as
   "fixed at lock-in". Before today the repo had no `gcpsig.config`
   module — every Phase 1 test that needed randomness rolled its own
   seed. Created `src/gcpsig/config.py` with a pinned integer
   `RNG_SEED = 20_260_506` (the ISO date the seed was first committed,
   to give it a traceable provenance). The numerical magnitude is not
   load-bearing — anything fixed would do — but tying the value to
   today's date makes its origin auditable. At OSF lock-in the same
   integer is recorded in `docs/pre_registration.md` and treated as
   immutable thereafter.

2. **Generator API is parameter-bound objects, not pure functions.**
   The user spec named the generators with constructor parameters
   (`MeanShiftGenerator(delta_sigma)`, `TemporalCorrelationGenerator(rho)`,
   `MarginalBiasGenerator(p_offset)`). Settled on a uniform shape:
   the constructor binds the *distribution parameter*, and a
   `generate(n_seconds, n_eggs, *, seed=RNG_SEED)` method does the
   sampling. `BinomialNullGenerator` has no distribution parameter
   and an empty constructor. A `TrialSumGenerator` `Protocol` documents
   the shape so callers (notably `PseudoArchiveEmitter` and the future
   control runners) can be typed against the abstract contract.

3. **σ-units → Bernoulli rate conversion in `MeanShiftGenerator`.**
   Pre-registration §6.8.3 specifies "mean shifts δ ∈ {0.01, 0.05,
   0.1, 0.3, 0.5} σ into Binomial(200, 0.5 + δ/200) data". Read
   literally, `0.5 + δ/200` would treat δ as already being in
   probability units, which contradicts "shifts in σ" and the rest of
   the proposal where δ is in σ-units of the trial-sum distribution.
   The mathematically consistent reading is

       p_offset = δ · σ / n  =  δ · √50 / 200

   so that a per-trial mean shift of δ σ-units (i.e. shifting the
   trial-sum mean by `δ·√50`) corresponds to shifting `p` by
   `δ·√50/200 ≈ 0.00354·δ`. For δ = 0.1 σ this gives Δp ≈ 3.5×10⁻³,
   matching the literature's ~1/3 σ per-event characterisation when
   converted back. The implementation uses the consistent reading;
   the derivation is in the `MeanShiftGenerator` docstring. If the
   pre-registration meant the literal reading at §6.8.3, that needs an
   amendment; flagging here so the question is visible.

   > **Correction pointer (2026-07-10, anchor amendment):** the closing claim above — that
   > δ = 0.1 σ "match[es] the literature's ~1/3 σ per-event characterisation when converted
   > back" — is withdrawn: the per-second↔per-event conversion omits the √(T₀/2) aggregation
   > factor (a sustained per-second, per-egg 0.1 σ shift is a vastly super-GCP per-event
   > effect; and XOR cancels mean shifts anyway — generator (i) is a reference arm, per the
   > 2026-06-01 amendment). The σ→p conversion itself (p_offset = δ·√50/200) is correct and
   > unaffected; note in passing that its inline restatement "≈ 0.00354·δ" carries a factor-10
   > slip (√50/200 = 0.0354) while the δ = 0.1 value 3.5×10⁻³ is right. Corrected anchor:
   > `pre_registration.md` §6.8.7 (the [ξ₀, ρ_w] bracket).

4. **`MarginalBiasGenerator` parameterised in *probability units*, not
   σ-units.** Mathematically equivalent to `MeanShiftGenerator` under
   `p_offset = delta_sigma · √50 / 200`, and the equivalence is
   asserted in `test_equivalence_to_meanshift_under_conversion`. Two
   generators with overlapping behaviour exist because each control
   has its own natural parameterisation: the synthetic-injection power
   curve is parameterised in σ (the proposal's effect-size unit); the
   XOR ablation is parameterised in p (the natural input to the level-1
   MMD's response).

5. **`TemporalCorrelationGenerator` is Gaussian AR(1), not discrete.**
   The XOR-ablation control needs a process with (i) zero marginal
   bias (mean = 100), (ii) variance matching the GCP null (= 50), and
   (iii) controlled lag-1 autocorrelation ρ for level-2+ MMD to detect.
   A discrete construction (e.g. Pitt-Walker thinning of correlated
   Bernoullis) would match the marginal exactly but is significantly
   more complex; the simplest construction with the target moments and
   ACF is

       Y₀ ~ N(0, 50);   Yₜ = ρ · Yₜ₋₁ + εₜ,   εₜ ~ N(0, 50(1-ρ²));   Xₜ = 100 + Yₜ

   `Xₜ` has marginal mean 100, marginal variance 50, and lag-k ACF =
   ρᵏ exactly. The marginal is Gaussian rather than Binomial, but the
   pre-registration's XOR-ablation acceptance criterion (§6.8.4) only
   requires that level-1 MMD see no marginal deviation and level-2+
   MMD see the autocorrelation — the marginal's exact *shape* is not
   load-bearing. Documented as a deliberate choice in the
   `TemporalCorrelationGenerator` docstring. `Xₜ` is *not* clipped to
   `[0, 200]`; clipping would introduce a small marginal deviation
   that would contaminate the level-1-null arm of the ablation.

6. **`PseudoArchiveEmitter` writes byte-compatible parquet rather than a
   richer dataclass.** The user spec says synthetic outputs must be
   "byte-compatible with `evaluate_event` and downstream phases — the
   same code paths run on real and synthetic data." Concretely: same
   `PARQUET_SCHEMA` (timestamp ns UTC, egg_id int32, trial_sum float32,
   out_of_bound bool, rotten bool), same per-year file layout, same
   `{YYYY}.metadata.json` keys as `clean.YearSummary.to_metadata_dict`.
   `_build_synthetic_day_table` mirrors `clean.py::_build_day_table`'s
   sort and cast logic. Test
   `test_emit_one_day_schema_byte_compatible` asserts
   `pq.read_schema(parquet_path).equals(PARQUET_SCHEMA)`. Test
   `test_metadata_sidecar_keys_match_clean_module` pins the JSON key
   set to the cleaning module's keys.

7. **`PseudoArchiveEmitter` does not introduce nulls or rotten masking.**
   Synthetic data represents an *idealised* clean record: no network
   outages, no rotten eggs. The `rotten` column is always `False`;
   `null_trials` and `rotten_egg_seconds` are 0 in the metadata
   sidecar. `out_of_bound` *is* computed from the synthetic
   `trial_sum` using the same non-strict thresholds as `clean.py`
   (≥ 145 or ≤ 55), so a tail draw from `BinomialNullGenerator` that
   happens to land at 146 is flagged exactly as a real one would be —
   downstream `evaluate_event(exclude_out_of_bound=True)` behaves
   identically on synthetic and real data. If a future control needs
   to inject null trials or rotten periods, it should compose the
   appropriate masking step *after* generation and before emission;
   keeping the generator clean and the masking explicit.

8. **Per-day reproducibility via `numpy.random.SeedSequence`.**
   The user spec requires reproducibility (same seed → same output)
   across the whole archive, not just per call. Implemented by spawning
   one child `SeedSequence` per day from the parent `seed`, and using
   `child.generate_state(1, dtype=np.uint64)[0]` as the integer seed
   passed to `generator.generate(...)`. Two consequences worth flagging:
   - Adding a day to the date range changes only the *last* day's
     seed (older days' seeds are determined by their position relative
     to `start_date`), so historic content is stable across range
     extensions starting at the same `start_date`.
   - The same `(start_date, end_date, seed)` produces byte-identical
     parquet on two parallel runs. Test
     `test_reproducibility_same_seed_byte_identical` pins this.
   `power_curve` uses the same SeedSequence pattern: one child per
   delta, then one grandchild per simulation, so adding a `delta` to
   the grid does not perturb the seeds of pre-existing entries.

9. **`autocorrelation_block_length` zero-variance check uses
   `np.all(arr == arr[0])`, not a numerical-tolerance test on the
   variance.** First implementation tested `var0 == 0.0` after the
   FFT path; this fails on `np.full(100, 3.14)` because the mean of
   100 copies of 3.14 (in float64) introduces a `~1e-16` relative
   error in the centred series, leaving `var0 ≈ 1e-31` (tiny but
   non-zero). Switched to the structural check: if every entry equals
   the first, raise. This is the semantic intent and is exact under
   floating-point. The defensive `if var0 == 0.0` check inside
   `_acf_fft` remains as a private invariant for any future caller
   that bypasses the public function.

10. **`PowerCurveResult.is_monotonic_increasing` uses a slack
    tolerance, not strict monotonicity.** Pre-registration §6.8.3 says
    "power curve monotonically increasing in δ". With finite
    simulations the empirical curve will have small dips even when the
    true curve is monotone (the dip's standard error is two times
    `√(p(1-p)/n)`). The implementation accepts a `tolerance` argument;
    the default `0.05` corresponds to two standard errors at
    `n_simulations = 400` and power around 0.5 — comfortably above
    monte-carlo noise at the simulation budgets the synthetic-injection
    control will run with. The check is `power[i+1] >= power[i] - tol`,
    not absolute distance, so a sustained drop still fails the test.
    The acceptance threshold itself is not pre-registered; pinning the
    default to 0.05 here so the future synthetic-injection runner has
    a documented start point.

### Items still owed (Phase 6 work that depends on later phases)

- **§6.8.4 XOR-ablation control: thresholds need empirical recalibration
  during §9.2.** Phase 3 Tests A and B are now in place, and the
  XOR-ablation behaviour against `MarginalBiasGenerator` and
  `TemporalCorrelationGenerator` has been characterised against the
  locked Phase 2 path-construction pipeline (full discussion in
  `docs/phase3_diagnostics.md`, "XOR-ablation in synthetic form: literal
  vs idealised"). Two faithful properties of the truncated-signature
  representation make the pre-reg's strict claims untestable as
  pass/fail thresholds:

  1. **Marginal bias propagates to every signature level via the
     cumsum drift.** A path with deterministic mean drift `v · t` has
     non-zero level-`n` signature `v^{⊗ n} / n!` at every level, so
     the unbiased linear-kernel MMD² distinguishes biased from null
     paths at every level — not only at level 1.
  2. **AR(1) inflates the cumsum's level-1 variance.** Even with
     per-second marginal variance matched to the null,
     `Var(S_T) ≈ T · σ² · (1 + ρ)/(1 − ρ)` so the path displacement
     (level 1) carries information the AR(1) cohort encodes
     differently. Level-1 MMD² therefore *can* reject under (ii) at
     moderate ρ.

  Both behaviours are correct signature representation, not
  implementation bugs. Consequence: the literal pre-reg "level-1 MMD
  detects (i) but is null on (ii); level-2+ MMD detects (ii)" is
  testable only as the two **detects** half-claims; the two **null**
  half-claims do not robustly hold and the §7.6 level-share thresholds
  (>60% / <40%) are directional heuristics rather than unambiguous
  diagnostics.

  **Action when §9.2 calibration runs:** the synthetic-injection power
  curve at known δ on the tuning set will produce empirical
  distributions of *per-level MMD² shares* under known mechanisms (pure
  marginal shift, pure AR(1), and any combinations Phase 9.2 chooses to
  inject). Use those distributions to:
  - Set empirical thresholds for the §6.8.4 production control's
    pass/fail criteria (e.g. accept the control if the *directional*
    pattern of level-1-rejecting-strongest under (i) and level-2+
    rejecting-strongest under (ii) holds, rather than insisting on
    null-on-other-levels).
  - Recalibrate or re-justify the §7.6 level-1-share thresholds against
    the empirical distributions, or amend §7.6 to a directional
    interpretation if the 60% / 40% splits are not separating the two
    mechanisms cleanly on real-archive-scale samples.

  Either route — recalibration or amendment — must be recorded in
  `docs/amendments.md` before the production §6.8.4 control runs on
  the main set, per pre-reg §13.

- **Pseudorandom-archive integration.** `phase1_diagnostics.md` records
  that the GCP algorithmic pseudorandom dataset URL is not findable on
  the public site (8 plausible paths returned 404 on 2026-05-06), and
  `download.download_archive(pseudorandom=True)` raises
  `NotImplementedError`. `BinomialNullGenerator` stands in until the
  real dataset is recovered. Once it is, add a
  `PublishedPseudorandomGenerator` reading from a parquet copy of the
  GCP-supplied archive; the K-S uniformity check in §6.8.1 then runs
  on the recovered dataset rather than the substitute.
- **Four control runners.** Deferred per Path A. Each runner consumes:
  one or more generators here, the `PseudoArchiveEmitter`, the §9
  calibration utilities here, and (still to land) `Phase 3 Test A`
  (truncated sig-MMD, §6.1) and `Phase 3 Test B` (level-decomposed
  MMD, §6.2). Wire-up should be straightforward once those land.
- **§9 calibration entry points.** `select_phi_scaling` (§9.1),
  `calibrate_effect_size_threshold` (§9.2), and
  `calibrate_block_bootstrap_length` (§9.3) all need Phase 3
  Test A; only the third also needs the Phase 4 anomaly score
  (§6.6). Until then, `power_curve` and
  `autocorrelation_block_length` are the building blocks.

## 2026-05-14 — Runner kwarg discipline and lock-in audit step

The §9.3 (`calibrate_block_length`) and §9.1/§9.2/§6.8.3
(`run_power_sweep`) runners both expose tunable keyword arguments
(threshold, max_lag_seconds, selection_delta_sigma, target_power,
monotonic_tolerance, alpha_type_i, etc.). The defaults match the
pre-registration values exactly; the parameters exist so unit tests
can exercise selection / threshold / monotonicity logic on
non-standard grids without disabling the locked behaviour.

Discipline:

- **Production calibration runs use defaults exclusively.** No
  production lock-in run passes any of these kwargs.
- **Verdict file echoes the actual values.** Each runner's
  `config_echo` records every keyword argument it consumed; that
  echo is serialised verbatim into the verdict JSON. Any deviation
  from the pre-registered defaults is therefore visible in the
  ``git diff`` of the verdict file.
- **Lock-in audit step (mandatory before OSF registration).** As
  part of the lock-in checklist, run a one-line audit that compares
  each verdict file's ``config_echo`` against the pre-registered
  defaults and refuses to lock if any value differs without an
  accompanying ``docs/amendments.md`` entry. This codifies the
  discipline structurally; the runner's flexibility is for
  development only.

The audit step is cheap (a string-equality check against the
runners' ``DEFAULT_*`` constants and the documented grids) and goes
into the lock-in CLI in a later chunk alongside the
"refuse-to-overwrite + committed-verdict-file" mechanism already in
the `_verdict` module.

### §6.8.2 synthetic stand-in: two distinct claims

`run_shuffled_event_control` ships today against
`BinomialNullGenerator` while the GCP archive is unavailable. The
verdict file produced by that run tests **"the wiring works"** —
i.e. Test A is calibrated to ``Uniform(0, 1)`` under a strict
synthetic null, and the runner's seeding / output / verdict-writer
plumbing functions end-to-end. It does **not** test the §6.8.2
hypothesis in the pre-registration sense, which is **"the
baseline-matching procedure on real archive data introduces no
spurious signal under permuted event placement."** The two claims
share a test statistic but operate on different inputs and answer
different questions.

When the archive returns and the runner is swapped to draw real
windows at permuted tuning-set dates, that becomes the §6.8.2
verdict of record. The lock-in audit step (above) must:

- refuse to lock if the §6.8.2 verdict file's ``config_echo`` does
  not indicate a real-archive input source (e.g. via a
  ``synthetic_stand_in: false`` flag added at swap time, or by
  presence of a parquet-archive directory reference);
- treat the present synthetic verdict as **developer infrastructure
  evidence only**, never as evidence that §6.8.2 has been satisfied
  in the pre-registration sense.

This is one of the easiest mistakes for a future self to make once
the archive returns and the same runner name happens to "still
pass." Calling it out here so the audit catches it.

---

## 2026-06-14 — Cross-egg injection generators (§6.8 (ii), (iii), (iv)) for the Phase 5 battery

### Scope of this commit

The 2026-06-01 amendment (item 3) replaced §6.8's single marginal-mean-shift
injection with four generators run through the full Phase 3–5 pipeline. Three
of them did not exist: `controls/synthetic.py` shipped only `MeanShiftGenerator`
(generator (i)) and the two XOR-ablation generators (`MarginalBiasGenerator`,
`TemporalCorrelationGenerator`). This commit adds the missing three as a
stand-alone `controls/synthetic.py` addition with their own structure-recovery
tests, ahead of the Phase 5 implementation that consumes them:

- `InterEggCorrelationGenerator(rho)` — generator (ii), the relational effect.
- `VarianceInflationGenerator(variance_scale)` — generator (iii), non-relational.
- `SharedVolatilityGenerator(sigma_log_sd)` — generator (iv), nonlinear coupling.

They are general cross-egg generators, not Phase-5-specific: the φ/effect-size
recalibration (amendment item 4, still owed — see below) and any future power
work consume the same objects, so they live in `controls/synthetic.py` beside
the existing four rather than buried in the Phase 5 runner.

### Construction and the (ii)/(iii)/(iv) contrast

All three are Gaussian, match the null marginal (mean 100, variance 50), and
emit unclipped `float32` — the same conventions and rationale as
`TemporalCorrelationGenerator` (the discrete marginal shape is not load-bearing
for the level-2 structure the controls exercise; clipping would bias the
marginal). What distinguishes them is exactly the inter-egg structure Phase 5
must resolve:

- **(ii) inter-egg correlation.** Per second, `z_i = √ρ·g + √(1−ρ)·ε_i` with a
  common factor `g` shared across eggs. Every egg pair has contemporaneous
  correlation ρ; no temporal correlation; per-egg variance stays 50 for any ρ.
  The equicorrelation matrix `(1−ρ)I + ρ·11ᵀ` is PSD for ρ ∈ [0, 1) and any egg
  count, so the construction is always valid. → Phase 5 must REJECT (Outcome 1).
- **(iii) individual-egg variance inflation.** `z_i = √s·ε_i` with independent
  `ε_i`. Variance lifts to `50·s` on the diagonal; inter-egg correlation is 0.
  → Phase 5 must be NULL (Outcome 6). The (ii)-vs-(iii) separation at matched
  network variance is the Outcome-1-vs-6 discrimination §6.8 requires.
- **(iv) nonlinear shared volatility.** `z_i = σ(t)·ε_i` with a common
  log-normal `σ(t)² = exp(η − ω²/2)`, `η ~ N(0, ω²)`, independent `ε_i`. Centred
  so E[σ²] = 1 (variance stays 50). Linear correlation `Cov(z_i, z_j) = 0`;
  squared correlation `Cov(z_i², z_j²) = Var(σ²) = exp(ω²) − 1 > 0`. → the §6.7
  exploratory decomposition must read this as level-1-null / level-2-present. A
  per-second i.i.d. σ(t) suffices because Phase 5's contemporaneous kernel needs
  only that the volatility be shared across eggs at each second, not persistent
  in time.

### Structure-recovery tests

Each generator is tested on its defining claim, not just smoke-tested:
(ii) the off-diagonal correlation recovers ρ across ρ ∈ {0, 0.2, 0.5, 0.8} and
the lag-1 autocorrelation is null; (iii) the per-egg variance equals `50·s`
across s ∈ {1, 2, 4} while the off-diagonal correlation is null; (iv) the linear
inter-egg correlation is null while the squared correlation is positive and
matches the analytic `(e^{ω²} − 1)/(3e^{ω²} − 1)`, collapsing to zero at ω = 0.
Plus the standard shape/dtype/determinism/default-seed/validation tests. Sample
sizes (10⁵–2×10⁵ seconds) put the tolerances many σ from the truth under the
fixed seed, so the tests are not flaky.

### Still owed (carried, not fixed here)

`power_sweep` (§9.1 / §9.2 / §6.8.3) still calibrates the φ-scaling and
effect-size threshold on `MeanShiftGenerator` (generator (i)); amendment item 4
re-targets both to generator (ii) at the GCP-scale effect (ρ ≈ 1/3 σ). That is a
pre-registration-conformance fix to the Phase 3/6 calibration runner, out of
scope for this Phase-5 chunk and logged here so it is not lost.

## 2026-07-10 — §6.8.7 event-set calibration: production run at the corrected anchor

The first production run of the event-set calibration engine
(`gcpsig.controls.runners.event_set_calibration`, commit 8e9ce61; the Stage-B
build of the 2026-07-10 anchor amendment). All synthetic; no real-archive data.
Config: M = 450 events × T = 900 s centred windows, 10 matched baselines per
event, N_cal = 30 eggs, depth 5, c = 1, B = 10,000, α = 0.05, seed = RNG_SEED,
100 replicates per grid point (200 for the floor batch); 4 workers,
wall = 8.9 h (curve) + 1.7 h (Phase-5 floor). Checkpoints:
`results/event_set_calibration/*.json` (gitignored; values transcribed here).

### The §6.8.7 bracket power curve (pass 1, c = 1) — Test A and Phase 5 on the same draws

| ρ | Test-A power (95% CI) | median set-MMD² | P5-joint power | median P5 MMD² | routing both/A-only/P5-only/neither |
|---|---|---|---|---|---|
| 1.420e-05 | 0.05 (0.022, 0.112) | −1.08e+12 | 0.05 | −1.30e-04 | 0/5/5/90 |
| 2.569e-05 | 0.03 (0.010, 0.085) | −1.00e+12 | 0.05 | −2.08e-04 | 0/3/5/92 |
| **4.260e-05 (ξ₀)** | **0.03 (0.010, 0.085)** | −6.42e+11 | 0.04 | −2.20e-04 | 1/2/3/94 |
| 4.647e-05 | 0.03 (0.010, 0.085) | −1.17e+12 | 0.03 | −1.91e-04 | 0/3/3/94 |
| 8.407e-05 | 0.01 (0.002, 0.054) | −1.08e+12 | 0.10 | 1.84e-04 | 0/1/10/89 |
| 1.521e-04 | 0.07 (0.034, 0.137) | −1.13e+12 | 0.23 | 5.61e-04 | 3/4/20/73 |
| 2.751e-04 | 0.05 (0.022, 0.112) | −1.20e+12 | 0.76 | 2.24e-03 | 5/0/71/24 |
| 4.977e-04 | 0.07 (0.034, 0.137) | −1.18e+12 | 1.00 | 8.48e-03 | 7/0/93/0 |
| **5.429e-04 (ρ_w)** | **0.04 (0.016, 0.098)** | −1.44e+12 | **1.00** | 9.79e-03 | **4/0/96/0** |
| 9.004e-04 | 0.07 (0.034, 0.137) | −1.26e+12 | 1.00 | 2.69e-02 | 7/0/93/0 |
| 1.629e-03 | 0.06 (0.028, 0.125) | −7.24e+11 | 1.00 | 8.38e-02 | 6/0/94/0 |

### Verdicts and measured values

- **§6.8.3 gate (set-level power ≥ 0.80 at ρ_w): FAIL.** Test-A power at ρ_w is
  0.04 (CI 0.016–0.098) — indistinguishable from the Type-I level — and the
  whole curve is flat at ≈ α across the bracket, including its 3ρ_w top.
  Power at ξ₀: 0.03 (CI 0.010–0.085) — recorded per §6.8.7.
- **§9.2 deliverable (b): ρ\* does not exist within the bracket** (never
  extrapolated). Consequently the §9.1 c-selection, the §9.2 clean-rejection
  threshold, the §6.8.6 gate floor (S1) and the §7.2 Test-C AUC floor are
  **undefined at the corrected anchor** — a recorded calibration failure per
  §10 ("blocks the tests that consume it"); the resolution is a pending
  amendment decision, not a silent workaround.
- **Why Test A is blind here (measured, not assumed):** at c = 1 the set-level
  MMD² is dominated by level-5 signature noise — the median total is *negative*
  (≈ −1e12) at every grid point, so the §7.6 level shares **degenerate**
  (all-zero by the Test-B nonpositive-total convention) across the bracket.
  The locked c-grid {1.0, 1.5, 2.0, 3.0} can only *up-weight* the high levels
  further; no grid member down-weights them. (A per-level power measurement at
  the anchors — is the level-2 block alone informative? — is the follow-up
  arm; appended below when complete.)
- **Phase 5 (M_b joint) detects at bracket scale:** power crosses 0.80 at
  **ρ\*_P5 ≈ 3.04e-04** (log-interpolated; measured power there 0.885,
  CI 0.833–0.922, n = 200), saturating at 1.00 from ≈ 5e-04. The **§6.7/§7.2
  Phase-5 joint-RBF floor = 3.166e-03** (median set-level joint-RBF MMD² at
  ρ\*_P5) — the S2 value, provisional pre-lock. Per-summary powers at ρ\*_P5:
  **off-diagonal mean 0.985, spectral radius 0.04, participation ratio 0.045**
  — at honest scale the detection is carried entirely by the off-diagonal
  mean; the spectral coordinates are MP-noise-blind at per-window T = 900
  (consistent with the §15 q = N/T analysis and the 2026-06-25 flat-SNR
  ρ√T picture).
- **O1/O8 routing at honest scale (the flagged finding):** in the detectable
  region (ρ ≥ 2.75e-04) **71–96% of true generator-(ii) replicates produce the
  Outcome-8 pattern** (Test-A null ∧ Phase-5 reject); at ρ_w it is 96/100, with
  0 Test-A-only and 4 both. There is **no regime in the bracket where routing
  to Outcome 1 is reliable**: genuinely aggregate-visible correlation at
  GCP scale is read by the locked protocol as Outcome 8. Material leakage →
  the routing-caveat amendment is now a live follow-up decision (per the
  Stage-B scoping: reported, not pre-committed).

### Pending decisions this run queues (owner: protocol)

1. **§6.8.3/§9.2 calibration failure at the corrected anchor** — candidate
   routes: extend the φ-grid below 1 (level-down-weighting), promote a
   level-targeted statistic, re-scope Test A's confirmatory role at honest
   scale, or accept-and-disclose (§6.8.7's model-dependence disclosure already
   scopes the null). Requires an amendment; blocked on the per-level power
   follow-up below.
2. **O1/O8 routing caveat** — §7.4's O1-vs-O8 split keys on the Test-A verdict,
   which this run shows is ≈ α-level noise at bracket scale.

### Per-level power follow-up (2026-07-11) — the c-grid is not the problem

Per-level set-level Test-A power (each level's own linear-MMD² permutation p at
α = 0.05; same geometry/engine, ARM_SLOT 7; ρ_w n = 200, ξ₀ n = 100;
`results/event_set_calibration/per_level_power.json`):

| ρ | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|
| ρ_w = 5.429e-04 | 0.060 | 0.070 | 0.060 | 0.055 | 0.045 |
| ξ₀ = 4.260e-05 | 0.020 | 0.060 | 0.050 | 0.050 | 0.040 |

Median per-level p ≈ 0.44–0.57 everywhere (uniform-ish). **Every level
individually — including level 2, where the (N−1)ρ variance signal lives — is
at Type-I level.** A φ-weighted sum of individually powerless levels is
powerless at every c, so **no φ-grid (including c < 1) rescues Test A at
bracket scale: the signature-MMD on the network-aggregate path is structurally
underpowered at honest GCP scale at this geometry**, not mis-weighted.

Why (the measured picture, consistent with the arithmetic): the level-2
signature features are *window-integrated* quadratic path functionals — each
window contributes one draw whose sampling noise is path-level, so the
set-level aggregation is only √(windows)-fold: per-feature z ≈
(N−1)ρ_w · √(n_eff ≈ 409) ≈ 0.3σ. The netvar-equivalent budget
Z_agg ≈ ρ(N−1)√(T_w/2)·√M ≈ 7σ is attainable only by a statistic that keeps
the *within-window* per-second degrees of freedom (the GCP's own χ²/netvar
does; Phase 5's off-diagonal mean does — per-window SNR ∝ ρ√(T·pairs) — which
is exactly why it detects at ρ\*_P5 while Test A cannot). The signature-MMD
discards the √(T_w/2) ≈ 21× within-window aggregation factor — **the same
factor the retired anchor had silently baked into its inflated ρ, which is why
every pre-correction calibration looked healthy.**

Decision-1 fork, resolved by measurement: **not c-grid-fixable** → the
resolution amendment chooses among (a) accept-and-disclose (Test A confirmatory
only for effects far above the bracket; §6.8.7's disclosure + a scope note;
Phase 5 is the powered instrument at honest scale, floor measured), (b) §10
demotion of the tests consuming the failed §9.2 calibration with outcome
routing re-derived around Phase 5, (c) a primary-statistic redesign that
retains per-second sufficiency (protocol surgery; pre-lock but major). Owner:
protocol (user decision), with (1) and (2) of the pending-decisions list above.

### Route-(c) exploration (2026-07-11) — τ-scale sub-path expected-signature Test A

The user chose route (c): a primary-statistic redesign giving the signature
method honest-scale power. Candidate measured: per window, the **mean truncated
signature over m = T/τ disjoint τ-second sub-paths** (each built by the same
§5.1 steps; an m-sample estimate of the Chevyrev–Oberhauser expected signature
of the τ-scale network path law — the locked whole-window construction is the
m = 1 case; windows remain the §6.1 permutation units, so the null is
untouched). Oracle: per-window SNR ≈ (N−1)ρ·√(T/2τ); the netvar statistic is
recovered as the τ→small level-2 diagonal. Engine: `_subpath_mean_signature` +
`sub_window_tau` (commit e444f7c); sweep:
`scripts/study1_subpath_signature_exploration.py` (ARM_SLOT 8, B = 2,000,
n = 50/cell, full production geometry, c ∈ {0.25, 0.5, 1.0} + per-level
powers from one permutation pass;
`results/event_set_calibration/subpath_exploration.json`).

| τ | ρ | total power c=1 (95% CI) | c=0.5 | per-level power L1..L5 |
|---|---|---|---|---|
| 3 | ξ₀ | 0.10 (0.04–0.21) | 0.08 | 0.02, 0.04, 0.08, 0.06, 0.06 |
| **3** | **ρ_w** | **0.88 (0.76–0.94)** | **0.96** | 0.06, **1.00**, 0.14, **0.98**, 0.14 |
| 5 | ξ₀ | 0.04 | 0.02 | 0.00, 0.06, 0.02, 0.08, 0.04 |
| 5 | ρ_w | 0.40 | **0.80** | 0.02, **0.98**, 0.06, **0.92**, 0.08 |
| 15 | ξ₀ | 0.10 | 0.14 | 0.02, 0.08, 0.08, 0.06, 0.10 |
| 15 | ρ_w | 0.08 | 0.14 | 0.04, 0.52, 0.04, 0.58, 0.08 |
| 60 | ξ₀ | 0.04 | 0.04 | 0.02, 0.02, 0.02, 0.04, 0.04 |
| 60 | ρ_w | 0.10 | 0.10 | 0.06, 0.18, 0.08, 0.22, 0.10 |
| 5 | 0 (Type-I) | 0.06 | 0.06 | 0.08, 0.06, 0.08, 0.06, 0.06 |

**Findings.**

1. **The redesign restores honest-scale power: at τ = 3 s, set-level Test A
   detects generator (ii) at ρ_w with power 0.88 (c = 1) / 0.96 (c = 0.5)** —
   against 0.04 for the locked whole-window construction on the same geometry.
   Type-I is clean (0.06 ≈ α at n = 50).
2. **The mechanism is confirmed coordinate-by-coordinate:** detection is
   carried by level 2 (power 1.00 at τ = 3 — the σ² image of the variance
   signal) and level 4 (0.98 — the σ⁴ image); the odd levels sit at α as the
   theory requires for a pure variance effect. The measured level-2 power
   ordering across τ (1.00 / 0.98 / 0.52 / 0.18) tracks the oracle
   √(T/2τ) prediction (3.9σ / 3.0σ / 1.7σ / 0.9σ) almost exactly.
3. **The pooled statistic pays a real but modest dilution tax** from the
   non-signal levels: mild level-down-weighting recovers it (τ = 5:
   0.40 → 0.80 between c = 1 and c = 0.5). Under the redesign the §9.1 c-grid
   must therefore extend **below 1** — the responsiveness the selection
   machinery was built for, now on ground where it can matter.
4. **ξ₀ (the uniform-field reading) remains sub-detection at every τ** —
   consistent with the §6.8.7 budget (~0.6σ) and disclosure; the redesign
   changes the *statistic's efficiency*, not the field-reading scope
   limitation.
5. **Disclosed trade-off for the amendment:** τ-scale features cannot see
   within-window temporal structure at lags > τ (folded into the
   across-sub-window variation the mean averages away). Mitigations: a
   multi-τ robustness report (the multi-T pattern), and the §6.8.4
   XOR-ablation temporal-correlation arm must be re-verified under the new
   construction at build time.

**Recommendation (pending user confirm):** amend the primary construction to
τ\* = 3 s sub-path expected-signature features (headline), τ = 15 s as the
robustness echo, c-grid extended below 1, all §9 calibrations re-run through
the existing event-set machinery at B = 10,000 (power curve, ρ\*, §9.2
threshold, §9.1 selection, O1/O8 routing re-measurement, S1/Test-C floor
unblock). Drafting is gated on user review of these numbers.

### Route-(c) code-disposition ledger (2026-07-11, running)

- **Done (b50e902):** canonical `gcpsig.paths.features.subpath_expected_signature`
  (+ locked scales); `Window.network_z_series`; Phase-4 scan on §6.6 item 1;
  engine τ_s-threading; `DEFAULT_C_GRID` extension; driver `--tau`/`--c-grid`.
- **Done (this chunk):** `run_test_c_on_features` — the §6.3 features entry
  (exact paths-API equivalence asserted) — and the engine's Test-C floor arm
  switched to it (τ_s-aware); driver `testc-floor` guard dropped.
- **Done — supervised paths APIs (2026-07-13).** The canonical §5.1 feature map
  is `gcpsig.paths.features` — `stack_window_features` (the Window → raw-feature
  bridge, via `Window.network_z_series`) + `phi_weight` / `phi_weight_levels`
  (the shared c^n weighting). Test A and Test B gained features entries
  (`run_test_a_on_features` / `run_test_b_on_features`, mirroring test_c),
  refactored to a shared core so path-based and features-based build identical
  statistics (asserted bit-for-bit on whole-window signatures across c ∈
  {0.5, 1, 2} and both kernels). Test D now rebuilds each perturbed window's
  sub-path feature (default `sub_window_tau = 3`; `None` = the whole-window
  echo). The path-based `run_test_a/b/c` stay only as the §5.1 descriptive
  echo. **§6.9 battery alignment — done (2026-07-13):** `alternatives/day_of_week.py`
  (§6.9.5) now builds `stack_window_features` + `phi_weight` (sub-path τ_s=3),
  so the stratification compares the headline effect. Scope was exactly one
  module: `spectral_band.py` (§6.9.6) and `timing_archive.py` (§6.9.4) build no
  signature features, and `network/matrix.py` is the retired per-egg
  signature-Gram (Phase 5's primary is M_b, per-second — not the sub-path
  object). **Route-(c) code disposition is complete.**
- **Done — §6.8.4 re-verification + AR(lag ≈ 30 s) arm (2026-07-13).** Runner
  adapted (dbab62b) + measurement (see the 2026-07-13 §6.8.4 record below):
  directional criterion holds and is sharper under sub-path; §7.8-A5 loss mild
  (≤ 10 pts, only at τ_corr = 300 s; none at 30 s). No §10 re-opening.
- **In flight:** the §9 re-run at τ_s\* = 3, B = 10,000
  (`results/event_set_calibration_tau3/`).

### The §9 re-run under the §5.1 sub-path construction (2026-07-12/13) — gate PASSES, ρ* exists, O1 reachable

The full §9 sequence re-run through the event-set engine at **τ_s\* = 3 s, B = 10,000**,
production geometry (N_cal = 30, M = 450, 10:1, 100 reps/curve-point, 200/threshold & floor),
`results/event_set_calibration_tau3/` (10.5 h/curve × 3 curves + stages; the "exit -1" on the
launching session was a detach artifact — the job outlived its session; all five checkpoints
wrote and the run reached `done.`).

**Bracket power curve — pass-1 (c = 1) vs final (selected c = 0.5), Test A and Phase 5 on the same draws:**

| ρ | A-power c=1 | A-power c=0.5 | P5 power | routing @c=0.5 both/Aonly/P5only/neither |
|---|---|---|---|---|
| ξ₀ = 4.26e-05 | 0.07 | 0.10 | 0.07 | 1/9/6/84 |
| 8.41e-05 | 0.04 | 0.04 | 0.16 | 1/3/15/81 |
| 1.52e-04 | 0.14 | 0.12 | 0.34 | 7/5/27/61 |
| 2.75e-04 | 0.29 | 0.41 | 0.78 | 39/2/39/20 |
| 4.98e-04 | 0.86 | 0.92 | 1.00 | 92/0/8/0 |
| **ρ_w = 5.43e-04** | **0.93** | **0.95** | **1.00** | **95/0/5/0** |
| 9.00e-04 | 1.00 | 1.00 | 1.00 | 100/0/0/0 |
| 1.63e-03 | 1.00 | 1.00 | 1.00 | 100/0/0/0 |

**Verdicts.**

1. **§6.8.3 gate PASSES.** Set-level Test-A power at ρ_w is **0.95** (c = 0.5) / 0.93 (c = 1),
   against the required 0.80; the curve is monotone; Type-I clean (below). The 2026-07-10
   whole-window failure (0.04 at ρ_w, ρ\* nonexistent) is resolved.
2. **ρ\* exists: 4.33×10⁻⁴** (c = 0.5; 4.68×10⁻⁴ at c = 1) — inside the bracket, below ρ_w, as
   the design intends (a clean-rejection floor reached before the field-anchor scale).
3. **§9.1 selected c = 0.5** — the extended-below-1 grid earned its place. Power-by-c at the
   selection point ρ\*₍c₌₁₎: {0.25: 0.26, **0.5: 0.86**, 1.0: 0.79, 1.5: 0.54, 2.0: 0.35,
   3.0: 0.18}; Type-I-by-c all ≤ 0.055; tie set {0.5, 1.0} (within 2 SE), smallest → 0.5. The
   locked whole-window grid {1.0…3.0} would have missed the optimum.
4. **§9.2 clean-rejection threshold = 8.28×10⁻⁵** (median set-level MMD²_{≤5} at ρ\*, c = 0.5;
   IQR [4.98e-05, 1.29e-04]; rejection rate there 0.81, confirming ρ\* is the 80% crossing).
5. **§6.7/§7.2 Phase-5 joint-RBF floor = 2.82×10⁻³** (median joint-RBF MMD² at ρ\*_P5 =
   2.90×10⁻⁴, power 0.855; per-summary offdiag/specrad/PR = 0.94/0.06/0.05 — carried by the
   off-diagonal mean, spectral MP-blind at T = 900, unchanged from the retired run since M_b is
   τ_s-independent; the small value shift 3.17e-3 → 2.82e-3 is the c-in-seed re-draw, not a
   construction effect).
6. **O1/O8 routing — the routing-caveat question, resolved.** With Test A now powered, true
   generator-(ii) at ρ_w routes **95/100 to BOTH** (Outcome-1 reachable), 5 P5-only, 0
   Test-A-only. Under the retired construction the same point was 4/0/96/0 — 96% forced into
   the Outcome-8 pattern because Test A never fired. The redesign restores Outcome 1 as the
   home for aggregate-visible correlation. The residual O8 routing is confined to the
   sub-ρ_w transition band (ρ ≈ 1.5–2.75×10⁻⁴, where Test A is still climbing while Phase 5
   saturates) — which is **arguably-correct behaviour**, not a defect: at those ρ the scalar
   aggregate genuinely is sub-detection while the pairwise matrix is not. Recommendation: a
   one-line §7.4-O8 note that a true aggregate-visible effect near the detection margin can
   present as O8, rather than a defect-caveat amendment. (Follow-up decision — user's.)

**§7.6 level shares at ρ\* (the recalibration input).** Median shares MMD²_{(n)}/MMD²_{≤5}:
c-scaled (c = 0.5): (**−0.05, 0.68, 0.04, 0.27, 0.01**) — level 2 dominant; unscaled (c = 1):
(−0.00, 0.11, 0.03, **0.74**, 0.11) — level 4 dominant. The level-1 share is robustly ≈ 0 under
both, so the §7.6 rule's level-1 test correctly reads "not a directional/mean effect"
(Outcome-4 family), and the 2026-07-10/11 "shares degenerate all-zero" pathology of the retired
construction is gone. The level-2-vs-4 dominance flip across c is the c-dependence the
2026-07-07 §7.6 amendment flagged provisional; these are its recalibration numbers (the cut
lives on the level-1 share, which is c-robust here). Detection is the σ² (level 2) and σ⁴
(level 4) images of the variance signal, exactly as the exploration predicted.

**Type-I (ρ = 0, the §9.1 null source, n = 200):** the per-c Type-I rates in item 3 are all at
or below nominal (0.03–0.055); the c = 0.5 rate is 0.045.

**Test-C AUC floor (§6.3/§7.2) — done 2026-07-13.** The `testc-floor` stage (not in
`--stage all`; run explicitly) on the §5.1 sub-path features via `run_test_c_on_features` at
ρ\* = 4.33×10⁻⁴, c = 0.5, 15 replicates (33 min): **median nested-5×5-CV AUC = 0.558**
(per-replicate 0.53–0.58). Modestly above chance by design — the §9.2 MMD aggregates set-level
while the logistic classifier separates per-window, so per-window separability of a variance
effect is low even at the MMD's 80%-power injection scale. This is the AUC floor a real Test-C
result must clear for a §7.1 clean rejection. `results/event_set_calibration_tau3/testc_floor.json`.

### §6.8.4 XOR-ablation re-verification + AR(lag) loss arm under the §5.1 construction (2026-07-13)

Scheduled by the 2026-07-11 amendment (§6.8.4 note; §7.8-A5). Runner adapted to the sub-path
construction (commit dbab62b); measurement `scripts/study1_xor_ablation_subpath_reverification.py`
→ `results/event_set_calibration_tau3/xor_ablation_reverification.json`. Geometry: T = 900 s,
n_eggs = 30, depth = 5, n_paths = 20 + 20, n_sim = 40, B = 1,000, α = 0.05, c = 1. All synthetic.

**Part A — directional criterion (per-level rejection rate; the criterion is (i) → level-1,
(ii) → some level ≥ 2):**

| substrate | construction | L1 | L2 | L3 | L4 | L5 | L≥2 (any) |
|---|---|---|---|---|---|---|---|
| (i) marginal bias p=0.05 | **sub-path τ_s=3** | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| (i) marginal bias p=0.05 | whole-window | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| (ii) temporal ρ=0.5 | **sub-path τ_s=3** | 0.10 | 1.00 | 1.00 | 1.00 | 1.00 | **1.00** |
| (ii) temporal ρ=0.5 | whole-window | 0.18 | 0.50 | 0.10 | 0.58 | 0.13 | 0.68 |

**Verdict: the §6.8.4 directional criterion holds under the sub-path construction, and (ii) is
sharper** — level-≥2 detection 1.00 vs whole-window's 0.68 at ρ = 0.5, the √m sub-window
averaging (the route-(c) benefit) applied to the control itself. *(Correction, 2026-09-26: the
bonus finding that follows is withdrawn. Level 1 of the sub-path feature is the whole-window
level-1 block divided by m, so level-1 p-values are identical on identical draws; the 0.10 against
0.18 compared differently salted draws. Third 2026-09-26 entry, §1.)* **Bonus finding:** (ii)'s
level-1 rate under sub-path (0.10, and ≈ nominal at higher ρ — see Part B) is closer to α than
whole-window's 0.18 — the sub-path *partially restores* the level-1-null property that the
whole-window full-length cumsum destroyed (the (1+ρ)/(1−ρ) variance inflation that forced the
2026-07-07 directional-only restatement is per-τ_s, not per-T, under sub-path). The
directional-only criterion stays (conservative and correct), now with cleaner separation.

**Part B — AR(lag) loss arm (§7.8-A5): temporal correlation of timescale τ_corr = −1/ln(ρ) s,
detectability under both constructions (level-≥2 rejection; per-level in brackets):**

| τ_corr | ρ | sub-path τ_s=3 | whole-window |
|---|---|---|---|
| 1 s (within τ_s) | 0.368 | **1.00** [.03,1,1,1,1] | 0.57 [.03,.38,.03,.53,.05] |
| 3 s (at τ_s) | 0.717 | 1.00 [.05,1,1,1,1] | 1.00 [.05,.98,.05,.98,.05] |
| **30 s (beyond τ_s)** | 0.967 | **1.00** [.03,1,.38,1,.30] | 1.00 [.05,1,.05,1,.05] |
| 300 s (≫ τ_s) | 0.997 | 0.90 [.10,.90,.20,.85,.15] | 1.00 [.08,1,.10,1,.08] |

**Verdict: the §7.8-A5 blind spot is mild for AR-type structure and absent at the named 30 s
scale.** At τ_corr ≤ 30 s the sub-path detects the AR at level-≥2 = 1.00 — no loss versus
whole-window (and *more* at 1 s, where the short-lag structure is exactly what sub-path
captures). Only at τ_corr = 300 s (ρ = 0.997, a 5-minute timescale, ⅓ of the window) does a
modest 10-point gap appear (0.90 vs 1.00). The reason is physical and honest: an AR(1) process
couples short and long lags — even a 300 s-timescale AR has lag-1 ρ = 0.997, strong *within*-τ_s
structure that the sub-path detects. The blind spot the §7.8-A5 disclosure names would bite only
for a process with long-lag correlation and *negligible* short-lag structure; the GCP's
documented ~1-second correlation scale (Bancel & Nelson 2008, p. 17 — "inter-RNG correlations on
a 1-second time scale") is the opposite. **The §7.8-A5 disclosure is therefore conservative:**
the realized loss for physically-motivated temporal structure is ≤ 10 points and only at
multi-minute timescales; at the increment scale where the GCP effect is documented to live, the
sub-path construction loses nothing. (The RBF-kernel arm of the §7.8-A5 mitigation — long-lag
dependence inflating the across-window feature spread — was not exercised here; the linear-kernel
Test-B result already shows the loss is small, so the RBF is headroom, not a needed rescue.)

**Owed — §6.8.4 done (2026-07-13):** the runner adaptation + this re-verification close the
§6.8.4 line of the amendment; no directional failure → no §10 re-opening. **The §6.9-battery
feature alignment (`alternatives/day_of_week.py`, §6.9.5) is also done (2026-07-13) — the last
route-(c) code chunk; the whole route-(c) code disposition is now complete** (see the
code-disposition ledger above).

### §7.6 directional-vs-correlation level-share measurement (2026-07-14) — the level-1 rule does not survive route (c)

The §7.6 recalibration input scheduled by the review's F2. `scripts/study1_level_share_directional.py`
→ `results/event_set_calibration_tau3/level_share_directional.json`. Per-effect median Test-B
level shares under the §5.1 sub-path construction (τ_s = 3, T = 900 s, N = 30, 80 + 80 windows,
15 replicates), at the locked c = 0.5 and unscaled c = 1. All synthetic.

| effect (generator) | L1 share (c=0.5 / c=1) | profile c=0.5 [L1..L5] | profile c=1 [L1..L5] |
|---|---|---|---|
| **directional** (i) mean-shift 0.5σ | 0.02 / 0.00 | [.02, .07, .21, .33, **.38**] | [.00, .00, .03, .17, **.80**] |
| **directional** (i) mean-shift 1.0σ | 0.00 / 0.00 | [.00, .01, .04, .22, **.73**] | [.00, .00, .00, .07, **.93**] |
| **correlation** (ii) inter-egg ρ_w | 0.00 / 0.00 | [.00, **.19**, .00, .12, .00] | [.00, .03, .00, **.32**, .10] |
| **correlation** (ii) inter-egg 5·ρ_w | −0.02 / 0.00 | [−.02, **.68**, .05, .26, .01] | [−.00, .11, .03, **.71**, .13] |

**Finding 1 — the level-1 share rule is dead under the sub-path construction.** §7.6 routes on the
level-1 share (> 60% → Outcome 12 directional; < 40% → correlation), on the premise that a mean
shift lands at level 1. That premise is a **whole-window artifact**: there the terminal cumsum
displacement *is* the mean shift at level 1. Under sub-paths, a coherent network mean shift makes
each 3-s sub-path a steep ramp whose signature energy — via lead-lag — piles into the **top
levels**, so a directional effect has **level-1 share ≈ 0** (measured 0.00–0.02), the same place
the correlation effect's level-1 share sits (≈ 0). Neither effect ever reaches the 60% level-1
cut; the rule's directional branch is unreachable and its correlation branch, while it fires, does
so for the wrong reason (level-1 ≈ 0 for *everything*). The 2026-07-10 "shares degenerate" note
was the first symptom; this is the diagnosis.

**Finding 2 — the two effect types *do* separate, at higher levels.** The mechanistic distinction
survives, just not at level 1: **correlation → even levels** (level-2 at c = 0.5, level-4 at
c = 1 — the σ²/σ⁴ Wick images of a variance effect, odd levels ≈ 0), **directional → the top
level** (level-5 dominant, 0.73–0.93 at c = 1; present odd levels — the drift's high-order
iterated integrals). At the locked c = 0.5 the cleanest single discriminators are the **level-2
share** (correlation 0.19–0.68 vs directional 0.005–0.07) and the **level-5 share** (directional
0.38–0.73 vs correlation ≈ 0.00–0.01) — two well-separated, non-overlapping regions.

**Consequence for the §7.6 recalibration.** This is not a "confirm 60/40 and de-provisionalize"
close; route (c) moved the mean/variance information out of level 1, so the rule must be re-based:
- the **correlation / Bancel–Nelson locus (Outcome 4/1)** is the **level-2 concentration** —
  clean, low-noise, and the expected outcome;
- the **directional locus (Outcome 12)** is the **top-level (level-5) concentration with level-2
  absent** — real and separated, but level-5 is the noisiest coordinate, consistent with
  Outcome 12's "genuinely novel, power not pre-committed" status;
- the cuts should be calibrated at §9-time against generators (i) and (ii) (the injections this
  measurement used), reported at both c per the 2026-07-07 obligation.

Amendment draft staged for review; the level-1 > 60% / < 40% rule is retired in favour of the
level-2 (correlation) / level-5 (directional) re-basing.

### τ_s = 15 robustness rung — pooled Test-A dilutes to ~null; the mechanism (level-2/4) persists (2026-07-16)

The locked §5.1 robustness echo (τ_s = 15) was **already measured** in the amendment-design
τ-sweep (`scripts/study1_subpath_signature_exploration.py`, B = 2,000, n = 50/cell, **full
production geometry**; `results/event_set_calibration/subpath_exploration.json`; the τ-grid table
above, 2026-07-10/11). **No separate B = 10,000 production run is done:** the τ = 15 pooled
near-null is *structural* (dilution-driven), so more permutations tighten the CI without lifting
the power — the dev-scale measurement (which already uses the real M / N / T geometry) is accepted
as the recorded robustness result. At ρ_w:

| τ_s | pooled A-power c=1 | c=0.5 | level-2 | level-4 |
|---|---|---|---|---|
| 3 (headline) | 0.88 | 0.96 | 1.00 | 0.98 |
| 5 | 0.40 | 0.80 | 0.98 | 0.92 |
| **15 (robustness)** | **0.08** | **0.14** | 0.52 | 0.58 |
| 60 | 0.10 | 0.10 | 0.18 | 0.22 |

**Finding.** The *pooled* Test-A statistic (total MMD²_{≤5}) at τ_s = 15 has **~null power at ρ_w**
(0.08 / 0.14), even though level-2 and level-4 individually hold **0.52 / 0.58**. Dilution, not
disappearance: m = T/15 = 60 sub-windows vs 300 at τ_s = 3 → within-window √(T/2τ_s) averaging
≈ √5 weaker → each level's SNR drops → the pooled statistic averages the level-2/4 signal against
the three α-level noise levels (1/3/5) and washes out. The pooled power **cliffs** between τ_s = 5
(0.80 at c = 0.5) and τ_s = 15 (0.14); the *per-level* power decays smoothly (√(T/2τ_s)), so the
cliff is a pooling nonlinearity, not a mechanism change.

**Consequence (→ §7.8-A6).** The route-(c) headline (τ_s = 3, pooled 0.96 at c = 0.5) does **not**
survive the locked τ_s = 15 rung on the pooled statistic; it survives at the **Test-B level
decomposition** (level-2/4 = 0.52/0.58 — the σ²/σ⁴ images the headline detection rides). The
τ_s = 15 robustness is reported at the level decomposition; the pooled near-null is disclosed
(§7.8-A6) as a predicted coarser-scale consequence, not fragility.

**Discipline.** τ_s = 5 (pooled 0.80 at c = 0.5) would be a stronger echo, but τ_s = 15 is the
**locked** rung (§5.1); swapping it for the higher-power value would be the post-hoc τ-tuning the
protocol forbids. Reported as locked. No pre-reg construction change — disclosure only (§7.8-A6).
Pre-lock, synthetic-only; no real-archive analysis run.

### §7.8-D2 era-uniformity harness — built and validated on planted era drift (2026-07-18)

The D2 mitigations were disclosure-now / measure-when-the-archive-returns. The
measurement harness is now built ahead of the archive (mitigation (i)'s check runner,
the mitigation-(iii) within-matched-block permutation null, and the baseline-pool era
audit — `gcpsig.controls.runners.era_uniformity`), so archive-return day is
measurement, not development. The block-restricted fast path is asserted equal to a
brute-force reference draw-by-draw (`tests/controls/runners/test_era_uniformity.py`).
Validation matrix: `scripts/study1_era_uniformity_validation.py` →
`results/era_uniformity/era_uniformity_validation.json`. Geometry (validation-scale,
run beside the o8-verdict production calibration): M = 40 events × 5 baselines,
T = 300 s, N = 10 eggs, L = 5, τ_s = 3, c = 0.5, B = 2,000, n = 100
replicates/scenario, seeds RNG_SEED+{0..3}; drift = per-era variance scales
(1.00, 1.04, 1.08, 1.12) over 4 eras (a +12% span; the minimal drift model). All
windows null — this is a calibration check, not a power measurement.

| scenario | pooled KS-p / Type-I (CI) | block KS-p / Type-I (CI) | era-match share |
|---|---|---|---|
| homogeneous (no drift) | 0.50 / 0.070 (0.034–0.137) | 0.52 / 0.080 (0.041–0.150) | 0.255 |
| era-local drift (regime 2) | 0.081 / 0.030 (0.010–0.085) | 0.14 / 0.030 (0.010–0.085) | 1.000 |
| **imbalanced drift (regime 3)** | **0.0000 / 0.410** (0.319–0.508) | **0.0000 / 0.400** (0.309–0.498) | 0.248 |
| imbalanced + era-matched | 0.99 / 0.040 (0.016–0.098) | 0.93 / 0.040 (0.016–0.098) | 1.000 |

**Verdicts.**

1. **Baseline calibrated** — both null schemes uniform on the homogeneous null
   (Type-I CIs contain 0.05).
2. **The check fires decisively on the D2 confound** (the positive control): events
   concentrated in the drifted era against a spread baseline pool inflate the pooled
   null's Type-I to **0.41** at nominal 0.05, KS p ≈ 0. The instrument detects the
   miscalibration it was built to detect.
3. **A null swap does not remedy the imbalanced regime — measured, not argued.** The
   block-restricted null fails identically there (0.40): blocks are internally
   era-imbalanced, so within-block exchangeability is violated too. The load-bearing
   mitigation for imbalance is D2-(ii) era-augmented **matching**, which closes the
   hole completely (scenario 4: Type-I 0.040/0.040, KS p 0.99/0.93).
4. **Under era-local blocks (regime 2), the pooled null did not anti-conservatively
   break at this drift magnitude** — it measures mildly conservative (Type-I 0.030,
   KS p = 0.081, borderline-low in the super-uniform direction), the block null
   similar (0.030). So at a +12% variance-scale drift with era-local pools, the
   feared pooled-null inflation does not materialise; the (iii) block null's
   robustness margin is real but not load-bearing in this regime either.
5. **Audit sanity**: independent-uniform assignment over 4 eras gives share ≈ 0.25
   (= Σw²) as expected; era-local gives 1.000 exactly.

**Honest caveats (what this does NOT establish).** The drift model is marginal
variance scaling only — the minimal model; real era effects can differ in kind
(autocorrelation changes, missing-data patterns, egg-identity/roster composition) and
magnitude, and nothing here measures the archive's actual era structure — that is
mitigation (i)'s archive-gated run, on real windows with epoch tags frozen from egg
up/down metadata before any RNG values are read. Scenario-2's benign verdict is
conditional on this drift model and magnitude; it does not license skipping the real
check. Protocol status unchanged: the pooled permutation remains the locked primary;
building the (iii) null does not elect it (election would be an amendment).
Runtime: 469 s total at 2 workers.

### §6.8(v) Outcome-8 control at set scale, on the live verdicts (2026-07-18) — the clean O8 window is ABSENT; review owed item 5 closed

The verdict-level re-pointing owed by Pass-3 finding 9: generator (v) through the
event-set engine (`run_outcome8_verdict_discrimination`, commit 5692409) at the
§9.1-selected c = 0.5, full production geometry (M = 450, 10:1, N_cal = 30, T = 900 s,
τ_s = 3, L = 5), B = 10,000, n = 100/point, grid ρ_w × {1/5, 1/2, 1, 3, 9, 27, 81} +
c = 1 dual at {ρ_w, 27ρ_w}. Wall 9.6 h at 4 workers.
`results/event_set_calibration_tau3/o8_verdict.json`.

| ρ | A-power (c=0.5) | P5-power | P5 offdiag/specrad/PR | routing both/Aonly/P5only/neither |
|---|---|---|---|---|
| 1.09e-4 (ρ_w/5) | 0.02 | 0.04 | 0.04/0.04/0.03 | 0/2/4/94 |
| 2.72e-4 (ρ_w/2) | 0.03 | 0.02 | 0.02/0.06/0.01 | 0/3/2/95 |
| **5.43e-4 (ρ_w)** | **0.03** | **0.03** | 0.07/0.01/0.03 | **0/3/3/94** |
| 1.63e-3 (3ρ_w) | 0.08 | 0.11 | 0.05/0.09/0.14 | 2/6/9/83 |
| 4.89e-3 (9ρ_w) | 0.21 | **1.00** | 0.63/1.00/1.00 | 21/0/**79**/0 |
| 1.47e-2 (27ρ_w) | **0.93** | 1.00 | 1.00/1.00/1.00 | **93**/0/7/0 |
| 4.40e-2 (81ρ_w) | 1.00 | 1.00 | 1.00/1.00/1.00 | 100/0/0/0 |

c = 1 dual: A-power 0.09 at ρ_w (α-level, closing the `_OUTCOME8_C` gap — invisibility
now measured at both c's), 0.96 at 27ρ_w (deflation detection is c-robust).

**Measured poles.** Detection (P5 80% crossing): **ρ = 3.82×10⁻³**. Deflation
visibility (live Test-A 0.10 crossing): **ρ = 1.93×10⁻³**. **Clean O8 window: ABSENT**
(deflation bound < detection bound) — exactly the contingency the 2026-06-24 amendment
pre-committed as a **reported finding, not a calibration failure** ("if no ρ-window
exists where spectral detection clears the floor while the aggregate deflation stays
below Test A's").

**Findings.**

1. **The design expectation for (v)'s detection scale is refuted.** The 2026-06-24/25
   reasoning ("(ii) and (v) share the same M_b spectrum") predicted (v)-detection near
   ρ*_P5 = 2.9×10⁻⁴; measured: **13× higher**. Cause: at set scale (ii)'s Phase-5
   detection is carried by the **off-diagonal mean** (per-summary 0.985 at ρ*_P5,
   spectral pair MP-blind at T = 900 — the 2026-07-10 record); (v)'s off-diagonal mean
   is −ρ/(N−1) — (N−1)× weaker — so (v) must wait for the spectral pair to clear the
   Marchenko–Pastur noise floor (specrad/PR 0.09/0.14 at 3ρ_w → 1.00/1.00 at 9ρ_w).
   The per-window control's "all three summaries detect (v)" (2026-06-25, measured at
   ρ = 0.1–0.5) is true but does not transfer to set scale at bracket-adjacent ρ.
2. **The deflation prediction held at the power level.** Test A's 80%-power crossing on
   (v)'s aggregate deficit ≈ 1.2×10⁻², matching the predicted (N−1)·ρ*_A ≈ 1.26×10⁻²;
   but the *visibility* bound (0.10 rejection rate, the locked threshold inherited from
   the per-window control) crosses far earlier (1.93×10⁻³) because power lifts off α
   gradually. Threshold-sensitivity note (reported, not re-thresholded): at a 0.20
   visibility bar the window would be ≈ [3.8×10⁻³, 4.5×10⁻³] — at best narrow, never
   wide.
3. **{1 vs 8} routing at set scale, live verdicts.** At ρ_w true-(v) routes 0/3/3/94 —
   **invisible to the entire battery at GCP scale** (contrast true-(ii): 95/0/5/0 →
   Outcome 1). The O8 pattern (P5-only) peaks at 9ρ_w with 79/100 — but 21/100 route
   to *both*; and from 27ρ_w true-(v) routes 93–100% to **both**, i.e. a strong
   sign-balanced effect would present as *Outcome 1*: the aggregate deflation fires the
   sign-blind Test-A MMD, and no locked verdict consults the shift's **sign** (the
   deficit vs excess direction lives only in descriptive echoes). O8-pattern reads are
   therefore confined to a narrow, impure band, and a *both* routing does not by itself
   exclude sign-balanced structure.
4. **What this does NOT change.** The §6.8.3/§9 (ii)-side results are untouched; the
   per-window `run_outcome8_control` remains the aggregator's pipeline-functionality
   gate (its mechanism validation at per-window magnitudes stands); no §7.4 outcome is
   re-routed by this record. §6.8(v)'s text was deliberately left untouched pending
   this measurement (2026-07-15 decision) — the re-pointing decision now goes to the
   protocol owner with these numbers.

**Honest caveats.** All synthetic; the pure sign-balanced (v) is the worst case for
aggregate visibility (exact cancellation) — a partially-balanced loading pattern
interpolates between (ii) and (v) and was not swept; the window verdict is under the
locked 0.10/0.80 thresholds and n = 100 (boundary crossings carry Wilson-CI width
≈ ±0.06–0.08); the c = 1 dual covers two named points, not the full grid.

**Resolution (2026-07-19).** The protocol owner adopted **B-lite**: the §7.4
direction-of-shift disclosure (amendment 2026-07-19) — a mandatory signed
aggregate-shift report (S + two one-sided permutation p's from the same B = 10,000
stream) whenever Test A rejects, with the deficit-direction interpretation
pre-committed; no routing change, no new constants. **B-proper** (sign-aware routing +
its discrimination calibration arm) is recorded in the same amendment entry as
considered-and-deferred on proportionality.

---

## 2026-07-29 — Test A under a heterogeneous event set: hypothesis REFUTED, a real cost found

**Why run it.** Building the §6.8.6 gate control on 2026-07-29, a window-concentrated
injection produced a **negative** unbiased MMD² that grew more negative as the injection
strengthened (−6.1e2 / −1.5e3 / −1.6e3 at ρ = 0.60 / 0.75 / 0.90, n_windows = 24). The
hypothesis that raised was serious: if a real effect confined to a minority of event windows
reads as negative MMD², Test A has a **blind spot rather than an attenuation**, and §7.8's
assumption set would be missing a sibling of A2 — stationarity *across the event set*.

`scripts/study1_window_heterogeneity.py`; n_windows = 40, T = 60 s, 12 eggs, τ_s = 3, L = 5,
linear kernel, B = 200.

### The hypothesis is refuted
Sweeping the carrying fraction f over both generators and both magnitude conventions,
**every MMD² came out positive** — no inversion anywhere:

| f | mean-shift, fixed per-window | mean-shift, fixed total | inter-egg, fixed total |
|---|---|---|---|
| 1.000 | +1.03e3 (p 0.005) | +1.03e3 (p 0.005) | +3.34e3 (p 0.005) |
| 0.500 | +2.16e2 (p 0.005) | +1.49e3 (p 0.005) | +2.90e3 (p 0.005) |
| 0.250 | +2.46e1 (p 0.020) | +2.64e3 (p 0.005) | +1.55e3 (**p 0.134**) |
| 0.125 | +4.30e0 (p 0.169) | +7.40e3 (**p 0.045**) | +1.68e3 (**p 0.060**) |

The original negative is **erratic, not systematic**. Holding f = 0.25 and ρ = 0.90 and
varying only the window count: n = 16 → **+8.76e3**, n = 24 → **−1.36e3**, n = 40 →
**+3.67e3**. There is no monotone pattern in n, so the earlier "more negative as the
injection strengthens" was a within-one-configuration coincidence at n = 24 that does not
survive changing the sample size. It is high estimator variance under extreme heterogeneity,
not a sign flip. **Test A does not have the blind spot hypothesised.**

### What the sweep did find, and it is not nothing
**At fixed total effect, concentration degrades detection while inflating the point
estimate.** Read the fixed-total columns: as f falls from 1.0 to 0.125 the mean-shift MMD²
*rises* 1.03e3 → 7.40e3 while p *worsens* 0.005 → 0.045; inter-egg reaches p = 0.134 at
f = 0.25 — a **failure to reject at α = 0.05 on the same total effect that rejects cleanly
when distributed**. The permutation null's spread grows faster than the statistic, so a
larger measured discrepancy is less significant.

That is a genuine §7.8-relevant property: Test A is **less sensitive to a concentrated effect
than to a distributed one of equal total magnitude**. Worth considering as a stated
assumption alongside A1/A2 — but as a *power* characteristic, not the blind spot claimed.

**Honest caveat.** Synthetic, one geometry (40 windows × 60 s × 12 eggs), B = 200, two
generators, and the fixed-total convention scales magnitude as 1/√f which is itself a
modelling choice — a different scaling would move the columns. The refutation is solid (no
negatives across the whole grid); the power finding is directional and its magnitude is not
calibrated against the §6.8.7 anchor.

### 2026-07-29 (addendum) — the "erratic" reading was also wrong: it is monotone in n

The section above called the negative MMD² "erratic, not systematic", on three single-seed
reads at n = 16 / 24 / 40. Challenged and re-measured with **8 seeds per point** across
n ∈ {12 … 48} at f = 0.25, ρ = 0.90:

| n windows | seeds negative | mean MMD² | min | max |
|---|---|---|---|---|
| 12 | **5/8** | −5.53e3 | −3.53e4 | +1.22e4 |
| 16 | 4/8 | −2.74e3 | −5.27e4 | +2.65e4 |
| 20 | 3/8 | −1.41e3 | −2.63e4 | +1.90e4 |
| 24 | 2/8 | +3.90e3 | −1.59e4 | +2.60e4 |
| 28 | 2/8 | +7.46e3 | −3.64e3 | +2.25e4 |
| 32 | 1/8 | +6.998e3 | −3.11e3 | +2.06e4 |
| 40 | 1/8 | +7.83e3 | −1.16e3 | +1.60e4 |
| 48 | **0/8** | +9.18e3 | +1.03e3 | +2.38e4 |

**The negative rate falls monotonically from 5/8 to 0/8 and the mean crosses from strongly
negative to strongly positive.** That is systematic in **sample size**, not erratic. The
single-seed reads looked erratic only because the per-seed spread is ±3×10⁴ — an order of
magnitude larger than the mean — so any one draw says almost nothing.

**Corrected characterisation.** With a concentrated, high-magnitude effect and a **small
event set**, the unbiased MMD² estimator is strongly **negative-biased and extremely
high-variance**, resolving by n ≈ 48 in this geometry. It is neither a blind spot (the first
hypothesis) nor noise-without-structure (the second).

**Scope — where this does and does not bite.** Study 1's main set holds 500+ events, far
above the regime where this appears, and the §6.8.6 leave-outs remove ≤ 10 %, so the
analysed set stays large. The exposure is to **synthetic calibration and control runs at
small event-set sizes** — including §6.8's injections and any §9.2-style set-level median
computed on a small replication. Such runs should use event sets comfortably above the
transition (n ≳ 48 here) or report MMD² summaries as biased low and highly variable.

**Process note, recorded deliberately.** This finding has now been characterised three times
— blind spot, then erratic noise, then small-n bias — and each correction came from
measuring more rather than reasoning more. The first two readings were each drawn from a
single seed per configuration. **One draw of a statistic whose per-seed spread exceeds its
mean by an order of magnitude is not evidence**, and both earlier characterisations treated
it as such.

---

## 2026-08-19 — The §5.1 sub-path feature is exactly invariant to each sub-window's first second

**What was measured, and why it was looked at.** While testing whether the route-(c)
construction would make a better Phase-5 pairwise matrix than M_b
(`docs/phase5_diagnostics.md` 2026-08-19 — answer: no), the algebra of the level-1 sub-path
coordinate came out as the *last* τ_s − 1 seconds of each sub-window rather than all τ_s of
them. That is a property of the production feature, not of the Phase-5 port, so it was measured
directly. Harness: `scripts/study1_subpath_origin_defect.py`.

**The mechanism.** `subpath_expected_signature` builds each sub-path as
`lead_lag(time_augment(cumulative_sum(segment), T=tau))`. `cumulative_sum` is `np.cumsum`, which
starts at the segment's **first value**, so the sub-path is `[z₁, z₁+z₂, …]` — τ_s points, τ_s − 1
increments. A signature is translation-invariant, so the first second sets an origin that the
signature discards. Nothing is attenuated; the dependence is exactly zero.

| τ_s | m | increments | seconds inert | ‖Δfeature‖, 1st second of every sub-window perturbed by +5 |
|---|---|---|---|---|
| 2 | 450 | 1 | 50.0% | 3.3×10⁻¹⁶ (origin-started: 3.8×10²) |
| **3** | **300** | **2** | **33.3%** | **2.8×10⁻¹⁶** (origin-started: 4.0×10²) |
| 5 | 180 | 4 | 20.0% | 3.6×10⁻¹⁵ (origin-started: 4.5×10²) |
| 15 | 60 | 14 | 6.7% | 2.8×10⁻¹⁴ (origin-started: 1.4×10³) |
| 60 | 15 | 59 | 1.7% | 8.0×10⁻¹³ (origin-started: 8.5×10³) |

**The temporal reach, measured.** A sub-path with *k* increments carries lags 1…*k*−1. MA
processes with autocorrelation at exactly one lag, `z(t) = (ε(t) + θ·ε(t−ℓ))/√(1+θ²)` (θ = 0.30,
N = 30, T = 900, 400 windows per group, B = 2,000, linear-kernel two-sample MMD on the §5.1
feature at τ_s = 3, L = 5):

| process | current (k = 2) | origin-started (k = 3) |
|---|---|---|
| lag-1 only (control) | p = 0.0005 | p = 0.0005 |
| **lag-2 only** | **p = 0.7901** | **p = 0.0005** |
| lag-3 only | p = 0.7421 | p = 0.6842 |

Both constructions detect lag 1, so this is not a general power deficit — the gap is specific to
the lag-2 reach the τ_s\* = 3 rationale claims. p = 0.0005 is the B = 2,000 floor.

The lag-3 row is a second finding: **§7.8-A5's disclosed blind band is off by one under both
constructions.** It states blindness "at lags in (τ_s, T]", which at τ_s = 3 asserts lag 3 is
covered; neither construction sees it. The true band is [τ_s − 1, T] as implemented and
[τ_s, T] origin-started.

**Set-level Test-A power at the anchor.** Through the production event-set calibration machinery
(`_ReplicateSpec` / `_run_replicate_level`) at the geometry the route-(c) amendment used —
N = 30, T = 900, M = 450 events, 10:1 baselines, τ_s = 3, L = 5, B = 2,000, n = 50 replicates per
cell — with the construction swapped by patching the single function the runner calls, so the two
arms run on **identical draws**:

| ρ | construction | c = 0.25 | c = 0.5 | c = 1.0 |
|---|---|---|---|---|
| ρ_w | current (k = 2) | 0.520 | 0.920 | 0.900 |
| ρ_w | origin-started (k = 3) | 0.720 | 0.920 | 0.900 |
| 0 (Type I) | current (k = 2) | 0.020 | 0.040 | 0.080 |
| 0 (Type I) | origin-started (k = 3) | 0.060 | 0.040 | 0.040 |

**Caveats.** One geometry and one injection (generator (ii) at ρ_w); B = 2,000, not the
pre-registered 10,000; the MA generators are synthetic constructs built for this question and are
not §6.8 roster members; θ = 0.30 is a large autocorrelation chosen to make the lag battery
decisive rather than to be GCP-realistic, so the lag rows establish *reach*, not *sensitivity at
GCP scale*. What the invariance table establishes is exact and geometry-independent: it is an
algebraic property of the construction, not a statistical estimate.

## 2026-08-22 — The §9 re-run moved to Atlas, and the substitute environment was checked bitwise

**Why this was measured.** The §9 calibration is owed a full recomputation for three
reasons that all landed on main within a day of each other: `ddbc581` (the §5.1
sub-path cumulative sum now restarts at the origin — every Phase-3 feature vector
moves), and `2eb5529` twice over (`chunk_size` no longer seeds, so every replicate's
draw changes; φ-scaling removed from Test C, so the §9.2 AUC floor is c-independent
and must stop being reported "at c = 0.5"). At ~245 core-hours the run belongs on
NUS compute — but the cluster could not be given the same environment as the
development machine, and **"the versions match" is not the same claim as "the numbers
match"**. §9 outputs feed locked values, so the substitution is a provenance question.

**Why the environment could not be reproduced directly.** NUS Atlas runs **glibc 2.17**
(RHEL 7 era) with system gcc 4.8.5. `uv sync` fails: `pyarrow==24.0.0` has no wheel
this old system accepts and falls back to a Rust build. The pre-existing
`~/gcpsig-env` does hold pyarrow 24.0.0, pandas 3.0.3, numpy 2.4.6 and scipy 1.17.1 —
exactly the pinned versions — but its wheel tags are `cp311-cp311-linux_x86_64`, not
manylinux, which is the tell: an earlier session compiled them from source on that
machine. Adding `scikit-learn==1.8.0` and `iisignature==0.24` failed the same way, and
there is no partial-run escape — `event_set_calibration.py:135` imports Test C at
module load, so *every* stage needs sklearn, not only `testc-floor`. Available
alternatives were poor: the `anaconda3` module is conda 4.3.34 on Python 3.6.1 (2017),
and no container runtime is on PATH.

**What was built instead.** A conda-forge environment via micromamba 2.9.0 — a static
binary, so the glibc floor does not apply — at `~/gcpsig-mm`, pinned to the locked
versions and to `libblas=*=*openblas` so the BLAS backend would not silently become
MKL. `iisignature` is not on conda-forge and was pip-installed into it (the
conda-forge toolchain builds it without complaint); `gcpsig` is installed editable
against the cluster clone.

**The measurement.** `scripts/hpc/calibration/numeric_probe.py` walks the path the
calibration actually walks — synthetic generators → §5.1 sub-path expected signature →
linear and RBF MMD² → permutation null at `RNG_SEED` — and compares arrays by SHA-256
of their raw bytes, so agreement is bitwise rather than to a tolerance.

| quantity | laptop (PyPI wheels) | Atlas (conda-forge) |
|---|---|---|
| `sig(event)` sha256 | `1488f6a54c32cbf0` | `1488f6a54c32cbf0` |
| `sig(baseline)` sha256 | `429a684506afcfa1` | `429a684506afcfa1` |
| linear MMD² | `-31178394177536` | `-31178394177536` |
| RBF MMD² | `-0.034897392762722523` | `-0.034897392762722523` |
| permutation p | `0.57711442786069655` | `0.57711442786069655` |
| permutation distribution sha256 | `49ae54ef81117cf0` | `49ae54ef81117cf0` |
| BLAS *label* | `scipy-openblas` | `blas` |

Identical on every number. The BLAS label differs and is reported for honesty, but a
label is not a result; the bytes are.

**What this does *not* establish.** One geometry at one seed, and a small one: depth 4,
twelve windows, 120 s, five eggs, B = 200. It would not catch a divergence appearing
only at production scale (M = 450, T = 900 s, L = 5, B = 10,000), in a code path the
probe does not touch — Test C's solver and the pooled Phase-5 Gram are both absent —
or under a different worker count. It also says nothing about *timing*, only values.
The claim it supports is the narrow one the decision needed: these two environments
agree on this computation, bitwise, so moving the run does not itself move the answer.

**The run.** Job `989811.venus01`, `parallel` queue, 12 cores / 48 GB / 72 h walltime,
submitted 2026-08-22 from `04cb0cc`. Sequence: `--stage all` (curve → selection →
final-curve → threshold → phase5-floor), then `testc-floor`, then `o8-verdict`, then
`scripts/study1_level_share_directional.py` for the §9.2(e) generator-(i) arm that the
threshold stage does not produce. Geometry passed explicitly although every value is a
default, so the run is comparable line-for-line with the superseded one: M = 450, 10:1
baselines, N = 30, T = 900 s, τ_s = 3, B = 10,000, the amended six-point φ grid, and
replicates 100 / 200 / 200. Resumable — each stage skips on an existing checkpoint.

**A sizing correction worth recording.** The module docstring's "≈ 30-40 core-hours" is
an under-estimate by ~3.2×: the probe behind it set `with_phase5=False` while
`_stage_curve` passes `True`. Measured at production geometry the cost is ~313
core-seconds per replicate over ~2,800 replicates ≈ **245 core-hours**, about 20 h on
twelve cores. The docstring figure should not be used for future scheduling.

---

## 2026-08-24 — The §9 re-sequence under the origin-restart construction: c = 0.5 holds, and the Type-I gate was flipping on noise

**Why this ran.** The 2026-08-19 §5.1 amendment (sub-path cumulative sum restarted at the origin)
owed a §9 re-run: every calibrated quantity is derived from the feature the amendment changed.
Three jobs on NUS Atlas, all at the pre-registered geometry (N = 30, T = 900 s, M = 450 events,
10:1 baselines, τ_s\* = 3, L = 5, B = 10,000, the locked six-point c-grid), all self-verifying the
fix in their logs (`grep -n concatenate src/gcpsig/paths/features.py`):

| job | stages | wall | cput | outcome |
|---|---|---|---|---|
| 989811 | all + testc-floor + o8-verdict + directional shares | 6.3 h | 68 core-h | **selected c = 1.0** — see below |
| 990058 | selection only, Type-I arm n = 2,000 | 7.4 h | 88 core-h | **selected c = 0.5** |
| 990257 | final-curve → threshold → phase5-floor, + testc-floor, + o8-verdict, at c = 0.5 | 11.2 h | 128 core-h | the authoritative set |

**The Type-I gate was deciding the locked hyperparameter on Monte Carlo noise.** Job 989811 selected
c = 1.0 — not because power moved, but because c = 0.5 (the *highest*-power point, 0.915) was
disqualified by a Type-I estimate of 0.080 against the `≤ 0.05` gate. At n = 200 that estimate has
SE = 0.0154, so 0.080 is 1.95σ above the gate; an independent 200-replicate run measured the same
quantity at 0.025. At n = 2,000 (SE = 0.0049) every c collapses to 0.043–0.050 — all at or below
nominal, as a super-uniform permutation test requires — and c = 0.5 is admissible and uniquely best.

| c | power (n = 2,000) | Type-I (n = 2,000) | Type-I (n = 200) |
|---|---|---|---|
| 0.25 | 0.4365 | 0.0460 | 0.065 |
| **0.5** | **0.9180** | **0.0500** | **0.080** |
| 1.0 | 0.8175 | 0.0430 | 0.040 |
| 1.5 | 0.6485 | 0.0435 | 0.040 |
| 2.0 | 0.5255 | 0.0455 | 0.040 |
| 3.0 | 0.4140 | 0.0445 | 0.035 |

**The fragility is structural, not a sample-size problem.** c = 0.5's Type-I is 0.0500 — 100
rejections in 2,000 — passing by one rejection. More replicates cannot fix it: the permutation test
is super-uniform, so its true Type-I converges *onto* α and the estimate sits on the boundary by
construction. The gate wants a rule change (compare an upper confidence bound, or set the threshold
above α), recorded as a disclosed fragility in §9.1 rather than silently patched.

**The authoritative numbers (job 990257, c = 0.5).**

| deliverable | pre-fix (2026-07-13) | this run |
|---|---|---|
| §9.1 selected c | 0.5 (tie {0.5, 1.0}) | **0.5** (tie {0.5}, n = 2,000) |
| §9.2(b) ρ\* | 4.33×10⁻⁴ | **4.114×10⁻⁴** |
| §9.2(a)(d) power at ξ₀ / ρ_w | 0.10 / 0.95 | **0.050 / 1.000** |
| §9.2(c) threshold | 8.28×10⁻⁵ | **2.587×10⁻⁴** (IQR [1.75, 3.57]×10⁻⁴, rejection 0.835) |
| §9.2(e) shares, c = 0.5 | (−.05, .68, .04, .27, .01) | **(−.019, .473, .076, .382, .043)** |
| §9.2(e) shares, c = 1 | (−.00, .11, .03, .74, .11) | **(−.0004, .045, .032, .646, .271)** |
| §6.7 Phase-5 ρ\* / floor | — | **2.714×10⁻⁴ / 2.239×10⁻³** (joint power 0.80) |
| §7.2 Test-C AUC floor | 0.558 | **0.540** (c-independent since 2026-08-21) |

The §6.8.3 gate passes: ρ\* = 4.114×10⁻⁴ ≤ ρ_w = 5.429×10⁻⁴, curve monotone, ξ₀ sub-detection.

**The threshold's 3.1× rise is a change of ruler.** It is a squared distance in the feature space,
and the origin restart takes every sub-path from τ_s−1 to τ_s increments. Sensitivity moved the
*other* way: ρ\* fell and power at ρ_w rose to 1.00. The threshold must be replaced wholesale
wherever it is quoted, never described as a shift.

**Outcome 8: the flip was an artefact of the wrong c.** Job 989811 reported "clean O8 window exists
= True" (detection 3.8174×10⁻³ < deflation 3.8279×10⁻³, a 0.3% margin) — contradicting the recorded
2026-07-18 finding. At the correct c = 0.5 (job 990257): detection 3.7733×10⁻³ > deflation
1.6288×10⁻³, **clean window ABSENT**, reproducing 2026-07-18 (3.82×10⁻³ vs 1.93×10⁻³). The verdict
pinned in §6.8, the 2026-07-19 B-lite amendment and `adversarial_review_response.md` **stands**.

**§7.6 cuts re-derived, not substituted.** Level-1 share stays ≈ 0 for both mechanisms, so the
2026-07-14 retirement of the level-1 rule holds. But the correlational level-5 share is now
0.043–0.050, sitting *on* the old ≲ 0.05 cut — the correlation branch would have been decided by
noise. Measured separation at c = 0.5: correlational L2 0.463–0.473 / L5 0.043–0.050; directional
L2 0.001–0.019 / L5 0.594–0.856. New cuts: correlation L2 ≳ 0.25 ∧ L5 ≲ 0.15; directional L5 ≳ 0.45
∧ L2 ≲ 0.10 — disjoint, ≈ 3× headroom on the correlation side, ≈ 1.3× on the directional. *Caveat:*
the correlational arm rests on 200 replicates at B = 10,000, the directional arm on 15; the
directional cut should be re-measured at §9 replicate scale before lock.

**An unplanned cross-validation.** A local run of the same stages (2026-08-21, superseded because it
predated the per-window seeding of `2eb5529`) shares no random numbers with job 990257 — different
seeding scheme, machine and worker count. It agrees anyway: ρ\* 4.100 vs 4.114×10⁻⁴, threshold 2.437
vs 2.587×10⁻⁴, shares c = 0.5 (−.023, .472, .076, .399, .043) vs (−.019, .473, .076, .382, .043).
Two independent RNG streams landing within ~1–6%, and to three decimals on most level-share
coordinates, is evidence that neither carries a systematic error.

**Artifacts.** `results/study1_sec9_2026-08-24/` (JSON per stage plus the job log), copied from
Atlas `~/gcp-signature-reanalysis/results/calibration_c05_final/`. `results/` is gitignored, so the
values above are the committed record.

---

## 2026-08-25 — generator (iv): the ω = 0 guard and common random numbers pull against each other

Review finding F14, carried over from `review/study1-paths-signature`. **No protocol
quantity moves and no amendment is owed**; the §6.8 gate results stand, for the reason in
"blast radius" below.

### The finding as reported, and why its fix would have been wrong

The review observed that `SharedVolatilityGenerator.generate` guarded its `eta` draw with
`if omega > 0.0`, that `rng.normal(scale=0.0)` returns zeros **but still advances the
stream**, and that the ω = 0 null arm therefore drew its innovations from a different stream
position than every ω > 0 arm at the same seed. All true — measured 27.4 trial-sum units
between ω = 0 and ω = 1e-12, which are mathematically indistinguishable (σ ≡ 1 to ~24
decimals). Its proposed fix: *"Deleting the branch (letting `rng.normal(0.0, omega, ...)`
run) fixes it."*

Deleting the branch breaks a different, **documented and tested** property.
`test_zero_dispersion_is_exactly_the_independent_null` pins that at ω = 0 this construction
reduces to σ ≡ 1 — exactly what `VarianceInflationGenerator(variance_scale=1.0)` emits — so
the two generators must land on the same array at the same seed. Its docstring states the
mechanism explicitly: an unguarded `eta` draw "consumes a block of the seeded stream before
the innovations are drawn ... Every coupling statistic is invariant to that shift; the
realised array is not." The guard was there on purpose.

### Measured, all three options

| draw order | ω = 0 == independent null | ‖ω = 0 − ω = 1e-12‖ |
|---|---|---|
| `if omega > 0` guard (original) | **True** | 27.4 |
| guard deleted (as reviewed) | False | **0.0** |
| **innovations drawn first** | **True** | **0.0** |

Drawing the innovations from stream position 0 satisfies both: they are identical across
every ω, and ω = 0 still coincides with the independent null. Adopted.

Both properties are now pinned, and the pair is mutually constraining — verified by
mutation, each alternative kills a *different* test: restoring the guard kills
`test_common_random_numbers_hold_across_omega`; deleting it kills
`test_zero_dispersion_is_exactly_the_independent_null`. Neither test alone specifies the
construction, which is why both exist.

### Blast radius: none

Generator (iv) is **not in `power_sweep`'s `Injection` literal** — the sweep supports (i)
`mean_shift`, (ii) `inter_egg_correlation`, (iii) `variance_inflation` and (v)
`sign_balanced`. `SharedVolatilityGenerator` has no caller in `src/` at all; it is exercised
only by its own tests, pending the §6.7 exploratory nonlinear-coupling decomposition it is
specified to calibrate. So the ω-sweep whose common random numbers the finding describes
does not yet exist, no recorded §6.8 number changes, and the reordering costs nothing while
pre-empting the problem for whoever builds that sweep.

Worth stating plainly: had the sweep existed, the review's fix would have traded a real
defect for a different one, and the test that would have caught it was already in the
repository.

---

## 2026-08-25 — §7.6 directional cut re-measured after a seeding defect; the cut is unchanged

Harness `scripts/study1_level_share_directional.py` at `--n-replicates 200 --workers 8`,
T = 900, N = 30, n_event = n_baseline = 80, τ_s = 3, L = 5, B = 100, ρ_w = 5.429e-04.
Output: `results/level_share_directional_reseeded.json`. Wall: 460 s on 12 local cores.

### Why it was re-run

`/code-review max` (2026-08-25) found the replicate seeds derived from `hash(cell.label)`.
Python salts string hashing per interpreter process and `PYTHONHASHSEED` is pinned nowhere,
so the same label gave **4073632705 / 3444751376 / 370299166** across three runs: `--seed` did
not determine the draws. `pre_registration.md` §7.6 sets the locked directional cut from this
harness, so a binding threshold rested on a measurement not re-derivable from its stated seed.

A second defect had to be fixed in the same run or it would have been baked into the result:
`supervised/test_b` returns an **all-zero share vector** when the unbiased total is
non-positive — its docstring says the field "is intended for headline cases where the total is
positive" — and this harness read it unconditionally and medianed it in.

### Result — the cut holds, at the recorded values

| cell (c = 0.5) | L2 | L5 | L5 IQR | L5 range | degenerate |
|---|---|---|---|---|---|
| `(i)mean_shift_0.5σ` | 0.019 | **0.594** | [0.594, 0.595] | [0.5917, 0.5968] | 0/200 |
| `(i)mean_shift_1.0σ` | 0.001 | **0.856** | [0.856, 0.856] | [0.8557, 0.8570] | 0/200 |
| `(ii)inter_egg_ρ_w` | 0.394 | 0.042 | [−0.038, 0.120] | [−3.659, 14.198] | **72/200** |
| `(ii)inter_egg_5×ρ_w` | 0.451 | 0.050 | [0.046, 0.056] | [0.0353, 0.102] | 0/200 |

Against the locked directional cut **level-5 ≳ 0.45 ∧ level-2 ≲ 0.10**: both directional cells
clear it with margin. The recorded ranges — directional L2 0.001–0.019 / L5 0.594–0.856
(`pre_registration.md` §7.6) — are **reproduced exactly**. No cut moves.

This simultaneously discharges §7.6's other open caveat, that the directional arm rested on 15
replicates against the correlational arm's 200. At 200 the answer is identical.

### What this does *not* establish, and it matters

**The cut survived because it was never seed-sensitive — that is luck, not safety.** The
directional L5 IQR is [0.594, 0.595]: essentially zero replicate-to-replicate spread, because
these cells are dominated by the injection magnitude rather than by sampling noise. The salted
hash was a real defect that happened to land on the one measurement insensitive to it. Read as
"the defect was harmless" it would be the wrong lesson; the correct one is that the harness
could not have told us either way.

**The degeneracy is severe where the signal is weak.** `(ii)inter_egg_ρ_w` returned
**72 of 200 (36%) degenerate replicates**, with an L5 range of [−3.66, 14.20]. Those were
previously medianed in as `[0,0,0,0,0]`. Two limits on reading that: this script's `(ii)` cells
are **contrast only** — §7.6's correlational numbers come from the §9.2 threshold stage at
B = 10,000, a different harness — and the reseed and the filter changed together, so neither
can be attributed the shift alone.

**The correlational arm has not been re-measured.** Whether the §9.2 stage suffers the same
degeneracy is unknown; it uses a different harness and was not touched here.

**B = 100, not the pre-registered floor.** Legitimate and unchanged: `level_share` is computed
from the observed statistic alone (`test_b.py:381`), so B cannot move it — verified separately,
shares bit-identical to 17 s.f. at B = 100 / 1,000 / 5,000 while p moved 0.1683 → 0.0994. The
run carries `exploratory_reason` accordingly.

---

## 2026-08-25 (second entry) — the §9.2 threshold stage carries the same share degeneracy; measured at 1%

Follow-up to the entry above, which left this open: §7.6's *correlational* numbers come from
the §9.2 threshold stage, a different harness from the directional one, and its exposure to
the all-zero-share degeneracy was unmeasured.

### It has the defect, independently reimplemented

`controls.runners.event_set_calibration._median_shares` does not call
`supervised.test_b.level_share` — it reimplements the convention, and its docstring says so:
"shares are 0.0 for a replicate whose total MMD² is ≤ 0". It then medians over **every** row
including those zeros, with no count. Two call sites: the bracket-curve path and the §9.2
threshold path, the latter being the source of the recorded correlational profile.

### Measured — and it is harmless *here*

Probe at the §9.2 operating point: ρ\* = 4.11e-4, c = 0.5, M = 450 events at 10:1 baselines,
T = 900, N = 30, L = 5, τ_s = 3, **100 replicates**, 1,591 s on 10 workers.

| | |
|---|---|
| degenerate (total MMD² ≤ 0) | **1 / 100 = 1.0%** |
| total MMD² min / median / max | −3.654e-03 / 3.294e-02 / 1.163e-01 |
| median shares, zeros pooled (as computed today) | `[-0.0004, 0.0478, 0.0323, 0.6547, 0.2550]` |
| median shares, degenerates dropped | `[-0.0004, 0.0481, 0.0329, 0.6549, 0.2576]` |

**The medians move in the fourth decimal. No recorded number changes and no re-derivation is
needed.** B was set to 2 rather than 10,000 deliberately: degeneracy depends only on the
observed MMD², not on the permutation count, so this measures the true rate at 1/5000th the
cost — the same reasoning `SHARES_ARE_PERMUTATION_INDEPENDENT` records.

**Why it is 1% here and 36% at the weak cell.** Sample size, not luck: §9.2 estimates the
unbiased MMD² from 450 events against 4,500 baselines, where the directional harness's weak
contrast cell used 80 against 80. The rate is a property of the operating point. That is
precisely why the count is now *reported* rather than assumed small — `run_bracket_curve`
sweeps grid points **below** ρ\*, where nothing currently says which regime it is in.

### A false alarm avoided, recorded because the trap is easy to re-enter

The raw probe returned L2 = 0.048, L5 = 0.255, against §7.6's recorded correlational
L2 0.463–0.473 / L5 0.043–0.050. Read directly that contradicts the pre-registration and fails
the correlation cut (level-2 ≳ 0.25 ∧ level-5 ≲ 0.15) on both coordinates.

It does not. The threshold stage builds its replicate specs at **`c_phi = 1.0`** and applies
the φ-weighting afterwards as `level_observed * _c_weights(c, depth)`, where the weights are
**c^(2n)** — quadratic, because MMD² is quadratic in the features. Rescaling the measurement
gives `[-0.0161, 0.4820, 0.0814, 0.4126, 0.0402]`: **L2 = 0.482, L5 = 0.040**, reproducing the
recorded ranges. The pre-registration is correct.

Two traps in one: `level_observed` is the **c = 1** per-level MMD² and the spec's `c_phi` is
not what scales it; and a `c^n` weighting instead of `c^(2n)` gives L2 = 0.185 — wrong, but
not obviously enough to notice.

### The change

`_median_shares` now returns `(shares, n_degenerate)`, and `GridPointResult` and
`ThresholdBatchResult` each carry `n_degenerate_shares`. The tuple return is deliberate: the
count cannot be dropped by forgetting to ask for it. The pooling convention is **unchanged**
and now pinned by a test, because dropping the zeros would move the recorded §9.2 profile.

---

## 2026-08-25 (third entry) — the window-heterogeneity sweep runs again, and no longer reproduces "every MMD² positive"

`scripts/study1_window_heterogeneity.py` could not run at all between 2026-07-29 and today:
the `B >= 10,000` floor landed `9ed5540` (2026-07-29) and this script runs at B = 200, so its
documented `Usage::` aborted with `ProtocolViolationError`. It now carries an
`exploratory_reason` — the recorded reading is the **sign of the observed MMD²**, which the
permutation count cannot move (`/code-review max` 2026-08-25).

Re-run at the script's current defaults, post-2026-08-19 origin-restart construction:

| f | mean-shift, per-window | mean-shift, fixed total | inter-egg, per-window | inter-egg, fixed total |
|---|---|---|---|---|
| 1.000 | +1.55e4 | +1.55e4 | +2.34e4 | +2.34e4 |
| 0.750 | +8.19e3 | +1.57e4 | +1.46e4 | +2.38e4 |
| 0.500 | +3.07e3 | +2.41e4 | +6.23e3 | +1.95e4 |
| 0.250 | +6.21e2 | +7.25e4 | +1.33e3 | +1.23e4 |
| 0.125 | +1.35e2 | +2.25e5 | **−8.96e1** | **−1.62e3** |

**Two negatives**, both `inter_egg` at f = 0.125 (5 of 40 windows carrying). The 2026-07-29
entry above records **+1.68e3** for that cell and states "every MMD² came out positive — no
inversion anywhere".

### What this does and does not mean — read before acting on it

**It is not a refutation of that entry's conclusion.** The 2026-07-29 analysis anticipated
exactly this observation and argued past it: it recorded a negative at n = 24 (−1.36e3),
showed no monotone pattern in window count (16 → +8.76e3, 24 → −1.36e3, 40 → +3.67e3), and
concluded "high estimator variance under extreme heterogeneity, not a sign flip". Negatives at
the most extreme f are consistent with that reading.

**But its specific stated claim is no longer reproduced**, and two things changed underneath
it: the §5.1 lift was amended on 2026-08-19, and the script's own f grid has changed (the
record sweeps 1.0/0.5/0.25/0.125; it now sweeps 1.0/0.75/0.5/0.25/0.125), so this is not a
like-for-like re-run and no conclusion should be drawn from the comparison alone.

**Open, not resolved.** Deciding whether §7.8 is missing a stationarity-across-the-event-set
sibling of A2 needs the n-sweep the 2026-07-29 entry used, re-run under the amended
construction at the recorded geometry (n_windows = 40, T = 60 s, 12 eggs, B = 200). That is a
measurement, not a reading of this table. Same class as the route-(c) Phase-5 conclusion
flagged in `scripts/study1_phase5_instrument_comparison.py`: **a recorded conclusion whose
harness has since been amended underneath it**, where the honest status is "unmeasured", not
"still true" or "refuted".

---

## 2026-08-26 — §7.6 on the directional harness at production geometry: the last cell of the degeneracy 2×2

Atlas job **991982.venus01** (`cnode-33-43-22`, exit 0, walltime 07:58:44, 91.7 core-hours,
`resources_used.mem` 16.26 GB against 24 GB requested, 12 cores), HEAD `04cb0cc`. Harness
`level_share_n200.py` — the Atlas copy of `scripts/study1_level_share_directional.py`, taken
**before** the `_label_seed` fix (see "what this does not establish"). Geometry T = 900,
N = 30, **n_event = 450 / n_baseline = 4,500**, τ_s = 3, L = 5, n_sim = 200,
ρ_w = 5.429e-04; B is the harness default 100 and is not echoed in the artifact. Artifacts:
`results/level_share_directional_n200_atlas991982/` (JSON, job log, and the exact script run).

The two 2026-08-25 entries above measured three corners of a 2×2 — harness × operating point.
This is the fourth: the **directional** harness at **production** geometry.

| | 80/80 windows | 450/4,500 windows |
|---|---|---|
| directional harness | 36% degenerate at ρ_w (first entry) | **0/200, this entry** |
| §9.2 threshold harness | — | 1% degenerate at ρ\* (second entry) |

### Result — c = 0.5 (the locked c)

| cell | profile [L1..L5] | L5 IQR | L5 range over 200 | degenerate |
|---|---|---|---|---|
| `(i)mean_shift_0.5σ` | [.002, .019, .098, .287, **.594**] | [0.594, 0.595] | [0.5931, 0.5957] | 0/200 |
| `(i)mean_shift_1.0σ` | [.000, .001, .013, .130, **.856**] | [0.856, 0.856] | [0.8559, 0.8563] | 0/200 |
| `(ii)inter_egg_ρ_w` | [−.014, **.474**, .089, .390, .046] | [0.036, 0.060] | [0.0126, 0.1614] | 0/200 |
| `(ii)inter_egg_5·ρ_w` | [−.001, **.450**, .095, .402, .052] | [0.051, 0.053] | [0.0475, 0.0577] | 0/200 |

### Result — c = 1 (the scaling-free baseline)

| cell | profile [L1..L5] | L5 range over 200 |
|---|---|---|
| `(i)mean_shift_0.5σ` | [.0, .0, .009, .107, **.884**] | [0.8833, 0.8842] |
| `(i)mean_shift_1.0σ` | [.0, .0, .001, .037, **.963**] | [0.9625, 0.9626] |
| `(ii)inter_egg_ρ_w` | [−.0, .045, .036, **.623**, .285] | **[0.0867, 0.6146]** |
| `(ii)inter_egg_5·ρ_w` | [−.0, .043, .036, **.608**, .313] | [0.3027, 0.3361] |

Both columns are computed **natively** at their own c — the harness passes `c_phi=c` into
`run_test_b_on_features` per column (`level_share_n200.py:123`). It therefore does not carry
the c^(2n) rescaling trap the second entry documents for the §9.2 stage, which builds its specs
at `c_phi = 1.0` and weights afterwards.

### Finding 1 — the degeneracy rate tracks the operating point, and here it is zero

Zero degenerate replicates in all four cells, in **both** c columns. This is verifiable rather
than asserted, and the verification does not need the run to carry a filter — it did not, being
the pre-fix copy. A degenerate replicate emits an **exactly zero** share vector, so a single one
would pull the L5 minimum to 0.0. Every L5 minimum across the eight columns above is strictly
positive; the smallest is 0.0126. Hence none was degenerate, and the absent filter is **provably
inert in this run**.

Read together with the second entry, the three measured rates are monotone in signal strength at
fixed geometry and in geometry at fixed harness: 36% (80/80, ρ_w) → 1% (450/4,500, ρ\*) → 0%
(450/4,500, ρ_w), with ρ\* = 4.114e-04 < ρ_w = 5.429e-04. That is the second entry's "the rate is
a property of the operating point" with a third point on the curve, and it is why
`run_bracket_curve`'s sub-ρ\* grid points are the ones worth watching.

### Finding 2 — the directional cut is safe, on the minimum rather than the median

Against **level-5 ≳ 0.45 ∧ level-2 ≲ 0.10**: the weakest directional cell's L5 **minimum over
200 replicates is 0.5931** — a 1.32× margin held by the worst replicate, not the median, with a
total spread of 0.0023. Three independent draws now agree: this run [0.5931, 0.5957], job 991154
before its walltime kill [0.5931, 0.5954], and the 2026-08-25 local run at the other geometry
[0.5917, 0.5968]. The 15-replicate estimate the §7.6 caveat flagged was already ample; the caveat
is discharged in `pre_registration.md` §7.6 and in the `amendments.md` 2026-08-24 entry.

### Finding 3 — the correlational L5 ≲ 0.15 conjunct is crossed in the tail. Recorded, not patched

`(ii)inter_egg_ρ_w` has median L5 0.046 and q90 0.076, but a **maximum of 0.1614** — above the
correlation branch's own ≲ 0.15 conjunct. At least one replicate in 200 crosses it; the recorded
quantiles do not resolve how many, only that it is under 10%.

**The consequence is an abstention, not a misclassification**, and this does not depend on the
joint distribution of the levels, which the recorded marginal quantiles do not give. A replicate
above 0.15 fails the correlation branch on that conjunct alone, whatever its level-2. It cannot
instead satisfy the *directional* branch, which needs L5 ≳ 0.45: the largest correlational L5 in
800 replicates is 0.1614, 2.8× below that cut and 3.7× below the smallest directional L5 (0.5931).
So it falls to §7.6's third branch — "neither dominant → no mechanism localised". The two regions
stay disjoint.

For orientation rather than as part of that argument, the correlational level-2 marginal sits at
median 0.474 with a 10th percentile of 0.379 — an order of magnitude above the directional
branch's ≲ 0.10, so the L2 conjunct is not what is close here.

Raising the conjunct to ≲ 0.20 would restore a one-sided margin, but that is a change to a
pre-registered decision rule and is **left for a decision of its own**, as the §9.1 Type-I
fragility was (`amendments.md` 2026-08-24, item 3).

### Finding 4 — the cuts are c = 0.5 cuts, and the c = 1 column is not a second decision path

At c = 1 the correlational `(ii)inter_egg_ρ_w` L5 spans **[0.0867, 0.6146]**, crossing the
directional cut of 0.45. §7.6 obliges reporting shares at both the locked c and c = 1, so a reader
who applied the cuts to the c = 1 column would read that replicate as directional. §7.6 already
scopes its cuts "at c = 0.5"; this is the measurement that makes the scoping load-bearing rather
than decorative, and §7.6 now says explicitly that the c = 1 column is a scaling-free baseline for
inspection. A clarification of an existing rule, not a change to one.

### What this does not establish

**It carries the salted-hash defect.** The Atlas copy predates the 2026-08-25 `_label_seed` fix and
still seeds from `hash(cell.label)`, so this exact JSON is **not re-derivable from its stated
`--seed`**. The salt randomises *which* sample is drawn, not the distribution it is drawn from, so
the statistical content stands and a re-run under `_label_seed` will give a different, equally valid
sample. The direct evidence: job 991154 — same script, same HEAD, same core count — drew a different
sample and returned identical medians and IQRs to 3–4 dp, differing only in the extremes (0.5957 vs
0.5954; [0.8559, 0.8563] vs [0.8560, 0.8564]). That divergence is the defect's fingerprint, and the
agreement either side of it is a free cross-validation.

**The correlational arm is still not re-measured on its own harness.** These `(ii)` cells are
contrast only; §7.6's correlational numbers come from the §9.2 threshold stage. What is new is that
they are now measured at that stage's *geometry* — which is what makes the 2×2 above readable.

**B is inert, not verified here.** Shares are computed from the observed statistic alone
(`test_b.py:381`), so the permutation count cannot move them — established by the first 2026-08-25
entry's B = 100 / 1,000 / 5,000 bit-identity check, not re-run here.

---

## 2026-09-01 — the §7.6 correlational level-5 tail is a NUMERATOR effect: the denominator hypothesis is refuted

Atlas job **994645.venus01** (`cnode-33-43-34`, exit 0, walltime 07:43:09, 89.2 core-hours,
`resources_used.mem` 16.21 GB against 24 GB requested, 12 cores), HEAD `db4ffdd`. Geometry
T = 900, N = 30, n_event = 450 / n_baseline = 4,500, τ_s = 3, L = 5, **n_sim = 400**, B = 100,
ρ_w = 5.429e-04. Harness `scripts/study1_level_share_directional.py --only inter_egg
--emit-per-replicate`. Artifacts: `results/level_share_tail_2026-08-31/`.

Run to settle the question the 2026-08-26 entry left open and the 2026-08-24 amendment refused
to pre-empt: the correlational level-5 share crosses its own ≲ 0.15 conjunct in the tail, and
**shares are a ratio**, so the crossing could be a wide level 5 (numerator) or a near-zero total
(denominator). The fix differs completely between the two. The reading below was pre-committed
in `scripts/hpc/calibration/study1_level_share_tail.pbs` before the job ran.

### Result — c = 0.5 (the locked c)

| cell | profile [L1..L5] | L5 IQR | L5 range over 400 | degenerate |
|---|---|---|---|---|
| `(ii)inter_egg_ρ_w` | [−.014, **.476**, .088, .388, .044] | [0.035, 0.058] | [−0.0069, **0.1919**] | 0/400 |
| `(ii)inter_egg_5·ρ_w` | [−.001, **.452**, .095, .402, .052] | [0.051, 0.053] | [0.0479, 0.0572] | 0/400 |

Medians reproduce the 2026-08-26 run (.474/.046 then, .476/.044 now) on an independent sample.
**0/400 degenerate** in all four columns confirms that entry's finding at double the replicates.

### The verdict: numerator, decisively

| ρ_w cell, c = 0.5 | Spearman ρ | p |
|---|---|---|
| total MMD² vs level-5 share — *the denominator hypothesis* | **+0.272** | 3.2e-08 |
| level-5 MMD² vs level-5 share — *the numerator* | **+0.779** | 1.4e-82 |

The denominator hypothesis predicted a **strong negative** correlation between the total and the
share. The measured correlation is **positive**, and the numerator's is three times stronger.

The five crossing replicates (5/400 = 1.25%) sit at total percentiles **62.7, 21.0, 50.0, 12.8,
41.0** — scattered through the middle of the total distribution, not gathered in its low tail.
Their level-5 *numerators* are 4.18e-05 … 9.10e-05 against an overall median of 1.93e-05:
**2.2× to 4.7× the typical numerator**. Level 5 is genuinely fluctuating high; the total it is
divided by is unremarkable.

The `5·ρ_w` control behaves as a control should — no crossings, L5 range 0.0479–0.0572, and both
correlations weak (−0.119 and +0.224). A stronger injection pins the profile and neither end
moves much, so whatever drives the ρ_w tail is specific to the weak operating point.

**Consequence: a denominator guard would have been the wrong fix**, and would have been adopted
had the cut been widened on the plausible story rather than the measured one. Nothing in §7.6
needs a guard on the total.

### What the rule actually costs as written

Applying §7.6's correlation branch (L2 ≳ 0.25 ∧ L5 ≲ 0.15) to every replicate:

| cell | correlation fires | directional fires | abstains |
|---|---|---|---|
| `(ii)inter_egg_ρ_w` | **392/400 (98.00%)** | **0/400** | 8/400 (2.00%) |
| `(ii)inter_egg_5·ρ_w` | **400/400 (100%)** | **0/400** | 0/400 |

**Zero misclassifications in 800 replicates.** The whole cost of the cut as written is 2% of
abstentions at the weakest correlational operating point, where power is 1.000 so essentially
every replicate reaches §7.6 in the first place.

And the L5 conjunct is **not the sole binding constraint**: of the 8 abstentions, 5 fail on
L5 > 0.15 and **3 fail on L2 < 0.25** (L2 minimum 0.189). Widening L5 to ≲ 0.20 moves the branch
from 98.00% to 99.25%; widening it to ≲ 0.30 buys *exactly the same* 99.25%, because the residual
three fail on the other conjunct, which no L5 change can reach.

### What this does not establish

**No growth trend is demonstrated.** The 2026-08-26 sample's maximum was 0.1614 and this one's is
0.1919, but they are independent samples, not a sequence — and within this run the maximum
already appears in the first 100 draws. The extreme is sample-dependent; that two independent
samples both cross 0.15 is the finding, not that the tail grows with n.

**No cut is moved here, and none is recommended by this entry.** The measurement licenses a
decision; it is not one. Per `CLAUDE.md`'s do-not list, re-cutting is a separate, dated act.

## 2026-09-17 — §7.6's directional region is unreachable at GCP scale; level shares cannot see sign symmetry; and a sign-mixed push reads as correlational

All synthetic. Code: `scripts/study1_level_locus_parity.py` — subcommands `xor`, `profiles`
(K = 300,000 sub-paths) and `harness`; artifacts `results/level_locus_parity_2026-09-17/`. Local
workstation, 12 cores. Seeds: `xor` and `profiles` draw from `default_rng(20260917)`; `harness`
draws from `SeedSequence([RNG_SEED, blake2b(label), replicate])`, the §7.6 harness's own scheme.

Prompted by a conceptual question — what kind of egg response survives the XOR mask — whose answer
runs through §7.6's level decomposition. (The picture behind the question, and what it predicts, is
recorded in `docs/conceptual_model_notes.md` 2026-09-17, written up 2026-09-20; it is interpretive
and governs nothing here.) **No cut is moved here.** The project lead decided the same
day to rebuild the directional rule in its own dated amendment; the proposal and its pre-committed
verification follow, in `docs/preregistration_design_notes.md` 2026-09-17.

### 1. The XOR mask at the bit level

30 eggs, 200 bits per trial, 6,000 trials; alternating masks, 15 eggs in each phase. A shared tilt ε
on the probability of a 1, acting on the raw bits (before the mask) or on the recorded bits (after).
"Mask-signed" counts a pair's correlation as positive when the two masks line up, negative otherwise.
Pure NumPy — no project code.

| shared tilt | acts | mean z | mean pair r | mask-signed r | netvar excess |
|---|---|---|---|---|---|
| none | — | +0.0020 | −0.0003 | −0.0002 | −0.0069 |
| steady, ε = 0.01 | before | +0.0005 | −0.0001 | −0.0001 | −0.0050 |
| steady, ε = 0.01 | after | **+0.2792** | +0.0001 | +0.0003 | **+2.3417** |
| per second, sd 0.02 | before | −0.0007 | −0.0003 | −0.0002 | −0.0072 |
| per second, sd 0.02 | after | +0.0059 | **+0.2437** | −0.0095 | **+9.6246** |
| per bit, sd 0.10 | before | −0.0008 | −0.0017 | **+0.0411** | −0.0480 |
| per bit, sd 0.10 | after | +0.0041 | **+0.0405** | −0.0022 | **+1.1683** |

Null standard errors: mean z 0.0024, netvar excess 0.018. Hand calculations: 0.2828, 0.2427, ±0.0400
(mean over pairs −0.0014), 0.0400, 1.160 — each within noise.

- **A tilt constant across a trial's 200 bits is erased before the mask — the correlation as well as
  the mean.** The expected count is 100 whatever the tilt, so a shared tilt gives the eggs nothing in
  common to co-vary on.
- **A tilt varying bit by bit survives, with a sign each pair's relative mask phase sets**: +0.04 for
  aligned pairs, −0.04 for opposed ones, cancelling in the network total. This is proposal §3.6's
  third, instrumental route; only a pairwise analysis (Phase 5, Outcome 8) can see it. The simulation
  aligns bits across eggs, which the real network does not; the row shows the mechanism, not its size.
- **Only an influence on the recorded numbers produces a positive correlation visible in the network
  total** — the pattern the GCP reports.

### 2. The sign-flip identity of the §5.1 feature map

Negating the network z-series negates the lift's two path channels and fixes its two time channels,
so a signature word with *k* path letters picks up (−1)^k. On the real feature map: **all 1,364
coordinates at L = 5 are exactly ±1 under negation, 682 each way** (exact equality; checked at
τ_s = 3 by `profiles`, and pinned at τ_s = 3 and 15, L = 4–6, by
`tests/paths/test_features.py::TestSignFlipOddMask` in the rebuild's commit).
Consequence, exact: an effect with no preferred direction puts **zero** expected linear-kernel MMD² on
the sign-flipping coordinates, at any size. Measured on coherence at ρ*, ρ_w and 5·ρ_w: the
sign-flipping part is at most 6.5 × 10⁻⁵ of any level's energy (levels 2–5; Monte Carlo residue).

### 3. The directional level profile across push size

Expected shares under the unbiased estimator are a function of the mean feature displacement alone
(`E[MMD²_(n)] = ‖c^n Δ_n‖²`), estimated with common random numbers. Generator (ii) is modelled exactly
in law (the network series is N(0, 1 + (N−1)ρ)); generator (i) as N(√N·δ, 1 − δ²/8), which carries the
binomial variance loss. **Validation:** the method reproduces the 2026-08-26 production medians to
within 0.002 in every strong cell (0.5σ: [.002, .019, .099, .288, .592] against
[.002, .019, .098, .287, .594]; 1σ level 5 0.855 against 0.856; 5·ρ_w level 2 0.450 against 0.450),
and the §9.2 clean-rejection threshold, 2.59 × 10⁻⁴, as 2.586 × 10⁻⁴.

> **Correction (2026-10-01).** Generator (i)'s trial variance is 1 − δ²/200, not 1 − δ²/8: with
> p = 0.5 + δ√50/200 a trial's variance is 200(¼ − Δp²) = 50(1 − δ²/200) (`MeanShiftGenerator`'s own
> docstring; measured per egg 0.99425 at δ = 1). The model above, and every push value in this entry
> and the next computed from it, carried a binomial loss 25× too large. `scripts/study1_level_locus_parity.py`
> now uses δ²/200; the recorded outputs were not regenerated. The difference is largest at 1σ
> (variance 0.875 against 0.995), where the validation above still matched the production medians to
> within 0.002, and negligible at the netvar-matched 0.0229σ (π 0.66759 against 0.66670). (review, `controls/runners/` chunk 5, claims C7; amendment 2026-10-01, third entry).

"Odd share" is the fraction of the expected MMD² on sign-flipping coordinates.

| push per egg | z per 900-s window | E[MMD²] ÷ at ρ* | shares L1…L5 (c = 0.5) | odd share c = 0.5 / c = 1 | §7.6 as written |
|---|---|---|---|---|---|
| 0.00203σ (window mean z = Z₀) | 0.33 | 5.03 | .429 .113 .345 .047 .066 | 0.9999 / 0.9998 | **neither** |
| 0.01σ | 1.64 | 122 | .426 .114 .345 .049 .066 | 0.9971 / 0.9957 | **neither** |
| 0.0229σ (window netvar Z = Z₀) | 3.76 | 658 | .416 .117 .345 .053 .068 | 0.9846 / 0.9778 | **neither** |
| 0.1σ | 16.4 | 2.0 × 10⁴ | .257 .158 .342 .135 .107 | 0.793 / 0.789 | **neither** |
| 0.3σ | 49.3 | 2.0 × 10⁶ | .024 .082 .228 .317 .350 | 0.592 / 0.762 | **neither** |
| 0.35σ | 57.5 | 5.1 × 10⁶ | .013 .058 .189 .323 .418 | 0.604 / 0.787 | **neither** |
| 0.4σ | 65.7 | 1.2 × 10⁷ | .007 .040 .154 .318 .482 | 0.624 / 0.810 | directional |
| 0.5σ (§7.6's cell) | 82.2 | 6.3 × 10⁷ | .002 .019 .099 .288 .592 | 0.673 / 0.851 | directional |
| 1.0σ (§7.6's cell) | 164 | 2.4 × 10¹⁰ | .000 .001 .013 .131 .855 | 0.856 / 0.947 | directional |

(0.2σ and 0.25σ, in the JSON, fill the gap: odd share 0.616 and 0.592, both "neither".)

**Finding 1 — the directional region is reached only above ≈ 0.375σ per egg** (level 5 crosses 0.45
between 0.35σ and 0.4σ): about 60σ per 900-s window, ~180× the GCP per-event scale. A GCP-scale shift
reads "neither" however "GCP scale" is sized — by its own window mean z (0.00203σ) or by the GCP's
netvar statistic (0.0229σ, 11× larger). Outcome 12 is unreachable where the study is built to operate.

**Finding 2 — §7.6's stated mechanism holds only far above that scale.** "The sub-path lead-lag
embedding moves a directional effect's signature energy to the top levels, not level 1"
(`pre_registration.md` §7.6, from the 2026-07-14 measurement at 0.5σ and 1.0σ) describes a steep ramp
— drift 2.7–5.5 per second against noise 1 — where high powers of the drift dominate. A faint tilt is
in the linear regime: its energy is at levels **1 and 3** (0.43 and 0.35), and level 1 is its largest
share. The magnitude dependence was visible in the original two cells (0.59 → 0.86) and was not
extrapolated downward.

**Finding 3 — it is specific to the locked c.** Unweighted (c = 1) the same faint tilt is level-5
dominated (0.64); c = 0.5 multiplies level 5's contribution by 0.5¹⁰ ≈ 0.001 against 0.25 for level 1.

**Finding 4 — the odd share does not have the problem.** It is 0.59–1.00 for a consistent push at
every size in the table and exactly 0 in expectation for any direction-free effect, because it reads
which *kind* of coordinate moved — fixed by the effect's symmetry — rather than where across levels
the movement lands, which depends on the effect's size.

### 4. Through the real harness

`scripts/study1_level_share_directional.py`'s `_run_cell` — the function that produced the §7.6 cuts —
at 450 event / 1,500 baseline windows (production uses 4,500 baselines; expected shares do not depend
on the count), B = 100.

| cell | n | median shares L1…L5 (c = 0.5) | §7.6 as written |
|---|---|---|---|
| push 0.5σ (control) | 6 | .002 .019 .098 .287 .594 | directional 6/6 |
| coherence 5·ρ_w (control) | 12 | −.001 .452 .093 .403 .051 | correlation 12/12 |
| push 0.00203σ | 20 | .423 .113 .351 .050 .064 | **neither 20/20** |
| push 0.01σ | 20 | .429 .114 .346 .048 .063 | **neither 20/20** |
| push 0.03σ | 12 | .407 .120 .347 .057 .069 | **neither 12/12** |

Both controls reproduce the production medians; **0 of 52 small-push replicates read as directional**,
none degenerate. Push 0.00203σ's level-1 interquartile range is [0.368, 0.463].

### 5. The sign-mixed push: a directional mechanism the correlation branch labels

Half the event windows pushed up by δ, half down. By §2 the sign-flipping coordinates cancel exactly in
the pooled event mean; what is left is second order in δ and spreads across levels almost exactly as
coherence does:

| | L1 | L2 | L3 | L4 | L5 | §7.6 |
|---|---|---|---|---|---|---|
| coherence, ρ_w | .000 | .463 | .097 | .390 | .050 | correlation |
| sign-mixed push, 0.0229σ | .000 | .488 | .087 | .383 | .042 | **correlation** |

**How big does it have to be to matter?** On the two sizings of "GCP scale":

- *Sized by its own window mean z* (0.00203σ): expected MMD² 1.7 × 10⁻⁷ — undetectable. Matching
  coherence at ρ* needs δ = 0.01275σ (window |z| 2.10, 6.27 Z₀).
- *Sized by the GCP's netvar statistic* (0.0229σ — the statistic the reported Z₀ is in, and the one ρ_w
  reproduces; netvar is blind to sign and to persistence, so this push raises E[Z_net²] − 1 by exactly
  (N−1)ρ_w = 0.01574 per second): expected MMD² **10.5×** the ρ* point and **6.0×** coherence at ρ_w.
  *(Corrected 2026-10-23: 10.5× and 6.0× are the population values, which hold for independent
  signs. The half-up, half-down set the harness below draws is balanced, and the unbiased estimator
  then gives the odd part −‖a_odd‖²/(n − 1) (amendment 2026-10-01, third entry, C2): at n = 450,
  **9.0×** and **5.2×**. The harness's 20 replicates average 2.31 × 10⁻³, 0.3 SE from the balanced
  2.33 × 10⁻³ and 4.5 SE from the population 2.71 × 10⁻³. Its 20 of 20 rejections and the
  correlation label stand. The `scripts/` round, chunk 4a, lens 2, C5.)*

Through the real entry points (`run_test_a_on_features`, B = 200; `run_test_b_on_features`; 450/1,500
windows; 20 replicates each):

| cell | Test A rejects at α = 0.05 | median shares L1…L5 | §7.6 as written |
|---|---|---|---|
| sign-mixed push, 0.0229σ | **20/20** (median p 0.005, the B = 200 floor) | −.071 .560 .046 .430 .037 | **correlation 20/20** |
| coherence, ρ_w | 20/20 (median p 0.005) | −.020 .490 .081 .392 .044 | correlation 20/20 |

**Finding 5 — at the GCP's own size, a sign-mixed push is detected and labelled as the correlational
(Outcome 4 / Outcome 1) locus.** Not conservative: it attaches the study's expected mechanism to a push.
§7.8-C2 discloses the Outcome-4 ambiguity with a bidirectional mean shift and names a supplementary
check (level-1 MMD within valence categories); it does not gate the §7.6 label. *Correction recorded:*
in the discussion that led here, this was first described as limited to effects ~6× the GCP's — that
figure sized the push by mean z, which is not the unit the GCP's Z₀ is in.

> **Note (2026-10-01).** The sign-mixed push's negative level-1 share, −0.071, is the estimator, not
> noise. Its event set is split exactly half up, half down, so the windows are not identically
> distributed, and the unbiased MMD²'s sign-flipping part has expectation −‖a‖²/(n − 1), where a is
> one window's displacement on those coordinates. Level 1 is all sign-flipping; the predicted share
> is −0.067. (review, `controls/runners/` chunk 5, claims C2; amendment 2026-10-01, third entry).

### 6. Where the two separate: persistence, inside level 2

A sub-path's level-2 sign-blind coordinates carry two numbers: the squared 3-second displacement D²
(the symmetric words; lead–lead is D²/2) and the sum of squared steps Q (the lead–lag area, by the
identity lead–lag exists for). D² − Q is twice the sum of cross-second products, so their comparison
asks whether the excess persists from one second to the next:

| effect | rise in E[D²] | rise in E[Q] | ratio |
|---|---|---|---|
| coherence (a fresh shared factor each second) | 3(N−1)ρ | 3(N−1)ρ | 1 |
| push lasting the window, either sign | 9m² | 3m² | 3 |
| temporal correlation (lag-1 φ), variance unchanged | 4φ + 2φ² | 0 | unbounded |

Measured (area ÷ symmetric-word movement): **2.000** for coherence at 5·ρ_w, **0.665** for a sign-mixed
push at 0.03σ — a factor of **3.01**. This is a variance ratio, and the b = 3 case of Bancel & Nelson's
blocking analysis; §7.6's shares add both kinds of word within a level and so discard it. A ratio above
1 means "persists", not "push": temporal correlation raises it too, and separating those two needs the
lag structure carried by the time-weighted words at level 3.

### 7. Sizing the verification's other cells

For the verification pre-committed in the design note, in expectation:

| injection | E[MMD²] ÷ coherence at ρ_w | shares L1…L5 | odd share | §7.6 as written |
|---|---|---|---|---|
| variance inflation 1.03 (generator (iii)) | 3.65 | .000 .460 .096 .393 .050 | 7 × 10⁻⁶ | correlation |
| per-egg AR(1), φ = 0.02 | 1.90 | .000 .477 .089 .389 .045 | 3 × 10⁻⁵ | correlation |
| coherence 5·ρ_w + push 0.005σ | — | .163 .307 .207 .258 .064 | 0.414 | correlation |
| coherence 5·ρ_w + push 0.0065σ | — | .212 .264 .241 .214 .068 | 0.537 | correlation |
| coherence 5·ρ_w + push 0.008σ | — | .248 .233 .267 .182 .071 | 0.630 | neither |
| coherence 5·ρ_w + push 0.012σ | — | .304 .183 .306 .132 .075 | 0.772 | neither |

### What this does not establish

- **§§3, 5 (population), 6 and 7 are expectations**, not finite-sample distributions. The harness
  counts in §§4–5 are finite-sample, at a third of the production baseline count and 6–20 replicates
  per cell. The verification in the design note is where the rule's finite-sample behaviour is gated.
- **The XOR table idealises bit alignment** across eggs; it establishes which forms of influence can
  survive the mask, not how large any real one is.
- **Nothing here is a rule change.** The directional rebuild is a separate, dated act
  (`docs/preregistration_design_notes.md` 2026-09-17, verification pending). Finding 5 concerns the
  correlation branch and is left as a decision of its own.

## 2026-09-17 (second entry) — the level-2 persistence share: exact identities, exact values, and what the correlation label is to mean

All synthetic. Code: `scripts/study1_level_locus_parity.py persistence` (K = 300,000 sub-paths, seed
20260917); artifact `results/level_locus_parity_2026-09-17/persistence.json`. Local workstation.

Finding 5 of the first entry — a sign-mixed push reads as the correlational locus — was raised with the
project lead, who asked for it to be fixed by its own amendment under the same discipline as the
directional rebuild. This entry records what the design turned on, **including a decision about the
correlation label's meaning that the measurements forced and the lead made.** No rule is changed here.

### 1. Three exact per-path identities

For a τ_s = 3 sub-path with one-second steps x₁, x₂, x₃, three level-2 coordinates of the §5.1 lift
(channels τ_lead, S_lead, τ_lag, S_lag) are, **exactly and per path**:

- S^{lead,lead} = D²/2, with D = x₁ + x₂ + x₃ (the shuffle identity);
- S^{lead,lag} − S^{lag,lead} = Q = x₁² + x₂² + x₃² (the lead-lag area identity);
- S^{lag,lead} = C = x₁x₂ + x₁x₃ + x₂x₃ (their combination).

Checked through the real feature map on 2,000 random sub-paths: maximum error **3.6 × 10⁻¹⁵**.

So the mean-embedding difference between event and baseline windows carries, in two coordinates, the
change in the sum of squared steps (**q**, the fresh-each-second part of the second-moment excess) and in
twice the cross-second products (**p**, the part that carries over from one second to the next). Define
the **persistence share** π = |p| / (|p| + |q|). For a stationary effect with per-second variance excess v
and cross-second covariances γ₁ (lag 1) and γ₂ (lag 2) on the network series, q = 3v and p = 2(2γ₁ + γ₂)
exactly.

### 2. The values

| effect | π exact | π simulated | §7.6 as written | P(π̂ ≥ 0.5), predicted |
|---|---|---|---|---|
| coherence (generator (ii)), ρ*, ρ_w, 5·ρ_w | 0 | 0.000 | correlation | 0.0032 / 0.0001 / 0.0000 |
| variance inflation 1.03 (generator (iii)) | 0 | 0.000 | correlation | 0.0000 |
| sign-mixed push, netvar-matched (0.0229σ) | 0.668 | 0.668 | **correlation** | 0.9999 |
| sign-mixed push matching ρ* (0.01275σ) | 0.668 | 0.668 | **correlation** | 0.8875 |
| consistent push, netvar-matched | 0.668 | 0.668 | neither | — |
| within-egg AR(1), φ = 0.02 / 0.2 | 1.000 | 0.999 | **correlation** | 1.0000 |
| coherence ρ_w, common factor AR 0.2 | 0.233 | 0.192 | correlation | 0.0033 |
| coherence ρ_w, common factor AR 0.5 | 0.463 | 0.444 | correlation | 0.2940 |
| coherence ρ_w, common factor AR 0.9 | 0.643 | 0.641 | **correlation** | 0.9991 |
| coherence 5·ρ_w, common factor AR 0.2 / 0.5 / 0.9 | 0.233 / 0.463 / 0.643 | 0.214 / 0.454 / 0.642 | correlation | 0.0000 / 0.0035 / 1.0000 |
| coherence ρ_w + sign-mixed push, m² = a/2 | 0.400 | 0.400 | correlation | 0.0255 |
| coherence ρ_w + sign-mixed push, m² = a | 0.500 | 0.500 | correlation | 0.4992 |
| coherence ρ_w + sign-mixed push, m² = 2a | 0.571 | 0.571 | correlation | 0.9999 |

> **Correction (2026-10-01).** The three push rows' π, "exact" and simulated, are 0.668 only under the
> previous entry's 1 − δ²/8 variance model, which is 25× too large (that entry's correction). A
> window-long push of either sign has π = 2/3 exactly with no variance loss; under the generator's
> 1 − δ²/200 it is 0.66670. The predicted P(π̂ ≥ 0.5) beside them was computed under the same model and
> was not recomputed. (review, `controls/runners/` chunk 5, claims C7; amendment 2026-10-01, third entry).

(a = (N−1)ρ_w = 0.01574, the per-second netvar excess of coherence at ρ_w; m² the push's. "Simulated" is
the population feature displacement by common random numbers; the common-factor rows draw the factor
independently, so their simulated values carry Monte Carlo error of a few hundredths.)

**The last column is a prediction, not a measurement:** the plug-in π̂ at the production geometry (450
event / 4,500 baseline windows) under a Gaussian approximation with p̂ and q̂ independent and their null
standard errors, 0.0099 and 0.0070. The pre-committed verification measures it.

### 3. What the values force

**Every persistent effect reads "correlation" under §7.6 as written** — within-egg temporal structure and
persistent common factors, not only the sign-mixed push. The level profiles are all correlational
(level-2 share 0.43–0.50, level-5 ≤ 0.05).

**No level-2 rule can single out the sign-mixed push.** A push constant over a window with a random sign
per event is, mathematically, inter-egg correlation whose shared factor never refreshes within the window
— the φ → 1 end of a continuum whose other end is fresh-each-second coherence. π moves continuously along
it (0.233, 0.463, 0.643 at factor persistence 0.2, 0.5, 0.9), crossing 0.5 at factor autocorrelation
**0.5652** (exactly −1 + √(1 + 1.5·(N−1)/N) at N = 30). For a blend of coherence and a sign-mixed push,
π < 0.5 exactly when the push's share of the netvar excess is smaller than coherence's (m² < a).

So the fix could not be scoped to "the push". The question became what the correlation label — the
Outcome 4 / Outcome 1 locus, "the network variance (inter-egg correlation) … consistent with Bancel–Nelson
(2008)" (§7.4) — should mean. Put to the project lead on 2026-09-17 with three options:

1. **The 1-second timescale** — keep the label only when most of the level-2 excess is fresh each second
   (π < 0.5); persistent structure reads "neither" with π reported.
2. **Push-only** — remove the label only when the cross-second excess is flat across lags 1 and 2, using
   time-weighted level-3 coordinates; within-egg temporal structure and persistent correlation keep it.
3. **Disclosure only.**

**The lead chose option 1.** It is the reading Bancel & Nelson's blocking result gives the effect ("driven
by inter-RNG correlations on a 1-second time scale"), it rests on an exact identity with one statistic,
and it resolves both alternative readings §7.8-C2 attaches to Outcome 4 — temporal structure and a
bidirectional mean shift — instead of neither.

### What this does not establish

- **The finite-sample rates are predictions.** Under an effect the standard errors of p̂ and q̂ grow and
  the two need not be independent; the verification pre-committed in
  `docs/preregistration_design_notes.md` 2026-09-18 measures the rule instead. *(Corrected 2026-09-18:
  this line first pointed at a design-note entry dated 2026-09-17; the entry was written the next day.)*
- **Option 1 changes more than the push's label.** Within-egg temporal structure and inter-egg correlation
  whose shared factor persists past ≈ 2 s would also leave the correlation locus. That is the decision as
  made, recorded here so the amendment cannot present it as incidental.
- **Nothing here is a rule change.**

## 2026-09-18 — the §7.6 directional rebuild, verified at production geometry: PASS, and it reaches GCP scale

Atlas array **1008732[]** (14 subjobs, 12 cores / 32 GB each, `parallel`; nodes cnode-33-43-28 and
neighbours; started 2026-09-18T00:20:48+08, last finished 05:11:24+08; no FATAL, traceback or kill in
any subjob log). Clone `~/gcpsig-s1locus` at `2cbaec7`, code byte-identical to the pre-commitment
`5c82b21`; *(Byte-identical in its tracked files: the driver's guard could not see an untracked one, and neither the records nor the verdict name the commit that evaluated them. The `scripts/` round, chunk 3, lens 3, I4, 2026-10-22.)* env `~/gcpsig-mm` (Python 3.11.16, numpy 2.4.6, scipy 1.17.1). Plan, criteria and seed
(2026091703) fixed before the first replicate in `docs/preregistration_design_notes.md` 2026-09-17.
Geometry: N = 30, T = 900 s, 450 event / 4,500 baseline windows, τ_s = 3, L = 5, c = 0.5, 200
replicates per cell, B = 100. Artifacts: `~/s1_level_locus_verification/` on Atlas;
`results/level_locus_verification_2026-09-18/directional_verdict.json` locally.

**VERDICT: PASS — no criterion failed.** Every cell ran 200 replicates with **0 degenerate**.

### Gated cells

| cell | rule reads directional | odd share q01 / q50 / q99 | the 2026-08-24 rule reads |
|---|---|---|---|
| push 0.0229σ (netvar-matched) | **200/200** | 0.976 / 0.984 / 0.989 | neither 200/200 |
| push 0.1σ | **200/200** | 0.788 / 0.791 / 0.795 | neither 200/200 |
| push 0.3σ | **200/200** | 0.591 / 0.592 / 0.592 | neither 200/200 |
| push 0.5σ | **200/200** | 0.673 / 0.674 / 0.675 | directional 200/200 |
| push 1.0σ | **200/200** | 0.857 / 0.857 / 0.857 | directional 200/200 |
| coherence ρ_w | **1/200** | −0.301 / −0.038 / 0.291 | correlation 198, neither 2 |
| coherence 5·ρ_w | 0/200 | −0.005 / −0.002 / 0.022 | correlation 200 |
| sign-mixed push, netvar-matched | 0/200 | −0.305 / −0.164 / −0.072 | correlation 200 |
| variance inflation 1.03 | 0/200 | −0.033 / −0.009 / 0.108 | correlation 200 |
| within-egg AR(1) 0.02 | 0/200 | −0.111 / −0.021 / 0.156 | correlation 200 |

Sensitivity ≥ 95%: met at 100% in all five gated push cells. Specificity ≤ 1%: the worst is coherence
at ρ_w, **1 replicate in 200 (0.5%)**, where the odd share is noisiest because the signal is weakest;
every other direction-free cell is 0. Non-interference ≤ 1%: the tie-break fired in **0** replicates of
either coherence cell. Completeness: 200/200 with 0 degenerate everywhere.

> **Note (2026-10-01).** The sign-mixed push's odd share, −0.305 to −0.072 with all 200 negative, is
> the balanced split under the unbiased estimator: its sign-flipping part has expectation
> −‖a‖²/(n − 1), predicted to give a share near −0.159 at this geometry. So the cell tested the most
> favourable sign-mixed case; a push whose sign is an independent fair coin per event has expected
> odd part exactly zero and a share that straddles zero. Its directional rate is owed as a reported
> measurement. (review, `controls/runners/` chunk 5, claims C2; amendment 2026-10-01, third entry).

### Reported, not gated

- **The GCP-scale push (0.00203σ, window mean z = Z₀): 200/200 directional**, odd share 0.931–1.043,
  against **0/200** under the 2026-08-24 rule, which reads neither 200/200. That is the gap the
  rebuild closes, measured at the scale the study is built for. Its median level profile is
  [0.431, 0.113, 0.342, 0.045, 0.061] — the level-1/level-3 shape of a faint tilt.
- **Mixtures** (coherence 5·ρ_w plus a consistent push of 0.005σ / 0.0065σ / 0.012σ): correlation
  197, neither 3 — both regions held in 3; then the overlap band, where the tie-break does its work:
  **both regions held in 157 of 200**, giving neither 157, correlation 24, directional 19; then
  directional 200/200 at 0.012σ, where the 2026-08-24 rule reads neither 200/200.

### What this does not establish

- **It is a synthetic-injection verification of a decision rule**, not evidence about the archive.
- **The 0.5% specificity at ρ_w is a measured rate at one operating point**, not a bound: the odd
  share's spread there ([−0.60, 0.63] over 200 replicates) is what a weak total does to a ratio.
- **No real-archive analysis has run**, and the amendment adopting the rule is a separate, dated act.

## 2026-09-18 (second entry) — the §7.6 persistence conjunct, verified at production geometry: PASS

Atlas array **1008810[]** (same shape and settings; node cnode-33-43-47 and neighbours; started
2026-09-18T04:20:30+08, last finished 07:10:08+08; no FATAL, traceback or kill). Clone
`~/gcpsig-s1persist` at `4e4e88f`, code byte-identical to the pre-commitment `e120f59`. *(Byte-identical in its tracked files: the driver's guard could not see an untracked one, and neither the records nor the verdict name the commit that evaluated them. The `scripts/` round, chunk 3, lens 3, I4, 2026-10-22.)* Plan, criteria
and seed (2026091704) fixed before the first replicate in `docs/preregistration_design_notes.md`
2026-09-18. Same geometry and replicate count. Artifacts:
`~/s1_level_locus_persistence_verification/` on Atlas;
`results/level_locus_verification_2026-09-18/persistence_verdict.json` locally.

**VERDICT: PASS — no criterion failed.** Rates are conditional on the 2026-08-24 correlation region
holding (*base*), as pre-committed.

### Gated cells

| cell | base | conjunct removes the label | persistence share q01 / q50 / q99 |
|---|---|---|---|
| coherence ρ_w | 199/200 | **0** | 0.006 / 0.115 / 0.350 |
| coherence 5·ρ_w | 200/200 | **0** | 0.001 / 0.026 / 0.082 |
| variance inflation 1.03 | 200/200 | **0** | 0.000 / 0.074 / 0.216 |
| coherence 5·ρ_w, shared factor AR(0.2) | 200/200 | **0** | 0.160 / 0.235 / 0.285 |
| sign-mixed push, netvar-matched | 200/200 | **200 (100%)** | 0.558 / 0.661 / 0.752 |
| within-egg AR(1) 0.02 | 200/200 | **200 (100%)** | 0.786 / 0.950 / 0.998 |
| coherence ρ_w, shared factor AR(0.9) | 200/200 | **199 (99.5%)** | 0.520 / 0.645 / 0.726 |

Retention ≤ 1%: met at 0% in all four cells. Exclusion ≥ 95%: met at 100%, 100% and 99.5%. Coverage
≥ 50%: the lowest gated base is 199/200. Completeness: 200 replicates each, 0 degenerate.

### Reported, not gated

| cell | base | removed | persistence share q50 | note |
|---|---|---|---|---|
| coherence ρ* | 187/200 (2 degenerate) | 0 | 0.167 | the weakest anchor; the label survives |
| coherence ρ_w, factor AR(0.2) | 200 | 0 | 0.234 | mild persistence at the weak anchor |
| coherence ρ_w, factor AR(0.5) | 200 | 61 (30.5%) | 0.469 | just below the 0.5652 factor boundary |
| coherence ρ_w + mixed push, ½ | 200 | 2 (1%) | 0.394 | push is half of coherence's netvar share |
| coherence ρ_w + mixed push, equal | 200 | 108 (54%) | 0.504 | **on** the boundary, by construction |
| coherence ρ_w + mixed push, double | 200 | 200 (100%) | 0.572 | push exceeds coherence |
| sign-mixed push at the ρ* size | 149/200 (43 degenerate) | 137 (92%) | 0.639 | barely detectable, so noisy |

The boundary behaves as the identity says it must: at the equal blend, where the push and coherence
contribute the same netvar excess, π sits at 0.504 and the label is removed in about half the
replicates. The predicted rates recorded on 2026-09-17 (second entry) — 0.0001, 0.0000, 0.0000,
0.0033 for the retention cells and 0.9999, 1.0000, 0.9991 for the exclusion cells — match the measured
0, 0, 0, 0 and 1.000, 1.000, 0.995; the boundary cells' predictions (0.294 and 0.499) match 0.305 and
0.540.

### The combined rule, discharged from the recorded counts

`docs/preregistration_design_notes.md` 2026-09-18 pre-committed that if both proposals are adopted,
the combined rule's directional specificity is read from the directional run's recorded
`directional_region` counts rather than re-run. Those counts: the tie-break held in **0** replicates
of every direction-free cell of array 1008732[], so no replicate changes its reading when the conjunct
shrinks the correlation region. **The combined rule's directional specificity is therefore the measured
1/200 at coherence ρ_w and 0/200 elsewhere — unchanged, and inside the 1% criterion.**

### What this does not establish

- **Synthetic injections again**, and the same operating-point caveat.
- **Effects sitting on the boundary are decided by noise**, by construction: the equal blend and the
  factor-AR(0.5) cell are reported, not gated, for exactly that reason.
- **Adoption is a separate, dated act**, in `docs/amendments.md`.

## 2026-09-18 (third entry) — the lag structure of the persistent part: level 2 sums over lags, levels 2–4 recover them exactly

All synthetic. Code: `scripts/study1_level_locus_parity.py lag` (K = 300,000 sub-paths, seed 20260917;
1,500 generator-(0) baseline windows for the measured errors); artifact
`results/level_locus_parity_2026-09-17/lag.json`. Local workstation, 98 s. The library code measured is
`gcpsig.paths.features.{quadratic_word_mask, pair_moment_readout, lag_moment_readout}` and the new
`TestBResult.lag_*` fields.

The persistence conjunct adopted this morning (`docs/amendments.md` 2026-09-18, second entry) disclosed a
limit in §7.8-C2: it moves a window-long bidirectional push and within-egg temporal correlation out of the
correlation locus, but cannot tell them from each other, because "they differ in how the cross-second
excess depends on lag, which the level-2 coordinates sum over". The project lead asked for that to be
taken care of. This entry measures what the feature map can resolve. No rule is changed here.

*Provenance note.* The `persistence` subcommand's effect table was factored into a function shared with
`lag`, so both read the same effects. The refactor was checked before use: `persistence --k 3000` printed
output and JSON are identical before and after, all 18 effects.

### 1. What each level can see — exact

A signature word with k path letters is a homogeneous polynomial of degree exactly k in a sub-path's
steps (checked: scaling the series by s scales exactly the k = 2 coordinates by s², on every coordinate of
a τ_s = 15 window, where all are live). The **k = 2 words are quadratic forms**, so they are an exact linear
image of the six products x_i x_j (i ≤ j) of a τ_s = 3 sub-path. There are 4, 24, 96 and 320 of them at
levels 2–5 (C(n,2)·2ⁿ). Their rank over the six moments:

| coordinates used | rows | rank over the 6 moments | rank over (variance, γ₁, γ₂) |
|---|---|---|---|
| level 2 | 4 | **2** | **2** |
| level 3 | 24 | 5 | **3** |
| levels 2–3 | 28 | 5 | 3 |
| levels 2–4 | 124 | **6** | 3 |
| levels 2–5 | 444 | 6 | 3 |

- **Level 2 sees exactly two things: the total of the squares and the total of the cross products** (its
  row space equals their span; residual 1.2 × 10⁻¹⁵). This is the disclosed limit, stated algebraically:
  lag 1 and lag 2 enter level 2 only through 2γ₁ + γ₂.
- **Level 3 separates the lags.** Under stationarity (the three unknowns variance, γ₁, γ₂) level 3 alone
  has full rank.
- **Levels 2–3 are blind in one direction only: m₂₂ − (m₁₁ + m₃₃)/2**, the middle step's variance against
  the outer two — a within-sub-path variance profile, whose overlap with the variance, lag-1 and lag-2
  functionals is zero (≤ 7 × 10⁻¹⁷). Checked on hand-built windows differing only along it: equal at
  levels 2–3, different at level 4 (`tests/paths/test_features.py`).
- **Levels 2–4 recover all six moments exactly.** The library readout
  (`pair_moment_readout`, the pseudo-inverse of this design, refused unless it inverts to 10⁻⁸) returns
  x_i x_j to **3.4 × 10⁻¹³** on 2,000 random non-stationary sub-paths. It is an identity, not a fit: no
  distributional assumption, no estimator choice.
- **τ_s = 15 has no lag readout.** Its 444 quadratic coordinates span 14 of the 120 moments; the 15 lag
  functionals, rank 5 at condition number 9.7 × 10¹⁶. The library refuses it. So the lag structure is
  readable at the headline τ_s = 3 only, and there only at lags 1 and 2 (§7.8-A5 already records that
  τ_s = 3 carries exactly these).

### 2. The values

γ₁, γ₂: the lag-1 and lag-2 autocovariance excesses of the network series (z units). λ = γ₂/γ₁: exactly 1
for a push of either sign (every product gains μ²), φ for AR(1) temporal correlation. "Simulated" applies
the library readout to the common-random-number mean feature displacement.

| effect | γ₁ / γ₂ exact | γ₁ / γ₂ simulated | λ |
|---|---|---|---|
| coherence ρ*, ρ_w, 5·ρ_w; variance inflation 1.03 | 0 / 0 | ≤ 2 × 10⁻⁴ in magnitude | — |
| sign-mixed push, netvar-matched (0.0229σ) | 0.0157 / 0.0157 | 0.0157 / 0.0157 | 1 |
| consistent push, netvar-matched | 0.0157 / 0.0157 | 0.0154 / 0.0153 | 1 |
| sign-mixed push at the ρ* size (0.01275σ) | 0.00488 / 0.00488 | 0.00488 / 0.00488 | 1 |
| within-egg AR(1) 0.02 | 0.0200 / 0.0004 | 0.0201 / 0.00046 | 0.02 |
| within-egg AR(1) 0.2 | 0.200 / 0.040 | 0.200 / 0.0405 | 0.2 |
| coherence ρ_w, shared factor AR 0.2 / 0.5 / 0.9 | 0.0033 / 0.0007; 0.0081 / 0.0041; 0.0147 / 0.0132 | 0.0029 / −0.0000; 0.0077 / 0.0035; 0.0145 / 0.0131 | 0.2 / 0.5 / 0.9 |
| coherence 5·ρ_w, shared factor AR 0.2 / 0.5 / 0.9 | 0.0163 / 0.0033; 0.0407 / 0.0204; 0.0733 / 0.0660 | 0.0153 / 0.0017; 0.0398 / 0.0191; 0.0729 / 0.0657 | 0.2 / 0.5 / 0.9 |
| coherence ρ_w + sign-mixed push, m² = a/2, a, 2a | 0.0079, 0.0157, 0.0315 (γ₂ = γ₁) | 0.0079, 0.0157, 0.0315 | 1 |

The mixed push agrees to four digits because its ±μ halves cancel the linear noise term by symmetry; the
consistent push carries it (2%), and the factor rows draw their factor independently (a few hundredths of
Monte Carlo error, as in the second 2026-09-17 entry).

### 3. Production standard errors

Closed form under the Gaussian null (per sub-path Var(x²) = 2, Var(x_i x_j) = 1; 300 sub-paths per
window; 450 event / 4,500 baseline windows), against the per-window spread of the library readout on 1,500
generator-(0) windows:

| | variance (lag 0) | γ₁ | γ₂ |
|---|---|---|---|
| closed form | 2.33 × 10⁻³ | 2.02 × 10⁻³ | 2.85 × 10⁻³ |
| measured | 2.32 × 10⁻³ | 1.97 × 10⁻³ | 2.80 × 10⁻³ |

corr(γ̂₁, γ̂₂) = −0.013 under the null. At the netvar-matched push γ₁ is **8.0** standard errors; at the
within-egg AR(0.02), **10.1**.

### 4. The reading — why an interval, not a point cut

The design note (2026-09-18, second entry) proposes reading the contrast d = γ̂₂ − γ̂₁/2: **flat** when γ̂₁
and d are both resolved above 0 at z = 1.96, **decaying** when γ̂₁ is resolved and d below, **unresolved**
otherwise. Predicted rates at production geometry (Gaussian approximation, null covariance; 10⁶ draws):

| effect | γ₁ z | d z | flat | decaying | unresolved | point cut λ̂ < ½ |
|---|---|---|---|---|---|---|
| fresh (coherence, variance) | 0 | 0 | 0 | 0.0028 | 0.9972 | 0.61 (noise) |
| sign-mixed / consistent push, netvar-matched | 7.97 | +2.64 | **0.752** | **1 × 10⁻⁶** | 0.248 | 0.0042 |
| sign-mixed push at the ρ* size | 2.47 | +0.82 | 0.060 | 0.0026 | 0.937 | 0.213 |
| within-egg AR(1) 0.02 | 10.13 | −3.22 | **0** | **0.896** | 0.104 | 0.9994 |
| within-egg AR(1) 0.2 | 101 | −20.1 | 0 | 1.000 | 0 | 1.000 |
| coherence ρ_w, factor AR 0.2 | 1.65 | −0.33 | 0.0011 | 0.034 | 0.965 | 0.645 |
| coherence 5·ρ_w, factor AR 0.2 | 8.25 | −1.64 | 0.0002 | 0.374 | 0.626 | 0.949 |
| coherence ρ_w / 5·ρ_w, factor AR 0.5 | 4.12 / 20.6 | 0 | 0.023 / 0.025 | 0.025 / 0.025 | 0.95 | 0.50 |
| coherence ρ_w, factor AR 0.9 | 7.42 | +1.97 | 0.503 | 5 × 10⁻⁵ | 0.497 | 0.025 |
| coherence 5·ρ_w, factor AR 0.9 | 37.1 | +9.84 | 1.000 | 0 | 0 | 0 |
| coherence ρ_w + mixed push, m² = a/2, a, 2a | 3.99, 7.97, 15.9 | +1.32, +2.64, +5.28 | 0.248, 0.752, 0.9995 | ≤ 6 × 10⁻⁴ | 0.751, 0.248, 0.0005 | 0.094, 0.004, 0 |

The case for the interval: **a flat effect whose γ₁ is three standard errors** is read "decaying" by the
point cut λ̂ < ½ **16.2%** of the time (one in six), and by the interval reading **0.155%** (one in 645) —
while the interval says "unresolved" 88% of the time instead of guessing. The point cut buys its extra
resolution at large effects with confident misreadings at small ones; the interval does not.

### 5. What it cannot separate

- **A push from slowly decaying correlation.** A shared factor with φ = 0.9 has λ = 0.9 and reads flat, as
  it should under "at least half survives a second": at ρ_w, 50% flat, never decaying. With lags 1 and 2
  only (τ_s = 15 has no readout, §1), decay slower than about 0.7 per second cannot be told from none.
- **Within-egg from inter-egg temporal correlation.** Both decay. Their lag-0 excess differs — 0 for a
  variance-preserving within-egg AR(1) (the generator's innovation variance is 50(1 − φ²)), (N−1)ρ for a
  correlated factor — and the readout reports it, but no reading is built on it here.
- **A push's sign structure.** Mixed and consistent pushes are both flat; §7.6's sign-breaking share
  separates those.
- **Effects on the boundary** (factor AR 0.5, λ = ½ exactly) split evenly and mostly read unresolved, by
  construction.

### What this does not establish

- **§4's rates are predictions** under a Gaussian approximation with the null covariance. Under an effect
  the per-window products gain variance (a push adds 2μ² per pair) and the lags covary; the verification
  pre-committed in `docs/preregistration_design_notes.md` 2026-09-18 (second entry) measures the reading
  through the real pipeline instead.
- **Synthetic injections**, with the same operating-point caveat as every entry above.
- **Nothing here is a rule change**, and the reading moves no §7.4 outcome; it would add a reading to
  §7.8-C2's disambiguation.

## 2026-09-19 — the §7.8-C2 lag reading, verified at production geometry: PASS

Atlas array **1009207[]** (16 subjobs, one per cell; nodes cnode-33-43-20, -22, -23, -25, -36, -44 and
-47; first started 2026-09-18T18:37+08, last finished 2026-09-19T00:18+08; every subjob exit 0; no
FATAL, traceback or kill). Clone `~/gcpsig-s1lag` at `9ee1519`, code byte-identical to the
pre-commitment `9eede70`. *(Byte-identical in its tracked files: the driver's guard could not see an untracked one, and neither the records nor the verdict name the commit that evaluated them. The `scripts/` round, chunk 3, lens 3, I4, 2026-10-22.)* Plan, criteria and seed (2026091805) were fixed before the first replicate in
`docs/preregistration_design_notes.md` 2026-09-18 (second entry). That entry discloses one earlier
smoke replicate (within-egg AR 0.02, replicate 0), which the run recomputed identically. Production
geometry (N = 30, T = 900 s, 450 / 4,500 windows, τ_s = 3, L = 5, c = 0.5), 200 replicates per cell,
read through `classify_lag_structure` itself. Evaluated 2026-09-19 by the committed `evaluate` step.
Artifacts: `~/s1_lag_structure_verification/` on Atlas;
`results/lag_structure_verification_2026-09-18/verdict.json` locally.

**VERDICT: PASS — no criterion failed; one is met exactly on its bound.**

### Gated cells

| cell | expected | FLAT | DECAYING | UNRESOLVED | predicted flat / decaying | gate |
|---|---|---|---|---|---|---|
| push, netvar-matched, mixed sign | flat | 146 (73%) | 0 | 54 | 0.752 / 1 × 10⁻⁶ | misread + resolution |
| push, netvar-matched, consistent | flat | 148 (74%) | 0 | 52 | 0.752 / 1 × 10⁻⁶ | misread + resolution |
| push 0.1 | flat | 200 | 0 | 0 | ≈ 1 / 0 | misread + resolution |
| coherence ρ_w + mixed push, equal | flat | 142 (71%) | 0 | 58 | 0.752 / ≤ 1 × 10⁻⁶ | misread + resolution |
| coherence ρ_w + mixed push, double | flat | 200 | 0 | 0 | 0.9995 / ≤ 1 × 10⁻⁶ | misread + resolution |
| coherence ρ_w + mixed push, half | flat | 45 (22.5%) | 0 | 155 | 0.248 / 5.5 × 10⁻⁴ | misread |
| mixed push at the ρ* size | flat | 17 (8.5%) | **1 (0.5%)** | 182 | 0.060 / 2.6 × 10⁻³ | misread |
| within-egg AR 0.02 | decaying | 0 | 178 (89%) | 22 | 0 / 0.896 | misread + resolution |
| coherence 5ρ_w, factor AR 0.2 | decaying | 0 | 66 (33%) | 134 | 2 × 10⁻⁴ / 0.374 | misread |
| coherence ρ_w, factor AR 0.2 | decaying | **2 (1.0%)** | 6 (3%) | 192 | 1.1 × 10⁻³ / 0.034 | misread |
| coherence ρ*, ρ_w, 5ρ_w; variance 1.03 | fresh | 0 | 0 | 800 of 800 | labelled 0.0028 | fresh |

1. **No misreading** (≤ 1%). Flat cells read DECAYING at worst 1/200, the push at the ρ* size. Decaying
   cells read FLAT at worst **2/200 = 1.0%, exactly the bound**, in coherence ρ_w with factor AR 0.2.
2. **Resolution** (≥ 50%). The lowest gated cell is the equal blend, at 142/200 (71%).
3. **Fresh stays unlabelled** (≤ 5%). 0 of 800.
4. **Completeness.** 200 replicates in every cell.

### The bound, disclosed

The factor-AR(0.2) cell at ρ_w read FLAT twice in 200, against a predicted 1.1 × 10⁻³ (0.2 expected).
Under the prediction, two or more happens about 2% of the time. So the Gaussian §4 approximation
understates this cell's misread rate; its contrast has a median z of −0.28, almost nothing to read.

Two things bound the consequence:
- **The reading is never applied to this cell.** Every one of its 200 replicates has persistence
  share < 0.5, so the conjunct removes none of them, and §7.8-C2 never reads them. *(This said the
  conjunct "keeps all 200 in the correlation locus"; the run recorded no base region, so that was not
  established. Corrected 2026-10-01.)*
- **The criterion held as written.** It was pre-committed as ≤ 1% over all replicates, and it held.

The pass is recorded as sitting on its boundary, not as a margin. That is the treatment the §9.1
Type-I at exactly 0.0500 received.

### Among the replicates the reading is for

The pre-commitment asked for the reading's rates among the replicates the persistence conjunct actually
removes from the correlation locus (persistence share ≥ 0.5):

| cell | removed by the conjunct | FLAT | DECAYING |
|---|---|---|---|
| push, netvar-matched, mixed / consistent | 200 / 200 | 146 / 148 | 0 / 0 |
| push 0.1 | 200 | 200 | 0 |
| blend equal / double / half | 103 / 200 / 6 | 78 / 200 / 1 | 0 / 0 / 0 |
| mixed push at the ρ* size | 185 | 17 | 1 |
| within-egg AR 0.02 | 200 | 0 | 178 |
| factor AR 0.2 at 5ρ_w and at ρ_w; the four fresh cells | 0 | — | — |
| factor AR 0.5 / 0.9 (reported) | 50 / 200 | 2 / 90 | 0 / 0 |

Within that population the push-like cells were read DECAYING once in 1,094 removed replicates. Within-egg
temporal correlation was read FLAT in none of its 200.

> **Correction (2026-10-01).** The column headed "removed by the conjunct" counts every replicate with
> persistence share ≥ 0.5 (`summarise_cell`'s `n_persistent`). The conjunct removes only those also in
> the 2026-08-24 correlation region, and this run recorded no base region. The consistent pushes
> (netvar-matched and 0.1σ, 400 of the 1,094) read directional and lay outside that region in all 200
> replicates of each in the directional verification (1008732[]), so they are not removed. The
> removed push-like population is at most 694, with 0 or 1 read DECAYING, and the records cannot say
> which: the mixed push at the ρ* size had 185 with share ≥ 0.5 here, while the persistence
> verification at the same size found the base region in 149 of 200. The exact rate is owed: the
> seven push-like cells re-run with the base flag recorded, reported, gating nothing. The gated
> criteria read every replicate, not this column, and the PASS stands (review, `controls/runners/`
> chunk 5, claims C1; amendment 2026-10-01, third entry).

### Reported, not gated

- **Factor AR 0.5**, on the threshold: 4 flat, 1 decaying, 195 unresolved (predicted 0.023 / 0.025).
- **Factor AR 0.9**, flat by definition: 90 flat (45%), 0 decaying (predicted 0.503 / 5 × 10⁻⁵).

Both behave as the definition requires.

### Against the predictions

The resolution rates match the §4 predictions within replicate noise:

| cell | measured | predicted |
|---|---|---|
| netvar-matched pushes | 0.73 and 0.74 | 0.752 |
| within-egg AR 0.02 | 0.89 | 0.896 |
| equal blend | 0.71 | 0.752 |
| factor AR 0.2 at 5ρ_w | 0.33 | 0.374 |
| half blend | 0.225 | 0.248 |
| push at the ρ* size | 0.085 | 0.060 |

Misreads are higher than predicted only in the two weakest cells: 0.5% against 0.26%, and 1.0% against
0.11%. Where the contrast is barely resolved, the approximation understates them. Everywhere else the
misread count is zero, as predicted. *(Corrected 2026-10-23: the data supports "understates" in one of
the two cells. At the ρ\* push, 1 misread against 0.52 expected has P(≥ 1) = 0.41, consistent with the
prediction; at factor AR 0.2, 2 against 0.22 has P(≥ 2) = 0.021. The `scripts/` round, chunk 3, lens 6,
F5.)*

### What this does not establish

- **Synthetic injections**, with the same operating-point caveat as every verification above.
- **The weakest cells' misread rates rest on one and two events.** The true rates could be several times
  higher or lower.
- **Adoption is a separate, dated act**, in `docs/amendments.md`.

## 2026-09-25 — the per-window Outcome-8 discrimination routes on a proxy its Test A cannot replace; §9.1's paired band against McNemar

Two measurements from the `controls/runners/` chunk-1 conformance lens
(`docs/controls_runners_review_2026-09-24.md`, round 6). The first steered an owner decision
(`docs/amendments.md` 2026-09-25, second entry); the second steered a decision *not* to change
§9.1.

### 1. Per-window §6.8(v) discrimination: Test A against the variance-ratio proxy

`power_sweep.run_outcome8_control` routes (ii) → 1, (iii) → 6, (v) → 8 on the M_b spectral
structure and a Monte Carlo aggregate variance-ratio proxy, `_aggregate_variance_ratio`, with
cuts at 1.5 (visible) and 1.05 (invisible). The 2026-06-25 amendment names Test A for the
visibility axis. The proxy's use in its place was disclosed only in `phase5_diagnostics.md`'s
2026-06-25 prose, and none of the four cut-points (1.5, 1.05, 0.3, 0.35) is registered.

**Measured**, at the recorded per-window geometry (N = 16, 20/20 windows, T = 900 s, depth 5,
c = 1, ρ = 0.1 for (ii) and (v), variance scale 2.0 for (iii)), through the real `_run_cell` at
n = 100 simulations, B = 199, seed 23:

| generator | Test-A rejection (± binomial SE) | proxy ratio |
|---|---|---|
| (ii) inter-egg correlation | 0.090 (± 0.029) | 2.541 |
| (iii) variance inflation | 0.040 (± 0.020) | 1.992 |
| (v) sign-balanced | 0.080 (± 0.027) | 0.912 |

Test A cannot tell the three apart. Every rate is within Monte Carlo noise of α = 0.05, and (ii)
has 2.5× the aggregate variance of the null. A smaller run (n = 20, B = 99, seed 11) read 0.00 /
0.05 / 0.10. The proxy separates them cleanly. The per-window control's Test A is the retired
whole-window m = 1 echo (review finding C1), so this is a fact about that construction, not
about the §5.1 headline pipeline.

**What it does not establish.** The budget is n = 100 and B = 199, not the recorded n = 200 and
B = 10,000. B affects only the resolution of each p-value, not the level, so the rates cannot
rise to separate a 2.5× variance change. It says nothing about the set-level control, which
runs the §5.1 sub-path construction at the selected c. Its record (this file, 2026-08-24; job
990257) routes (v) at ρ_w 0/2/2/96 (both, A-only, P5-only, neither) against (ii)'s 95/0/5/0.

### 2. §9.1's paired tie band against McNemar's test

The band ties a c when `e²·n <= 4(d·n − e²)`, i.e. `e² <= 4dn/(n + 4)`, over the discordant
pairs (e = n10 − n01, d = n10 + n01). This is Agresti's matched-pairs variance for a
difference. Enumerated over every (n10, n01) with d ≤ 400 at the production n = 2,000, against
three criteria at the same 2-SE level (two-sided 0.0455):

| criterion | cells where it ties and the band separates | cells where it separates and the band ties |
|---|---|---|
| McNemar asymptotic (null variance d/n², ties iff e² ≤ 4d) | 22 | 0 |
| McNemar mid-p | 22 (the same cells) | 0 |
| McNemar exact conditional | 382 | 0 |

The 22 cells are the window `e² ∈ (4dn/(n + 4), 4d]`: twenty with `e² = 4d` exactly (a 4–0 split
is one) and two with `e² = 4d − 3` ((171, 210) and its mirror). The exact test's 382 reflect its
known conservatism. Fagerland, Lydersen & Laake (2013, *BMC Med. Res. Methodol.* 13:91)
recommend the mid-p or asymptotic test over it.

**Decision:** disclosed in `_paired_tied`'s docstring and not changed. §9.1 names the paired
SE of the difference, the code computes it, and the recorded selection (n = 2,000; best rival
c = 1.0 at 0.8175 against 0.918) is at least 201 discordant pairs from any tie under all four
rules. The agent enumerated all 165 tables consistent with each rival's recorded marginals.

**What it does not establish.** The recorded `selection.json` keeps no per-replicate
decisions, so "untied under every table" rests on enumerating the tables consistent with the
recorded marginals, not on the realised one.

### 3. How many replicates §6.8.1 and §6.8.2 need to catch a miscalibrated Test A

The chunk-2 commitments lens found that §6.8.1 and §6.8.2 state no replicate count, and that the
lock-in gate accepted a pseudorandom control run on 3 simulations. **Measured** (scipy, seed
20260925, 20,000 runs per n): a Test A whose null p-values are Beta(0.5, 1), so its Type-I at
α = 0.05 is 0.224, 4.5× nominal, fails the K-S uniformity test at α = 0.05 in

| replicates n | 3 | 10 | 20 | 50 | 100 | 200 |
|---|---|---|---|---|---|---|
| fraction of runs caught | 0.158 | 0.399 | 0.664 | 0.965 | 1.000 | 1.000 |

The agent's independent run gave 0.169 / 0.409 / 0.963 / 1.000 at n = 3 / 10 / 50 / 200. This
steered the owner's decision to register **at least 200** replicates, the runner's default
(amendment 2026-09-25, fourth entry).

**What it does not establish.** One alternative, a smooth anti-uniform p-value density. A
miscalibration concentrated near p = 0 with the rest uniform, or a milder one, needs more
replicates to catch; 200 is the minimum the protocol now requires, not a guarantee of power
against every departure.

## 2026-09-25 (second entry) — §6.8.4's verdict does not depend on c; the replicate counts the gates were reading, against a resolution rule

**Why.** Two owner questions from the `controls/runners/` chunk-2 invariants lens (review findings
I1 and past-cap item 6), each decided on these measurements (amendment 2026-09-25, eighth entry).

### 1. §6.8.4 is invariant to c

**Question.** §6.8.4 names no c, its runner takes `c_phi` as a required argument, and the lock-in
gate cross-checks c only for §6.8.1, §6.8.2 and the set-level §6.8(v). Should §6.8.4 run at the
§9.1-selected c?

**Argument.** Test B's φ-scaling multiplies level n's features by cⁿ. A per-level permutation
p-value is invariant to rescaling that level's features. The linear-kernel MMD² and every permuted
MMD² scale by c²ⁿ together. The RBF bandwidth, set by the median heuristic, rescales with the
features. §6.8.4's pass criterion reads only the per-level *unadjusted* p-values (level 1 on the
marginal-bias substrate, the minimum over levels ≥ 2 on the temporal-correlation substrate).

**Measurement.** `run_xor_ablation` at c ∈ {0.25, 0.5, 1.0, 1.5, 3.0}, T = 60 s, depth 4, 6
simulations per substrate, B = 200, seed 11, weak effects (marginal-bias offset 0.004, AR ρ 0.05) so
the p-values sit off their floor. Every Test B result was captured with a spy. The runner's seeds do
not include c (`_seed_for_substrate_sim`), so every c saw identical draws and permutations.

| Test B output | equal across all five c, all 12 runs? |
|---|---|
| per-level unadjusted p-values | **yes, exactly** |
| per-level FWER-adjusted p-values | no: in run 0 the smallest adjusted p moves from level 1 (c = 0.25) to levels 3–4 (c = 1) to level 4 (c = 3) |
| scaled level shares | no: level 1 carries 0.78 at c = 0.25 and 0.00 at c = 3 |
| unscaled level shares | yes, to float rounding |

At the default effect sizes every rejection rate saturates at 1.0 for every c, so the verdict alone
cannot show the invariance; the captured p-values do.

**Consequence.** Requiring the selected c would change no §6.8.4 verdict. The owner chose to state
the invariance and pin it with a test (`test_the_verdict_does_not_depend_on_c`), rather than add a
guard that could never change a verdict. The test also asserts that the adjusted p-values differ on
the same draws. Its power check made the criterion read the adjusted p-values, and the test failed.

### 2. The replicate counts, against a resolution rule

**Question.** The gate read no replicate count but §6.8.1's and §6.8.2's. Every producer and the
driver defaulted the §9.1 selection to 200, the count at which amendment 2026-08-24 records a
Type-I arm excluding c = 0.5 and selecting c = 1.0.

**Exact exclusion probabilities.** The probability that c = 0.5 is excluded (estimated Type-I > 0.05)
if its true Type-I is p, from the binomial:

| true p | n = 200 | 500 | 1,000 | 1,900 | 2,000 | 5,000 |
|---|---|---|---|---|---|---|
| 0.043 | 0.244 | 0.187 | 0.123 | 0.062 | 0.058 | 0.008 |
| 0.045 | 0.291 | 0.253 | 0.199 | 0.135 | 0.130 | 0.043 |
| 0.047 | 0.341 | 0.327 | 0.295 | 0.248 | 0.243 | 0.150 |
| 0.050 | 0.417 | 0.447 | 0.462 | 0.473 | 0.473 | 0.483 |

At p = 0.050 no count helps: this is the disclosed fragility (c = 0.5 at exactly 100/2,000), and the
rule below does not fix it.

**The rule the owner adopted.** A Monte Carlo rate compared with a registered cut p₀ needs SE at the
cut ≤ min(p₀, 1 − p₀)/10, i.e. n ≥ 100·max(p₀, 1 − p₀)/min(p₀, 1 − p₀). The 0.05 monotone allowance
must cover two SEs of a step between two independent rates at p = ½, i.e. n ≥ 2/0.05² = 800. A
median needs a relative SE ≤ 5%, estimated as √(π/2)·(IQR/1.349)/√n over the median.

| result | cut(s) | floor | recorded (2026-08-24) | meets? |
|---|---|---|---|---|
| §9.1 selection, both arms | Type-I vs 0.05 | 1,900 | 2,000 | yes |
| power curves | power vs 0.80; steps vs 0.05 | 800 | 100 | no |
| set-level §6.8(v) | Test A vs the 0.10 bar | 900 | 100 | no |
| Phase-5 floor | power vs 0.80 | 400 | 200 | no |
| §9.2 threshold (median) | relative SE ≤ 5% | 170 on its spread | 200 (4.6%) | yes |
| Test-C floor (median AUC) | relative SE ≤ 5% | 1 on its spread | 15 (1.3%) | yes |
| §6.8.4 | rejection rate vs 0.80 | 400 | default 200 | — |
| §6.8.5(a) | Type-I vs 0.01 | 9,900 | not run | — |

The monotone allowance was first sized as two SEs of a *single* rate at n = 400
(`calibration_utils.PowerCurve.is_monotonic_increasing`), which is one SE of a step. The rule
sizes it for the step.

**What this does not establish.**
- The median rule uses the normal approximation from quartiles, which is what a record holding only
  the median and IQR supports.
- The recorded results below their floors stay valid as provisional estimates. The gate will refuse
  them at lock, and the §6.8.7 re-run at the exact M, already required before lock, must meet the
  floors.
- The invariance in §1 is shown for the linear and median-heuristic RBF kernels Test B uses. A
  kernel whose bandwidth did not rescale with the features would break it.

## 2026-09-26 — mutation campaign over `controls/runners/` chunk 2 (the lock-in gate): 83.2 % at `933c39d`, 53 gaps closed

**Why.** The source-side check of chunk 2 (`aggregator.py`) after its seven review lenses (`docs/controls_runners_review_2026-09-24.md`, chunk 2).

### Basis

- **Compute.** Atlas `1012389`: one parallel job with 16 cores, 24 GB and a 72 h limit. It ran a coverage map over the whole suite (16 shards), then a merge and selection baseline (5 test files, **508 passed, 1 xfailed**, unmutated), then 16 mutant shards. The cap was lifted (`GCPSIG_MAX_COVERING_TESTS=0`) and the budget was `--timeout 7200`: chunk 1's 2,400 s had let most shard controls overrun. It finished in 2 h 40 min with every shard exit 0 and a record for all 464 of 464 mutants.
- **Scripts and clone.** The stage scripts are under `scripts/hpc/mutation/campaigns/cr2/`. The clone is `~/gcpsig-mut-cr2`, pinned at `933c39d` with a clean tree.
- **Mutants.** 464, generated by `scripts/mutation/generate.py` over `src/gcpsig` and filtered to the chunk: all in `aggregator.py`, since `__init__.py` has lazy exports only.
- **Scoring.** The current `report.py` with the campaign's mutant list.
- **Replays.** `aggregator.py` changed after `933c39d` (another session's Phase-4 work), so the 79 undecided mutants were remapped to HEAD `1afe609` by a line-level diff. `run_slice.apply_mutant` checks the original text at each new span, and all 79 applied. They were replayed with the harness's own `apply_mutant`, bytecode off, after an unmutated control, then restored and md5-checked.
  - **One replay was stopped by hand mid-mutant and left that mutant applied in the copy.** The copy's `aggregator.py` was restored from HEAD, and every source file was compared with `git archive HEAD` before the next replay.

### Result

| mutants | killed | survived | no tests | error | killed / decided |
|---|---|---|---|---|---|
| 464 | 377 | 76 | 3 | 8 | **83.2 %** |

- **The 8 errors are the mutants' own.** Four move `TUNING_SET`'s date constants to invalid dates, and four turn `ID + ".phase5"` into a string subtraction; each raises at import.
- **All 79 undecided (76 survived, 3 unreached) also survived HEAD's 321 tests.**

### The 79

- **Gaps (53).** Each is killed at HEAD by a new test in `TestTheChunk2Campaign`, **each replayed**:
  - **`_OUTCOME_NAMES`' keys ±1 (24).** No test read the number-to-name map. It is now compared with §7.4's table, parsed from `pre_registration.md`.
  - **`_rho_star_failures` (7), written in round 7's pass B the day before:**
    - the skip for a curve with no Phase-5 powers;
    - a zero or missing ρ, where `r > 0` loosened to `>= 0` took a log of zero and `and` → `or` compared `None`;
    - the dropped refusal;
    - a curve that never crosses, beside a stored `None`.
  - **The median rule's inclusive 5% (3).** `<=` → `<` at the threshold and at both floors. **Exact inputs were found** by stepping one quartile an ulp at a time until `median_relative_se` returned exactly 0.05:
    - at n = 200, median 1.0 with quartiles [0.0, 0.7610917482059234];
    - at n = 400, [0.0, 1.0763462725230655];
    - five AUCs [0.55, 0.55, 0.6, 0.6222…, 0.6222…].

    One ulp over, each is refused.
  - **The Test-C AUC reader (5).** One AUC (no quartiles), two equal AUCs, a NaN, and median → mean. The mean is killed by a skewed set whose median passes at 4.47% while its mean, pulled down by three zeros, fails at 5.38%.
  - **Power of exactly 0.80 at ρ_w passes (2).** 640/800 at both §6.8.3's Test-A gate and the Phase-5 arm: "at least 0.80".
  - **Event dates (2):** unreadable dates, a line no test reached; and a one-day span, which is not "backwards".
  - **The Phase-5 floor as a two-point curve (2):** a line no test reached, and its guard.
  - **Other (8):**
    - `LockInVerdict` frozen;
    - a threshold quartile that is not a number;
    - a one-replicate selection, re-derived rather than given up on (L2's guard);
    - a decision list that is a dict, and a NaN power;
    - an equal `mtime` ("strictly older");
    - an event-set echo that is not a mapping, which raised `TypeError`.
- **Equivalent (10):**
  - the owed-Phase-5 warning's call, whose outcome set has been empty since 2026-06-15;
  - `points[0]` → `points[-1]` on a list of one (2);
  - `zip(strict=True)` → `False` after an equal-length filter, and `strict=False` → `True` after a length check (2);
  - the exact-grid-point tolerance (3): the registered points equal ρ_w bitwise and their neighbours are 9% away;
  - `at[0]` → `at[-1]` on a strictly ascending grid;
  - `rel_tol` 1e-9 → 1.1e-9, deliberately unpinned (`TestValuesEqualToleranceBand`).
- **Unreachable (1):** the owed-Phase-5 warning's append.
- **Prose (15):**
  - the event-date messages' indices (9);
  - which bad replicate count is printed (1; the decision reads any bad one);
  - the re-derivation message (2);
  - the failed selection's fallback text (3).

  An exception's or a message's wording is not pinned.

**At HEAD, over mutants whose code still exists:** (377 + 53) / 453 = **94.9 %**. This is arithmetic over individually replayed kills, not a second campaign.

**What this does not establish.** The equivalence verdicts are arguments. The 53 kills were replayed against the new class alone; the 79 had already survived the whole file without it. `__init__.py` changed after the campaign's commit (another session deleted three names on 2026-09-26), and that change is outside this measurement.

## 2026-09-26 (second entry) — §6.8.1/§6.8.2's Test-A arm calibrated the whole-window echo; §6.8.4's magnitudes sat far above its detection edge; the Phase-5 arm's D⁽²⁾ conjunct

**Why.** The `controls/runners/` chunk-3 commitments lens (review record, chunk 3, round 1) measured three things the owner then decided on (amendment 2026-09-26, fifth entry). Every run was at `dea0f57`, on synthetic data, and re-run on a fresh archive before the findings went to the owner. The probes are kept at `/tmp/claude-1000/k3/probes/`.

### 1. The construction §6.8.1/§6.8.2 calibrated (finding K1)

`uniformity._run_null_simulations` drew paths with `power_sweep._generate_paths` and called `test_a._run_test_a_unchecked_window_size`. At T = 60, L = 4, the features Test A received equal `subpath_expected_signature(net, tau=T)`, §5.1's whole-window m = 1 echo, **exactly** (max |diff| 0.0). They differ from the τ_s\* = 3 s headline feature by up to 3.2×10³ in one coordinate.

On an i.i.d. null the construction cannot change the verdict, since the permutation p-value is exact for any feature map. On a null that breaks exchangeability it does. Using `era_uniformity.run_era_uniformity_check` (D2's era imbalance: late-era per-egg variance ×1.05, events drawn 80/20 across eras against baselines 20/80; M = 20, k = 5, N = 10, L = 5, c = 0.5, B = 500, 200 replicates, pooled null; seed 20260926):

| T | construction | Type-I (pooled) | 95% CI | K–S p | K–S verdict |
|---|---|---|---|---|---|
| 900 | τ_s = 3 (the headline) | **0.265** | 0.209–0.330 | 4.5×10⁻²² | fails |
| 900 | whole-window (m = 1) | 0.085 | 0.054–0.132 | **0.184** | **passes** |

The lens found the same at a second seed (0.270 against 0.070, K–S p 0.771), and ran two T = 300 controls:
- homogeneous: both constructions nominal (0.055 and 0.060);
- ×1.15 variance: both fail.

A §6.8.2 built the way `uniformity` built it would certify Test A while the headline construction's Type-I was 0.27.

### 2. §6.8.4's magnitudes against its detection edge (finding K3)

`run_xor_ablation` at T = 900, L = 5, N = 5, 20 + 20 windows, τ_s = 3, c = 0.5, n = 40 per point, B = 200, seed 20260926:

| p_offset : ρ | (i) level-1 rate | (ii) level ≥ 2 rate | verdict (≥ 0.80 each) |
|---|---|---|---|
| 0.05 : 0.5 (the defaults) | 1.00 | 1.00 | pass |
| 0.005 : 0.05 | 1.00 | **0.60** | **fail** |
| 0.002 : 0.02 | 1.00 | 0.17 | fail |

The lens also found (i) at 1.00 down to 0.001 and 0.85 at 0.0005, and (ii) at 0.15 at 0.01. The defaults sit about 100× (i) and 10× (ii) above the detection edge, where the directional check cannot fail for a working pipeline.

### 3. The Phase-5 arm's D⁽²⁾ conjunct (finding K4)

A uniform M_b joint null stream beside a D⁽²⁾ stream drawn from Beta(0.5, 1) (K–S p = 1.3×10⁻⁹) gave `phase5_passed = False`. The gate demoted Outcomes 1, 4, 6 and 8, although §12.1 says no exploratory ledger entry gates a §7.4 outcome.

**What this does not establish.** §1 is one nuisance, era imbalance, at small geometry. It shows the constructions can disagree, not how much they disagree on the real substrate. §2's counts are small (n = 40, B = 200). They locate the edge only coarsely, and the registered edge is measured at N = 30, n = 400 and B = 10,000 before lock.

### 4. What the construction change did to the end-to-end §6.8.1 test's discrimination (implementation, same day)

`TestPseudorandomEndToEnd` asserts the control passes on a synthetic null with a K–S floor of 0.01, and cites `docs/test_provenance_audit.md` §13.4. There, the adversarial bug B11 gave every simulation one event draw. The floor was set between clean `ks_p = 0.0875` and broken `0.0001`. Both numbers were measured on the whole-window echo. I re-measured them on the τ_s = 3 construction at the test's own parameters: c = 1, L = 4, T = 60, 20 + 20 windows, N = 5, B = 500, seed 20260514. B11 was emulated by fixing every event draw to one seed, with baselines and Test-A seeds still varying.

| case | n | Test-A K–S p | verdict |
|---|---|---|---|
| clean | 50 | 0.869 | passes |
| clean | 100 | 0.561 | passes |
| B11 | 100 | **0.659** | **passes** |

> *Correction (2026-09-26, the same day; review, chunk 3, round 2, finding C2):* the B11 row below is **wrong as a reading of B11**. My emulation froze every event draw to `SeedSequence(12345)`, not to simulation 0's draw as the catalogued edit does, and 12345 is one of the minority draws. The catalogued edit gives **ks_p = 0.0005**, which the end-to-end test kills, and 6 of 8 frozen draws fall below 0.01 (third entry below). The structural test stays; the next paragraph's "no longer separates" and its mechanism are withdrawn.

**On §5.1's feature, this K–S no longer separates B11.** I have not diagnosed why. The likely mechanism is that averaging twenty sub-paths removes the heavy tail a fixed sample stood out by on the whole-window echo. Per-simulation independence is now pinned structurally: `test_each_simulation_draws_fresh_windows_and_a_fresh_seed` requires distinct event arrays, distinct baseline arrays and distinct Test-A seeds across simulations. It fails under the B11 emulation. The end-to-end test keeps its verdict assertion and its 0.01 floor, as a collapse guard. `test_provenance_audit.md` §13.4's "clean passes, B11 fails" was true of the construction it measured, and carries a dated note saying so.

**What this does not establish.** It covers one seed and one geometry. It says nothing about whether §6.8.1 at production scale (n = 200, B = 10,000, the real substrate) can detect a dependence defect of B11's kind. The structural test is what now guards against one.

## 2026-09-26 (third entry) — level 1 is construction-invariant; the level-1 null on (ii) holds under Test B's linear kernel; B11 re-measured

**Why.** The `controls/runners/` chunk-3 claims lens (review record, chunk 3, round 2) found three false claims. Two sit in binding text (§6.8 item 4; the 2026-07-07 amendment's basis). The third is my own §4 above. I re-ran each probe on a fresh `git archive 73d4acc` before the findings went to the owner. The owner's decisions are in amendment 2026-09-26 (sixth entry). Probes: `/tmp/claude-1000/k3r2/probes/` (the lens's) and `$CLAUDE_JOB_DIR/tmp/v2/probes/` (mine).

### 1. Level 1 of the §5.1 feature is the whole-window level-1 block over m (finding C1)

Each sub-path's lift runs its time channels 0 → 1 and its value channels 0 → the segment sum. Level 1 of a signature is the total increment. So the mean over m sub-paths is (1, S/m, 1, S/m), against the whole window's (1, S, 1, S). Measured on N(0, 1) series at T = 900: level 1 at τ ∈ {3, 5, 7} equals S_{mτ}/m to the last digit. A per-level permutation p-value is invariant to rescaling one level. On 12 identical draws of substrate (ii) through the runner, the level-1 unadjusted p-values were **identical** across the two constructions, while level 2 differed (whole-window 0.01–0.88, τ_s = 3 at the floor 0.005). T = 900, L = 4, N = 5, 20 + 20, B = 200.

So "the sub-path partially restores the level-1-null property" (§6.8 item 4; `phase6_diagnostics.md` 2026-07-10, the 2026-07-13 subsection) cannot be true. The recorded 0.10 (sub-path) against 0.18 (whole-window) came from different draws: the re-verification script salts each construction's seed with its own label (`SeedSequence([cell.seed, _label_seed(cell.label), sim_index])`). At n = 40 they are 4/40 against 7/40.

### 2. The level-1 rejection rate on substrate (ii) sits at α (finding C3)

The 2026-07-07 amendment dropped "level-1 null on (ii)", on the ground that cumulative-summing an AR(1) inflates the level-1 variance by (1 + ρ)/(1 − ρ) and that "the unbiased MMD² is sensitive to any distributional difference". The inflation is real: the lens measured an AR(0.5)/null level-1 variance ratio of 3.137 against 3.000 per-T, identical under both constructions. But Test B's kernel is **linear** (`test_b.py`: "Linear kernel only"), so its level-1 MMD² estimates ‖Δμ₁‖², and the generator matches the null's mean. Level-1 unadjusted rejection rate on (ii) at ρ = 0.5, read as the runner reads (i), T = 900, L = 4, N = 5, B = 200, whole-window (level 1 is construction-invariant, §1):

| windows | replicates | seed | level-1 rate | source |
|---|---|---|---|---|
| 20 + 20 | 200 | 20260926 | 0.090 | lens |
| 20 + 20 | 150 | 20260927 | 0.033 | mine |
| 80 + 80 | 200 | 20260926 | 0.040 | lens |
| 160 + 160 | 150 | 20260927 | 0.040 | mine |
| 320 + 320 | 200 | 20260926 | 0.070 | lens |
| null vs null, 20 + 20 | 200 | 20260926 | 0.075 | lens |

There is no growth over a 16× increase in windows. The rates scatter around α as a null rejection rate does (the SE at 0.05 is 0.015–0.018). The recorded empirical basis, level-1 p "between roughly 0.03 and 0.25 across seeds", is what a uniform null p looks like. **The other removed clause, level-2+ null on (i), does fail.** Lead-lag couples time and value channels, and (i) rejects at every level (2026-07-13 table), so the criterion stays directional. The owner chose to report the level-1 rate on (ii), gating nothing, and to measure it in the owed §6.8.4 Atlas run at the registered geometry.

### 3. B11 re-measured (finding C2; corrects §4 of the second entry)

This is `TestPseudorandomEndToEnd`'s own geometry: c = 1, L = 4, T = 60, 20 + 20, N = 5, B = 500, seed 20260514, n = 100. Each row freezes every simulation's event draw to one simulation's draw; baselines and Test-A seeds still vary. The catalogued edit (`scripts/mutation/adversarial_bugs.py`, B11) freezes simulation 0's draw. Clean: 0.869 at n = 50, 0.561 at n = 100.

| frozen draw | ks_p |
|---|---|
| sim 0 (**the catalogued B11**) | **0.00051** |
| sim 1 | 0.0025 |
| sim 2 | 0.00019 |
| sim 3 | 0.0030 |
| sim 4 | 0.59 |
| sim 5 | 0.0086 |
| sim 6 | 0.41 |
| sim 7 | 0.0018 |
| `SeedSequence(12345)` (§4's emulation) | 0.66 |

Applied through the harness's own edit, the catalogued B11 fails `TestPseudorandomEndToEnd` (exit 1, ks_p = 0.0005056). The test's verdict assertion fires. *(Correction, 2026-09-27: this added "and its 0.01 floor". The floor was implied by `passed`, since K–S p > 0.05 > 0.01, so it could not fire separately; it has been removed; controls/runners review, chunk 3, vacuity lens V5.)* 6 of 8 frozen draws fall below 0.01, so the K–S does separate B11 on §5.1's feature, but not for every frozen draw. The structural test added in round 1 catches all of them, and stays. §4's "no longer separates B11 at all", and the mechanism offered for it, rested on one unrepresentative draw. Both are withdrawn.

**What this does not establish.** §2's rates are at N = 5 and B = 200, not at the registered geometry (N = 30, B = 10,000); the owed Atlas run measures the reported rate there. §3 is one geometry and eight frozen draws.

## 2026-09-26 (fourth entry) — the 200-replicate K–S against a tail-concentrated Type-I excess; §6.8.4's rates against the per-simulation α

**Why.** The `controls/runners/` chunk-3 invariants lens (review record, chunk 3, round 3) measured two things the protocol had not fixed. The owner decided on both (amendment 2026-09-26, seventh entry). I re-ran each on a fresh `git archive 2f381cf` before the findings went to the owner.

### 1. What the §6.8.1/§6.8.2 K–S resolves at 200 replicates (finding I3)

**Setup.** Two null-p laws with P(p < 0.05) = t:
- **beta:** Beta(a, 1);
- **tail:** (1 − π)·U(0, 1) + π·U(0, 0.05). The excess sits where Test A rejects.

Against each: the one-sample K–S at α = 0.05, and a one-sided exact binomial on count(p < 0.05) against Binomial(200, 0.05), failing at a count of 16 or more (size 0.044).

**Runs.** The lens: seed 20260926, 10,000 runs per cell. Mine: seed 20260927, 4,000 runs.

| t | K–S, beta (lens / mine) | K–S, tail | binomial, tail |
|---|---|---|---|
| 0.050 | 0.053 / 0.052 | 0.049 / 0.049 | 0.045 / 0.045 |
| 0.075 | 0.359 | 0.084 | 0.432 |
| 0.100 | 0.836 / 0.832 | **0.219 / 0.219** | **0.860 / 0.857** |
| 0.150 | 0.998 / 0.998 | 0.794 / 0.807 | 0.999 / 1.000 |
| 0.200 | 1.000 | 0.993 | 1.000 |

The 2026-09-25 derivation of the 200 floor measured the Beta(0.5, 1) alternative, where the K–S is strong. It disclosed, unmeasured, that "a miscalibration concentrated near p = 0 … or a milder one, needs more replicates". This measures it: a Test A at twice nominal, with the excess where it rejects, passes the K–S 78 % of the time. The binomial conjunct raises that power to 0.86 at the same replicates.

**Cost.** A calibrated Test A now fails the arm with probability up to the sum of the two sizes, about 0.09. The rows above are that law's sizes: 0.049 and 0.045.

### 2. §6.8.4's rates against the per-simulation α (finding I2)

**Setup.** Identical draws; α does not enter the seeding. A spy on Test B's unadjusted per-level p-values. T = 300, N = 5, L = 5, τ_s = 3, 20 + 20 windows, B = 200, n = 40 per substrate.

| p_offset / ρ | seed | α | (i) | (ii) | passes 0.80 | (i), (ii) reach 0.90 |
|---|---|---|---|---|---|---|
| 0.001 / 0.2 | 20260928 | 0.01 | 0.700 | 1.000 | no | no, yes |
| 0.001 / 0.2 | 20260928 | 0.05 | 0.925 | 1.000 | yes | yes, yes |
| 0.001 / 0.2 | 20260929 | 0.01 | 0.725 | 1.000 | no | no, yes |
| 0.001 / 0.2 | 20260929 | 0.05 | 0.950 | 1.000 | yes | yes, yes |

The first seed is re-run by me and reproduces exactly; the second is the lens's. The lens's lower-magnitude rows (p_offset 0.0005 and 0.00025) show the same direction. So α moves substrate (i) across both the pass line and the edge rule's line. The value is 0.05, per level, unadjusted: what every recorded §6.8.4 measurement used.

**What this does not establish.** §1 is scipy draws from two named laws, not Test A. A real miscalibration may have another shape, and the two conjuncts' power against it is not measured here. §2 is two seeds at a small geometry. The edge magnitudes are measured at N = 30 and B = 10,000 in the owed Atlas run, now at a registered α.

## 2026-09-27 — the XOR mask erases substrate (ii); a "slow" shared modulation does not survive the mask; level 1 at unequal sizes; the family false-block rate

**Why.** The `controls/runners/` chunk-3 conformance lens (review record, chunk 3, round 7) measured four things the owner then decided on (amendment 2026-09-27). I re-ran each probe on a fresh `git archive 035ab20` before the findings went to the owner. Probes: `/tmp/claude-1000/k3r7/probes/` (the lens's). The seeds are recorded in each probe.

### 1. What a deterministic mask does to §6.8.4's two substrates (finding F1)

**Setup.** Raw-bit tilt p_s = 0.5 + 0.02·y_s, with y an AR(0.5) across seconds and constant within each 200-bit trial. Masks: Orion `01`, PEAR `1010`, and a 560-bit mask of 70 balanced bytes. 20,000 trials.

**Result.** Trial-sum lag-1 ACF before the mask 0.111–0.125; after it, −0.011 to +0.006 under every mask, at two seeds. A constant tilt (substrate i) loses its mean the same way (mean z 0.99 → ≈ 0). What the mask keeps is bit-scale structure, and it reaches the 1 Hz sums as a variance change: a bit-sticky stream moves var/50 from 1.21 to 0.81, with ACF ≈ 0.

**Reading.** The mask erases both substrates if the mechanism acts before it, and keeps both if it acts after. So the (i)/(ii) contrast is not an XOR contrast. This entry of 2026-09-17 already recorded the core of it: "a tilt constant across a trial's 200 bits is erased before the mask — the correlation as well as the mean".

### 2. Pairwise correlation under period-2 masks: which modulation survives (finding F2)

**Setup.** Two eggs share a tilt, at the same or opposite mask phase, under three tilt structures, at two seeds.

| shared tilt | pre-mask trial r | post-mask, same phase | post-mask, opposite phase |
|---|---|---|---|
| slow: constant within a trial, AR(0.5) across seconds | +0.74 | −0.0005 / +0.0027 | +0.0005 / −0.0027 |
| fast: white per bit, bit-synchronous | +0.007 / +0.013 | +0.015 / +0.017 | −0.015 / −0.017 |
| bit-level AR(0.95), ~20-bit correlation time | +0.34 | +0.008 / +0.003 | −0.008 / −0.003 |

**Reading.** Only the bit-rate component of a shared modulation becomes a pairwise output correlation with sign sᵢsⱼ. A "slow" one is erased, as the 2026-09-17 entry found for a single egg. That entry also noted that its simulation aligns bits across eggs, which the real network does not.

### 3. Test B's linear level-1 statistic at unequal group sizes (finding F3)

- **The estimator** is Gretton's unbiased MMD² with a linear kernel: ‖x̄ − ȳ‖² − tr Ŝ_x/n − tr Ŝ_y/m. At equal means and a tripled event spread it moves from −0.508 to −3.901, matching the closed form exactly. So the statistic reads spreads, while its expectation is mean-only.
- **The permutation test** on substrate (ii) through the real runner, level-1 rejection rate at α = 0.05 (T = 60, L = 4, N = 5, B = 199, 200 simulations, three seeds, lens):
  - 4:40 windows: 0.160 / 0.130 / 0.145;
  - 40:4: 0.010 / 0.010 / 0.000;
  - 22:22: 0.040 / 0.075 / 0.050.
- **Reading.** At equal sizes, the registered 20 + 20, the level-1 test is valid for a mean-only reading. At unequal sizes it is anti-conservative when the smaller group has the larger spread. §4.5's Phase-3 geometry is 1:10.

### 4. The rate conjunct's size, per arm and per family (finding F4)

**Setup.** 10,000 exact-null streams of n = 200 through the real `_ks_verdict`, at three seeds.

| stream | K–S fails | rate fails | both | arm fails |
|---|---|---|---|---|
| continuous | 0.051–0.053 | 0.044–0.046 | 0.003–0.004 | 0.092–0.094 |
| B = 10,000 lattice | 0.047–0.049 | 0.041–0.044 | 0.003–0.005 | 0.085–0.088 |

- **The two conjuncts are nearly disjoint,** so the arm's size attains the disclosed sum ("up to about 0.09").
- **§6.8.1 and §6.8.2's blocking Test-A arms run independent streams** (vacuity lens V4, round 6). So a calibrated Test A blocks lock-in with probability 1 − (1 − 0.085…0.094)² ≈ **0.16–0.18**, against about 0.10 before the conjunct. The same holds for the two Phase-5 arms demoting Outcomes 1, 4, 6 and 8.
- **Power replay,** tail law at t = 0.10: the K–S alone fails it 0.217–0.220; the rate conjunct fails it 0.855–0.859; the arm as a whole fails it 0.863–0.867.

### 5. The K–S on the permutation-p lattice (finding F6)

**Setup.** 20,000 exact-null lattice streams of n = 200, through the real `ks_uniformity_test`.

| lattice | K–S rejection rate at α = 0.05 |
|---|---|
| continuous | 0.049 / 0.053 |
| B = 10,000 | 0.051 / 0.048 |
| B = 999 | 0.050 / 0.046 |
| B = 99 | 0.050 / 0.048 |
| B = 19 | **0.281 / 0.280** |

The lattice does not measurably move the K–S size at B ≥ 99; it breaks at B = 19. The docstring's "mildly anti-conservative … (Phipson & Smyth 2010)" attributed to that paper a K–S property it does not state. The paper supports the (b+1)/(m+1) lattice and its validity.

**What this does not establish.**
- §1–§2 are bit-level simulations of the mask algebra. They do not model Mindsong's actual byte layout, nor whether any bit-synchronous route exists across unsynchronised egg clocks.
- §3's unequal-size rates are at a small geometry, not at Phase-3 scale.
- §4 and §5 are exact-null laws, not Test A itself.

## 2026-09-27 (second entry) — §6.8.4's c- and construction-invariance are exact in ℝ; in float64 an exact tie at level 1 falls either side

**Why.** The `controls/runners/` chunk-3 linear lens (review record, chunk 3, round 8, finding L1) found that §6.8 item 4's "invariant" to c fails in float64 at c ∈ {1.5, 3}. Re-running its probes on a fresh `git archive 965a374` (the two runners are unchanged since `8682944`), I found that the item's other exactness claim has the same flaw. That is the claim that the level-1 p-value is "identical on identical draws" across the whole-window and sub-path constructions (the 2026-09-26 third entry, §1). The owner decided on 2026-09-27 to qualify both sentences (amendment 2026-09-27, second entry). Probes: `/tmp/claude-1000/k3r8a/probes/` (the lens's), and `q1_construction_level1.py` and `q2_level1_tie_count.py` in `$CLAUDE_JOB_DIR/tmp/k3r8v/probes/` (mine).

### 1. The mechanism

Both invariances are exact in ℝ. Scaling level n by cⁿ scales the level's observed and permuted MMD² by the same c²ⁿ. Level 1 of the §5.1 feature is the whole-window level-1 block divided by m, which scales them by 1/m². Test B then counts `perm >= obs` exactly (`test_b.py`).

A permutation whose statistic equals the observed one in ℝ is counted ≥ or < according to the rounding. The scaling changes the rounding unless the factor is a power of two.

Such ties exist wherever the level has a lattice:
- **At level 1**, at equal group sizes, the unbiased linear MMD² is a function of the event group's level-1 sum alone. That function is symmetric under the sum's reflection about the midpoint. The sum is an integer (Σ over seconds and eggs of the trial sum − 100) times a constant. So a random split ties the observed statistic whenever its integer sum equals the observed sum or its reflection.
- **At higher levels** only duplicate splits tie: the observed split and its complement.

### 2. Measured

**c, on identical draws** (lens, `p10`). `run_xor_ablation` at 20 + 20, N = 3, T = 60, depth 4, B = 199, weak effects (offset 0.004, ρ 0.05), seeds 20–29, 8 Test-B calls per seed, 320 unadjusted p-values per c, compared with c = 1:

| c | p-values moved | verdicts moved |
|---|---|---|
| 0.25 | 0 | 0 of 10 |
| 0.5 | 0 | 0 of 10 |
| 1.5 | 1 (seed 29, substrate (i), level 1: 0.010 → 0.005) | 0 of 10 |
| 2.0 | 0 | 0 of 10 |
| 3.0 | 1 (the same p-value) | 0 of 10 |

At 6 + 6 windows (three seeds, lens `p9`), 5 of 96 moved, each by one count. Three of the four moving calls contained a duplicate-split tie, and one contained only a level-1 lattice tie. `test_the_verdict_does_not_depend_on_c` compared c = 0.5 with c = 1.5 at one seed. It now compares 0.5 with 2.0, where the invariance is bit-exact.

**The construction, on identical draws** (mine, `q1`). The same runner and weak effects at N = 3, T = 60, depth 4, B = 199, seeds 40–49, 8 calls per seed. Level-1 unadjusted p-values, whole-window (`sub_window_tau=None`) against τ_s = 3 (m = 20), at c = 1 and c = 0.5 (identical results):

| windows | level-1 p-values that differ |
|---|---|
| 20 + 20 | 0 of 80 |
| 6 + 6 | 15 of 80 (e.g. 0.015 → 0.005, two counts) |

The 2026-09-26 third entry's "identical" rested on 12 draws at 20 + 20, where this also found none.

**Exact level-1 ties at the registered geometry** (mine, `q2`). The claim above is about the geometry the rule is run at, so I counted ties there directly rather than through Test B.
- **Setup.** Integer window sums under the null Binomial(200, ½) at N = 30, T = 900, 20 + 20. B = 10,000 random splits per draw, 20 draws.
- **Count.** A split is tied when its event-group sum equals the observed one or its reflection.
- **Result.** Tied splits per Test B: 2, 1, 3, 3, 1, 0, 1, 1, 0, 1, 2, 1, 0, 1, 1, 1, 1, 4, 1, 1 (mean 1.3). The normal approximation, at the centre of the null, gives 2.2.

At levels ≥ 2 the duplicate-split rate at 20 + 20 is 2B / C(40, 20) = 1.45 × 10⁻⁷ per Test B.

### 3. Reading

- **The two sentences are exact in ℝ.** In float64 they are bit-exact when the scaling factor is a power of two. On the §9.1 grid those values are c = 0.25, 0.5, 1 and 2, the selected 0.5 included. Otherwise an exact-in-ℝ tie, about one per level-1 Test B at the registered geometry, can fall either side, moving that p-value by the tied count.
- **A verdict moves only if the observed p sits within those counts of α.** At the registered B that is about one count in 10,001. No verdict moved in any run here. Against the 0.80 rule's margin (a 0.90 edge is about six standard errors above it at n = 400) this is not a reachable failure.
- **The tie itself is not c's doing.** At c = 1 the same tied permutation is counted by whichever rounding the sum happens to take. Phipson & Smyth's (b + 1)/(m + 1) counts a tie as ≥, so a tie counted < makes that p one count low.

**What this does not establish.**
- **No Test B was run at the registered geometry.** The p-value movements are at N = 3, T = 60 and B = 199; the registered-geometry figure is an exact tie count under the null, not a measured movement.
- **Substrate (i)'s bias moves the observed sum off the null's centre,** where ties are rarer, so 1.3 is an upper-side figure for (i).
- **The same lattice exists wherever Test B's level 1 reads integer trial sums, Phase 3 on the archive included.** There a reported level-1 p can be one count low. I did not measure it at Phase-3 geometry. It is flagged for the review of Phase-3 Test B, beside §4.5's 1:10 geometry (2026-09-27, §3).

**Addendum (linear pass B, same day).** At `test_the_verdict_does_not_depend_on_c`'s own geometry (N = 30, 20 + 20, T = 60, L = 4, B = 200), c = 1.5 moved **0 of 960** unadjusted p-values against c = 0.5 over 30 seeds (`/tmp/claude-1000/k3r8b/probes/c_old_comparison_seeds.py`). The larger per-window integer spread there makes an exact tie rarer than at N = 3. On a tie-prone geometry (6 + 6, N = 3, T = 30, B = 199, 40 seeds), c = 0.5 against c = 2.0 moved 0 of 160, and the detector control, c = 1.5, moved 35 (`c2_pow2_exact.py`). So the test's old comparison was not fragile in practice. The move to 2.0 follows the qualified contract.

## 2026-09-27 (third entry) — the K4 build's smoke run: Phase 5's M_b joint detects generator (iv) at a tiny geometry

**Why.** This is the first end-to-end run of `event_set_calibration.run_generator_battery` (amendment 2026-09-27, third entry), made to check the wiring before the Atlas runs. It steered no decision. It is recorded because one observation bears on a claim §6.7 makes, and because that observation would otherwise have lived only in a chat.

**Setup.**
- M = 20 events, 3 baselines per event, N = 6, T = 60 s, depth 4, B = 199.
- 20 replicates per point, c = 0.5, seed 1, τ_s = 3.
- Three magnitudes per generator: (iii) s ∈ {1.05, 1.3, 2.0}; (iv) ω ∈ {0.1, 0.4, 0.8}.

| generator | magnitudes | Test-A power | Phase-5 joint power |
|---|---|---|---|
| (iii) | 1.05, 1.3, 2.0 | 0.05, 0.95, 1.00 | 0.00, 0.00, 0.00 |
| (iv) | 0.1, 0.4, 0.8 | 0.05, 0.15, 0.25 | 0.00, 0.30, 1.00 |

**Reading.**
- **(iii) behaves as Outcome 6 requires.** §5.1's nominal z-score keeps the variance inflation, so Test A sees it. The correlation matrix normalises it away, so Phase 5 does not.
- **(iv) is detected by Phase 5's M_b joint.** §6.7 says purely nonlinear coupling "is null in the linear primary M_b by construction". That holds of M_b's expectation: Cov(zᵢ, zⱼ) = 0. The joint RBF test, though, compares the distribution of each window's three summaries. A shared volatility makes each window's sample correlation matrix noisier, which spreads its spectral summaries. The per-window battery saw the same effect faintly: the joint flagged (iv) at p ≈ 0.03 (`docs/phase5_diagnostics.md`, "The (iv)-joint result").
- **This gates nothing.** (iv) demotes nothing. But if Phase 5's primary rejects on purely nonlinear coupling, then a (iv)-type effect would read as relational (Outcomes 1, 4, 6) rather than through D⁽²⁾ (Outcome 8's nonlinear reading).

**What this does not establish.**
- **Scale.** It is one seed at a tiny geometry with 20 replicates. ω = 0.8 is a large effect: Var(σ²) = 0.90.
- **Which summary.** It does not say which of the three summaries carries the detection.
- **The GCP-relevant range.** It does not say whether Phase 5 detects (iv) at any magnitude that matters.
- **Where this is decided.** The registered set-level run, on the (iv) grid at N = 30, T = 900, B = 10,000 and 800 replicates, measures it after chunk 4's fixes.
- **For review.** §6.7's sentence is flagged for the review that reads §6.7.

## 2026-09-28 — §9's tests do not see generator (ii)'s Gaussian marginal: Test A rejects at 0.055 and 0.060, Phase 5 at 0.041 and 0.046, against 0.05

**Why this was opened.** Generator (ii), `InterEggCorrelationGenerator`, matches the null's mean and
variance but draws continuous Gaussian values where the binomial null draws integer counts. The
Phase-4 scan tells the two apart with no correlation at all (`docs/phase4_diagnostics.md` 2026-09-27:
an uncorrelated Gaussian plant scores 0.144 ± 0.029 below binomial windows). The §6.8.7 / §9
event-set calibration draws its event windows from generator (ii) whenever ρ > 0 and its baselines
from the binomial null. Its Type-I point at ρ = 0 is binomial against binomial, so it never tested
the marginal. Had Test A or Phase 5 detected it, part of §9's calibrated power at small ρ would have
been shape, not correlation. The project lead chose to measure this.

### Provenance

- Atlas job **1012824**, node `cnode-33-43-43`, 2026-09-28 02:31–06:58 +08, exit 0; 52.8 CPU-hours.
  Clone `~/gcpsig-p4meas` at `965a374`, guard pinned to `2180c38`.
- `scripts/study1_splice_visibility.py`: the production `run_bracket_curve`, unchanged, at the §9
  geometry (M = 450, 10:1 baselines, N = 30, T = 900 s, τ_s = 3, depth 5, B = 10,000, Phase 5 on the
  same draws). One-point grid ρ = 1e-9, which routes the event windows through generator (ii) (a
  magnitude of exactly 0 would route to the binomial null) with a correlation far below anything
  detectable. 1,000 replicates at c = 1 and 1,000 at c = 0.5, seed arm 20 (the calibration uses 1–7).
- Output `~/s1_splice_visibility/splice_visibility.json`.

### What it measured

| c | Test A rejections (95% CI) | P(X ≥ k \| 0.05) | Phase-5 joint | median Test-A MMD² |
|---|---|---|---|---|
| 1 | 55 / 1,000 = 0.055 (0.042, 0.071) | 0.25 | 0.041 | −0.0035 |
| 0.5 | 60 / 1,000 = 0.060 (0.047, 0.076) | 0.087 | 0.046 | −1.3e-5 |

Routing at c = 0.5 (both / Test A only / Phase 5 only / neither): 4 / 56 / 42 / 898.

### What it means

- **Neither test sees the marginal.** Each rejection rate is consistent with the 0.05 a test blind to
  it would give, and the median MMD² is zero at both c values. At most about one point of §9's power
  at small ρ could be the marginal: 0.060 against 0.05, not significant. The recorded §9 curves read
  power 0.96 at ρ_w, so the marginal does not bear on them.
  *(Corrected 2026-10-23: 0.96 is route (c)'s figure at c = 0.5 (2026-07-10), measured before the
  2026-08-19 origin restart. The recorded §9 curves (`results/study1_sec9_2026-08-24/`) read Test A's power
  at ρ_w as 1.00 at c = 0.5 and 0.98 at c = 1, which strengthens the sentence. The `scripts/`
  round, chunk 4a, lens 2, C8.)*
- **The splice matters only to the Phase-4 scan.** There it cancels in the recall comparison
  (`docs/phase4_diagnostics.md` 2026-09-28).

### What this does not establish

- **Why the scan sees what Test A does not.** Both read §5.1 sub-path signatures. The scan whitens
  them against a holdout corpus and scores by nearest neighbours, which can weight high-level
  coordinates heavily. Test A's φ-weighted linear kernel on raw levels does not. That is a plausible
  reading, not a measured one.
- **Other generators.** Generator (v) (`SignBalancedInterEggGenerator`) is Gaussian too and was not
  run. Its control reads a sign-balanced effect the aggregate cannot see, so a marginal that Test A
  does not see for (ii) is unlikely to matter there. That is not measured either.
- **The cost.** 95 core-seconds per replicate, about a third of the 313 recorded in the 2026-08-24
  entry. The code has changed since (the 2026-09 review rounds), as has the node; the cause is not
  isolated.

## 2026-09-28 (second entry) — the dead-harness reading cannot decide at the registered floors; Phase 5's M_b joint detects generator (iv) at N = 30, T = 900

**Why.** The `controls/runners/` chunk-4 commitments lens (review record, chunk 4, round 1, findings K1 and K3) measured both. I re-ran its probes on a fresh `git archive 05f2c6f` before the findings went to the owner, and every figure below reproduced. The decisions are amendment 2026-09-28. The probes are at `/tmp/claude-1000/k4r1/probes/`: `p2_k4_numerics.py`, `p3_iii_dead_test_a.py`, `p3b_ii_under_mutant.py` and `p4_iv_phase5.py`.

### 1. "Never rejects above α", read as "the highest power exceeds α" (finding K3)

The probability that a harness at exactly its null rate (every point's rate ~ Binomial(n, α)/n) has some point above α, computed exactly:

| n per point | points | P(read live when dead) |
|---|---|---|
| 900 | 11 ((iii)) | 0.9989 |
| 800 | 8 ((iv)) | 0.9925 |
| 1,900 | 11 | 0.9991 |

A regression that the rule should catch:
- **Setup.** The z-score standardises each egg by its own window spread. The run used M = 10 events, 3 baselines, N = 6, T = 60, depth 4, B = 99, 40 replicates, an 11-point (iii) grid s ∈ [1.02, 2.0], and seeds 1–3.
- **Effect on (ii).** Test A still sees (ii) (0.075 / 0.73–0.80 / 0.98–1.0 / 1.0 against the control's 0.05–0.18 / 0.53–0.58 / 0.98 / 1.0), so §6.8.3's (ii) gate cannot catch it.
- **Effect on (iii).** Test A drops to ≤ 0.10 at every point.
- **The rule's reading.** Seeds 1 and 3 still read "live". In seed 3 the gate returned no demotion: Outcome 6 stayed reachable on a vacuous separation.

**The adopted readings, and their edges.**
- **(iii):** Test A reaches 0.80 somewhere on the grid (inclusive).
- **(v) and (iv):** some point's count is significant against Binomial(n, α), one-sided exact, at 0.05 / (points). The smallest live counts:

| grid | n | α | smallest live count |
|---|---|---|---|
| (v), 7 points | 900 | 0.05 | 63 (0.0700); 62 is dead |
| (iii)-size, 11 points | 900 | 0.05 | 64 |
| (iv), 8 points | 800 | 0.05 | 57 (0.0712) |

A harness at its null rate reads live at most 5% of the time under the significance reading, by the Bonferroni bound.

### 2. Phase 5's M_b joint on generator (iv) (finding K1)

- **Setup.** `run_generator_battery(generator="iv")` at N = 30, T = 900 and τ_s = 3, on the registered ω grid. The set was small: M = 20 events at 3:1, B = 199, 20 replicates, depth 4 (Phase 5 does not read the signature). Seeds 1 and 2 were run; seed 1 was reproduced.

| ω | 0.1 | 0.2 | 0.4 | 0.8 |
|---|---|---|---|---|
| Test A | 0.05 | 0.10 | 0.15 | 1.00 |
| M_b joint | 0.05 | 0.30 | **1.00** | 1.00 |
| off-diagonal mean, λ_max, participation ratio | 0.00, 0.00, 0.10 | 0.05, 0.15, 0.50 | 0.10, 1.00, 1.00 | 0.05, 1.00, 1.00 |

- **Reading.**
  - At ω = 0.4 Phase 5 rejects while the network path is near null. That is Outcome 8's linear pattern, so §6.7's nonlinear reading ("a null M_b primary alongside a present D²") is not reached.
  - The spectral summaries carry the detection; the off-diagonal mean does not.
  - The per-window battery had seen the joint flag (iv) at p ≈ 0.03 (`docs/phase5_diagnostics.md`).

**What this does not establish.**
- **Scale.** It is not the registered M = 450, B = 10,000 or 800 replicates. At 450 events the joint will detect lower ω than this.
- **D⁽²⁾.** It says nothing about D⁽²⁾, which was measured nowhere. The (iv) battery now runs it.
- **The mutant.** §1's mutant is one plausible regression, at a tiny geometry.

## 2026-09-28 (third entry) — (iv)'s dead-harness false-live rate over two curves; D⁽²⁾ where the M_b joint is null

**Why.** The `controls/runners/` chunk-4 claims lens (review record, chunk 4, round 2) measured both. I re-ran the probes on a fresh archive of `1cdcafb`, and they reproduced. §1 steered the owner's decision on C2 (amendment 2026-09-28, second entry). §2 is recorded for §6.7's settlement after the registered (iv) run. The probes are at `/tmp/claude-1000/k4r2/probes/`: `p1_k3_numbers.py`, `p3_iv_null_fwer.py`, `p3b_iv_fwer_correlated.py` and `p8b_k1_low_omega.py`.

### 1. A dead (iv) harness read live, when either curve's significance counts (finding C2)

**The Bonferroni bound, per curve**, exact under the null rate: one curve of 7 points at 900 is 0.0365 ((v)); 11 points at 900 is 0.0382; 8 points at 800 is 0.0423 ((iv)'s Test A, or its Phase 5, alone).

**Test A and Phase 5 together**, as (iv) was built to read (either curve significant at 0.05/8):
- **Dependence.** Measured on the real replicate path at a tiny null (600 replicates, 2 seeds): Test A 0.033/0.042, Phase 5 0.045/0.037, both 0.000/0.007. The phi correlation between Test A's and Phase 5's rejections was −0.04/+0.14.
- **Monte Carlo of the predicate:** 20,000 dead harnesses at 800 × 8 with bivariate-Bernoulli replicates at φ ∈ {0, 0.14, 0.5}. It read the harness live **0.0856, 0.0826 and 0.0794** of the time.

Under the decided reading (Bonferroni over all 16 points) the bound is 5% by construction. The smallest live count at 800 is 59, against 57.

### 2. D⁽²⁾ is present where the M_b joint is null (K1 follow-up)

On K1's small set (N = 30, T = 900, M = 20 at 3:1, B = 199, 20 replicates):

| seed | ω | 0.05 | 0.1 |
|---|---|---|---|
| 1 | D⁽²⁾ power | 0.75 | 1.00 |
| 1 | M_b joint power | 0.05 | 0.05 |
| 2 | D⁽²⁾ power | 0.70 | 1.00 |
| 2 | M_b joint power | 0.15 | 0.00 |

- **Reading.** At small ω, §6.7's nonlinear reading ("a null M_b primary alongside a present D²") is reached. Only at ω ≥ 0.4 does the joint fire too (K1). So §6.7's sentence fails for large ω, not for every ω.
- **Reproduction.** K1's own figures reproduced at seed 1: Test A 0.05/0.10/0.15/1.00; joint 0.05/0.30/1.00/1.00.

**What this does not establish.**
- **Scale.** Neither is at the registered M = 450, B = 10,000 or 800 replicates. At 450 events each statistic detects lower ω than here.
- **§1's dependence.** It was measured at a tiny geometry.

## 2026-09-28 (fourth entry) — §6.8.4's detection edge: the rule selects p_offset 0.000390625 and ρ 0.125, where substrate (i) also rejects at levels 2 and 3

**Why.** Amendment 2026-09-26 (fifth entry) registered §6.8.4's geometry and a magnitude *rule*: for each substrate, the smallest point of a factor-2 grid whose rate reaches 0.90 at n = 400. It gave the rule's purpose: "so that a pipeline reading the wrong level can fail". This entry records the Atlas run that measures the edge, and a local follow-up on what a wrong-level pipeline reads at the selected magnitudes.

### 1. The edge run (Atlas `1012849`)

**Provenance.**
- `scripts/study1_xor_edge.py` at `f26fcb5` (driver pinned at `3248af8`; `src/` identical), on `cnode-33-43-27`.
- 13 workers, 1,611 s wall, peak RSS 0.15 GB per worker.
- The production `run_xor_ablation` at its registered defaults: N = 30, 20 + 20 windows, T = 900 s, L = 5, τ_s = 3 s, B = 10,000, α = 0.05 per level unadjusted, n = 400 per substrate, c = 0.5.
- Master seed 2415238380: `RNG_SEED` under the salt "§6.8.4 detection edge", apart from the verdict's draws. The same seed at every grid point, so the curves are on common random numbers.

**Curves** (k = 0 … 12; (i) reads level 1; (ii) reads the smallest unadjusted p over levels 2..5):

| k | (i) p_offset | (i) rate | (ii) ρ | (ii) rate | (ii) level-1 rate (reported) |
|---|---|---|---|---|---|
| 0 | 0.05 | 1.0000 | 0.5 | 1.0000 | 0.0400 |
| 1 | 0.025 | 1.0000 | 0.25 | 1.0000 | 0.0325 |
| 2 | 0.0125 | 1.0000 | 0.125 | **1.0000** | 0.0325 |
| 3 | 0.00625 | 1.0000 | 0.0625 | 0.8925 | 0.0325 |
| 4 | 0.003125 | 1.0000 | 0.03125 | 0.4250 | 0.0375 |
| 5 | 0.0015625 | 1.0000 | 0.015625 | 0.2350 | 0.0375 |
| 6 | 0.00078125 | 1.0000 | 0.0078125 | 0.2000 | 0.0375 |
| 7 | 0.000390625 | **1.0000** | 0.00390625 | 0.1750 | 0.0375 |
| 8 | 0.0001953125 | 0.7800 | 0.001953125 | 0.1750 | 0.0375 |
| 9 | 9.765625e-05 | 0.2800 | 0.0009765625 | 0.1675 | 0.0375 |
| 10 | 4.8828125e-05 | 0.1150 | 0.00048828125 | 0.1650 | 0.0375 |
| 11 | 2.44140625e-05 | 0.0675 | 0.000244140625 | 0.1650 | 0.0375 |
| 12 | 1.220703125e-05 | 0.0525 | 0.0001220703125 | 0.1650 | 0.0375 |

**What the rule selects:** (i) p_offset = **0.000390625** (k = 7) and (ii) ρ = **0.125** (k = 2), both at a measured rate of 1.00. Neither grid's smallest point reaches 0.90, so both descents reached below the edge. Both curves are monotone.

**Three readings the rule does not state:**
- **(ii)'s floor is 0.165, not α.** (ii) takes the smallest of four unadjusted p-values, so its null rate is the chance that any of four correlated level tests rejects: 0.165 measured, against 1 − 0.95⁴ = 0.185 if the levels were independent. It is far below the 0.80 pass line.
- **(ii)'s selection is draw-sensitive.** The next point down, ρ = 0.0625, measured 0.8925: half a standard error (0.015 at n = 400) under the 0.90 line. At a true rate of 0.8925, another n = 400 draw reaches 0.90 with probability 0.35 (exact binomial, 360 of 400), and would select ρ = 0.0625. (i)'s selection is not draw-sensitive: its next point is 0.78, about six standard errors under.
- **Level 1 on (ii) stays at α**, 0.0325–0.0400 at every ρ, as the sixth 2026-09-26 entry predicted for a linear kernel on a mean-matched substrate.

### 2. What each level reads at the selected magnitudes (local follow-up)

**Setup.** The same runner at its registered defaults, n = 100 per substrate, with a spy on `run_test_b_on_features` recording each level's unadjusted p-value. The first 100 calls are substrate (i), the next 100 (ii). Seed 11, apart from the edge run's and the verdict's; seed 12 for the repeat. The core of the probe:

```python
calls = []
real = x.run_test_b_on_features
def spy(ev, bl, **k):
    r = real(ev, bl, **k); calls.append(dict(r.level_p_values_unadjusted)); return r
with mock.patch.object(x, "run_test_b_on_features", side_effect=spy):
    x.run_xor_ablation(c_phi=0.5, n_simulations=100, marginal_bias_p_offset=p, ar_rho=rho, seed=11)
# calls[:100] is substrate (i), calls[100:] is (ii); a level detects when its p < 0.05
```

Rate of p < 0.05 at each level:

| magnitude (i) : (ii) | substrate | L1 | L2 | L3 | L4 | L5 | min over 2..5 |
|---|---|---|---|---|---|---|---|
| 0.000390625 : 0.125 (selected) | (i) | 0.99 | **0.99** | **0.99** | 0.70 | 0.81 | 0.99 |
| | (ii) | 0.04 | 1.00 | 0.69 | 1.00 | 0.75 | 1.00 |
| same, seed 12 | (i) | 1.00 | **0.99** | **1.00** | 0.71 | 0.87 | 1.00 |
| | (ii) | 0.02 | 1.00 | 0.77 | 1.00 | 0.77 | 1.00 |
| 0.0001953125 : 0.0625 (next down) | (i) | 0.84 | 0.32 | 0.58 | 0.13 | 0.30 | 0.61 |
| | (ii) | 0.04 | 0.87 | 0.10 | 0.76 | 0.13 | 0.89 |

The same, at the three quarter-octave points inside (i)'s bracket, and the matching (ii) points (seed 11):

| magnitude (i) : (ii) | substrate | L1 | L2 | L3 | L4 | L5 | min over 2..5 |
|---|---|---|---|---|---|---|---|
| 0.000232 : 0.0743 (×2^¼) | (i) | 0.93 | 0.54 | 0.76 | 0.19 | 0.41 | 0.80 |
| | (ii) | 0.04 | 0.94 | 0.13 | 0.89 | 0.20 | 0.94 |
| 0.000276 : 0.0884 (×2^½) | (i) | 0.99 | 0.75 | 0.91 | 0.31 | 0.54 | 0.96 |
| | (ii) | 0.04 | 1.00 | 0.23 | 0.98 | 0.30 | 1.00 |
| 0.000328 : 0.1051 (×2^¾) | (i) | 0.99 | 0.92 | 0.96 | 0.46 | 0.69 | 0.98 |
| | (ii) | 0.04 | 1.00 | 0.46 | 1.00 | 0.52 | 1.00 |

The runner's own rates on each run equal the spy's L1 on (i) and min-over-2..5 on (ii), so the spy reads the calls the verdict reads.

**Reading.** On (i), level 3 tracks level 1 closely and level 2 lags it. Level 1 first passes 0.90 at the ×2^¼ point, where level 2 is 0.54 and level 3 0.76. One quarter-octave up, level 3 is 0.91. At the selected point every level from 1 to 3 is saturated. On (ii), level 1 sits at α at every magnitude, and levels 2 and 4 carry the detection, as the §9.1 φ amendment's reading of the sub-path construction says (2026-07-11).

### 3. Mechanism

Two facts combine.
- **Lead-lag spreads (i)'s mean shift into the higher levels at a fixed fraction of level 1's efficiency.** Reading probit slopes off the next-down row: level 1 at 0.84 is an effective z of about 2.6; level 3 at 0.58 is about 1.8 (0.70 of level 1); level 2 at 0.32 about 1.2 (0.45). §6.8 item 4 already says the level-2+ null on (i) fails under lead-lag; this measures by how much.
- **A factor-2 step doubles the effective z.** Level 1 goes from 0.78 to 1.00 in one step, so the first grid point at or above 0.90 lands where level 1's z is about 5. There, 0.70 and 0.45 of it saturate too.

So the factor-2 grid cannot place (i) in the band where level 1 passes and levels 2 and 3 do not. That band spans about a factor of 1.2 in magnitude.

### 4. What this does and does not establish

**It establishes:**
- At the registered rule's selection, a pipeline that reads (i) one or two levels too high passes §6.8.4 at 0.99.
- Combined with (ii), where levels 2 and 4 are at 1.00, a pipeline whose level index is shifted up by one passes both substrates.
- The only wrong-level reading §6.8.4 fails at these magnitudes is (ii) read at level 1.

**It does not establish:**
- **The band's edges.** The follow-up is n = 100: a standard error of about 0.04 near 0.80. At the selected point the saturated rates sit far from 0.80 on two seeds, so the conclusion there is decided. The quarter-octave points are one seed each, and they locate the band only coarsely: level 3's 0.76 at ×2^¼ is not resolved against 0.80.
- **A reading of "any level from 2 up" on (i)** — the reading (ii) uses — is at 0.80 already at ×2^¼. No point where level 1 reaches 0.90 fails it by a margin. What a finer grid would buy is a failing level-2 reading (0.54) and a marginal level-3 one, not a failing "min over 2..5".
- **What §6.8.4 should do.** That is the owner's decision; this entry records the measurement only. A change to the registered grid would be a separate, dated amendment.

## 2026-09-28 (fifth entry) — the median rule at small counts; the gate at an undefined Phase-5 floor; the §6.8(v) deflation bound on the bar

**Why.** The `controls/runners/` chunk-4 invariants lens (review record, chunk 4, round 3) measured all three. Its probe directory did not survive a session restart, so I rebuilt each probe from its report and re-ran it on a fresh archive of `77c832b`. §1 and §2 steered the owner's decisions on I1 and I2 (amendment 2026-09-28, fourth entry). §3 made the code match §6.8(v)(b)'s text, and needed no decision.

### 1. What the median rule admits at small counts (finding I1)

**The rule:** the gate's `median_relative_se` ≤ 5%, with σ̂ = IQR/1.349 read from the sample's own quartiles.

**Setup:** lognormal draws matched to the recorded §9.2 threshold spread (median 2.5866×10⁻⁴, IQR [1.755, 3.566]×10⁻⁴, so σ_log = 0.526), with numpy's default quartiles as the producer uses them. 20,000 samples per n, two seeds.

| n | 2 | 3 | 4 | 5 | 10 | 20 | 50 | 100 | 150 | 200 | 300 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P(passes), seed 1 | **0.163** | 0.035 | 0.016 | 0.051 | 0.007 | 0.001 | 0.001 | 0.019 | 0.228 | **0.743** | 1.000 |
| P(passes), seed 2 | **0.160** | 0.033 | 0.016 | 0.052 | 0.007 | 0.001 | 0.001 | 0.020 | 0.224 | **0.745** | 1.000 |

- **Reading.** Below about n = 6 the quartiles sit on or next to the median, so the rule reads its own noise as precision. At n = 2 it passes one threshold in six.
- **The lens's real-run check.** 9 of 40 real 2-replicate `run_threshold_batch` calls (tiny geometry) passed through `_threshold_relative_se`; 3 of 40 at n = 3. I did not re-run this; the lognormal rows reproduce its direction.
- **Test C.** The rule divides by the median AUC (about 0.53), not by the floor's excess over 0.5, and the gate needed only two AUCs. So a 2-AUC floor passes it too.
- **At the default.** The recorded spread passes the rule at n = 200 about 74% of the time. That is disclosure: a production threshold may need more than 200 to resolve, and the rule, not the floor, decides that.

### 2. The gate at an undefined Phase-5 floor (finding I2)

`aggregate_verdicts` on the test suite's all-pass directory, with the event-set verdict's final-curve Phase-5 powers (below, at, above ρ_w) replaced. Where the curve's own ρ*_P5 does not exist, the floor is written as `None`, as the producer writes it.

| Phase-5 powers | lock-in | unreachable outcomes | refusals |
|---|---|---|---|
| 0.3, 0.9, 1.0 | permitted | 7, 9, 10 | 0 |
| 0.3, 0.7, 0.85 | permitted | 1, 4, 6, 7, 9, 10 | 0 |
| 0.3, 0.7, 0.79 | **refused** | 1, 4, 6, 7, 9, 10 | **9**: "no §6.7 Phase-5 floor recorded" and eight config-audit `<absent>` keys |

- **Reading.** The gate was not monotone in Phase-5 power. The Phase-5 arm already demotes {1, 4, 6} in both lower rows. Only the undefined floor added the refusal.

### 3. §6.8(v)'s deflation bound on the bar (finding I3)

`derive_outcome8_window` on the registered 7-point grid at 900 replicates, against the per-window twin's strict rule (`power_sweep._interp_threshold_crossing(..., strict=True)`):

| cell | Test-A counts /900 | set-level (`>=`) | twin (strict) |
|---|---|---|---|
| first rung on the bar | 90, 81, 108, 300, 700, 900, 900 | deflation at the grid floor; not clean | 6.7×10⁻⁵; clean |
| plateau on the bar | 60, 90, 90, 300, … | 5.0×10⁻⁵; not clean | 1.0×10⁻⁴; clean |
| bar, then a dip | 90, 72, 270, … | at the grid floor; not clean | 5.5×10⁻⁵; clean |

§6.8(v)(b) calls a rate "at or below the 0.10 visibility bar" null, so the twin is right. A rate of exactly 90/900 is ordinary on the lattice.

**What this does not establish.**
- **§1 is a lognormal model of the threshold's spread,** not the threshold. The real-run check is the lens's, at a tiny geometry, and I did not repeat it.
- **§2 and §3 are the gate's and the rule's behaviour on constructed inputs.** They say nothing about how often a production curve lands in these cells.

## 2026-09-30 — ρ*'s interpolation scale on the recorded curves; the median rule at the Test-C floor's n

**Why.** The `controls/runners/` chunk-4 conformance lens (review record, chunk 4, round 6) measured both, and I re-ran them after it (§1 on its probe against the recorded curves at `a4932c4`; §2 rebuilt independently, the lens's probe files having been lost to a session restart). They steered the owner's decisions on F1 and F3 (amendment 2026-09-30).

### 1. ρ* read linearly in log₁₀ ρ, against linearly in ρ (finding F1)

On the recorded 2026-08-24 curves (`results/study1_sec9_2026-08-24/`, 100 replicates a point), the stored values reproduce bit for bit under the code's rule, the first grid interval whose upper point reaches 0.80 interpolated linearly in log₁₀ ρ. The alternative reading moves each:

| quantity | bracket (ρ), powers | stored = log-linear | linear in ρ | ratio |
|---|---|---|---|---|
| pass-1 ρ\* | 2.751–4.977 ×10⁻⁴, 0.23 → 0.89 | 4.5905 ×10⁻⁴ | 4.6735 ×10⁻⁴ | 1.018 |
| final ρ\* | same bracket, 0.42 → 0.98 | 4.1136 ×10⁻⁴ | 4.2616 ×10⁻⁴ | 1.036 |
| ρ\*_P5 | 1.521–2.751 ×10⁻⁴, 0.38 → 0.81 | 2.7135 ×10⁻⁴ | 2.7226 ×10⁻⁴ | 1.003 |
| §6.8(v) detection bound | | 3.7733 ×10⁻³ | 4.1199 ×10⁻³ | 1.092 |

- **The §9.2 threshold.** The median MMD² scales as ρ^k with k = 2.27 on the bracketing points of the final curve, so the linear-in-ρ ρ\* would put the threshold 7.3–8.3% higher (k = 2 to 2.27): 1.6–1.8 of its own median-rule standard error (4.6%).
- **What does not move.** §6.8.3's gate reads power at ρ_w, a grid point. The §6.8(v) window stays absent (deflation 1.63 ×10⁻³ below detection either way).
- **Bound.** On the grid's 1.809× step the two readings differ by at most 4.4% in ρ\*.

### 2. The median rule's standard error at small n (finding F3)

`calibration_utils.median_relative_se`, √(π/2)·(IQR/1.349)/√n / median with numpy's default (type-7) quartiles, against the Monte Carlo standard deviation of the sample median. Normal draws, 20,000 samples a cell, two seeds:

| n | true relative SE | estimate (mean) | est/true |
|---|---|---|---|
| 15 (mean 0.54, SD 0.05: AUC-shaped) | 0.0293 / 0.0294 | 0.0273 / 0.0273 | 0.930 / 0.930 |
| 200 (mean 1, SD 0.25) | 0.0221 / 0.0221 | 0.0220 / 0.0220 | 0.996 / 0.993 |

- **At the Test-C floor's n = 15** the rule reads the median's standard error about 7% low: type-7 quartiles shrink toward the median in small samples. The lens found 5.6–12% across four shapes, and a normal median whose true relative SE is 6.4% passing the 5% rule 32.6% of the time.
- **The quartile method matters at that n:** the "exclusive" (type-6) interquartile range is 1.15 times the type-7 one (median ratio over 4,000 samples of 15, both seeds).
- **At the threshold's n = 200** the estimate is unbiased (the lens: 0.998 on the threshold's own fitted shape).
- **At the recorded point** the Test-C floor reads 1.3% (1.5% exclusive), about 3.9× inside the 5% bar, so no recorded result is near the edge.

### 3. The Wilson interval conforms

The code's `wilson_ci` equals an independent Wilson score implementation to 3.3 ×10⁻¹⁶ over every k ≤ n ≤ 400 and the edge counts at n = 1,900 (the lens's probe). It is report-only: no gate reads a `_ci` field.

**What this does not establish.**
- **§1's threshold shift is extrapolated** from the recorded curve's MMD²–ρ scaling, not re-measured at the linear-in-ρ ρ\*; the recorded curves are at 100 replicates, below today's 800 floor.
- **§2 is normal and lognormal-shaped draws,** not Test-C AUCs; a real AUC distribution's quartiles may shrink differently.

## 2026-09-30 (second entry) — the Test-C floor's draws follow the c it is passed; the recorded floors' c

**Why.** The `controls/runners/` chunk-4 linear lens (review record, chunk 4, round 8, pass A, finding LA1) found that the lock-in gate checked neither §9 floor's c, after the 2026-09-28 amendment (K8) dropped the Test-C floor's c check because its computation "reads no c". I re-ran the lens's probe at two seeds. It steered the owner's decision on LA1 (amendment 2026-09-30, second entry).

### 1. The Test-C floor at c = 0.5 and c = 1

`run_test_c_auc_floor` as of `1adcb06` (run on the working tree, whose edits change only a comment in that function): tiny geometry (ρ = 0.05, M = 10, 2:1 baselines, T = 60 s, N = 4, L = 4, chunk 50), 3 replicates, nested 5 × 5 folds.

| seed | c | AUCs | median |
|---|---|---|---|
| 7 | 0.5 | (0.55, 0.575, 0.55) | 0.55 |
| 7 | 1.0 | (0.225, 0.525, 0.7) | 0.525 |
| 11 | 0.5 | (0.55, 0.925, 0.775) | 0.775 |
| 11 | 1.0 | (0.525, 0.8, 0.35) | 0.525 |

Each row reproduces exactly on a second call at the same (seed, c). The classifier reads no c: the difference is the draws, because each replicate's seed carries `round(c · 1e6)` (the module's seeding scheme). So a floor recorded at any c was a legitimate draw the gate could not tell from the registered one.

### 2. The recorded floors' c

From the 2026-08-24 records (`results/study1_sec9_2026-08-24/`): the Phase-5 floor was drawn at c = 1.0 at ρ\*_P5 = 2.7135 ×10⁻⁴, and the Test-C floor at c = 0.5, the selected c, at ρ\* = 4.1136 ×10⁻⁴ (median 0.5396). Both sit where the amendment now requires them, so neither recorded value moves.

**What this does not establish.** How far the floor moves between two c's at the production geometry. The tiny cells above spread widely because 3 replicates at M = 10 have little resolution; at the registered 15 replicates the median's spread is what §6.8's median rule bounds (5% relative standard error), and the recorded floor reads 1.3% (this file, 2026-09-30).

## 2026-10-01 — §6.8.4's detection edge on the quarter-octave grid, and the pooled per-level rates that selected within it

**Why.** Amendment 2026-09-28 (third entry) moved §6.8.4's magnitude grid to quarter-octave and resubmitted the edge run; this entry records that run (Atlas `1012970`), and the two per-level runs (`1014030`, `1014049`) that followed when its selection landed one step above the value the amendment expected. They steered the owner's decision to re-base the selection on a pooled estimate (amendment 2026-10-01).

### 1. The edge run (Atlas `1012970`)

**Provenance.**
- `scripts/study1_xor_edge.py` in the clone `~/gcpsig-xoredge` at `77c832b`, whose `src/` and driver equal `e97a9b5` (the job checks both). `src/` there also equals `c9b41f2` for the runner and every module it imports.
- The production `run_xor_ablation` at its registered geometry: N = 30, 20 + 20 windows, T = 900 s, L = 5, τ_s = 3 s, B = 10,000, α = 0.05 per level unadjusted, n = 400 per substrate per point, c = 0.5. Master seed 2415238380 (`RNG_SEED` under the salt "§6.8.4 detection edge"), the same at every point.
- k = 0 … 48 of both grids, one point per worker task. **The job ran on 24 cores, not the committed script's 25:** queued from 2026-09-28 10:43, it could not start, since no parallel-queue node had more than 24 free cores, and was resized by `qalter` on 2026-09-30 (the owner's decision). The worker count sets only the number of waves; each point's draws are its own. It ran 20:43–22:11 on `cnode-33-43-21`, exit 0, peak 0.69 GB.

**Reproduction.** Every fourth point is the factor-2 run's grid on the same seed. All 13 reproduce `1012849` exactly, every field of every point record but the index and the wall time.

**The curves near each edge** (the full 49-point table is in the run's `xor_edge.json`; both curves are monotone):

| substrate | k | magnitude | rate, n = 400 |
|---|---|---|---|
| (i) level 1 | 29 | 3.285×10⁻⁴ | 0.9975 |
| | 30 | 2.762×10⁻⁴ | 0.9775 |
| | 31 | 2.323×10⁻⁴ | 0.8950 |
| | 32 | 1.953×10⁻⁴ | 0.7800 |
| (ii) min over levels 2..5 | 10 | 8.839×10⁻² | 0.9975 |
| | 11 | 7.433×10⁻² | 0.9650 |
| | 12 | 6.250×10⁻² | 0.8925 |
| | 13 | 5.256×10⁻² | 0.7675 |

(ii)'s rate falls to a floor of 0.165, not α, as on the factor-2 grid; its level-1 rate stays at 0.0325–0.0400 at every point.

**What the rule, as then registered, selected:** (i) 2.762×10⁻⁴ (k = 30) and (ii) 7.433×10⁻² (k = 11). The amendment had expected (i) near 2.32×10⁻⁴ (k = 31).

### 2. The pooled per-level rates (Atlas `1014030`, `1014049`)

**Setup.** The 2026-09-28 follow-up's spy (fourth entry, §2) at the verdict's n = 400: the production runner, with every Test-B call's unadjusted per-level p-values recorded, the first n calls substrate (i) and the next n (ii). The probe asserts, on every run, that its level-1 count on (i) and its min-over-2..5 count on (ii) equal the runner's own rates; all 18 runs passed. Seeds 21–26, apart from the edge run's and the verdict's. Clone and interpreter as in §1, 12 cores per job, BLAS at one thread.
- `1014030` (2026-09-30 22:31–23:04): the pairs (i) k = 30 : (ii) k = 11, and (i) k = 31 : (ii) k = 12.
- `1014049` (2026-10-01): (i) k = 32 : (ii) k = 13, to bracket (i) on the same basis.

The probe's source, deployed at `/hpctmp/e1353371/s1_xor_levels/xor_levels_probe.py` (md5 `6f90c6dd…`), in full:

```python
"""Per-level rejection rates of §6.8.4's two substrates at one magnitude pair (measurement probe).

The 2026-09-28 follow-up's spy (docs/phase6_diagnostics.md 2026-09-28, fourth entry, §2) at the
verdict's n = 400: the production run_xor_ablation at its registered defaults, with every Test-B
call's unadjusted per-level p-values recorded. The first n calls are substrate (i), the next n (ii).
"""
import argparse, json, time
from unittest import mock
from gcpsig.controls.runners import xor_ablation as x

ap = argparse.ArgumentParser()
ap.add_argument("--p", type=float, required=True)
ap.add_argument("--rho", type=float, required=True)
ap.add_argument("--seed", type=int, required=True)
ap.add_argument("--n", type=int, default=400)
ap.add_argument("--out", required=True)
a = ap.parse_args()
calls = []
real = x.run_test_b_on_features
def spy(ev, bl, **k):
    r = real(ev, bl, **k)
    calls.append({int(l): float(p) for l, p in dict(r.level_p_values_unadjusted).items()})
    return r
t0 = time.time()
with mock.patch.object(x, "run_test_b_on_features", side_effect=spy):
    res = x.run_xor_ablation(c_phi=0.5, n_simulations=a.n, marginal_bias_p_offset=a.p, ar_rho=a.rho, seed=a.seed)
assert len(calls) == 2 * a.n, len(calls)
def counts(rows):
    levels = sorted(rows[0])
    per = {l: sum(r[l] < 0.05 for r in rows) for l in levels}
    per["min_2_to_L"] = sum(min(r[l] for l in levels if l >= 2) < 0.05 for r in rows)
    return per
out = {"p_offset": a.p, "ar_rho": a.rho, "seed": a.seed, "n": a.n,
       "i_counts": counts(calls[:a.n]), "ii_counts": counts(calls[a.n:]),
       "runner_i_rate": res.marginal_bias_level_1_rejection_rate,
       "runner_ii_rate": res.temporal_correlation_higher_levels_rejection_rate,
       "wall_s": round(time.time() - t0, 1)}
assert out["i_counts"][1] == round(out["runner_i_rate"] * a.n), "spy L1 on (i) must equal the runner's rate"
assert out["ii_counts"]["min_2_to_L"] == round(out["runner_ii_rate"] * a.n), "spy min on (ii) must equal the runner's"
open(a.out, "w").write(json.dumps(out, indent=1))
print(json.dumps(out))
```

**Rates of p < 0.05, pooled over the six seeds (n = 2,400 per substrate; standard errors 0.003–0.010):**

| (i) : (ii) | substrate | L1 | L2 | L3 | L4 | L5 | min L2–5 |
|---|---|---|---|---|---|---|---|
| k = 30 : 11 | (i) | 0.976 | 0.761 | 0.895 | 0.337 | 0.567 | 0.924 |
| | (ii) | 0.046 | 0.949 | 0.171 | 0.894 | 0.207 | 0.960 |
| k = 31 : 12 | (i) | 0.920 | 0.560 | 0.770 | 0.215 | 0.420 | 0.817 |
| | (ii) | 0.045 | 0.859 | 0.118 | 0.769 | 0.143 | 0.885 |
| k = 32 : 13 | (i) | 0.802 | 0.381 | 0.618 | 0.155 | 0.318 | 0.678 |
| | (ii) | 0.045 | 0.723 | 0.086 | 0.619 | 0.104 | 0.773 |

Per seed, (i)'s level-1 rate at k = 31 ran 0.905–0.935, and (ii)'s min-over-2..5 at k = 12 ran 0.845–0.923.

### 3. Reading

- **(i)'s edge is at k = 31.** Its pooled level-1 rate there is 0.920 (0.9204 ± 0.0055), and one step down, at k = 32, it is 0.802 (0.8021 ± 0.0081) — the bracket on one basis. The edge run's single draw read k = 31 at 0.8950, 358 of 400; at a true 0.920 a draw of 359 or fewer has probability **0.059** (exact binomial). *(Corrected 2026-10-23: 0.059 is at the pooled 0.9204; at 0.920 the same tail is 0.0625. The `scripts/` round, chunk 3, lens 6, F1.)* The rule stepped up one point on that draw.
- **(ii)'s edge is at k = 11**, on either basis: 0.960 there, 0.885 one step down. A fresh n = 400 draw at k = 12 would reach 0.90 with probability about **0.20**, so the single-draw rule was draw-sensitive on (ii) too. *(Added 2026-10-23, the `scripts/` round's chunk 3, lens 6's owed check: the six seeds' (ii) counts at k = 12, read from `/hpctmp/e1353371/s1_xor_levels/down_s21.json` to `down_s26.json` on Atlas, are 357, 358, 356, 338, 369 and 347 of 400. They spread more than six binomial draws should: dispersion χ² = 13.8 on 5 degrees of freedom, p = 0.017. The other three cells, (i) at k = 30 and 31 and (ii) at k = 11, are binomial (p = 0.61, 0.61 and 0.73). On the between-seed standard error, 0.0108, (ii)'s 0.885 sits 1.35 below 0.90, not the 2.2 the binomial 0.0065 gives, so the bracket is less resolved than "on either basis" reads. The rule reads the point estimate, so k = 11 stands; the cause of the spread is not established.)*
- **What a wrong-level pipeline does**, per n = 400 verdict (exact binomial at the pooled rate, against the 0.80 pass line):

| pipeline reads | at k = 30 : 11 | P(passes) | at k = 31 : 11 | P(passes) |
|---|---|---|---|---|
| (i) at level 1 (correct) | 0.976 | ≈ 1 | 0.920 | ≈ 1 |
| (i) at level 2 | 0.761 | 0.036 | 0.560 | ≈ 0 |
| (i) at level 3 | 0.895 | ≈ 1 | 0.770 | 0.082 |
| (i) smallest over levels 2..5 | 0.924 | ≈ 1 | 0.817 | 0.829 |
| (ii) smallest over levels 2..5 (correct) | 0.960 | ≈ 1 | 0.960 | ≈ 1 |
| (ii) at level 1 | 0.046 | ≈ 0 | 0.046 | ≈ 0 |

At k = 30 a level-3 reading of (i) passes, against §6.8 item 4's "sits near the 0.80 line", which was written for k = 31. At k = 31 the item's three statements hold as written.

### 4. What this does and does not establish

**It establishes** where each edge lies to within one grid step, on 2,400 simulations, and what each wrong-level reading does there.

**It does not establish:**
- **A rate for the verdict.** The verdict runs once, at `RNG_SEED`, at n = 400; the rates above are its expectation, not its outcome.
- **The rule's choice of basis.** The pooled basis was adopted after the edge run was seen (amendment 2026-10-01). It moves (i) one step toward a stricter check and leaves (ii) where it was.
- **Pipelines outside the table.** A pipeline that reads a level other than those listed, or that mislabels the substrates, is not measured here.

## 2026-10-01 (second entry) — the §6.8.4 production verdict at the registered magnitudes: pass

**Why.** Amendment 2026-10-01 registered §6.8.4's substrate magnitudes; the lock-in gate reads one §6.8.4 verdict at them and at the project seed. This records that verdict.

**Provenance.**
- `scripts/study1_xor_verdict.py` (added `bb28a2a`), Atlas job `1014059` from `scripts/hpc/calibration/study1_xor_verdict.pbs` (`5c56720`), in the clone `~/gcpsig-xorverdict` at `5c56720`, clean. The driver read the imported code's commit and a clean tree at start, and again before the write; the job checked `src/` and the driver against `bb28a2a`.
- The production `run_xor_ablation` at its registered defaults: bias offset 2.323×10⁻⁴, AR coefficient 7.433×10⁻², N = 30, 20 + 20 windows, T = 900 s, L = 5, τ_s = 3 s, B = 10,000, n = 400 per substrate, α = 0.05, the 0.80 pass rule, seed `RNG_SEED` (20260506), c = 0.5.
- `cnode-33-43-21`, 2026-10-01 01:45–02:17, 1,659 s, one process, peak 0.35 GB, exit 0.

**Result: PASS.**

| reading | rate (n = 400) | pooled expectation (2026-10-01) | pass line |
|---|---|---|---|
| (i) level 1 | **0.9175** | 0.920 | 0.80 |
| (ii) smallest over levels 2..5 | **0.9700** | 0.960 | 0.80 |
| (ii) level 1, reported, gating nothing | 0.0500 | 0.046 | — |

Both rates sit within one standard error of the pooled estimates (0.014 and 0.009 at n = 400). *(Corrected 2026-10-23: (i) sits within 0.2 standard errors; (ii), 0.970 against 0.960, sits 0.010 away, about 1.2 standard errors at the observed rate and about 1.0 at the pooled one. The agreement is ordinary; the sentence overstated it. The `scripts/` round, chunk 3, lens 6, F2.)*

**Read through the lock-in gate.** The verdict envelope names §6.8.4 and commit `5c56720`. The aggregator's config audit (`_audit_config_echoes`) passes on it with no failure, and its replicate floors raise nothing: every echoed value is the registered one, the magnitudes bit for bit. A passing §6.8.4 demotes nothing (§10).

**Where the verdict is.** `/hpctmp/e1353371/s1_xor_verdict/verdicts/xor_ablation.json` on Atlas, with a scratch copy locally. *(Corrected 2026-10-22: no local copy existed; the Atlas file was the only one, 3,032 bytes, md5 `328d004e83314a8e5ac73dd54232a7de`, on `/hpctmp`, which purges. The same day, at the owner's instruction, it was copied to `~/s1_xor_verdict/xor_ablation.json` on Atlas and to `results/s1_xor_verdict_2026-10-01/xor_ablation.json` locally (gitignored), each md5-verified; it reads 0.9175, 0.9700 and 0.0500, passed, at `5c56720`, as above. The `scripts/` round, chunk 3, K1.)* It is not committed: whether verdict files are committed at lock-in is the owner's open lock-in question.

**What this does not establish.**
- **A lock-in verdict.** Nothing yet ties the verdicts lock-in reads to one commit. If the runner's code changes before lock (the chunk-4 mutation campaign, `1014025`, mutates `xor_ablation.py`'s newest lines), this verdict is re-run at the lock-in commit.
- **Anything about real data.** Both substrates are synthetic; the check validates the level bookkeeping, not an effect.

## 2026-10-01 (third entry) — the era check across epochs, and the §7.6 tie-break after the persistence conjunct

**Why.** The `controls/runners/` chunk-5 invariants lens (review round 3) reported two measured behaviours, and the owner decided both on this evidence (amendment 2026-10-01, fourth entry):
- I1: the pre-committed era check's adoption rate on a clean archive, as the number of epochs grows;
- I2: a direction-free persistent profile reading *directional* under the adopted §7.6 rule.

I re-ran each measurement below myself, except where marked as the lens's.

### 1. The era check across epochs (I1)

**Oracle** (`k5r3/probes/p02_multiplicity_oracle.py`, md5 `9dc0d495…`). An exactly calibrated Test A gives p ~ U(0, 1), discretised as at B = 10,000; 200 per epoch; 20,000 epochs; seed 20261001. Each epoch is read by the two functions `run_era_check` composes (`ks_uniformity_test` at 0.05, `type_i_rate_check`). Per-epoch failure is **0.0924** (SE 0.0020): the K–S alone fails 0.0508, the rate conjunct alone 0.0464. The adoption probability when every epoch is exactly null is 1 − 0.9076^E:

| epochs E | 1 | 2 | 5 | 8 | 10 | 15 | 20 | 30 | 50 |
|---|---|---|---|---|---|---|---|---|---|
| P(adopt) | 0.092 | 0.176 | 0.384 | 0.540 | 0.621 | 0.766 | 0.856 | 0.945 | 0.992 |

**The real path** (`p02b_multiplicity_real.py`, md5 `cdf57200…`). 30 matched synthetic epochs (`synthetic_epoch_replicates`, every scale 1.0, so every epoch is exactly null), 200 replicates each, B = 499, through `run_era_check`. Geometry: 8 events, 2 baselines each, T = 30, 4 eggs, depth 4.
- At seed 101 on the round-3 code: 1 of 30 epochs failed, on the rate conjunct (17 of 200, binomial p 0.024), so the run adopts. The pooled rejection fraction was 0.0485.
- The lens's three seeds at `638d315`: all three adopted, 3 of 90 epochs failing.

**What a family-wise level costs** (`k5r3own/i1_power.py`, md5 `932bc29c…`). Test A's p-values lie in [0, 0.05) with probability τ, otherwise in [0.05, 1), the shape of the 2026-09-26 fourth entry's model; τ = 0.05 is calibrated. 4,000 epochs per τ; per-epoch failure:

| scheme | τ = 0.05 | 0.075 | 0.10 | 0.15 | 0.20 |
|---|---|---|---|---|---|
| unadjusted (each conjunct at 0.05) | 0.090 | 0.468 | 0.866 | 0.999 | 1.000 |
| Bonferroni, family 0.05, E = 5 | 0.006 | 0.129 | 0.547 | 0.987 | 1.000 |
| Bonferroni, family 0.05, E = 10 | 0.004 | 0.080 | 0.449 | 0.979 | 1.000 |

**Read.**
- At realistic epoch counts the unadjusted rule adopts the era-augmented match on a clean archive more often than not.
- A family-wise level would halve detection of one epoch at twice nominal Type-I.
- The owner kept the per-epoch rule and disclosed it. A false adoption tightens the §4.5 match and costs matched-pool size, not validity.

**Caveats.** The τ model is one shape of miscalibration, chosen because it is where Test A rejects; a miscalibration spread over the whole p-range is not measured here. The real-path run is at a tiny geometry and one seed.

### 2. The §7.6 tie-break after the persistence conjunct (I2)

**The defect.** `classify_level_locus` read "both regions" after the persistence conjunct. A profile in the 2026-08-24 level-share region with persistence share ≥ 0.5 and odd share ≥ 0.5 therefore read *directional*, where both verified rules read *neither*.

**The lens's single replicate** (`p08b_one.py`), re-run: within-egg AR(1) with φ = 0.02, replicate 4, 10 event windows against 20 baselines, through the real Test B (c = 0.5, τ_s = 3, T = 900, N = 30). Shares [0.633, 0.252, 0.118, 0.003, −0.006], odd share 0.882, π 0.879. The same result with π set to 0.49 reads neither.

**A random-sign push at 0.1σ** (`p08c_random_sign.py`, md5 `2653c087…`): 100 replicates, 10 against 20 windows, each window's sign an independent coin.

| rule | directional reads |
|---|---|
| tie-break on the adopted region (`638d315`) | 8 of 100 |
| tie-break on the level-share region (round 3) | 3 of 100 |
| the verified 5c82b21 rule | 3 of 100 |

The five moved reads all had the base region holding, π 0.54–0.81 and odd share 0.505–0.65. The lens also measured 18 against 13 at 0.05σ, and 26 against 23 at 0.0229σ.

**At production, from the records** of the persistence verification (Atlas array 1008810[], `~/s1_level_locus_persistence_verification/*.jsonl`):
- 14 cells, 2,800 replicates; md5 of the 14 files concatenated in name order `b68afa05…`.
- Each record was recounted under the round-3 rule, after checking that its recorded `base_correlation_region` and `directional_region` equal the cuts applied to its recorded shares.
- **0 of 2,800 replicates change locus.** The four directional reads of generator (ii) at ρ\* and the two of the mixed push at the ρ\* size all lie outside the base region, so amendment 2026-10-01 (second entry)'s disclosed counts, 4 of 198 and 2 of 157, are unchanged.

**What this does not establish.**
- A production rate for the random-sign push. Its 3–26% here are at 10 against 20 windows, and the owed run (`s1-level-locus-random-sign-push`) is what measures it.
- That the move costs no directional sensitivity. Under the round-3 rule, a base-region mixture with π ≥ 0.5 abstains instead of reading directional. The directional verification's gated cells all lay outside the base region (`docs/phase6_diagnostics.md` 2026-09-18), so its 200/200 stand, but its mixture cells were reported, not gated.

## 2026-10-01 (fourth entry) — the era check at small permutation groups; float ties at tiny groups; the block-restricted null against the pooled one

**Why.** The `controls/runners/` chunk-5 conformance lens (review round 6) found that the era check's K–S conjunct, which assumes continuous p-values, fails a calibrated Test A whose permutation group is small (F1). The owner set a group floor on this evidence (amendment 2026-10-01, fifth entry). The same round measured two neighbouring properties (F2, F3). I re-ran every measurement below, except where marked as the lens's.

### 1. Per-epoch failure by permutation-group size (F1)

G = C(n_events + n_baselines, n_events), the number of distinct labelings of a pseudo-event set (halved when the two sides are equal).

**Oracle** (`k5r6/probes/p01_ks_small_group_oracle.py`, md5 `ec79e90b…`):
- A calibrated Monte Carlo permutation test over G equally likely values, B = 10,000, 200 replicates per epoch, 2,000 epochs per row, read by `null_stream_rule`.
- Against it, randomised p-values (Habiger & Peña 2011), which are exactly uniform under the null.

| case | G | failure, ours | K–S alone | randomised p |
|---|---|---|---|---|
| lattice, G large | — | 0.0885 | 0.0430 | 0.0860 |
| 2 events, 2 baselines | 3 distinct | 1.0000 | 1.0000 | 0.0955 |
| 2, 3 | 10 | 0.9225 | 0.9225 | 0.0830 |
| 2, 4 | 15 | 0.4035 | 0.4035 | 0.0895 |
| 2, 6 | 28 | 0.1230 | 0.1215 | 0.0840 |
| 2, 10 | 66 | 0.0845 | 0.0635 | 0.0935 |
| 2, 20 | 231 | 0.0830 | 0.0555 | 0.0910 |

Near the edge (`p01b_threshold.py`, md5 `ca6cb7b6…`):

| G | 28 | 35 | 35 | 36 | 45 | 55 | 56 | 66 | 84 |
|---|---|---|---|---|---|---|---|---|---|
| failure | 0.135 | 0.095 | 0.103 | 0.092 | 0.083 | 0.064 | 0.063 | 0.073 | 0.072 |

**The real path** (`k5r6own/f1_real_path.py`, md5 `3b614e95…`):
- Exactly-null synthetic epochs (every scale 1.0), 2 events, 200 replicates per epoch, 60 epochs per row.
- Run through `run_era_check` at round 5's code, with Test A's feature entry, c = 0.5, depth 4, T = 30, 4 eggs.
- B = 999: the lattice is finer than every G here, and float ties are included.
- SE about 0.035 per row.

| baselines | 2 | 4 | 6 | 8 | 10 | 20 |
|---|---|---|---|---|---|---|
| G | 6 | 15 | 28 | 45 | 66 | 231 |
| epochs failing | 60/60 | 9/60 | 3/60 | 5/60 | 2/60 | 8/60 |

**At the registered B = 10,000** (`p02d_registered_b.py`, md5 `8fe550da…`): three exactly-null epochs of 2 events and 2 baselines, 200 replicates each, with `meets_floors` true. All three failed (K–S p 8e-8 to 2e-6), and the run adopted the match.

**Read.**
- The real path fails far more often than the rule's nominal ~0.09 only at G ≤ 15. From G = 28 it is at nominal within its noise.
- The oracle, a calibrated test with the continuous assumption broken by G alone, reaches nominal at G ≈ 36–45.
- 45 is the smallest G at which both are at nominal. It became the floor.
- A full §4.5 match gives G ≥ 231 even for a 2-event epoch, so the floor binds only on small epochs with matching shortfalls.

**Caveats.**
- The real path is at a tiny geometry, 60 epochs per row.
- The oracle's model, G equally likely values, is an idealisation. The real statistic's values are not equally likely, which is why the real path is milder at G = 15 (0.15 against 0.40).
- How often a real epoch lies below the floor depends on the unbuilt producer: whether its baselines are matched within the epoch or across the archive.

### 2. Float ties at tiny groups (F2, the lens's measurement, re-run)

`p04_float_ties_small_group.py` (md5 `44d9e830…`): 2 events against 2 baselines, null, B = 999, 200 replicates. Each is compared with a tolerant count of ties, scipy's 100 × eps relative tolerance.

| count | replicates below 0.30 | min p | p < 0.05 | K–S p |
|---|---|---|---|---|
| Phipson & Smyth as coded | 26 | 0.036 | 1 | 3.9e-6 |
| tolerant | 0 | 0.303 | 0 | 3.9e-21 |

- **89 of 200 replicates count the tie differently.** A re-drawn observed partition, or its label-swapped complement, equals the observed statistic in ℝ but not always in float.
- At the registered geometries the chance of re-drawing the observed partition is negligible.
- At the new floor (G ≥ 45) the real path above includes this effect and held its size. No code change; it is recorded in `permutation_test`'s Notes and left to an `mmd/` round.

### 3. The block-restricted null against the pooled one (F3)

`p05_block_null_exactness.py` (md5 `32372f95…`), at 1,000 replicates: 20 blocks of 4 + 1, toy 6-dimensional features, each block's members i.i.d. N(μ_i, s_i² I), B = 499.

| scenario | block Type-I | block K–S p | pooled Type-I | pooled mean p |
|---|---|---|---|---|
| homogeneous | 0.046 | 0.956 | 0.045 | 0.501 |
| block means N(0, 3²) | 0.053 | 0.657 | 0.000 | 0.986 |
| block scales 0.3–3 | 0.045 | 0.452 | 0.043 | 0.495 |

- The block null is exact under between-block heterogeneity, while the pooled null's p-values pile toward 1.
- The 2026-07-18 validation (in the 2026-07-10 entry) never separated the two; its era-local regime gave 0.030 against 0.030.
- Pinned at 150 replicates, B = 99, by `TestBlockRestrictedNullUnderBetweenBlockHeterogeneity`: block K–S p 0.38, mean 0.52; pooled mean 0.98.

### What this does not establish

- **How many real epochs fall below the floor.** That needs the producer and the archive's match counts.
- **The floor's behaviour at a production epoch's feature dimension and window length.** The real-path runs are at depth 4, T = 30, 4 eggs.
- **That 45 is a sharp edge.** It is the smallest value measured at nominal on both the oracle and the real path, with the real path's 60-epoch rows carrying an SE of about 0.035.

## 2026-10-01 (fifth entry) — anti-persistence under §7.6 and the lag reading; the lag reading's γ̂₁ gate is one-sided

**Why.** The `controls/runners/` chunk-5 linear lens (round 8, pass A, L3) found that §7.8-C2 called the lag reading's 1.96 "two-sided", while its bullets, and the code, gate γ̂₁ one-sided. Reading the row literally would build |γ̂₁|. The owner asked what anti-persistence should be read as. This entry is the measurement that answered, and it steered the decision (amendment 2026-10-01, sixth entry).

**Run** (`k5r8own/anti_persistence.py`, md5 `e95246f1…`):
- Within-egg AR(φ) event windows (`TemporalCorrelationGenerator`) against Binomial-null baselines, 40 events against 80 baselines, T = 900, N = 30.
- The real Test B: c = 0.5, τ_s = 3, B = 100. Six replicates per φ.

| φ | level-2 share | π̂ | odd share | level-share region | §7.6 locus | γ̂₁ | γ̂₂ | lag reading |
|---|---|---|---|---|---|---|---|---|
| −0.2 | 0.51–0.55 | 0.91–1.00 | ≈ 0 | 6/6 | neither 6/6 | −0.199 to −0.212 | +0.018 to +0.060 | unresolved 6/6 |
| −0.5 | 0.55–0.56 | 0.96–1.00 | ≈ 0 | 6/6 | neither 6/6 | −0.496 to −0.520 | +0.230 to +0.278 | unresolved 6/6 |
| +0.2 | 0.40–0.44 | 0.92–0.99 | ≈ 0 | 6/6 | neither 6/6 | +0.192 to +0.204 | +0.023 to +0.055 | decaying 6/6 |

**Read.**
- Anti-persistence is a third persistent mechanism. π reads |p|, so the conjunct removes it from the correlation locus just as it removes a push or positive AR.
- Under the one-sided gate it reads UNRESOLVED, although γ̂₁ is resolved far below zero.
- Its contrast d = γ̂₂ − γ̂₁/2 is positive (+0.12 to +0.16 at φ = −0.2). So a two-sided |γ̂₁| gate would read it FLAT, a window-long push, which is wrong. The conformance lens (round 6, F6) killed that mutant through `test_no_resolved_lag_one_excess_is_unresolved`.
- The owner kept the three labels: a γ̂₁ resolved below zero reads UNRESOLVED and is reported with its z.

**The fresh-cell labelled rate** (the linear lens's measurement, not re-run here):
- The one-sided gate caps it at P(Z > 1.96) = 0.025 with correct standard errors.
- Measured 0.0033 against a predicted 0.0028.
- A two-sided reading of γ̂₁ gives 0.0054.
- The lag verification's criterion-3 bound of 0.05 therefore fails only when the standard errors are under-reported by about 2×. It is pre-committed, disclosed and not re-cut.

**What this does not establish.**
- A rate at production geometry: 40 against 80 windows, six replicates per φ.
- That anti-persistence occurs in the archive. It is more plausibly a hardware artifact than the hypothesised effect, and the §6.9 battery, not this reading, is where such a mechanism is assessed.

## 2026-10-06 — §7.6's level-share cuts at lock: the check that replaces their recalibration

**Why.** The §7.6 reconciliation (2026-10-06). §7.6 called its level-share cuts "§9-calibrated (anchor-gated), not fixed", and §9.2(e) "the input that sets" them. Unlike every other anchor-gated value, they had no rule saying how (e) becomes a cut: the current 0.25 / 0.15 were chosen by judgment from the 2026-08-24 re-run, for headroom over the medians, and both pre-adoption verifications (1008732[], 1008810[]) ran at exactly those values. The owner fixed the cuts and replaced recalibration with a stated check at lock (amendment 2026-10-06). This entry measures the candidate checks.

**Data.** No new run; three existing records, all at the production geometry (450 events, 4,500 baselines), c = 0.5, τ_s = 3:
- `results/level_share_tail_2026-08-31/level_share_tail.json` (Atlas 994645): 400 per-replicate share vectors each for generator (ii) at ρ_w and 5·ρ_w, at c = 0.5 and c = 1;
- `results/level_locus_verification_2026-09-18/persistence_verdict.json` (Atlas 1008810[]): the level-share region's count per cell, including generator (ii) at ρ* = 4.11×10⁻⁴, the point §9.2(e) is computed at;
- the directional verification (1008732[]): median profiles of the direction-free cells.

**In-region rates (level 2 ≥ 0.25 ∧ level 5 ≤ 0.15, positive total), generator (ii):**

| cell | in region |
|---|---|
| ρ* | 187 of 198 live (94.4%; 95% Clopper–Pearson 90.3–97.2%) |
| ρ_w | 392 / 400 (98.0%); 199 / 200 and 198 / 200 in the two verifications |
| 5·ρ_w | 400 / 400 |
| ρ_w read at c = 1 | 0 / 400 (median level-2 share 0.047) |
| ρ_w under the pre-amendment cuts (level 2 ≥ 0.15 ∧ level 5 ≤ 0.05) | 247 / 400 (61.8%) |

**A median-only check is too weak.** The median profile of a 200-replicate lock run, by bootstrap from the 400 at ρ_w (20,000 resamples), sits at level 2 0.455–0.476 (SD 0.006) and level 5 at most 0.052 (SD 0.002). "Median inside the region" therefore passes in 100% of resamples at c = 0.5 and 0% at c = 1. But it also passes the pre-amendment cuts in 99.96% of resamples, though their level-5 bound sat on the level-5 median (0.043–0.050 against ≤ 0.05): the defect the 2026-08-24 re-derivation existed to fix.

**The adopted check: at least 80% of §9.2(e)'s 200 replicates at ρ* in the region (160 of 200).**
- A false failure at the measured 94.4% has probability 4×10⁻¹³, and at the rate's lower 95% bound (90.3%) 3.6×10⁻⁶.
- The pre-amendment cuts (61.8%) pass with probability 2×10⁻⁸, and (e) read at c = 1 cannot pass.
- At 85% the false failure rises to 0.65% at the lower bound; at 90% to 39%.

**What this does not establish.**
- The in-region rate at ρ* under the *lock* run's construction, which is the point of the check; the 94.4% is the 2026-09-18 construction's.
- Per-replicate shares at ρ*: the persistence verdict records counts, so the median bootstrap is at ρ_w, where the spread is smaller than at ρ*. The rate floor, not the median, carries the check, and its binomial risk above uses the ρ* rate itself.
- Anything about the persistence conjunct or the directional cut: the check reads the level-share region only, the part of §7.6 that was calibrated.

## 2026-10-10 — the confirmatory tree under the complete null: a positive outcome in 1.6% of replicates, 4.5% if "Phase 5 rejects" admits its marginal zone

**Why this was opened.** On 2026-10-09 the owner asked whether the reanalysis commits the ISIS-2 "star signs" error. The confirmatory core passed on structure:
- Test A is required for any rejection, and a clean one needs p < 0.005 and the §9.2 effect floor.
- §7.2 maps every combination of results to a verdict written in advance.
- The §12.1 ledger gates nothing.

The number a sceptic computes first had never been measured, though. With thirteen named outcomes and three routes to a positive one (Test A, Phase 4, Phase 5), how often does the tree report *something* when nothing is there? The owner asked for it. The reading was fixed in `scripts/study1_protocol_null_rate.py`'s docstring (`11df6a8`) before any replicate.

### Provenance

- **Code.** Script `scripts/study1_protocol_null_rate.py` at `11df6a8`; PBS `scripts/hpc/calibration/study1_protocol_null_rate.pbs` at `5ef2ba0`; clone `~/gcpsig-chance` at `5ef2ba0`.
- **Jobs.** Atlas array **1018987[0–3]**, nodes `cnode-33-43-52`, `-25` and `-39` (×2), started 2026-10-09 21:20 +08, 2.0–3.7 h each, all exit 0. 115 core-hours: 216 s a replicate, Test C included where it ran.
- **Replicates.** 1,920 at the §9 geometry: 450 event and 4,500 baseline windows, all binomial null (ρ = 0), N = 30, T = 900 s, τ_s = 3, depth 5, B = 10,000. Seed arm 21 under `RNG_SEED` via `_replicate_seed_seq`.
- **Values.** The provisional pre-lock values of job 990257 (2026-08-24): c = 0.5, §9.2 threshold 2.587×10⁻⁴, Test-C AUC floor 0.540, Phase-5 floor 2.239×10⁻³.
- **Instrument checks, all passed.**
  - In every subjob, the tiny-geometry check found two replicates equal to production `_run_replicate`, and Test B's per-level p equal to `run_test_b_on_features` on the same seed.
  - Each subjob's first production-geometry replicate equalled `_run_replicate` bit for bit (4 of 4).
- **Test C.** Production `run_test_c_on_features` ran 550 times: on replicates 0–479 unconditionally, and wherever Test A was marginal (86). Its label-permutation p is unbuilt (registry `s1-test-c-label-permutation`, absent). It is emulated by the 480 unconditional AUCs, leave-one-out, which under the complete null is the AUC's permutation distribution at a resolution of 1/480.
- **Phase 4 is not run here.** It is read from M2's and M4's `null_substrate` records, 9,900 stationary-null replicates each, paired by replicate index and combined under independence:
  - `results/phase4_combined_design_2026-10-07/null_substrate.json` (md5 `cecf3d11…`; registered `full.H.D` p and Outcome 5's Q);
  - `results/phase4_maxt_2026-10-09/m2/null_substrate.json` (md5 `38d94919…`; `minp53`, the design the 2026-10-10 §6.6 amendment adopts).
- **Local copies.** `results/study1_protocol_null_rate_2026-10-09/`, with `summary.json`.

### What it measured

**The tests, each under the complete null (1,920 replicates):**

| quantity | count | rate |
|---|---|---|
| Test A p < 0.05 | 95 | 0.049 |
| Test A p < 0.005 | 11 | 0.0057 |
| Test A clean rejection (and MMD² > 2.587×10⁻⁴) | 9 | 0.0047 |
| Test A marginal | 86 | 0.045 |
| Test B max-statistic p < 0.005 | 15 | 0.0078 |
| Phase-5 joint clean rejection / marginal | 10 / 81 | 0.0052 / 0.042 |

- **Test C's null AUC** has median 0.501, 95th percentile 0.532 and 99.5th 0.543. 4 of 480 exceed the 0.540 floor, so the floor sits just inside the 0.005 tail and binds little beyond the p.
- **Test B's null maximum** is spread across levels 1–5 in shares 0.21, 0.17, 0.17, 0.19 and 0.26. No level dominates it.

**The routes.** The 11 Phase-3 rejections (7 strong, 4 suggestive) are 9 clean Test As, plus 2 marginal Test As corroborated, one by a clean B and one by a clean C. The Bonferroni fallback for B gives the same 11, split 4 / 7.

| route | strict: Phase 5 relational = clean rejection | lenient: clean or marginal |
|---|---|---|
| Phase-3 rejection | 11 / 1,920 (0.0057) | 11 |
| Outcome 8 (Test A clean null ∧ Phase 5 relational) | 6 (0.0031) | 62 (0.032) |
| Phase-4 enrichment, adopted min-p · H · W | 72 / 9,900 (0.0073) | |
| Phase-4 enrichment, registered full · H · D | 89 / 9,900 (0.0090) | |
| enrichment or Outcome 5's Q > 18.42, adopted | 168 / 9,900 (0.017) | |

**Combined under independence:**

| | strict | lenient |
|---|---|---|
| **event-linked positive** (rejection, Outcome 8 or 13), adopted Phase 4 | **0.016** | 0.045 |
| event-linked positive, registered Phase 4 | 0.018 | 0.047 |
| any positive, Outcome 5 included, adopted | 0.026 | 0.054 |

*(Corrected 2026-10-23: the Phase-4 rows read M2's and M4's records on the calendar before
amendment 2026-10-10 (second entry) re-registered it, later that day. On the re-registered
calendar the same fields give 62 of 9,900 on the adopted route (`docs/phase4_diagnostics.md`
2026-10-21), and the arm on its fresh streams 82, so the adopted-route rows would read 0.015–0.017
strict and 0.044–0.046 lenient, inside the recorded interval; the registered route and Q were not
re-read. The amendment now lists this entry as unmeasured, by the owner's decision. The `scripts/`
round, chunk 4a, lens 2, C2.)*

**Production routing, paired with Phase-4 replicate r.** `assemble_base_outcome` on the non-rejections, strict reading:

| outcome | replicates |
|---|---|
| 2 | 1,450 |
| 11 | 422 |
| 5 | 18 |
| 13 | 13 |
| 8 | 6 |
| Phase-3 rejection | 11 |

The event-linked total is 30 / 1,920 = 0.0156 (Wilson 95% 0.011–0.022), matching the combination.
*(Corrected 2026-10-23: the split between Outcomes 2 and 11 is conditional on the run's default.
Test C ran only where A was marginal and on replicates 0–479, and an unrun C was read as a clean
null. That default is not inert, as the script said: beside a clean-null A it decides 2 against 11.
1,091 of the 1,450 replicates at Outcome 2 had no C; at the run C's marginal-or-clean rate (23 of
480) about 52 of them would read 11. One of the 4 suggestive rejections (r = 667) is also C's
default. No positive count moves, and neither do 0.016 and 0.045. The `scripts/` round, chunk 4a,
lens 2, C3.)*

*(Re-read 2026-11-06 under amendment 2026-11-06, the same records and Phase-4 fields through the
new route, strict reading: Outcome 2 1,312, Outcome 11 558, Outcome 5 18, Outcome 13 12, Outcome 8
6, §7.5 3, rejection 11. Of the 3, two are a clean Test C with Test A not rejecting, and one is the
enrichment beside a marginal Test A that Outcome 13 no longer takes, so the paired count reaches a
named event-linked outcome 29 times, not 30. The headline is a combination of rates and reads no
route: every rate, 0.016 and 0.045 are unchanged across all four readings. The split of 2 against
11 here still reads an unrun Test C as a clean null. The rate to use is in the 2026-11-06 entry.)*

*(Re-read again 2026-11-09 under amendment 2026-11-09, which reads Test C's tension cell on one
side: strict, Outcome 2 1,350 and Outcome 11 520, every other count as above. Rates and the
headline unchanged. The 2026-11-09 entry has the rate.)*

*(Re-read again 2026-11-12 under amendment 2026-11-12, which sends a clean Phase 5 beside a Test A
that neither rejects nor is null to §7.5. `summarise` was run on a scratch copy of the records, with
the same two Phase-4 records, and nothing was written to `results/`. Strict reading: Outcome 11 520
→ 517, §7.5 3 → 6, every other count as above. The three are r = 70 and 1801 (Test A
indeterminate) and r = 1722 (Test A marginal), none enriched and none above Q's band. A fourth
replicate with Test A weak and Phase 5 clean, r = 1551, is one of the suggestive confirmations
(Test A marginal, Test C clean at p = 0.002), so this rule does not reach it. Lenient reading,
which counts a marginal Phase 5 as a rejection and is not adopted: Outcome 11 516 → 490, §7.5 3 →
29. Rates, 0.016 and 0.045 unchanged. Phase 5 beside Outcome 2, which a Phase 5 short of a clean rejection does not block (the same amendment, which keeps that reading): of the 1,350 strict Outcome-2 replicates, Phase 5 is in the clean-null zone on 1,103, indeterminate on 196 and marginal on 51, and on 235, 53 and 10 of the 298 among r = 0–479, where Test C ran on every replicate.)*

*(Note 2026-11-13, amendment 2026-11-13: Test B's family-wise p is now single-step maxT on standardised level statistics. This entry's Test-B readings use the raw maximum (`p_maxstat`), and the records hold no permuted level values to re-read them, so its B zones are unmeasured under the amended procedure until the lock-in re-run.)*

*(Note 2026-11-19, amendment 2026-11-19: Test C's interval is now the permutation shift, read here on the stand-in null its p reads. Re-read with `summarise` on a scratch copy of the records, with the same two Phase-4 records, nothing written to `results/`. Two replicates leave Test C's tension cell and move from Outcome 11 to Outcome 2 in each reading. With max-statistic B, strict: 1,352 and 515; lenient: 1,301 and 488. With Bonferroni B, strict: 1,381 and 486; lenient: 1,330 and 459. Every other count, every rate and the 0.016 headline are unchanged. Of the 550 Test C runs, 16 have the interval wholly above 0.5, none of them at p ≥ 0.20.)*

### The reading

- **Headline, fixed before any replicate:** 0.016. The chat's "low single digits at most" holds. The tree's three primary routes each run near or under their nominal levels, and the event-linked total is under twice the largest of them.
- **The lenient reading nearly triples it.** A marginal Phase 5 (p < 0.05) beside a clean-null Test A routes to Outcome 8, "genuinely novel structure", in 62 replicates, not 6. Which reading is the protocol's? §7.4 says only "Phase 5 rejects". §7.2 zones Phase 5, but nothing maps its zone to the RELATIONAL / NULL input `assemble_base_outcome` takes (registry `s1-phase5-joint-rbf-es-floor`, consumer absent). That makes it a protocol question for the owner. It is reported, not decided here.
- **Test A's size.** It measured 0.049 at 0.05 and 0.0057 at 0.005, in line with the §6.8.3 Type-I record.

### What this does not establish

- **Phase 4's independence from the rest.** Positive association between the routes would lower the combination. Phase 4's null is the score-level stationary arm, not this run's windows.
- **Unbuilt pieces.**
  - Test C's p is emulated (above).
  - The MMD² event bootstrap is unbuilt, so p ≥ 0.20 reads as clean null. That can only add Outcome 8.
  - Test D, the §6.8.6 gate, the §7.6 locus and the §6.9 battery were not run. They only choose between positive outcomes: D fragile gives 3, the gate 7, the locus 1, 4, 6, 12 or §7.5.
- **Nuisance structure.** Only the complete null was run: no era, roster or weekday structure. That exposure is §6.8.5's, measured there. This entry measures chance alone.
- **The lock run's values.** Every threshold is provisional pre-lock; the lock run re-derives them.

### For the lock-in reminders

Test B's max-statistic domination trigger (§10; registry `s1-test-b-fwer-fallback`) does not fire under the complete null at this geometry. The §9 lock run still measures it on the tuning set.

## 2026-10-30 — §6.8.6's instrumental sliver chosen on integrity: a uniform effect survives it, a sliver-carried one does not, and near the floor the gate is noisy whatever chooses the sliver

**Why.** The `controls/` round, chunk 3, lens 1, K1. §6.8.6's instrumental trigger was the top *leverage* decile of the flagged tertile, and a uniform effect must survive the gate. Leverage on the Test-A statistic selects windows on the statistic. A first 20 replicates per ρ found a perfectly uniform effect falling below the floor on that subset, so the owner replaced it with the windows the §6.9.4 metrics rank worst, on condition that the design was measured first (amendment 2026-10-30, seventh entry). This is that measurement.

**Run.** `scripts/study1_genuineness_sliver.py`, locally on 9 workers, at `1df23aa`'s simulator: `windows` 200 replicates, 128 min, and `eggs` 20 replicates, 46 min. Seed tags `[20261030, 51, r]` and `[20261030, 52, r]`, fixed in the script before any replicate; none is a control stream. §9.2's geometry: 450 event windows against 4,500 baselines, N = 30, T = 900 s, τ_s = 3, L = 5, c = 0.5, the floor 2.5866×10⁻⁴. `_effect` equals `unbiased_mmd_squared_from_grams` to 1e-16, and the leave-one-out closed form equals direct removal. An earlier harness's four regenerated replicates matched its stored file on all 36 values.

- A replicate's arms share its baselines, which correlates arms within a replicate and not within an arm.
- An integrity sliver is independent of a uniform effect, so on a uniform arm a random draw of 15 windows is its law.
- A sliver arm places the effect in 15 windows and nowhere else, at the ρ given within them. `half` removes 8 of those 15 and 7 others, a metric that catches half of them.
- Years are 15 equal random groups. Baselines are not re-matched for a leave-out: on synthetic null windows the reduced set's baselines have the same law.

**Result: a uniform effect.** Each cell is the count below the floor among the replicates that cleared it.

| arm (n = 200) | ES_full median | cleared | integrity sliver | worst year | leverage, 15 | leverage, 45 | global decile |
|---|---|---|---|---|---|---|---|
| ρ\* | 2.32×10⁻⁴ | 92 | 8 of 92 | 38 of 92 | 78 of 92 | 92 of 92 | 92 of 92 |
| ρ_w | 4.06×10⁻⁴ | 163 | 5 of 163 | 28 of 163 | 83 of 163 | 153 of 163 | 162 of 163 |
| 1.5ρ_w | 1.04×10⁻³ | 200 | 0 of 200 | 0 of 200 | 0 of 200 | 37 of 200 | 126 of 200 |
| 2ρ_w | 1.75×10⁻³ | 200 | 0 of 200 | 0 of 200 | 0 of 200 | 0 of 200 | 3 of 200 |

- **The sliver's median ES ratio is 0.998–1.008 on every arm,** against 0.51 and 0.17 for leverage's 15 and 45 windows at ρ_w. Selection on the outcome was the whole of the collapse.
- **As a whole gate, on the sliver and the years:** at ρ_w 135 survive, 28 trigger and 37 are below the floor (`not_applicable`); at ρ\* 54, 38 and 108; at 1.5ρ_w and 2ρ_w, 200 survive. The eggs are not in these counts.
- **The null arm:** 121 of 200 have a negative ES_full, and 1 of 200 clears the floor.

**Result: an effect carried by the sliver.**

| arm (n = 200) | ES_full median | cleared | sliver removed: below the floor | half caught: below the floor |
|---|---|---|---|---|
| ρ = 30ρ_w in 15 windows | 4.96×10⁻⁴ | 187 | 186 of 187 | 162 of 187 |
| 60ρ_w | 2.47×10⁻³ | 200 | 198 of 200 | 17 of 200 |
| 120ρ_w | 1.47×10⁻² | 200 | 199 of 200 | 0 of 200 |
| ρ = 0.2 | 0.44 | 200 | 199 of 200 | 0 of 200 |
| ρ = 0.6 | 22.9 | 200 | 200 of 200 | 0 of 200 |

- **The trigger has power.** ES_full is positive on every arm at M = 450. The negative MMD² amendment 2026-07-29 measured for a window-concentrated effect was at 24 windows, and does not hold at this geometry.
- **The few misses are the null's own rate:** with the sliver gone what remains is null, which clears the floor about 1 time in 200.

**Result: the egg axis** (n = 20; the uniform arm leaves out all 30 eggs, a carrier arm the carrier and 5 others).

| arm | ES_full median | cleared | carrier removed: below the floor | an other egg below the floor |
|---|---|---|---|---|
| uniform at 2ρ_w | 1.94×10⁻³ | 20 | — | 0 of 20 |
| carrier, δ = 0.02 SD | 1.15×10⁻⁴ | 6 | 6 of 6 | 0 of 6 |
| δ = 0.05 | 7.47×10⁻⁴ | 20 | 20 of 20 | 1 of 20 |
| δ = 0.1 | 3.63×10⁻³ | 20 | 20 of 20 | 0 of 20 |
| δ = 0.2 | 1.41×10⁻² | 20 | 20 of 20 | 0 of 20 |
| δ = 0.5 | 8.84×10⁻² | 20 | 20 of 20 | 0 of 20 |

So δ = 0.1 clears the floor 14-fold, and it is the smallest of these at which the two halves of §6.8.6's sentence both held on every replicate, over the 5 of 29 other eggs this table reads. One full-roster replicate of the runner (carrier, r = 0) held on all 29. On the uniform arm a leave-out's ES is 0.93 of the full, the (28/29)² of a network one egg smaller, and the worst egg in 20 replicates 0.78.

**The control's cost, measured at `5125b85`.** One `validation_replicate` at the plan's defaults, one core, locally: 401.6 s (carrier, r = 0), 401.5 s (uniform, r = 0), 297.1 s and 256.7 s (uniform, r = 1, run twice). Peak RSS 439.7 MB and 442.7 MB on the two r = 1 runs. Over the run's 400, one arm each per replicate, that is 29–45 core-hours, and 5.3 GB on 12 workers. The 9-worker runs above cost 1.5–2× this per replicate under contention, so a shared node could reach 66–88 core-hours.

**What this does not establish.**
- **Real integrity metrics.** The metric here is either independent of the effect or tags its windows exactly. A real metric sits between, and `half` shows how quickly the trigger fades: at 60ρ_w, catching 8 of the 15 windows leaves enough effect above the floor that it fires 17 times in 200.
- **A concentrated effect in years.** Sliver arms are the only window-concentrated effect here.
- **The real N and M.** This is §6.8.7's geometry. Re-matched baselines are not run.
- **The egg rows at scale.** They are 20 replicates; the gate-validation reads 200.

## 2026-11-06 — §7.4's Outcomes 2 and 11 on the recorded null run: read as written, Outcome 2 takes 55% of a true null, not 76%

**Why.** The `controls/` round, chunk 3, lens 8 pass B, L1: the assembly read Outcomes 2 and 11 off the §7.2 verdict alone, where §7.4 writes zone conjuncts. The owner asked what each reading does before deciding. Amendment 2026-11-06 is the decision.

**Run.** A read-only pass over `results/study1_protocol_null_rate_2026-10-09/records/`, the 1,920 complete-null replicates of the 2026-10-10 entry, locally on 2026-11-06. No replicate was run and nothing was written to `results/`. The zones are `summarise`'s: the max-statistic B, the strict Phase 5, and Test C's p leave-one-out over the 480 unconditional AUCs. Phase 4 is not separated here (enrichment and anomalies read false), and the rows leave out rejections and Outcome 8.

Each reading is one rule:
- **As it stood:** Suggestive null gives 2, Inconclusive gives 11.
- **Literal §7.4:** all three clean null gives 2; all three marginal or indeterminate, the gap cell counted as indeterminate, gives 11; anything else gives §7.5.
- **The amendment:** `assemble_base_outcome`.

**Result.**

| replicates | reading | Outcome 2 | Outcome 11 | §7.5 |
|---|---|---|---|---|
| 0–479, C run on every one (475) | as it stood | 362 (76.2%) | 113 (23.8%) | 0 |
| | literal §7.4 | 260 (54.7%) | 28 (5.9%) | 187 (39.4%) |
| | the amendment | 260 (54.7%) | 213 (44.8%) | 2 (0.4%) |
| all 1,920, an unrun C read as clean null (1,903) | as it stood | 1,477 (77.6%) | 426 (22.4%) | 0 |
| | literal §7.4 | 1,334 (70.1%) | 46 (2.4%) | 523 (27.5%) |
| | the amendment | 1,334 (70.1%) | 567 (29.8%) | 2 (0.1%) |

**Use the first three rows.** Production runs Test C on everything, and the 1,370 replicates with no C flatter Outcome 2. The two §7.5 replicates are r = 318 and r = 403, each a clean Test C with Test B clean-null; Test A is clean-null on the first and indeterminate on the second.

*(The figures put to the owner before the decision differed slightly: 213 and 2 here read 214 and 1, and the literal row 22 and 193, on a p_c that was not leave-one-out and a literal rule that did not count the gap cell. The stated cost, about 45% against 24%, is unaffected.)*

**What keeps a true null out of Outcome 2.** 102 of the 362 Suggestive nulls (28.2%) are not all clean null. Taken alone:

| the one test short of clean null | replicates |
|---|---|
| Test C indeterminate (p 0.05–0.20) | 51 |
| Test C in the gap cell (p ≥ 0.20, its AUC interval excludes 0.5) | 41 |
| Test B indeterminate | 8 |
| two of them | 2 |

**The gap cell is not what its name says here.** Test C's interval is a fold interval over the five outer folds (`test_c._summary_ci`), and under this complete null it excluded 0.5 on 79 of 480 replicates, 16.5% against a nominal 5%. Of the 48 where p ≥ 0.20, 45 lie wholly *below* 0.5, an AUC under chance at a p above 0.74, which is no tension with a null in the direction this test looks. The 41 replicates above, 39 of them with the interval below 0.5, are 8.6 points of Outcome 11's 44.8. Read as clean nulls, Outcome 2 would take 301 (63.4%) and Outcome 11 172 (36.2%).

That is recorded and not acted on. §7.1 reads the interval two-sided as written, and §6.3 uses the same interval for its chance criterion. It is a question for the owner. *(Decided 2026-11-09: amendment 2026-11-09 reads Test C's cell on one side, and the interval is to be replaced on a measured comparison. The amendment row above is the two-sided reading; the 2026-11-09 entry gives the one-sided one.)*

**The re-read through production.** `scripts/study1_protocol_null_rate.py summarise` on a scratch directory holding a link to the records, with the 2026-10-10 entry's two Phase-4 records (md5 `cecf3d11…`, `38d94919…`), at the amendment's routing. Strict reading, max-statistic B: Outcome 2 1,312, Outcome 11 558, Outcome 5 18, Outcome 13 12, Outcome 8 6, §7.5 3, rejection 11. Under the lenient Phase 5 the same counts are 1,261, 554, 17, 12, 62, 3 and 11. With Bonferroni B, 1,341, 529, 18, 12, 6, 3 and 11 strict, and 1,290, 525, 17, 12, 62, 3 and 11 lenient. Every rate and combination row is equal to the recorded summary's across all four readings, and the headline stays 0.016.

*(Note 2026-11-12, amendment 2026-11-12: a clean Phase 5 beside a Test A that neither rejects nor is null now goes to §7.5, not Outcome 11. Three replicates here are that pattern: r = 70 and 1801 (Test A indeterminate) and r = 1722 (Test A marginal). In the table, r = 70 is the one in 0–479, so the amendment row reads 212 and 3. The all-1,920 amendment row reads 564 and 5. The production re-read at the current routing is in the 2026-10-10 entry's note of the same date.)*

*(Note 2026-11-13, amendment 2026-11-13: Test B's family-wise p is now single-step maxT on standardised level statistics. This entry's Test-B readings use the raw maximum (`p_maxstat`), and the records hold no permuted level values to re-read them, so its B zones are unmeasured under the amended procedure until the lock-in re-run.)*

### What this does not establish

- **Anything about a real effect.** This is one null run. Power under each reading was not measured. The routes of a rejection do not change, so power to reject does not either.
- **Tests A's and B's own gap cell.** The MMD² event bootstrap is unbuilt, so p ≥ 0.20 reads as clean null for both here. Once built, it can only send more replicates from Outcome 2 to Outcome 11, by an amount this run cannot say.
- **The lock run's values.** Every threshold and Test C's p are provisional or emulated, as in the 2026-10-10 entry.

## 2026-11-08 — §6.8.7's burst pilot: 95–116 core-seconds a replicate and 0.77 GB a task, so the full run is about 1,310 core-hours

**Why.** The burst-shape measurement (`docs/preregistration_design_notes.md` 2026-10-30) was sized from two recorded figures, 95 and 313 core-seconds a replicate, whose difference was never isolated. Its design runs a pilot first, and nothing else sizes the run.

**Run.** Atlas `1035462`, one 12-core pack on the parallel queue: `scripts/study1_burst_power.py task` over all 55 tasks at `REPLICATES=5`, through `scripts/hpc/calibration/study1_burst_power.pbs`. The clone `~/gcpsig-burst` was at `81c72d4`, whose `src/` and driver are `1a815b9`'s, and every record names that commit. It started 2026-11-08 at 14:17 +08, after 30 h in the queue, and took 47 min wall and 7.9 core-hours, exit 0. 55 records, no task failed. The records and the composed `burst_power.json` are on `/hpctmp/e1353371/s1_burst/pilot`, outside the repository.

**Result,** from each record's own `provenance` (one worker a task, BLAS on one thread):

| arm | core-seconds a replicate, min / median / max | peak RSS of a task |
|---|---|---|
| F | 95 / 99 / 102 | 0.77 GB |
| L | 96 / 102 / 106 | 0.77 GB |
| M | 98 / 102 / 106 | 0.77 GB |
| S | 96 / 102 / 105 | 0.77 GB |
| U | 106 / 116 / 116 | 0.77 GB |

**What it sizes.** The run is 2,200 tasks of 20 replicates, 8,800 replicates an arm. At each arm's maximum that is 4.71×10⁶ core-seconds, **1,308 core-hours**, against the design's 1,161–3,826; the design's lower recorded figure was the right one. Four packs of 24 cores run 23 waves of tasks of at most 39 min, about 15 h. A pack's 24 tasks at 0.77 GB peak are 18.5 GB, so the header's 32 GB for 24 cores holds the measured figure plus half again.

**The instrument.** `compose` read all 55 records at the one commit and wrote its curves. Five replicates a point carry no power, so none is read here. Arm F re-derives each replicate's clipped seconds, and the pilot found 0 to 2 of each replicate's 405,000 event seconds clipped at N = 30.

## 2026-11-09 — Test C's tension cell read on one side: a true null reads Outcome 2 63% of the time, Outcome 11 37%

**Why.** The 2026-11-06 entry found Test C's AUC interval under-covering, and the tension cell it fills keeping true nulls out of Outcome 2. The owner chose to read the cell on the side Test C's p tests, and to replace the interval on a measured comparison (amendment 2026-11-09). This entry is what the first half does.

**Run.** As the 2026-11-06 entry: a read-only pass over `results/study1_protocol_null_rate_2026-10-09/records/`, the zones `summarise` reads, Test C's p leave-one-out over the 480 unconditional AUCs, Phase 4 not separated. Only Test C's p ≥ 0.20 input differs between rows. Nothing was written to `results/`.

**Result,** replicates 0–479, where Test C ran on every one (475 after the 2 rejections and 3 Outcome-8 replicates):

| Test C's tension cell | Outcome 2 | Outcome 11 | §7.5 |
|---|---|---|---|
| two-sided, as it stood | 260 (54.7%) | 213 (44.8%) | 2 |
| the amendment: an interval wholly above 0.5 | 299 (62.9%) | 174 (36.6%) | 2 |
| for comparison, the interval ignored | 301 (63.4%) | 172 (36.2%) | 2 |

No §7.2 verdict differs between the rows: 365 suggestive nulls, 113 inconclusive, 1 strong rejection and 1 suggestive confirmation in each. The two replicates the amendment still keeps from Outcome 2 have intervals wholly above 0.5.

**The interval under the null**, replicates 0–479:
- AUC mean 0.5003, SD 0.0202 across replicates. The interval's median half-width is 0.0315, where 1.96 × 0.0202 = 0.0397.
- It contains 0.5 on 401 of 480, 83.5%. It excludes it below on 45 and above on 34, and the split is not lopsided.
- It covers the replicates' mean AUC on 83.8%.

**The re-read through production,** `summarise` on a scratch directory linking the records, with the 2026-10-10 entry's two Phase-4 records, at the amendment's routing:

| reading | Outcome 2 | Outcome 11 | Outcome 5 | Outcome 13 | Outcome 8 | §7.5 | rejection |
|---|---|---|---|---|---|---|---|
| max-statistic B, strict | 1,350 | 520 | 18 | 12 | 6 | 3 | 11 |
| max-statistic B, lenient | 1,299 | 516 | 17 | 12 | 62 | 3 | 11 |
| Bonferroni B, strict | 1,379 | 491 | 18 | 12 | 6 | 3 | 11 |
| Bonferroni B, lenient | 1,328 | 487 | 17 | 12 | 62 | 3 | 11 |

38 replicates move from Outcome 11 to Outcome 2 in each reading. Every rate and combination row equals the recorded summary's, and the headline stays 0.016.

*(Note 2026-11-12, amendment 2026-11-12: a clean Phase 5 beside a Test A that neither rejects nor is null now goes to §7.5, not Outcome 11. In the first table, r = 70 is that pattern (Test A and B indeterminate, Test C marginal, Phase 5 at p = 0.0033 above its floor). So each row reads one fewer Outcome 11 and 3 for §7.5: 212, 173 and 171. In the re-read, three replicates move, r = 70, 1722 and 1801. Strict: Outcome 11 517, §7.5 6 with max-statistic B, and 488 and 6 with Bonferroni. The lenient readings are not adopted; they move 26 replicates, giving 490 and 29, and 461 and 29. Every other count, every rate and the 0.016 headline are unchanged. Re-read with `summarise` on a scratch copy of the records, as above.)*

*(Note 2026-11-13, amendment 2026-11-13: Test B's family-wise p is now single-step maxT on standardised level statistics. This entry's Test-B readings use the raw maximum (`p_maxstat`), and the records hold no permuted level values to re-read them, so its B zones are unmeasured under the amended procedure until the lock-in re-run.)*

*(Note 2026-11-19, amendment 2026-11-19: with Test C's interval read off the permutations its p reads, the cell is empty, so the first table's third row, "the interval ignored", is the protocol's reading: 301 and 171 after the 2026-11-12 note. The re-read through production moves two replicates, as the 2026-10-10 entry's note of the same date gives. The figures above for the per-fold interval stay true of that interval.)*

### What this does not establish

- **The interval's coverage anywhere else.** 480 replicates at the §9.2 geometry under the complete null. Its coverage under an effect, and the replacement's, are the measured comparison the amendment owes.
- **The MMD² tests' cell.** Their bootstrap is unbuilt, so p ≥ 0.20 still reads as clean null for Tests A and B here.
- Everything the 2026-11-06 entry does not establish holds here too.

## 2026-11-10 — §6.8.7's burst-shape power: bursts of 60 s or more change neither crossing, a 3-s burst lowers Test A's to 0.69×, and Test 3's fluctuation is detected by Test A at 54 % with no mean shift

**Why.** §6.8.7's model-dependence disclosure: every power figure in the protocol is measured on injections uniform in time, and power against burst shapes "is measured before lock-in … and recorded as a dated diagnostic; it gates nothing" (amendment 2026-10-30, second and third entries). The design, the arms, the seed and the reporting rule were fixed before any code (`docs/preregistration_design_notes.md` 2026-10-30), and the run was sized by the pilot (2026-11-08 above).

**Run.** `scripts/study1_burst_power.py` at `81c72d4` (`src/` and driver identical to `1a815b9`), seed 2026103001, five arms on the registered 11-point grid at 800 replicates a point, 44,000 in all. §9's geometry: 450 event windows against 4,500 baselines, N = 30, T = 900 s, τ_s = 3, L = 5, c = 0.5, B = 10,000.
- **Atlas `1037037[0–3]`, 2026-11-09:** four 24-core packs, about 13 h each, 2,194 of the 2,200 tasks.
- **Six tasks refused at the end** (1817, 1854, 1856, 1857, 1908, 1910, all arm F, all on one node in pack 3). Each ran its replicates, then the driver's end check read git as `unknown` and refused to write a record that would not name its code. The clone was clean at `81c72d4`. The likely cause is 24 concurrent `git status` calls in one clone colliding on its index lock. The guard did its job. *(2026-11-12: probably not the index lock. Two refusals of the same kind in the Test C interval run recorded the commit unknown and the tree clean, so the status call answered and `git rev-parse HEAD`, which had 5 seconds, did not. That read now has 30 seconds; the 2026-11-12 entry.)*
- **Those six on the workstation, 2026-11-10,** by the owner's choice over waiting behind Study 2's jobs. Each ran from its own checkout at `81c72d4`, so no two shared an index. The job file's guards were applied by hand: the pin in history, `src/` and the driver equal to it, nothing untracked, `gcpsig` imported from the checkout. NumPy 2.4.6, SciPy 1.17.1 and scikit-learn 1.8.0 on both machines; Python 3.11.16 on Atlas and 3.11.15 here. About 64 min and 0.85 GB each. Their records name host `DESKTOP-F70A9CJ`.
- **Composed on Atlas's login node:** 2,200 records at one commit, `burst_power.json` md5 `639e5951…`, on `/hpctmp/e1353371/s1_burst/run`, outside the repository.

**Result: the 80 % crossings,** by the registered ρ\* rule, with the pointwise band from the Wilson bounds (a band, not a confidence interval for the crossing). Every curve is monotone.

| arm | Test A ρ\* (band) | ratio to U | Phase-5 ρ\* (band) | ratio to U |
|---|---|---|---|---|
| U, uniform (generator (ii)) | 4.20×10⁻⁴ (4.12–4.29) | 1 | 2.74×10⁻⁴ (2.65–2.95) | 1 |
| L, one 600-s burst | 4.19×10⁻⁴ (4.11–4.27) | 0.996 | 2.80×10⁻⁴ (2.68–3.01) | 1.021 |
| M, one 60-s burst | 4.12×10⁻⁴ (4.05–4.21) | 0.981 | 2.80×10⁻⁴ (2.68–3.01) | 1.021 |
| S, one 3-s burst | 2.91×10⁻⁴ (2.73–3.11) | **0.693** | 2.81×10⁻⁴ (2.68–3.02) | 1.025 |
| F, Test 3's fluctuation | 1.21×10⁻⁴ (1.07–1.36) | **0.287** | 2.70×10⁻⁴ (2.61–2.86) | 0.984 |

**Powers where they differ** (800 replicates, 95 % Wilson intervals; differences from U paired for L, M and S, unpaired for F):

| arm | ρ | Test A | Phase 5 |
|---|---|---|---|
| U | 1.42×10⁻⁵ (grid floor) | 0.051 (0.038–0.069) | 0.046 (0.034–0.063) |
| F | 1.42×10⁻⁵ | **0.542** (0.508–0.577) | 0.068 (0.052–0.087) |
| U | 4.26×10⁻⁵ (ξ₀) | 0.055 (0.041–0.073) | 0.061 (0.047–0.080) |
| F | 4.26×10⁻⁵ | **0.636** (0.602–0.669) | 0.068 (0.052–0.087) |
| U | 2.75×10⁻⁴ | 0.393 (0.359–0.427) | 0.802 (0.773–0.829) |
| S | 2.75×10⁻⁴ | 0.779 (0.749–0.806), +0.386 (SE 0.017) | 0.792 (0.763–0.819), −0.010 (SE 0.008) |

At ρ_w = 5.43×10⁻⁴ every arm's Test A is at 0.984 or above and its Phase 5 at 1.

### The reading

- **A burst carrying the mean for 60 s or longer costs nothing.** L and M sit within a few percent of U on both tests, inside the bands. Test 3's persistence figure is L's shape, so the disclosure's "uniform in time" condition does not flatter power for it.
- **A 3-s burst helps Test A and leaves Phase 5 alone.** Test A's crossing falls to 0.69 of uniform's. Phase 5's does not move.
- **Test A sees Test 3's fluctuation with no mean shift at all.** At the grid floor, where U's Test A rejects at its 5 % size, F's rejects 54 % of the time, and Phase 5 barely moves (0.068). F's per-window mean is ρ in expectation, with an SD of 3.69×10⁻⁴ about it (the design note), so most of what Test A detects at small ρ is the fluctuation, not the mean. Its crossing at 0.29× uniform's is mostly that.
- **The clip is negligible.** F clipped 69 to 227 of its seconds a point, over 800 replicates of 405,000 event seconds: 0.09 to 0.28 a replicate, as the design expected (0.2).
- **U is the uniform curve again, at another seed.** Its Test A crossing is 4.20×10⁻⁴ against the registered 4.11×10⁻⁴.

### What this does not establish

- **Whether Test 3 is real.** One statistic at Z = 2.22, its lag chosen after looking (the design note).
- **Any other shape:** several bursts a window, a window that misses its burst, Fig. 2's long tail.
- **Which coordinates carry F's detection.** It is not isolated here. The level-2/4 coordinates reading the per-second variance's excess and its lag-1 structure are the likely carriers, but that is a reading, not a measurement.
- **Power under the RBF kernel, Test B or Phase 4,** or at another N or T.
- **Anything about a gate.** None moves. ρ\*, c, the threshold and every gate stay as measured on generator (ii).

## 2026-11-12 — Test C's AUC interval: two candidates hold 95% under the null, and the permutation-shift interval leads on the rule

**Why.** Test C's per-fold t-interval contained 0.5 on 83.5% of 480 complete-null replicates (the 2026-11-09 entry), and amendment 2026-11-09 (decision 2) replaces it before lock, by a construction the owner chooses on a measured comparison. The four candidates, the two arms, the seed and the decision rule were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-09). This entry is that comparison's core tier. It moves no registered value.

**Run.** `scripts/study1_test_c_interval.py` at `2ef4906` (pin `d5fae41`), seed 2026110901, 1,000 replicates an arm, 200 tasks of 10. §9's geometry: 450 event windows against 4,500 baselines, N = 30, T = 900 s, τ_s = 3, L = 5, Test C's nested 5 × 5 CV once a replicate. Run on Atlas, Vanda's scheduler being down.
- **`1038567[]`, 2026-11-10:** did not launch; the node failed before the script ran.
- **`1039348[0–3]`, 2026-11-11:** 148 of the 200 tasks. Pack 0 died at launch on `cnode-33-43-20` again, exit −1 before the script ran, and took tasks 0–49 with it. Tasks 140 and 183 ran their replicates and were then refused by the driver's end check, which read the commit as `unknown` and the tree as clean. The 2026-11-10 entry took such a refusal for an index-lock collision between concurrent `git status` calls. These two records say otherwise: the status call answered, and it was `git rev-parse HEAD` that did not, inside its 5 seconds, with 24 tasks ending together on one shared clone. That read has 30 seconds since 2026-11-12 (`controls/runners/_verdict.py`).
- **`1039553`, 2026-11-12:** those 52 tasks in one 24-core pack pinned to `cnode-33-43-28`, 1 h 56 min, exit 0.
- **Composed on Atlas's login node:** 200 records at one commit, `intervals.json` md5 `fb34b257…`, on `/hpctmp/e1353371/s1_testc_interval`, outside the repository. 277 core-seconds a replicate, against the workstation's 176.

**Result.** The target is 0.5 under the null; under the effect it is each estimator's mean over the other effect replicates. Coverage with its 95% Wilson interval; misses are intervals wholly below and wholly above the target.

| candidate | null: covers 0.5 | misses below / above | effect: covers its target | misses below / above | median half-width, effect | wholly above 0.5, null | wholly above 0.5, effect |
|---|---|---|---|---|---|---|---|
| 1. per-fold t (Test C's own) | 0.845 (0.821–0.866) | 88 / 67 | 0.862 (0.839–0.882) | 75 / 63 | 0.0327 | 0.067 | 0.662 |
| 2. Nadeau–Bengio | **0.955** (0.940–0.966) | 27 / 18 | 0.958 (0.944–0.969) | 26 / 16 | 0.0491 | 0.018 | 0.394 |
| 3. DeLong on the pooled scores | 0.852 (0.829–0.873) | 79 / 69 | 0.855 (0.832–0.875) | 73 / 72 | 0.0279 | 0.069 | 0.767 |
| 4. permutation shift | **0.948** (0.932–0.960) | 26 / 26 | 0.949 (0.934–0.961) | 30 / 21 | 0.0384 | 0.026 | 0.611 |

The fold-mean AUC is 0.4997 under the null (SD 0.0198) and 0.5430 under the effect (SD 0.0195); the pooled AUC is 0.4991 and 0.5423. The effect arm's AUC SD is 0.983 of the null arm's, which candidate 4 assumes is near 1.

**The rule's reading.**
1. **Eligible** (null coverage within [0.94, 0.96]): Nadeau–Bengio at 0.955 and the permutation shift at 0.948. The per-fold t and DeLong are not: each covers 0.5 about 85% of the time, the under-coverage the 2026-11-09 entry found for the first.
2. **The leader:** the permutation shift. Its effect coverage is 0.949, 0.001 from 0.95, against Nadeau–Bengio's 0.958, 0.008 from it.
3. **No tie:** the two are not within 0.005, so width is not read.

**Reading it honestly.**
- **Coverage does not separate the two eligible candidates.** Their Wilson intervals overlap in both arms. The rule reads point estimates, as it was written to.
- **Width does.** The permutation shift's interval is 22% narrower, and at ρ\* it lies wholly above 0.5 in 61.1% of replicates against Nadeau–Bengio's 39.4%. That is the share of true effects the §7.1 reading would call resolved.
- **Candidate 4's null coverage is near 95% by construction here.** The null arm's AUCs stand in for each replicate's own label permutations. Its effect coverage is the informative number, and it holds.

**What it sets in motion.** The design's tier 2 applies when candidate 4 leads: 100 effect replicates with 1,000 label permutations each, so that its interval reads each replicate's own null. That is about 4,900 core-hours and is budgeted before it runs. It has not run. The choice of interval is the owner's, as its own amendment, and a choice against the rule is stated as one.

**What it does not establish.**
- Coverage at any other ρ, geometry or depth.
- The real archive's AUC distribution.
- For candidate 4, the difference between each replicate's own permutation null and the across-replicate null standing in for it, which tier 2 measures.

## 2026-11-14 — the 17-event replication set's power: Test A rejects 9.8% of the time at ρ_w and reaches 80% near four times it; §7.3 would read it as confirming in 3–8% of replicates there

**Why.** §4.3 holds 2015 out as the replication set: 17 accepted events on the pinned registry, against 448 in the main set (amendment 2026-11-14). §7.3 reads it one way. A strong rejection on the main set stands only if the replication set reaches at least suggestive confirmation, and a null or inconclusive main is reopened if it does. §4.3's asymmetry note (2026-07-29) says a quiet replication set "may simply lack power". No recorded measurement said how much it has. The owner asked for one on 2026-11-14. It gates nothing and moves no registered value.

**The design, fixed in the driver before any replicate** (`scripts/study1_replication_power.py`, commit `218adb7`). The §6.8.7 synthetic set through `event_set_calibration`'s own replicate, at the replication set's size: 17 event windows against 170 baselines, T = 900 s, τ_s = 3, L = 5, c = 0.5, B = 10,000, generator (ii) uniform in the window, seed 2026111401.
- **R**, N = 30 eggs: the null (1,900 replicates), the main set's recorded 80% point ρ\* = 4.114×10⁻⁴ (800), and 1, 2, 3, 4, 5, 6 and 8 times ρ_w(30, 900 s) = 5.429×10⁻⁴ (800 each).
- **E10 and E65**, N = 10 and 65 eggs, at 2 and 4 times their own ρ_w(N, 900 s), 400 replicates each, Test A only.
- **Beside a marginal Test A** (R only), the replicate's features are re-derived from its seeds, checked to reproduce its Test A p and MMD² exactly, and given to production Test B on Test A's permutation seed. Unless B is a clean rejection they go to Test C's nested 5 × 5 AUC at the full signature too. Elsewhere neither test can change what §7.3 reads.
- **The reading:** production `zone_of`, `combined_verdict` with Test D robust, and `final_verdict`, at the provisional values of the 2026-08-24 entry above (threshold 2.587×10⁻⁴, AUC floor 0.540). "Confirms" means the replication verdict is at least suggestive confirmation.
- **Test C's label-permutation p is not run.** It is 10,000 nested cross-validations a replicate, about ten core-hours at this size (3.5 s a permutation, timed once). "Confirms" is therefore a bracket. *Lower:* Test C is never a clean rejection. *Upper:* it is one wherever its AUC exceeds the floor.
- 17 events at ten baselines each is the most the replication set can hold: §4.2's bar and §4.5's matching only remove.

**Run.** The workstation (`DESKTOP-F70A9CJ`), 2026-11-14, 10:54 to 15:16 UTC, eight tasks at a time from a clone pinned at `218adb7`, with `gcpsig` imported from it. Atlas was reachable, with 17 of the project's subjobs already queued there. 198 tasks, 9,900 replicates, 33.0 core-hours, 0.27 GB a task at peak. Python 3.11.15, NumPy 2.4.6, SciPy 1.17.1, scikit-learn 1.8.0. All 198 records name the one commit, and none was refused. The composed table is `results/study1_replication_power_2026-11-14/replication_power.json`, md5 `7a0c0182…`, outside the repository.

**Result: Test A** (95% Wilson intervals).

| ρ | × ρ_w | n | power, α = 0.05 | p < 0.005 | p ≥ 0.20 |
|---|---|---|---|---|---|
| 0 (the null) | 0 | 1,900 | 0.054 (0.045–0.065) | 0.004 (0.002–0.008) | 0.795 (0.776–0.812) |
| 4.114×10⁻⁴ (the main set's ρ\*) | 0.76 | 800 | 0.071 (0.055–0.091) | 0.015 (0.009–0.026) | 0.730 (0.698–0.760) |
| 5.429×10⁻⁴ (ρ_w) | 1 | 800 | **0.098** (0.079–0.120) | **0.021** (0.013–0.034) | 0.720 (0.688–0.750) |
| 1.086×10⁻³ | 2 | 800 | 0.230 (0.202–0.260) | 0.050 (0.037–0.067) | 0.446 (0.412–0.481) |
| 1.629×10⁻³ | 3 | 800 | 0.560 (0.525–0.594) | 0.181 (0.156–0.209) | 0.163 (0.139–0.190) |
| 2.172×10⁻³ | 4 | 800 | 0.850 (0.824–0.873) | 0.512 (0.478–0.547) | 0.031 (0.021–0.046) |
| 2.715×10⁻³ | 5 | 800 | 0.974 (0.960–0.983) | 0.801 (0.772–0.827) | 0.003 (0.001–0.009) |
| 3.258×10⁻³ | 6 | 800 | 0.995 (0.987–0.998) | 0.949 (0.931–0.962) | 0 (0–0.005) |
| 4.343×10⁻³ | 8 | 800 | 1.000 (0.995–1) | 0.999 (0.993–1) | 0 (0–0.005) |

Every replicate at p < 0.005 is a clean rejection. The smallest MMD² among them is 5.55×10⁻³, 21 times the provisional threshold, so at this size the effect floor never binds.

**Result: what §7.3 would read,** Test D taken robust.

| × ρ_w | n | Test A marginal | Test B clean beside it | AUC > 0.540 beside it, B not clean | confirms, lower | confirms, upper |
|---|---|---|---|---|---|---|
| 0 | 1,900 | 96 | 9 | 59 | 0.008 (0.005–0.014) | 0.039 (0.032–0.049) |
| 0.76 | 800 | 45 | 8 | 27 | 0.025 (0.016–0.038) | 0.059 (0.044–0.077) |
| 1 | 800 | 61 | 9 | 36 | **0.033** (0.022–0.047) | **0.077** (0.061–0.098) |
| 2 | 800 | 144 | 30 | 89 | 0.087 (0.070–0.109) | 0.199 (0.173–0.228) |
| 3 | 800 | 303 | 102 | 179 | 0.309 (0.278–0.342) | 0.532 (0.498–0.567) |
| 4 | 800 | 270 | 121 | 146 | 0.664 (0.630–0.696) | 0.846 (0.820–0.870) |
| 5 | 800 | 138 | 76 | 62 | 0.896 (0.873–0.916) | 0.974 (0.960–0.983) |
| 6 | 800 | 37 | 25 | 12 | 0.980 (0.968–0.988) | 0.995 (0.987–0.998) |
| 8 | 800 | 1 | 1 | 0 | 1.000 (0.995–1) | 1.000 (0.995–1) |

**The 80% crossings,** by the registered ρ\* rule on R's positive points, in units of ρ_w, with the pointwise band from the Wilson bounds (a band, not a confidence interval for the crossing).

| reading | reaches 0.80 at | band |
|---|---|---|
| Test A power, α = 0.05 | 3.81 × ρ_w (2.07×10⁻³) | 3.71–3.91 |
| confirms, upper | 3.83 × | 3.74–3.93 |
| confirms, lower | 4.56 × | 4.45–4.67 |
| Test A clean rejection | 5.00 × | 4.89–5.16 |

**The egg count** (400 replicates a point; differences from R at the same multiple, unpaired).

| N | × ρ_w(N) | ρ | power, α = 0.05 | Δ from N = 30 (SE) | p < 0.005 | Δ from N = 30 (SE) |
|---|---|---|---|---|---|---|
| 10 | 2 | 3.499×10⁻³ | 0.255 (0.215–0.300) | +0.025 (0.026) | 0.048 (0.031–0.073) | −0.003 (0.013) |
| 10 | 4 | 6.998×10⁻³ | 0.877 (0.842–0.906) | +0.027 (0.021) | 0.510 (0.461–0.559) | −0.002 (0.031) |
| 65 | 2 | 4.920×10⁻⁴ | 0.228 (0.189–0.271) | −0.003 (0.026) | 0.050 (0.033–0.076) | +0.000 (0.013) |
| 65 | 4 | 9.841×10⁻⁴ | 0.840 (0.801–0.873) | −0.010 (0.022) | 0.527 (0.479–0.576) | +0.015 (0.031) |

### The reading

- **At the claimed effect the replication set is close to blind.** ρ_w is the per-window correlation that gives the GCP's Z₀ = 0.334 an event. There Test A rejects at α = 0.05 in 9.8% of replicates, against 5.4% under the null, and reaches p < 0.005 in 2.1%. At the main set's 450 events the same injection is detected in every replicate of the 2026-08-24 curve.
- **80% power needs about four times the claimed effect.** The crossing is 3.81 × ρ_w (band 3.71–3.91), and a clean rejection's is 5.00 ×.
- **The detectable correlation scales as 1/√M.** The main set's ρ\* times √(450/17) is 3.90 × ρ_w, and the measured crossing is 3.81 ×. The main set's curve predicts the replication set's from the event count alone. *(The estimate given to the owner before the run, from this scaling and a normal approximation, was 80% at 3.9 × ρ_w, with 16% power at ρ_w and 3% at p < 0.005. The last two were too high.)*
- **On a real effect of the claimed size, §7.3's downgrade would fire 92 to 97 times in 100.** A strong rejection on the main set stands only beside a replication verdict of at least suggestive confirmation. At ρ_w the replication set reaches one in 3.3% of replicates on the lower reading and 7.7% on the upper. A fragile Test D can only take confirmations away.
- **With nothing there, it reaches one in 0.8% to 3.9%.** That is how often §7.3 would reopen a null or inconclusive main on a null replication set. The lower figure is two routes of about equal size: Test A clean (7 of 1,900) and Test A marginal beside a clean Test B (9).
- **So the confirmation rate moves from 0.8% under the null to 3.3% at the claimed effect** on the lower reading, and from 3.9% to 7.7% on the upper. The rule's outcome barely depends on whether the effect is there.
- **The upper reading is loose, and the AUC floor is why.** Under the null, 87 marginal Test A's have a Test B that is not clean, and Test C's AUC exceeds 0.540 beside 59 of them. With 17 events the nested-CV AUC is too noisy for a floor calibrated at 450 to mean much. Test C's clean rejection also needs its label-permutation p below 0.005, which was not run, so the true rate lies nearer the lower reading.
- **The egg count does not matter in units of ρ_w.** At N = 10 and N = 65 the powers at 2 and 4 times their own ρ_w are within 1.3 standard errors of N = 30's. What a smaller network changes is ρ_w itself: the same per-event Z₀ needs a larger correlation among fewer eggs.

### Checks

- **Size.** 103 of 1,900 null replicates reject at 0.05: 0.054 (0.045–0.065).
- **The records reproduce.** Three recorded replicates of the 4 × point, recomputed in a fresh process, give the recorded p and MMD² exactly.
- **The replicates behave as independent draws.** Rejection counts by block of 50, within each arm and point, against the binomial: χ² = 171.7 on 170 degrees of freedom, p = 0.45. No first block stands out.
- **The driver.** 74 tests, with the curve runner and production's Test C entry as oracles and §7.2's table worked by hand for the reading. A throwaway pass of 52 textual mutants was all killed, with the unmutated control passing. A 4-replicate pilot of every point ran through the pinned clone before the run, for timing; its records are in no composition.

### A discrepancy, followed up before this was recorded

The grid was placed from a throwaway 66-replicate scoping run under another seed (987654321), before the driver existed. At 4 × ρ_w it read a power of 0.652, 43 of 66. The run reads 0.850, and under that rate such a block has probability 5×10⁻⁵.

- **The code is the same and deterministic.** The scoping run's 66 replicates, re-run from the pinned clone, read 0.652 again. Between its commit (`053a745`) and the run's, `src/` changed only in `supervised/phase3/run.py` and `supervised/test_d.py`, which the replicate does not read.
- **That seed's later replicates agree with the run.** Extended to 396, its six blocks of 66 read 0.652, 0.788, 0.803, 0.879, 0.818 and 0.833: 315 of 396, 0.795 (0.753–0.832).
- **The two seeds' 4 × points differ by 0.055, standard error 0.024.**
- **The run's own blocks show no such spread** (the χ² above).

The reading: the scoping run's first block was a low draw, about 3×10⁻⁴ under the pooled rate of 0.832, noticed because it was the outlier among the points looked at. Nothing further explains it. If the 4 × point were 0.795, the power crossing would be 4.02 × ρ_w and not 3.81, which is why the crossing is quoted as "about four times".

### What this does not establish

- **Test C's zone.** Its label-permutation p was not run, and the bracket's upper end ignores it.
- **Test D.** It is not simulated. A fragile Test D caps the replication verdict at fragile signal, which §7.3 does not read as confirmation, so both confirmation rates are upper bounds in that respect.
- **2015 itself.** The real set's egg count, missing data and within-2015 baseline pool are not known here. Fewer than 17 events or 170 baselines can only lower power, and the real N decides ρ_w.
- **Any other effect shape.** This is generator (ii), uniform in the window. The burst and fluctuation shapes of the 2026-11-10 entry were not run at this size.
- **The RBF kernel, another T or L, Phase 4 or Phase 5** at this size.
- **The locked values.** c, the threshold and the AUC floor are the provisional ones. The threshold does not bind here below 5.5×10⁻³; c and the AUC floor do matter.
- **Whether §7.3 should change.** That is the owner's decision. This entry records what the rule does at 17 events.

## 2026-11-16 — the tree-under-effect pilot: 1,150 core-seconds a replicate that runs Test D and 1.93 GB a task, so the full run is at most 1,280 core-hours

**Why.** The confirmatory tree's false-positive rate is measured (2026-10-10 above). Its power is not: every power gate reads one test at α = 0.05, and Test D (§6.4) and the genuineness gate (§6.8.6) have never been run on an effect. The owner asked on 2026-11-15 whether sound rules of the protocol fail to fire at the GCP's scale, approved a design of ten cells of 400 replicates, and chose Vanda. The design and its reading are fixed in `scripts/study1_tree_power.py`'s docstring (`c24d686`) before any replicate. This entry is the pilot that sized the run. The result will have an entry of its own.

**Run.** Vanda `1560785`, one 10-core job on `personal-e1353371`: `scripts/study1_tree_power.py task` over the 10 tasks of the pilot plan, five replicates in each of the ten cells, through `scripts/hpc/calibration/study1_tree_power_vanda.pbs`. The clone `~/gcpsig-tree` was at `b04894f`, whose `src/` and driver are `c24d686`'s, and every record names `b04894f`. It started 2026-11-16 at about 02:55 +08 on node CN-148 and ended at 04:13 +08, exit 0. Ten records, no task failed. The records and the composed `pilot.json` are in `~/tree_power_pilot` on Vanda, outside the repository.

**Result,** from each replicate's own timing (process time, one worker a task, BLAS on one thread) and each record's `provenance`:

| piece | run on | core-seconds a replicate, mean by cell | largest |
|---|---|---|---|
| base contrast: the draws, Tests A and B, Phase 5 | every replicate | 79–85 | 90 |
| Test D, 12 contrasts with their own baselines | Test A's p < 0.05 | 775–787 | 836 |
| the §6.8.6 gate over its full roster, 30 eggs included | the same | 138–140 | 143 |
| the §7.6 locus | the same | 14–16 | 18 |
| Test C's AUC | where the design runs it | 112–134 | 154 |

- A replicate that runs everything costs 1,120 to 1,153 core-seconds by cell. One that does not reject costs about 200, Test C included.
- A five-replicate task took 1.56 to 1.61 h of wall where Test A rejected throughout, and 0.28 h where it never did.
- Peak RSS of a task: 1.93 GB with Test D, 1.10 GB without.
- One production replicate timed on the workstation before submission read 1,657 core-seconds and 2.0 GB, so Vanda's cores are about 1.4 times faster on this load.

**What it sizes.** The full plan is 800 tasks of five replicates, 4,000 replicates. With every replicate running everything that is 4.61×10⁶ core-seconds, **1,281 core-hours**, against the 1,900 expected and 2,350 allowed when the run was sized from recorded figures on 2026-11-15. A pack holds its node until its longest task ends, so the charge is by pack: eleven packs of 72 tasks and a last one of 8, which takes 8 cores. The job file's walltime is 4 h, 2.5 times the longest task, and 72 tasks at the peak are 139 GB of the 240 GB it asks for.

**Submitted.** The full run went to Vanda on 2026-11-16 at about 09:10 +08, on `personal-e1353371` by the owner's choice: array `1561608[0-10]` and job `1561609` for the last pack, from `~/tree_power` with the job file as committed at `aba126d`. Six packs started at once, the per-user cap, and each named `b04894f` on its node.

**The instrument.** `compose` read all ten records at the one commit, held the null cell's Test A to its level and wrote every cell's shares. Five replicates a cell carry no power, so no share is read here. Before submission the driver's 63 tests passed and 21 planted faults at its call sites were each caught after an unmutated control.

**What this does not establish.**
- **Any rate.** The pilot measures cost and memory.
- **The cost of a full node.** The pilot ran 10 tasks on a node. Seventy-two together may run slower, which the walltime allows for by a factor of 2.5.
- **The balance.** `amgr` could not be read on 2026-11-16; the last reading was 7,018.5 CPU-hours on 2026-11-13.

## 2026-11-16 (second entry) — the confirmatory tree under a true effect: no positive verdict in 400 replicates on §6.8.7's own anchor at once or twice ρ_w, 15% for ρ_w held at every second Test D reads, 92% at 1.5 times it

**Why.** The entry above. The ten cells and the reading are fixed in `scripts/study1_tree_power.py`'s docstring (`c24d686`) before any replicate. This entry is the result.

**Run.** Vanda array `1561608[0-10]` and job `1561609` on `personal-e1353371`: the 800 tasks of the full plan, five replicates each, 400 a cell, through `scripts/hpc/calibration/study1_tree_power_vanda.pbs` as committed at `aba126d`. The clone `~/gcpsig-tree` was at `b04894f`, whose `src/` and driver are `c24d686`'s, and every record names `b04894f`. The first six packs started 2026-11-16 at 09:02 +08 and the last ended at 12:39 +08, on seven nodes, every pack exit 0. 800 records, no task failed.

- Seed 2026111501. Plan sha256 `6e348a8a…`, design digest `4a95e79c…`, composed `tree.json` sha256 `2870fa06…`.
- Cost: 1,032 core-hours of process time and 1,315 charged, since a pack holds its node until its longest task ends. The longest task took 1.84 h and the largest peak RSS was 1.94 GB. With 72 tasks on a node a replicate that runs everything cost about 1,300 core-seconds, against the pilot's 1,150 with ten.
- The records, the plan and `tree.json` are in `results/study1_tree_power_2026-11-16/`, outside the repository, and in `~/tree_power` on Vanda.

**Result: the §7.2 verdict, with Test D as run.** Counts of 400. A positive verdict is a strong rejection or a suggestive confirmation.

| cell | the effect | Test A p < 0.05 | Test A clean rejection | Test D robust, of the rejections | fragile signal | positive verdict | its 95% Wilson interval |
|---|---|---|---|---|---|---|---|
| `null` | none | 18 | 2 | 0 of 18 | 2 | 0 | [0.000, 0.010] |
| `window_1` | ρ_w in the analysed 900 s and nowhere else | 394 | 335 | 0 of 394 | 362 | 0 | [0.000, 0.010] |
| `window_2` | 2 ρ_w there | 400 | 400 | 0 of 400 | 400 | 0 | [0.000, 0.010] |
| `event_1` | the claimed per-event total over the registered seconds | 40 | 1 | 0 of 40 | 1 | 0 | [0.000, 0.010] |
| `event_2` | twice that total | 146 | 37 | 0 of 146 | 44 | 0 | [0.000, 0.010] |
| `event_4` | four times it | 394 | 321 | 4 of 394 | 342 | 4 | [0.004, 0.025] |
| `span_1` | ρ_w at every second of the 4,500 s Test D reads | 387 | 322 | 61 of 387 | 292 | 61 | [0.121, 0.191] |
| `span_1.5` | 1.5 ρ_w there | 400 | 400 | 369 of 400 | 31 | 369 | [0.892, 0.945] |
| `span_2` | 2 ρ_w there | 400 | 400 | 400 of 400 | 0 | 400 | [0.990, 1.000] |
| `span_3` | 3 ρ_w there | 400 | 400 | 400 of 400 | 0 | 400 | [0.990, 1.000] |

- Every positive verdict was a strong rejection.
- Three cells reach the 0.80 target: `span_1.5`, `span_2` and `span_3`.
- On §6.8.7's anchor as it is defined, the whole per-event Z₀ inside the analysed window, Test A rejects in 394 of 400 replicates and the verdict is the fragile signal in 362, no rejection in 38 and positive in none. At twice the size it is the fragile signal in all 400.

**Result: Test D by perturbation.** The share of Test A's rejections whose p leaves its §7.1 band.

| perturbation | `window_1` | `window_2` | `event_4` | `span_1` | `span_1.5` |
|---|---|---|---|---|---|
| start −1,800 s | 0.995 | 0.993 | 0.693 | 0.271 | 0 |
| start −900 s | 0.995 | 0.995 | 0.525 | 0.248 | 0 |
| start −300 s | 0.668 | 0.003 | 0.228 | 0.181 | 0 |
| start −60 s | 0.183 | 0 | 0.157 | 0.145 | 0 |
| start +60 s | 0.142 | 0 | 0.155 | 0.103 | 0 |
| start +300 s | 0.635 | 0.003 | 0.241 | 0.186 | 0 |
| start +900 s | 0.990 | 0.995 | 0.581 | 0.243 | 0 |
| start +1,800 s | 0.985 | 0.998 | 0.680 | 0.251 | 0 |
| duration ×0.5 | 0.541 | 0 | 0.536 | 0.568 | 0.075 |
| duration ×0.75 | 0.279 | 0 | 0.350 | 0.292 | 0.007 |
| duration ×1.25 | 0.274 | 0 | 0.170 | 0.140 | 0 |
| duration ×1.5 | 0.343 | 0 | 0.147 | 0.134 | 0 |

**Result: the §6.8.6 gate, among Test A's rejections.** The last three columns count the replicates in which a family's lowest admissible subset falls under the floor. A replicate can be in more than one.

| cell | rejections | full set already under the floor | survived | triggered | an egg | a year | the sliver |
|---|---|---|---|---|---|---|---|
| `window_1` | 394 | 59 | 251 | 84 | 80 | 56 | 6 |
| `event_2` | 146 | 109 | 5 | 32 | 31 | 23 | 2 |
| `event_4` | 394 | 73 | 208 | 113 | 106 | 86 | 11 |
| `span_1` | 387 | 64 | 230 | 93 | 89 | 71 | 8 |
| `window_2`, `span_1.5`, `span_2`, `span_3` | 400 each | 0 | 400 | 0 | 0 | 0 | 0 |

At ρ_w the gate triggers on 84 of the 335 rejections it applies to in `window_1`, 93 of 323 in `span_1` and 113 of 321 in `event_4`. There the mean effect over the rejections is 1.7 to 1.8 times the floor, the median worst egg leaves 0.73 of the full set's effect and the median worst year 0.79 to 0.81. At twice ρ_w, and at 1.5 ρ_w sustained, it never triggers. No year was inadmissible in any replicate.

**Result: the §7.4 outcome,** by production `assemble_base_outcome`. Phase 4's enrichment present gives Outcome 1 where its absence gives Outcome 4, and the two arms differ in nothing else.

| cell | no rejection | Outcome 3 | Outcome 1 or 4 | Outcome 7 |
|---|---|---|---|---|
| `null` | 398 | 2 | 0 | 0 |
| `window_1` | 38 | 362 | 0 | 0 |
| `window_2` | 0 | 400 | 0 | 0 |
| `event_1` | 399 | 1 | 0 | 0 |
| `event_2` | 356 | 44 | 0 | 0 |
| `event_4` | 54 | 342 | 4 | 0 |
| `span_1` | 47 | 292 | 57 | 4 |
| `span_1.5` | 0 | 31 | 369 | 0 |
| `span_2`, `span_3` | 0 | 0 | 400 | 0 |

Test D acts before the gate, so the gate decided 4 replicates of the 4,000. In the seven cells where Test A rejects at 0.96 or more, the §7.6 locus read correlation in all but 0 to 4 of the rejections.

**Why Test D reads fragile: four mechanisms.** These are read from the rows after the fixed reading above. Each row keeps the p and MMD² of all twelve contrasts.

1. **Four of the twelve windows hold none of a window-locked effect.** The shifts of ±900 s and ±1,800 s move a 900-s window wholly off itself. In `window_1` and `window_2` those four contrasts carry 0.00 of the unperturbed MMD² and reject at 0.04 to 0.07, the null's rate, so a rejection leaves its band in 0.985 to 0.998 of replicates. At 2 ρ_w the other eight contrasts changed band in 2 of 3,200 readings, and 390 of the 400 replicates changed band in exactly four. No size of this shape can be read robust.
2. **At the claimed size the band is drawn again at every window.** In `span_1` every perturbed window holds the same effect: the mean perturbed MMD² is 0.97 to 1.02 of the unperturbed, and each start shift still rejects at 0.05 in 0.98 to 1.00 of the rejections. The unperturbed p is under 0.005 in 334 of the 400 replicates, and each shifted contrast, with its own baselines, lands under 0.005 in 0.82 to 0.87 of the rejections. The rule needs thirteen such readings in one band, and 61 of 387 give it. No rejection in the middle band, 0.005 ≤ p < 0.05, was read robust in any cell: 0 of 329.
3. **The halved window.** At ×0.5 the mean MMD² is unchanged, 1.02 in `span_1`, but p is under 0.005 in 0.38 of that cell's rejections and under 0.05 in 0.77. The same ρ over 450 s is 0.71 of that window's own ρ_w. Where the effect covers every window this is the contrast that changes band most often: 0.568 in `span_1`, and 30 of the 31 fragile readings in `span_1.5`.
4. **A spread effect thins away from the centre.** In `event_4` the mean MMD² is 0.59 to 0.62 of the unperturbed at ±900 s and 0.46 at ±1,800 s, since some events' registered seconds do not reach the shifted window.

**The same rows under other readings of the twelve p-values.** Positive verdicts of 400. This table is post hoc and proposes nothing: it shows which part of the rule costs what. It was made with the driver's `cell_summary`, its `is_robust` replaced.

| reading | `null` | `window_1` | `window_2` | `event_4` | `span_1` | `span_1.5` |
|---|---|---|---|---|---|---|
| as registered: one band under all 12 | 0 | 0 | 0 | 4 | 61 | 369 |
| one band under the 8 that overlap the analysed window | 0 | 38 | 398 | 106 | 113 | 369 |
| one band under at least 10 of the 12 | 0 | 0 | 0 | 61 | 234 | 400 |
| p < 0.05 under all 12 | 0 | 0 | 0 | 99 | 250 | 398 |
| p < 0.05 under the 8 that overlap | 0 | 184 | 400 | 279 | 269 | 398 |
| Test D not read | 2 | 362 | 400 | 346 | 353 | 400 |

- With Test D not read, the null cell's two positives are Test A's two clean rejections, and the gate is the next conjunct. `window_1` then reads Outcome 1 in 250 replicates with Phase 4 present, Outcome 7 in 84, §7.5 in 27, an unlocalised rejection in 1 and no rejection in 38.
- None of the null cell's 18 rejections is robust under any reading that reads Test D. Eighteen put the upper limit on that share at 0.18.
- The 2026-10-10 entry's 1.6% counts a rejection as positive whatever Test D reads, so it bounds every row of this table under the null.

**Against the model fixed during the run.** `results/scratch_tree_model_2026-11-16/predictions_for_tree_power.json` (sha256 `942e0156…`, written 09:47 +08 by another session, which reports reading no record of this run) gives each share a 95% range for a 400-replicate cell from a Gaussian model of Test A's statistic, Test D's twelve contrasts and the gate.

- Of 368 shares compared, the two Phase 4 arms counted separately, 345 fall inside the model's range and 23 outside.
- The two headline shares, the positive verdict and Test D robust given a rejection, are inside in all ten cells. `span_1`: predicted 0.157 [0.120, 0.193] positive, measured 0.1525. `span_1.5`: predicted 0.901 [0.870, 0.925], measured 0.9225.
- The gate at `span_1`: predicted triggered 0.235, survived 0.600, not applicable 0.165; measured 0.240, 0.594, 0.165.
- The misses with a pattern: Test B's clean share is 4 to 5 points higher in the run in six cells (1.000 against 0.96 at `window_2` and the three larger `span` cells), which carries `span_1.5`'s Outcome 1 above its range (0.9225 against [0.845, 0.905]); and the duration contrasts change band more often in the `event` cells than the model has it.
- The model puts the 0.80 crossing near 1.4 ρ_w sustained. The run has no cell between 1 and 1.5.

**What it says.**

- **The protocol as written returns no positive verdict on the effect its own anchor defines,** at the claimed size or at twice it: 0 of 400 in each, an upper limit of 1.0%. The reading such an effect gets is the fragile signal, Outcome 3, in 0.905 of replicates at ρ_w and in all of them at 2 ρ_w. Test A's own power there is 0.985.
- **A positive verdict needs an effect held at every second from 30 minutes before the analysed window to 30 minutes after it, at about 1.5 ρ_w.** Over those 4,500 s, 1.5 ρ_w is a per-event Z of 1.12, 3.4 times the claimed 0.334.
- **The claimed total spread over the registered seconds is not seen by Test A:** 0.100 at once the claim, 0.365 at twice. At four times Test A rejects in 0.985 and the verdict is positive in 0.010.
- **Test D decides all of it.** The gate's triggers at ρ_w are real, 0.25 to 0.35 of the rejections it applies to, but they change 4 outcomes in 4,000 while Test D acts first.

**The instrument.**

- `compose` read 800 records at one commit and one design digest and refused nothing.
- The null cell's Test A rejects at 0.05 in 18 of 400, 0.045 [0.029, 0.070], which holds its level, and the null cell has no positive verdict.
- Replicates 0 to 4 of every cell equal the pilot's rows field for field, timings aside: 50 replicates, drawn again from the same seeds on other nodes.
- `git diff b04894f HEAD -- src scripts/study1_tree_power.py` was empty when the records were composed and read.
- Test C ran on all 400 null replicates, on the first 50 of every other cell and wherever it decided the class: 50 to 147 a cell.

**What this does not establish.**

- **Anything about the archive.** The events are generator (ii)'s Gaussian draws with a correlation set second by second, the baselines the binomial null, the integrity metrics independent uniform draws.
- **The floors at lock.** The threshold 2.587×10⁻⁴, the AUC floor 0.540 and the Phase-5 floor 2.239×10⁻³ are the provisional values of 2026-08-24.
- **Where between 1 and 1.5 ρ_w the sustained effect reaches 0.80.** The model's 1.4 is not a measurement.
- **A replacement rule.** The table of other readings was read after the result on the rows that suggested it, and its null side rests on 18 rejections. A rule taken from it needs its own null and power reading. Any rule on the twelve p-values or MMD²s can be read from these records without new compute.
- **Phase 4.** It is taken present and absent, never run.
- **Sizes other than these.** 450 of the calendar's 465 events, N = 30 throughout, one seed.

**What follows.** Nothing is changed by this entry. §6.4's criterion and §7.2's cap on a fragile rejection stand as written until the owner decides, and a change to either is a dated amendment of its own.

## 2026-11-17 — a candidate reading of Test D on fresh replicates: a positive verdict in 0.815 on §6.8.7's anchor at ρ_w, 0.945 to 0.975 of a one-minute edge artefact's rejections read fragile, and 13% of the null's chance rejections read robust

**Why.** The entry above: §6.4's criterion reads fragile on every rejection of the effect §6.8.7's anchor defines. The owner asked for a reading with power and on 2026-11-16 approved a run to confirm or refuse one before any amendment. The candidate came from the tree run's own rows, which therefore cannot confirm it. The candidate, three comparison readings, the four cells and the criteria are fixed in `scripts/study1_test_d_rule.py`'s docstring (`49fd328`) before any replicate. This entry is the result.

**The candidate.** Test A's result is robust when its p stays under 0.05 in at least 6 of the 8 perturbations whose window shares a second with the analysed one: the start shifts of ±60 s and ±300 s and the four duration changes. The shifts of ±900 s and ±1,800 s gate nothing.

**What suggested it.** Readings of the tree run's rows made on 2026-11-16 after the entry above and not recorded until now. Positive verdicts of 400; for `null`, the robust readings among its 18 rejections.

| reading of the twelve p-values | `null` | `window_1` | `window_2` | `event_2` | `event_4` | `span_1` | `span_1.5` |
|---|---|---|---|---|---|---|---|
| as registered | 0 | 0 | 0 | 0 | 4 | 61 | 369 |
| p < 0.05 in at least 6 of the 8 that overlap | 0 | 334 | 400 | 37 | 343 | 353 | 400 |
| p < 0.05 in at least 7 of the 13 windows, the unperturbed one counted | 0 | 338 | 400 | 40 | 346 | 353 | 400 |
| p < 0.05 under each of ±60 s, ×0.75 and ×1.25 | 0 | 339 | 400 | 25 | 330 | 335 | 400 |

- The three counting readings are within 5 replicates of each other at `window_1`. Six of eight was made the candidate on the artefact below. An effect in the first minute of the analysed window lies in the unperturbed window and in four of the eight that overlap it: −60 s, −300 s, ×1.25 and ×1.5. Seven of thirteen passes it when two of the eight windows that miss it reject by chance. Six of eight passes it when two of four do.
- A workstation check of the artefact's mechanics (2026-11-16, one replicate at each size, three baselines an event, seed 2026111699) found the burst in exactly those five windows and the other eight at p from 0.19 to 0.98.
- That table was made with `cell_summary` and the rule passed in. The entry above made its table by replacing `is_robust` on the module. Since `49fd328` the rule is an argument, `robust=`, and replacing the module attribute changes nothing: the old script, run at that commit, prints the registered reading under every label.

**Run.** Vanda, `personal-e1353371`, through `scripts/hpc/calibration/study1_test_d_rule_vanda.pbs` as committed at `c46b6ea`, pinned at `49fd328`. The clone `~/gcpsig-tree` was at `c46b6ea` and every record names it.

- Pilot `1567310`: one replicate a cell on 4 cores, 2026-11-16 21:20 to 21:41 +08, exit 0.
- Array `1567311[0-3]`, held until the pilot ended well: four packs of 40 cores, started 21:41 to 22:16 +08 and ended 00:30 to 01:26 +08 on 2026-11-17, on CN-133, CN-075, GN-A40-061 and CN-111, every pack exit 0. GN-A40-061 is a GPU node; the pack asked for no GPU and ran on its CPU cores in the `batch_cpu` queue.
- 960 records, 4,800 replicates: `null` 4,000, `window_1` 400, `edge_1` 200, `edge_3` 200. No task failed.
- Seed 2026111603. Plan sha256 `4f96ac60…`, design digest `d9721373…`, composed `rule.json` sha256 `a8168c80…`. The plan carries the tree run's 400 null-cell AUCs, which Test C is read against.
- Cost: 397 core-hours of process time and 467 charged, 466 for the packs and 1.3 for the pilot. The longest pack took 3 h 10 min and the largest peak RSS was 1.95 GB. With 40 tasks on a node a replicate that runs everything cost about 1,100 core-seconds, against 1,300 with 72 in the tree run.
- The records, the plans and `rule.json` are in `results/study1_test_d_rule_2026-11-16/`, outside the repository, and in `~/test_d_rule` on Vanda.

**Result: the criteria.** `compose` reads the candidate as confirmed.

| criterion, fixed before any replicate | cell | measured | 95% Wilson interval | needed | met |
|---|---|---|---|---|---|
| share of positive verdicts | `window_1` | 326 of 400, 0.815 | [0.774, 0.850] | at least 0.80 | yes |
| share of Test A's rejections read fragile | `edge_1` | 194 of 199, 0.975 | [0.943, 0.989] | at least 0.90 | yes |
| the same | `edge_3` | 189 of 200, 0.945 | [0.904, 0.969] | at least 0.90 | yes |
| share of the null's rejections read robust | `null` | 26 of 196, 0.133 | [0.092, 0.187] | reported only | |
| share of positive verdicts | `null` | 10 of 4,000, 0.0025 | [0.0014, 0.0046] | reported only | |

The power criterion is met by 6 replicates, and its interval reaches below 0.80.

**Result: the four readings on the same rows.** Only the first was a criterion.

| reading | `null`: robust, of 196 rejections | `null`: positive, of 4,000 | `window_1`: robust, of 395 rejections | `window_1`: positive, of 400 | `edge_1`: robust, of 199 | `edge_3`: robust, of 200 |
|---|---|---|---|---|---|---|
| at least 6 of the 8 that overlap (the candidate) | 26 | 10 | 337 | 326 | 5 | 11 |
| at least 7 of the 13 windows | 28 | 10 | 344 | 331 | 6 | 16 |
| each of ±60 s, ×0.75 and ×1.25 | 17 | 7 | 352 | 332 | 2 | 3 |
| as registered | 0 | 0 | 0 | 0 | 0 | 0 |

**Result: the §7.4 outcome under the candidate,** by production `assemble_base_outcome`. Phase 4's enrichment present gives Outcome 1 where its absence gives Outcome 4, and the two arms differ in nothing else.

| cell | replicates | no rejection | Outcome 3 | Outcome 1 or 4 | Outcome 7 | Outcome 12 | §7.5 | unlocalised |
|---|---|---|---|---|---|---|---|---|
| `null` | 4,000 | 3,985 | 5 | 0 | 9 | 1 | 0 | 0 |
| `window_1` | 400 | 45 | 29 | 240 | 68 | 0 | 17 | 1 |
| `edge_1` | 200 | 14 | 181 | 3 | 2 | 0 | 0 | 0 |
| `edge_3` | 200 | 0 | 189 | 11 | 0 | 0 | 0 | 0 |

- In `window_1` the §6.8.6 gate triggers on 81 of the 328 rejections it applies to, 0.25, as in the tree run (84 of 335). Of the 309 strong rejections, 240 read Outcome 1 or 4, 68 Outcome 7 and 1 is unlocalised. The 17 suggestive confirmations are §7.5's.
- In `null` all ten positive verdicts come from the 14 replicates in Test A's clean-rejection zone. The gate triggers on nine of them, on an egg or a year, and they read Outcome 7. One survives it with a directional locus and reads Outcome 12. No null replicate reads Outcome 1 or 4: 0 of 4,000, an upper limit of 0.001.

**Result: how many of the eight windows still reject,** among Test A's rejections. This describes where the candidate's 6 sits. No other count was fixed beforehand and this table moves nothing.

| of the 8 with p < 0.05 | `null` (196) | `window_1` (395) | `edge_1` (199) | `edge_3` (200) |
|---|---|---|---|---|
| 0 to 3 | 134 | 14 | 16 | 0 |
| 4 | 28 | 17 | 168 | 168 |
| 5 | 8 | 27 | 10 | 21 |
| 6 | 17 | 54 | 4 | 7 |
| 7 | 6 | 99 | 1 | 3 |
| 8 | 3 | 184 | 0 | 1 |

**How the artefact gets through: two chance rejections among the four windows that miss it.**

- The four windows that hold the first minute reject at 0.05 in all 200 `edge_3` rejections each, and in 185 to 198 of `edge_1`'s 199. All four reject together in 181 of 199 and 200 of 200.
- The four overlapping windows that miss it, +60 s, +300 s, ×0.5 and ×0.75, read null: they reject at 0.05 in 73 of 1,596 readings, 0.046, with median p from 0.43 to 0.55. The four windows that share no second reject in 72 of 1,596, 0.045.
- A robust reading therefore needs two of those four null windows to reject. That happens in 5 of 199 and 11 of 200, together 16 of 399, 0.040 [0.025, 0.064]. Four independent windows would give 0.014; these share most of their seconds.
- The leak is set by the count, not by the artefact's size: the burst supplies four rejections at either size and chance must supply two. The two cells' shares, 0.025 and 0.055, do not differ beyond sampling (exact p ≈ 0.2). In `edge_3` the window that rejects most often among the four is ×0.5, 17 of 200, which starts 165 s after the burst ends.

**Why chance rejections read robust: the perturbed windows share the seconds the chance sits in.**

- Among the null's 196 rejections the shifts of ±60 s reject again in 101 and 97, and the other six overlapping windows in 51 to 81. The four windows that share no second reject in 6 to 10, the null's rate.
- Six of the eight reject in 26 of 196. Of the 14 in the clean-rejection zone, 10 read robust; of the other 182, 16.
- The registered criterion read 0 of 196 robust, as it reads every cell. The tree run's 18 null rejections could not show this: at a rate of 0.133 none in 18 has chance 0.08.
- Test D was not written to refuse a chance rejection and the candidate does not: what holds the null is Test A's zone, the gate and the locus. The 2026-10-10 entry's 1.6% counts a rejection as positive whatever Test D reads, so it bounds the null's share under any reading of Test D.

**Against the rows that suggested it.** `window_1` positive verdicts of 400, tree rows then these: 334 then 326 for six of eight, 338 then 331 for seven of thirteen, 339 then 332 for the four smallest. The robust share of rejections went from 0.891 to 0.853 under the candidate. Each drop is 7 or 8 replicates, inside the sampling error of two counts of 400.

**What it says.**

- **The candidate is confirmed on the criteria fixed before the run.** On the anchor's own effect at ρ_w the positive verdict goes from 0 of 400 as registered to 326 of 400. A one-minute effect at the window's leading edge is read fragile in 0.975 and 0.945 of its rejections.
- **It is not a tight screen in either direction.** About one edge artefact in 25 gets a positive verdict, and 14 of the 400 read Outcome 1 or 4. Test D still reads one real effect in seven that Test A rejects as fragile, 58 of 395.
- **The reading under each of the four smallest perturbations did better here on all three counts:** 332 positive against 326, 5 of 399 artefacts through against 16, and 17 of 196 chance rejections robust against 26. It was named as a comparison and not as the candidate. On the tree rows it trailed on the spread shapes, 330 against 343 at `event_4` and 335 against 353 at `span_1`, and this run has no spread cell.
- **With the candidate the gate is the next conjunct.** The anchor's effect reaches a positive verdict in 0.815 and Outcome 1 in 0.60: the gate sends 68 of 400, 0.17, to Outcome 7.
- **Under the null the candidate's positives are 0.25%,** against none as registered, and nine in ten of them read Outcome 7.

**The instrument.**

- `compose` read 960 records at one commit and one design digest and refused nothing. Composed again on the workstation from the copied records, `rule.json` is byte for byte the same.
- The null cell's Test A rejects at 0.05 in 196 of 4,000, 0.049 [0.043, 0.056]; the exact binomial p against 0.05 is 0.80.
- The pilot's four rows equal replicate 0 of each cell field for field, timings aside, drawn again from the same seeds on other nodes.
- The artefact was what the design says: present in the four windows that hold its minute and absent from the eight that do not, at the rates above.
- `git diff 49fd328 HEAD -- src scripts/study1_test_d_rule.py scripts/study1_tree_power.py` was empty when the records were composed and read.
- Test C ran where it decides §7.2's class: on 186 null replicates, 67 of `window_1`, 20 of `edge_1` and none of `edge_3`.
- All 960 task logs hold one line, the record written.

**What this does not establish.**

- **Anything about the archive,** or the floors at lock. As in the entry above: generator (ii)'s draws, provisional floors of 2026-08-24, 450 of the calendar's 465 events, N = 30, one seed.
- **Power on any shape but the anchor's.** The candidate's numbers for the spread shapes, 343 of 400 at `event_4` and 353 at `span_1`, are still the tree rows' and post hoc.
- **Any artefact but a 60-s one at the leading edge.** The trailing edge was not run. An effect wider than a minute at the boundary was not run either: one confined to the first five minutes is held whole by four of the eight windows and in part by three more, and no reading here should be expected to refuse it. An effect a minute long that sits two minutes or more inside the window is in at least six of the eight and reads robust under every counting rule, which is what robust to the boundary means.
- **Which counting rule is best.** The four smallest lead on one shape and one artefact, read after the run.
- **The tree's null rate with Phase 4 run.** It is taken present and absent.
- **Anything about the gate.** Its triggers on a real effect at ρ_w are measured here and in the entry above, and no change to it has been proposed or tested.

**What follows.** Nothing is changed by this entry. §6.4's criterion and §7.2's cap on a fragile rejection stand as written. Adopting the candidate, another reading or none is the owner's decision, and a change is a dated amendment of its own.

## 2026-11-17 (second entry) — the four-smallest reading of Test D on fresh replicates: positive in 0.830 on the anchor and 0.853 on the sustained effect, 0.985 to 0.990 of one-minute edge artefacts refused at either end, and an edge effect of three minutes or more at three times the total read robust every time

**Why.** The entry above. One of its named comparisons, Test A's p under 0.05 under each of §6.4's four smallest perturbations, did better there than the candidate on all three counts, but had trailed on the spread shapes in the tree run's rows, and that run drew no spread shape, no artefact at the trailing edge and none wider than a minute. On 2026-11-17 the owner asked for that reading to be confirmed first on a fresh run that includes spread shapes, and for those artefacts to be tested. The candidate, three comparison readings, the ten cells, the criteria and what the construction implies for the wider edges are fixed in `scripts/study1_test_d_small.py`'s docstring (`9561037`) before any replicate. This entry is the result.

**The candidate.** Test A's result is robust when its p stays under 0.05 under each of the start shifts of ±60 s and the durations ×0.75 and ×1.25. The other eight perturbations gate nothing.

**Run.** Vanda, `personal-e1353371`, through `scripts/hpc/calibration/study1_test_d_small_vanda.pbs` as committed at `ffa4eaf`, pinned at `9561037`. The clone `~/gcpsig-tree` was at `ffa4eaf` and every record names it.

- Pilot `1574077`: one replicate a cell on 10 cores, 2026-11-17 11:31 to 11:51 +08, exit 0.
- Array `1574078[0-7]`, held until the pilot ended well: eight packs of 40 cores. Six started 11:52 to 12:01 +08 and the last two at 15:34 and 15:41, as the first ended; the last ended 19:37 +08. Nodes GN-A40-079, CN-118, CN-091 and CN-135 twice each, GN-A40-046 and CN-088. Every pack exit 0. The two GN nodes are GPU nodes; the packs asked for no GPU and ran on their CPU cores in `batch_cpu`.
- 1,040 records, 5,200 replicates. No task failed.
- Seed 2026111701. Plan sha256 `f6440648…`, design digest `6c325eb0…`, composed `small.json` sha256 `011550ae…`. The plan carries the tree run's 400 null-cell AUCs, the same pool as the entry above.
- Cost: 1,100 core-hours of process time and 1,230 charged. A pack took 3 h 40 min to 3 h 57 min and the largest peak RSS was 1.96 GB. A replicate that runs everything cost 1,120 to 1,180 core-seconds with 40 tasks on a node.
- The records, the plans and `small.json` are in `results/study1_test_d_small_2026-11-17/`, outside the repository, and in `~/test_d_small` on Vanda.

**Result: the criteria.** `compose` reads the candidate as confirmed.

| criterion, fixed before any replicate | cell | measured | 95% Wilson interval | needed | met |
|---|---|---|---|---|---|
| share of positive verdicts | `window_1`, ρ_w in the analysed 900 s | 664 of 800, 0.830 | [0.802, 0.854] | at least 0.80 | yes |
| the same | `span_1`, ρ_w at every second Test D reads | 682 of 800, 0.853 | [0.826, 0.875] | at least 0.80 | yes |
| share of Test A's rejections read robust | `event_4`, four times the claim over the registered seconds | 364 of 392, 0.929 | [0.899, 0.950] | at least 0.85 | yes |
| share of Test A's rejections read fragile | `edge_3`, three times the total in the first 60 s | 198 of 200, 0.990 | [0.964, 0.997] | at least 0.90 | yes |
| the same | `trail_3`, three times the total in the last 60 s | 197 of 200, 0.985 | [0.957, 0.995] | at least 0.90 | yes |

Reported, with no criterion:

| cell | Test A's rejections | read robust | positive verdicts |
|---|---|---|---|
| `null`, 2,000 replicates | 105 | 12, 0.114 [0.067, 0.189] | 7, 0.0035 [0.0017, 0.0072] |
| `lead120_3`, three times the total in the first 2 minutes | 200 of 200 | 18, 0.090 [0.058, 0.138] | 18 |
| `lead180_3`, in the first 3 minutes | 200 of 200 | 200 | 200 |
| `lead300_3`, in the first 5 minutes | 200 of 200 | 200 | 200 |
| `lead300_1`, the claimed total in the first 5 minutes | 200 of 200 | 152, 0.760 [0.696, 0.814] | 148, 0.740 [0.675, 0.796] |

**Result: the four readings on the same rows.** Robust readings among Test A's rejections, then positive verdicts among all replicates. Only the first column was held to a criterion.

| cell | rejections, of replicates | the four smallest (the candidate) | at least 6 of the 8 that overlap | at least 7 of the 13 windows | as registered |
|---|---|---|---|---|---|
| `null` | 105 of 2,000 | 12, 7 | 14, 8 | 16, 8 | 0, 0 |
| `window_1` | 791 of 800 | 714, 664 | 682, 645 | 695, 653 | 0, 0 |
| `span_1` | 786 of 800 | 729, 682 | 775, 714 | 785, 720 | 141, 141 |
| `event_4` | 392 of 400 | 364, 331 | 385, 344 | 392, 344 | 2, 2 |
| `edge_3` | 200 of 200 | 2, 2 | 11, 11 | 15, 15 | 0, 0 |
| `trail_3` | 200 of 200 | 3, 3 | 10, 10 | 15, 15 | 0, 0 |
| `lead120_3` | 200 of 200 | 18, 18 | 36, 36 | 74, 74 | 0, 0 |
| `lead180_3` | 200 of 200 | 200, 200 | 200, 200 | 200, 200 | 0, 0 |
| `lead300_3` | 200 of 200 | 200, 200 | 200, 200 | 200, 200 | 0, 0 |
| `lead300_1` | 200 of 200 | 152, 148 | 148, 144 | 155, 150 | 0, 0 |

- The four smallest against six of eight, row by row among the rejections. On `window_1` both keep 667, the four smallest alone keep 47 and six of eight alone keep 15. On `span_1` and `event_4` every row the four smallest keep, six of eight keep too, and six of eight keep 46 and 21 more.
- One-minute artefacts read robust, the two ends together: 5 of 400 under the four smallest, 0.013 [0.005, 0.029]; 21 of 400 under six of eight, 0.053 [0.035, 0.079]; 30 of 400 under seven of thirteen.

**Result: the §7.4 outcome under the candidate,** by production `assemble_base_outcome`. Phase 4's enrichment present gives Outcome 1 where its absence gives Outcome 4, and the two arms differ in nothing else.

| cell | replicates | no rejection | Outcome 3 | Outcome 1 or 4 | Outcome 7 | Outcome 12 | §7.5 | unlocalised |
|---|---|---|---|---|---|---|---|---|
| `null` | 2,000 | 1,987 | 6 | 0 | 5 | 2 | 0 | 0 |
| `window_1` | 800 | 85 | 51 | 488 | 144 | 0 | 31 | 1 |
| `span_1` | 800 | 79 | 39 | 461 | 173 | 0 | 48 | 0 |
| `event_4` | 400 | 56 | 13 | 215 | 88 | 1 | 25 | 2 |
| `edge_3` | 200 | 0 | 198 | 2 | 0 | 0 | 0 | 0 |
| `trail_3` | 200 | 0 | 197 | 3 | 0 | 0 | 0 | 0 |
| `lead120_3` | 200 | 0 | 182 | 18 | 0 | 0 | 0 | 0 |
| `lead180_3`, `lead300_3` | 200 each | 0 | 0 | 200 | 0 | 0 | 0 | 0 |
| `lead300_1` | 200 | 16 | 36 | 116 | 26 | 0 | 6 | 0 |

- The §6.8.6 gate triggers on 161 of the 663 rejections it applies to in `window_1`, 185 of 654 in `span_1` and 96 of 317 in `event_4`: 0.24, 0.28 and 0.30. Outcome 1 or 4 is reached in 0.61, 0.58 and 0.54 of replicates.
- In `null` the seven positive verdicts are among the 13 replicates in Test A's clean-rejection zone. The gate triggers on five, which read Outcome 7; two survive it with a directional locus and read Outcome 12. No null replicate reads Outcome 1 or 4.

**Which of the four windows fails, and why the reading trails on the sustained shapes: the window at ×0.75.**

- In `span_1` every window holds the same effect: each perturbed MMD² is 0.98 to 1.01 of the unperturbed. The shifts of ±60 s reject in 777 and 778 of the 786 rejections and ×1.25 in 784, but ×0.75 in 739. The same ρ over 675 s is 0.87 of that window's own ρ_w.
- Where exactly three of the four hold, the one that fails is ×0.75 in 42 of 51 rows in `span_1`, 19 of 24 in `event_4` and 33 of 58 in `window_1`.
- Six of eight tolerates two failures. Of the 57 rejections the four smallest lose in `span_1` it keeps 46, and of the 28 in `event_4`, 21. On the anchor it needs two of the four larger perturbations as well: the shifts of ±300 s and ×1.5 hold 0.44 to 0.46 of a window-locked effect's MMD², ×0.5 reads half the seconds, and the four reject in 560 to 720 of 791.
- The same window does the refusing. It leaves out the first and the last 112.5 s of the analysed window, so it holds none of a one-minute edge at either end and 7.5 s of a two-minute one.

**The artefacts, as designed.**

- `edge_3`: the four windows that hold the first minute reject in all 200. The four overlapping windows that miss it keep −0.001 to 0.001 of the MMD² and reject at 0.05 in 47 of 800 readings. The candidate reads robust where both +60 s and ×0.75 reject by chance: 2 of 200.
- `trail_3`, the mirror: +60 s, +300 s, ×1.25 and ×1.5 reject in all 200; −300 s, −60 s, ×0.5 and ×0.75 keep −0.001 to 0.001 and reject in 39 of 800 readings. Robust where both −60 s and ×0.75 reject: 3 of 200.

**The wider edges, against what the docstring wrote down.** The shares of the unperturbed MMD² that the start one minute later and the window at ×0.75 keep, expected then measured:

| cell | +60 s, expected | measured | ×0.75, expected | measured | ×0.75 rejects | the candidate |
|---|---|---|---|---|---|---|
| `lead120_3` | 0.25 | 0.249 | 0.007 | 0.004 | 18 of 200 | expected to refuse most: refuses 182 |
| `lead180_3` | 0.44 | 0.447 | 0.25 | 0.245 | 200 of 200 | expected to keep most: keeps 200 |
| `lead300_3` | 0.64 | 0.642 | 0.69 | 0.693 | 200 of 200 | expected to keep most: keeps 200 |

At the claimed total, `lead300_1`, the two windows keep 0.61 and 0.63 and reject in 185 and 159 of 200.

**Against the rows that suggested it.** Under the four smallest: `window_1` positive 332 of 400 in the entry above and 664 of 800 here, 0.830 both times; one-minute artefacts robust 5 of 399 there and 5 of 400 here; the null's rejections robust 17 of 196 there and 12 of 105 here. Against the tree run's rows, which were post hoc: `event_4` 330 of 400 then 331 of 400, `span_1` 335 of 400 then 682 of 800. Nothing shrank.

**What it says.**

- **The four-smallest reading is confirmed on the criteria fixed before the run,** and not by a thin margin: the anchor's interval lies above 0.80.
- **Against six of eight it is a trade, now measured on fresh rows.** It gives 2.4 points more on the anchor (664 against 645 of 800), lets a quarter as many one-minute artefacts through (5 against 21 of 400) and half as many two-minute edges (18 against 36 of 200). It gives 4.0 points less on the sustained effect (682 against 714 of 800) and 3.3 less on the spread one (331 against 344 of 400).
- **Neither counting rule refuses an effect that fills the window's first three minutes or more.** At three times the total every one of 400 such replicates reads robust under each of them. At the claimed total a five-minute edge reads robust in 0.76 and gets a positive verdict in 0.74, against the anchor's 0.83, and Outcome 1 or 4 in 0.58 against 0.61. What these readings refuse is an effect within about two minutes of the boundary. The registered criterion refuses all of them and every real effect too.
- **The gate is the next conjunct, as before.** With the candidate the anchor reaches a positive verdict in 0.83 and Outcome 1 in 0.61.
- **Under the null the candidate's positives are 0.35%,** five of the seven reading Outcome 7.

**The instrument.**

- `compose` read 1,040 records at one commit and one design digest and refused nothing. Composed again on the workstation from the copied records, `small.json` is byte for byte the same.
- The null cell's Test A rejects at 0.05 in 105 of 2,000, 0.053 [0.044, 0.063]; the exact binomial p against 0.05 is 0.61.
- The pilot's ten rows equal replicate 0 of each cell field for field, timings aside, drawn again from the same seeds on other nodes.
- Each boundary shape was what the design says: the windows that miss a one-minute burst keep under 0.002 of the MMD² and reject at the null's rate, and the shares the wider edges keep are the construction's to two decimals.
- `git diff 9561037 HEAD -- src scripts/study1_test_d_small.py scripts/study1_test_d_rule.py scripts/study1_tree_power.py` was empty when the records were composed and read.
- Before the run, with `scripts/study1_test_d_rule.py` changed to take a run's seed, cells and candidate, the entry above's 960 records recomposed to its `rule.json` byte for byte, and the tree run's 800 to `tree.json`. The tree driver's `rho_profile` is bit-identical to the old code's on every shape it had, over 33,750 profiles.
- Test C ran where it decides §7.2's class: on 99 null replicates, 128 of `window_1`, 134 of `span_1`, 77 of `event_4`, 25 of `lead300_1` and none elsewhere.
- All 1,040 task logs hold one line, the record written.

**What this does not establish.**

- **Anything about the archive,** or the floors at lock. As in the two entries above: generator (ii)'s draws, provisional floors of 2026-08-24, 450 of the calendar's 465 events, N = 30, one seed.
- **Where between two and three minutes an edge starts to read robust,** or how that moves with its size. A larger artefact passes at a narrower width: ×0.75 holds 7.5 s of a two-minute edge, and already rejects in 18 of 200 at three times the total against the 10 chance would give.
- **A wider edge at the trailing end.** Only the leading end was drawn at 2, 3 and 5 minutes. The two one-minute cells read alike: 2 and 3 robust under the candidate, 11 and 10 under six of eight.
- **That 0.85 is the right bar for a spread effect.** It was this run's own choice, argued in the docstring. The measured share is 0.929.
- **Whether an effect in the window's first minutes should be refused at all.** §6.4 names shifts of 1, 5, 15 and 30 minutes and does not say which a real effect may fail.
- **A reading that would refuse a five-minute edge.** One that required both ±300 s windows would: each rejects in 560 to 585 of the anchor's 791 rejections, so it would cost the anchor power. None was fixed or tested here.
- **The tree's null rate with Phase 4 run,** or anything about the gate.

**What follows.** Nothing is changed by this entry. §6.4's criterion and §7.2's cap on a fragile rejection stand as written. Adopting the four smallest, six of eight or neither is the owner's decision, and a change is a dated amendment of its own.

## 2026-11-18 — Test D's two readings and the gate where the egg count, the events, the coverage and the effect's carrier change: 21 of 25 lines held; with 8% of each event's seconds unreported Test A rejects a null in 0.069 and both readings keep 0.83 of a real effect; the share reading of the gate triggers on no even effect at thirty or sixty-five eggs, on every carrier, and on 0.28 of even effects at ten eggs

**Why.** Every run of Test D, the gate and the outcome tree so far drew one world: thirty eggs, complete data, every event alike, and an effect spread evenly over the eggs (`docs/simulation_assumptions_register.md`, section 6). Two rules wait on those runs: §6.4's criterion, with two candidate readings (the two entries of 2026-11-17), and §6.8.6's gate, which at the claimed size triggers on a quarter of evenly spread rejections. On 2026-11-18 the owner asked for a run that moves the assumptions those runs held fixed before either rule is amended, and then to build it and submit it. The cells, the readings and the lines are fixed in `scripts/study1_tree_stress.py`'s docstring (`cf22d1c`) before any replicate.

**The design.** Seventeen cells in six blocks, 8,300 replicates. Each block moves one assumption and leaves the others as the earlier runs had them. Otherwise it is the tree run's size, floors, 450 events and replicate.

- *Benchmark:* thirty eggs, complete data, every event alike. `null` (2,000) and `window` (400), ρ_w in the analysed 900 s.
- *Ten eggs and sixty-five eggs:* every window at that count, each effect at the count's own ρ_w(N). `n10_null`, `n65_null`, `n10_window`, `n65_window` (400 each); `n10_edge`, `n65_edge` (100 each), three times the window shape's total in the window's first 60 s.
- *Uneven events:* `half` (400), the set's total in every second event; `quarter` (400), in every fourth.
- *Missing data:* 8% of each event's seconds reported by no egg, single seconds over the whole span Test D reads, the baselines complete. `missing_null` (2,000), `missing_window` (400), `missing_edge` (100). The two sides' coverage differs by 0.08, inside §4.5's tolerance of 0.10. The events keep about 0.78 of their 3-second sub-paths.
- *Carriers:* `egg_04` and `egg_05` (200 each), one egg's mean raised by 0.04 and 0.05 SD and no correlation; `year_12` and `year_15` (200 each), 12 and 15 ρ_w in the 33 events of 2009 and nothing elsewhere.

**The readings.** Test D four ways, as in the second entry of 2026-11-17. The gate three ways: as registered; `half`, where an effect at or above the floor triggers when the worst admissible subset's removal leaves less than half of it; `both`, where the registered reading and `half` must both trigger. Four lines, 25 cells in all: a real effect is kept (at least 0.85 of Test A's rejections read robust, five cells under each of the two candidate readings); an artefact is refused (at least 0.90 read fragile, three cells under each); Test A holds its level with no effect (four null cells, an exact binomial upper tail of at least 0.01); and `half` tells a carrier from an even effect (at most 0.05 of `window`, at least 0.90 of each carrier).

**Run.** Vanda, `personal-e1353371`, through `scripts/hpc/calibration/study1_tree_stress_vanda.pbs` as committed at `b087b1a`, pinned at `cf22d1c`. The clone `~/gcpsig-tree` was at `e2ea6b4`, whose `src/` and three drivers are `cf22d1c`'s, and every record names it.

- Pilot `1582587`: one replicate a cell on 17 cores of CN-152, 07:20 to 08:01 +08, exit 0. It ran at half speed: each task's elapsed time was 1.45 to 2.10 times its processor time. Three one-core jobs (`1582622` to `1582624`) showed another user's processes, in no job's own cores, on nine of the pilot's seventeen.
- So the run was five jobs of a whole 72-core node each, a fifth of the tasks a job: `1582648` (CN-041, 08:16 to 12:50), `1582649` (CN-130, 08:16 to 12:39), `1582650` (CN-123, 08:26 to 12:56), `1582651` (CN-038, 08:26 to 12:55) and `1582652` (CN-122, 17:30 to 22:02). The fifth waited first for the allocation's balance and then for a free node, and ran as submitted. Every job exit 0.
- 1,660 records, 8,300 replicates. No task failed.
- Seed 2026111801. Plan sha256 `99512eee…`, design digest `f7067ef2…`, composed `stress.json` sha256 `25699223…`. The plan carries the tree run's 400 null-cell AUCs.
- Cost: 1,408 core-hours of process time and 1,617 charged for the five jobs. A job took 4 h 23 min to 4 h 34 min and the largest peak RSS was 2.20 GB. A replicate on which Test A rejects cost about 970 core-seconds at ten eggs, 1,160 at thirty and 1,490 at sixty-five, and Test C 115 to 155 more where it ran.
- The records, the plans, the logs and `stress.json` are in `results/study1_tree_stress_2026-11-18/`, outside the repository, and in `~/tree_stress` on Vanda.

**Result: the 25 lines.** `compose` reads 21 held. A line is read on the measured share, as fixed beforehand.

| line | reading | cell | measured | 95% Wilson interval | needed | held |
|---|---|---|---|---|---|---|
| a real effect is kept | the four smallest | `n10_window` | 348 of 398, 0.874 | [0.838, 0.903] | at least 0.85 | yes |
| | | `n65_window` | 350 of 395, 0.886 | [0.851, 0.914] | | yes |
| | | `half` | 344 of 394, 0.873 | [0.837, 0.902] | | yes |
| | | `quarter` | 367 of 396, 0.927 | [0.897, 0.949] | | yes |
| | | `missing_window` | 324 of 388, 0.835 | [0.795, 0.869] | | **no** |
| | six of eight | `n10_window` | 341 of 398, 0.857 | [0.819, 0.888] | at least 0.85 | yes |
| | | `n65_window` | 343 of 395, 0.868 | [0.831, 0.898] | | yes |
| | | `half` | 332 of 394, 0.843 | [0.803, 0.875] | | **no** |
| | | `quarter` | 360 of 396, 0.909 | [0.877, 0.934] | | yes |
| | | `missing_window` | 323 of 388, 0.832 | [0.792, 0.866] | | **no** |
| an artefact is refused | the four smallest | `n10_edge` | 98 of 100 | [0.930, 0.994] | at least 0.90 | yes |
| | | `n65_edge` | 99 of 100 | [0.946, 0.998] | | yes |
| | | `missing_edge` | 97 of 100 | [0.915, 0.990] | | yes |
| | six of eight | `n10_edge` | 96 of 100 | [0.902, 0.984] | at least 0.90 | yes |
| | | `n65_edge` | 97 of 100 | [0.915, 0.990] | | yes |
| | | `missing_edge` | 94 of 100 | [0.875, 0.972] | | yes |
| Test A holds its level | | `null` | 108 of 2,000, 0.054; upper tail 0.22 | [0.045, 0.065] | an upper tail of at least 0.01 | yes |
| | | `n10_null` | 25 of 400, 0.063; upper tail 0.15 | [0.043, 0.091] | | yes |
| | | `n65_null` | 18 of 400, 0.045; upper tail 0.71 | [0.029, 0.070] | | yes |
| | | `missing_null` | 137 of 2,000, 0.069; upper tail 0.00018 | [0.058, 0.080] | | **no** |
| `half` tells a carrier from an even effect | | `window` | 0 of 329 | [0.000, 0.012] | at most 0.05 | yes |
| | | `egg_04` | 168 of 168 | [0.978, 1.000] | at least 0.90 | yes |
| | | `egg_05` | 199 of 199 | [0.981, 1.000] | | yes |
| | | `year_12` | 130 of 131, 0.992 | [0.958, 0.999] | | yes |
| | | `year_15` | 190 of 191, 0.995 | [0.971, 0.999] | | yes |

Beside the first line, the benchmark `window`: 353 of 390 under the four smallest, 0.905 [0.872, 0.930], and 342 of 390 under six of eight, 0.877 [0.841, 0.906]. Each of the three shares under 0.85 has the bar inside its interval.

**Result: the four readings on the same rows.** Robust readings among Test A's rejections, then positive verdicts among all replicates. Only the first two columns were held to a line.

| cell | rejections, of replicates | the four smallest | at least 6 of the 8 that overlap | at least 7 of the 13 windows | as registered |
|---|---|---|---|---|---|
| `null`, the benchmark's | 108 of 2,000 | 14, 6 | 13, 5 | 16, 8 | 0, 0 |
| `window`, the benchmark's | 390 of 400 | 353, 337 | 342, 331 | 349, 336 | 0, 0 |
| `n10_null` | 25 of 400 | 0, 0 | 0, 0 | 0, 0 | 0, 0 |
| `n10_window` | 398 of 400 | 348, 333 | 341, 327 | 345, 330 | 0, 0 |
| `n10_edge` | 100 of 100 | 2, 2 | 4, 4 | 7, 7 | 0, 0 |
| `n65_null` | 18 of 400 | 2, 1 | 2, 1 | 2, 1 | 0, 0 |
| `n65_window` | 395 of 400 | 350, 338 | 343, 335 | 348, 339 | 0, 0 |
| `n65_edge` | 100 of 100 | 1, 1 | 3, 3 | 8, 8 | 0, 0 |
| `half` | 394 of 400 | 344, 323 | 332, 316 | 336, 319 | 0, 0 |
| `quarter` | 396 of 400 | 367, 346 | 360, 341 | 363, 344 | 0, 0 |
| `missing_null` | 137 of 2,000 | 16, 6 | 17, 7 | 21, 7 | 0, 0 |
| `missing_window` | 388 of 400 | 324, 301 | 323, 304 | 332, 311 | 0, 0 |
| `missing_edge` | 100 of 100 | 3, 3 | 6, 6 | 11, 11 | 0, 0 |
| `egg_04` | 195 of 200 | 171, 160 | 171, 157 | 172, 158 | 0, 0 |
| `egg_05` | 200 of 200 | 199, 198 | 196, 195 | 197, 196 | 0, 0 |
| `year_12` | 187 of 200 | 147, 122 | 143, 123 | 146, 124 | 0, 0 |
| `year_15` | 200 of 200 | 196, 189 | 192, 186 | 192, 186 | 0, 0 |

- The four smallest keep as many rejections as six of eight or more in each of the six even-effect cells, and refuse as many or more in each of the three artefact cells. One-minute artefacts read robust, the three cells together: 6 of 300 under the four smallest, 13 of 300 under six of eight.
- Row by row among the rejections of `window`: both keep 332, the four smallest alone 21, six of eight alone 10. In `half` 318, 26 and 14; in `missing_window` 299, 25 and 24.
- A carrier reads robust. Test D does not tell one egg or one year from an even effect and was not built to: 0.79 to 1.00 of the carriers' rejections under the four smallest. The gate is the rule that stops them.
- The registered criterion reads no rejection robust in any cell, as in the three earlier runs.

**Result: the gate's three readings.** Triggers among the rejections at or above the floor, the ones the gate applies to.

| cell | rejections at or above the floor | as registered | `half` | `both` |
|---|---|---|---|---|
| `window`, the benchmark's | 329 | 77, 0.234 [0.192, 0.283] | 0 [0.000, 0.012] | 0 |
| `n65_window` | 340 | 75, 0.221 [0.180, 0.268] | 0 [0.000, 0.011] | 0 |
| `half` | 326 | 87, 0.267 [0.222, 0.317] | 0 [0.000, 0.012] | 0 |
| `quarter` | 344 | 88, 0.256 [0.213, 0.304] | 0 [0.000, 0.011] | 0 |
| `missing_window` | 320 | 104, 0.325 [0.276, 0.378] | 2, 0.006 [0.002, 0.022] | 2 |
| `n10_window` | 326 | 171, 0.525 [0.470, 0.578] | 90, 0.276 [0.230, 0.327] | 86, 0.264 [0.219, 0.314] |
| `egg_04` | 168 | 165, 0.982 [0.949, 0.994] | 168, 1.000 [0.978, 1.000] | 165 |
| `egg_05` | 199 | 199 | 199 | 199 |
| `year_12` | 131 | 131 | 130, 0.992 [0.958, 0.999] | 130 |
| `year_15` | 191 | 191 | 190, 0.995 [0.971, 0.999] | 190 |
| `n10_edge`, `n65_edge`, `missing_edge` | 100 each | 0 | 0 | 0 |
| `null`, the benchmark's | 10 | 9 | 0 | 0 |
| `n10_null`, `n65_null`, `missing_null` | 2, 5, 19 | 2, 4, 15 | 1, 1, 1 | 1, 1, 1 |

The share the worst admissible subset's removal leaves, among the same rejections:

| cell | least | 5th percentile | median | 95th percentile | most |
|---|---|---|---|---|---|
| `window`, the benchmark's | 0.57 | 0.63 | 0.72 | 0.80 | 0.82 |
| `n65_window` | 0.56 | 0.66 | 0.78 | 0.85 | 0.89 |
| `half` | 0.51 | 0.62 | 0.72 | 0.79 | 0.83 |
| `quarter` | 0.54 | 0.63 | 0.72 | 0.80 | 0.83 |
| `missing_window` | 0.49 | 0.56 | 0.69 | 0.77 | 0.82 |
| `n10_window` | 0.23 | 0.38 | 0.55 | 0.67 | 0.72 |
| `egg_04` | −0.20 | −0.15 | −0.03 | 0.19 | 0.47 |
| `egg_05` | −0.09 | −0.08 | −0.01 | 0.19 | 0.46 |
| `year_12` | −0.28 | −0.17 | 0.00 | 0.31 | 0.68 |
| `year_15` | −0.18 | −0.12 | −0.02 | 0.20 | 0.68 |

- **At thirty and sixty-five eggs the two kinds do not overlap much.** An even effect keeps 0.49 or more of itself in every one of 1,659 rejections, and a carrier keeps under a half in all but one of each year cell. The cut of one half sits at the lower edge of the even effects: the least are 0.49 to 0.57.
- **At ten eggs they overlap.** One egg of ten is a tenth of the trials, the share's limit, and its removal leaves a median 0.55. Every one of the 90 triggers under `half` is a single egg, and all 171 registered triggers are.
- **The registered gate triggers on an even effect** in 0.22 to 0.27 of rejections at thirty and sixty-five eggs with complete data, 0.33 with the missing seconds and 0.53 at ten eggs. By family in `window`: a single egg 60, a calendar year 17. In `n65_window`: 27 and 48.
- **`both` reads as `half` does,** but for the three `egg_04` rejections the registered gate lets through and the four ten-egg ones it does not trigger on.

**Result: the §7.4 outcome,** by production `assemble_base_outcome`, Test D read under the four smallest. Phase 4's enrichment present gives Outcome 1 where its absence gives Outcome 4, and the two arms differ in nothing else.

| cell | replicates | the gate read | no rejection | Outcome 3 | Outcome 1 or 4 | Outcome 7 | Outcome 12 | §7.5 | unlocalised |
|---|---|---|---|---|---|---|---|---|---|
| `null`, the benchmark's | 2,000 | as registered | 1,990 | 4 | 0 | 6 | 0 | 0 | 0 |
| | | `half`, `both` | 1,990 | 4 | 0 | 0 | 5 | 0 | 1 |
| `window`, the benchmark's | 400 | as registered | 41 | 22 | 243 | 71 | 1 | 21 | 1 |
| | | `half`, `both` | 41 | 22 | 314 | 0 | 1 | 21 | 1 |
| `n10_window` | 400 | as registered | 31 | 36 | 153 | 155 | 0 | 23 | 2 |
| | | `half` | 31 | 36 | 226 | 80 | 0 | 23 | 4 |
| | | `both` | 31 | 36 | 230 | 76 | 0 | 23 | 4 |
| `n65_window` | 400 | as registered | 26 | 36 | 254 | 63 | 0 | 21 | 0 |
| | | `half`, `both` | 26 | 36 | 315 | 0 | 1 | 21 | 1 |
| `half` | 400 | as registered | 49 | 28 | 232 | 74 | 0 | 15 | 2 |
| | | `half`, `both` | 49 | 28 | 304 | 0 | 0 | 16 | 3 |
| `quarter` | 400 | as registered | 33 | 21 | 247 | 75 | 0 | 21 | 3 |
| | | `half`, `both` | 33 | 21 | 322 | 0 | 0 | 21 | 3 |
| `missing_window` | 400 | as registered | 56 | 43 | 200 | 85 | 1 | 11 | 4 |
| | | `half`, `both` | 56 | 43 | 283 | 1 | 1 | 11 | 5 |
| `missing_null` | 2,000 | as registered | 1,980 | 14 | 0 | 5 | 0 | 1 | 0 |
| | | `half`, `both` | 1,980 | 14 | 1 | 0 | 4 | 1 | 0 |
| `egg_04` | 200 | as registered, `both` | 32 | 8 | 0 | 157 | 2 | 0 | 1 |
| | | `half` | 32 | 8 | 0 | 160 | 0 | 0 | 0 |
| `egg_05` | 200 | each of the three | 1 | 1 | 0 | 198 | 0 | 0 | 0 |
| `year_12` | 200 | as registered | 66 | 12 | 0 | 120 | 0 | 1 | 1 |
| | | `half`, `both` | 66 | 12 | 1 | 119 | 0 | 1 | 1 |
| `year_15` | 200 | as registered | 9 | 2 | 0 | 189 | 0 | 0 | 0 |
| | | `half`, `both` | 9 | 2 | 1 | 188 | 0 | 0 | 0 |
| `n10_edge`, `n65_edge`, `missing_edge` | 100 each | each of the three | 0 | 98, 99, 97 | 2, 1, 3 | 0 | 0 | 0 | 0 |
| `n10_null` | 400 | each of the three | 398 | 2 | 0 | 0 | 0 | 0 | 0 |
| `n65_null` | 400 | each of the three | 396 | 3 | 0 | 0 | 1 | 0 | 0 |

- **A real even effect reaches Outcome 1 or 4** in 0.58 to 0.64 of replicates under the registered gate at thirty and sixty-five eggs with complete data, and in 0.76 to 0.81 under `half`: 243 against 314 of 400 on the benchmark. Under six of eight the same cells read 228 to 258 and 299 to 322.
- **At ten eggs** it is 153 of 400 under the registered gate and 226 under `half`.
- **A carrier reaches it in 0 of 800 replicates under the registered gate and in 2 under `half`,** one in each year cell.
- **Under the benchmark null the registered gate is the last filter.** Nine of the ten chance rejections at or above the floor trigger it, and the six that had passed Test D read Outcome 7. Under `half` none triggers, and those six read Outcome 12 (five) and unlocalised (one). No null replicate of the benchmark reads Outcome 1 or 4 under any reading, since Phase 5 must reject too.

**The missing-data block.**

- **Test A is off its level.** With no effect it rejects at 0.05 in 137 of 2,000, 0.069, against 108 of 2,000 in the benchmark, and reads p above 0.95 in 334, 0.167 [0.151, 0.184], against 91. Both tails are heavy: p under 0.01 in 40 and above 0.99 in 216, against 23 and 17. The two cells are independent draws.
- **The statistic is centred and too wide.** Its mean is 4×10⁻⁷ (standard error 1.6×10⁻⁶) and its standard deviation 7.10×10⁻⁵, 1.205 times the benchmark null's 5.90×10⁻⁵.
- **A reading of why, which the spread fits and no experiment of its own isolated.** The events are the smaller arm, 450 against 4,500, and here the noisier: a feature averaged over 0.78 of the sub-paths has 1.28 times the variance. The unbiased statistic subtracts each arm's own variance, so it stays centred. The permutation pools the arms, and the pooled variance is 1.03 times the baselines'. The difference of means then has 1.23 times the variance the permutations give it. The measured ratio of standard deviations is 1.205.
- **Against the earlier records.** §4.5 quotes the measurement of `docs/phase3_diagnostics.md` 2026-11-11, with scattered seconds in one arm: "The linear headline at τ_s\* = 3 s stayed at its level in every arm". That was 40 windows against 80, B = 200, 400 replicates: 0.058 for this arm against a reference row of 0.062. `docs/phase3_diagnostics.md` 2026-11-18, another session's run at 450 against 4,500, reads the linear statistic at 0.050 to 0.065 with one block of up to 6/60 of every event's window empty, on 200 replicates. Here the events' share of complete sub-paths is 0.22 below the baselines', the seconds are scattered, and there are 2,000 replicates at B = 10,000. The reading of the mechanism predicts a spread ratio of 1.09 at 6/60, which 200 replicates would not resolve.
- **Test D keeps less.** Each perturbed window holds missing seconds of its own and rejects a little less often: ×0.75 in 356 of 388 and ×1.25 in 359, against 372 and 376 of 390 on the benchmark. The share of the unperturbed MMD² each window keeps is the benchmark's.
- **Phase 5 reads a clean rejection in every replicate,** the null's 2,000 among them, with a median statistic 60 times its floor, against 4.5 times for the claimed effect in `window`. The driver builds M_b as production does, `correlation_matrix(z_score(...))`, a missing trial read at zero. This is the open item of `docs/phase5_diagnostics.md` 2026-09-08 (second entry), commitment `s1-phase5-coverage-matching`: the spectral summaries follow the count of measured seconds. It is measured here at the tree run's size.
- **So one null replicate of 2,000 reads Outcome 1 or 4 under `half`,** and two under six of eight: a chance rejection that passed Test D, with Phase 5 rejecting for the missing seconds. Under the registered gate none does.

**The benchmark against the earlier runs.** `window` under the four smallest: a positive verdict in 337 of 400, 0.843, against 664 of 800, 0.830, in the second entry of 2026-11-17. Under six of eight 331 of 400 against 645 of 800. The registered gate triggers on 77 of 329 against 161 of 663. The null's rejections read robust in 14 of 108 against 12 of 105.

**What it says.**

- **Both readings of Test D carry to another egg count and to uneven events.** The four smallest keep 0.87 to 0.93 of a real effect's rejections and refuse 0.97 to 0.99 of a one-minute artefact's. Six of eight keep 0.84 to 0.91 and refuse 0.94 to 0.97, and miss the bar in `half` by 0.007.
- **Neither reaches 0.85 with the missing seconds,** 0.835 and 0.832, and in that world Test A itself is not at its level. The second fact is the larger one. By the reading above it belongs to §5.1's feature and §6.1's permutation at the registered allocation of ten baselines an event, wherever the events hold fewer complete sub-paths than their baselines.
- **The share reading does what line 4 asked** at thirty eggs, and at sixty-five and with uneven events, where no line was drawn: no trigger on 1,339 even-effect rejections, and all but two of 689 carrier rejections triggered. It raises Outcome 1 or 4 on the benchmark from 0.61 to 0.79.
- **It has two costs the lines did not draw.** At ten eggs it triggers on 0.28 of even effects. And it gives up the registered gate's hold on the null's chance rejections.
- **A carrier in one egg or one year reads a positive verdict** in 0.61 to 0.99 of replicates. Only the gate stops it, and each of the three readings does.

**The instrument.**

- `compose` read 1,660 records at one commit and one design digest and refused nothing. Composed again on the workstation from the copied records, `stress.json` is byte for byte the same. The records' checksums on Vanda and on the workstation agree.
- The benchmark `null`'s Test A rejects at 0.05 in 108 of 2,000; the exact two-sided binomial p against 0.05 is 0.41.
- The registered gate's verdict recomputed from each row's stored effect sizes is the verdict production gave, on every row.
- A recount written without the driver, each reading restated from the docstring (`results/study1_tree_stress_2026-11-18/scripts/recount.py`), reproduces every count of the three unregistered readings of Test D and the three of the gate on all 17 cells, and decides each of the 25 lines as `compose` did. It does not recount the registered reading of Test D, Test C's zones or the outcomes.
- The pilot's 17 rows equal replicate 0 of each cell field for field, timings aside, drawn again from the same seeds on other nodes.
- Each task's elapsed time was 1.003 to 1.004 times its processor time at the median on every node, and 1.006 at most.
- All 1,660 task logs hold one line, the record written.
- The edge cells are what the design says: the four overlapping windows that miss the first minute keep under 0.01 of the MMD² and reject in 2 to 11 of 100.
- Test C ran where it decides §7.2's class, and on the first 400 replicates of each block's own null. On those 400 a null's zone counts are fixed by the construction (1, 18, 60 and 321, a rank among the other 399) and carry no information.
- Before the run: the three earlier runs' records recomposed to their stored results byte for byte with the driver's new hooks in place, `rho_profile` was bit-identical on 33,750 profiles, and 97 of 98 and 25 of 25 planted faults were caught (the survivor was an unused option, removed). A pool read in the packs' order and not the replicates' was found on paper before submission and fixed, and a test now composes the run's own 1,660-task table (`cf22d1c`).

**What this does not establish.**

- **Anything about the archive,** or the floors at lock. Generator (ii)'s draws, the provisional floors of 2026-08-24, 450 of the calendar's 465 events, one seed.
- **How often the archive holds a second no egg reports, in what shape, or whether events and their baselines differ in it.** The missing-data world is one dose, one shape and one side: 8% of every event's seconds, single seconds, the baselines complete. A second with no egg needs every egg silent at once.
- **Test A's level at a smaller gap, with the seconds in blocks, or with the baselines the thinner arm.** The reading of the mechanism says the last is conservative. None was drawn here.
- **That the reading of the mechanism is right.** The spread is measured and the calculation fits it.
- **The floors at another egg count.** The effect, AUC and Phase-5 floors are thirty eggs'. At ten and sixty-five the median MMD² at the count's own ρ_w is 1.67 and 1.61 times the effect floor, against 1.69 at thirty.
- **A cut other than one half,** or a share reading that knows the egg count. The cut was fixed beforehand and the table above is all that was measured.
- **A carrier in two eggs, in a few years, or beside an even effect,** and a carrier at another size. The four cells are one egg and one year, at two sizes each.
- **Two assumptions moved together,** or a roster that changes within a set.
- **That 0.85 is the right bar.** It is the second confirmation run's.
- **The tree's null rate with Phase 4 run,** Test C under its own label permutation, the gate with re-matched baselines or real integrity metrics.

**What follows.** Nothing is changed by this entry. §6.4, §6.8.6, §4.5 and §6.7 stand as written. Four things are the owner's:

- the reading of Test D, between the four smallest, six of eight and the registered criterion;
- the gate's rule, where the share reading's two costs are now measured beside what it gains;
- §4.5's sentence on the linear headline, which this run's missing-data null does not bear out at the registered allocation, and the tolerance of the sixth criterion the owner chose on 2026-11-12, for which `docs/phase3_diagnostics.md` 2026-11-18 lists four options and reads the linear statistic only to 6/60;
- Phase 5's coverage tolerance, open since 2026-09-08.

Each change is a dated amendment of its own.

## 2026-11-19 — the gate read by share at a third, on fresh replicates: 14 of 14 lines held; it triggers on no even effect at thirty or sixty-five eggs and on 0.019 at ten, on 0.95 to 1.00 of carried effects, and with no effect it lets 19 positive verdicts in 8,000 through where the registered gate lets 6

**Why.** The entry above read §6.8.6's gate by the share of the effect a subset carries, at a half. At thirty and sixty-five eggs that reading told a carried effect from an even one. It had two costs no line was drawn for: at ten eggs it triggered on 0.28 of even effects, and it triggered on none of the chance rejections of a set with no effect. On 2026-11-18 the owner asked for the share reading to be confirmed on fresh replicates. The candidate, the cells and the lines are fixed in `scripts/study1_gate_share.py`'s docstring (`aea08ff`) before any replicate.

**The candidate.** An effect at or above the floor triggers the gate when the worst admissible subset's removal leaves less than a third of it. Below the floor the gate is not applicable, as registered. The cut was read from the rows of the entry above, after that run: at a third the reading triggered there on 6 of 326 even-effect rejections at ten eggs and on 673 of 689 carried ones. That is why these replicates are fresh.

**The design.** Fourteen cells at three egg counts, 11,000 replicates, under a seed of the run's own. Each count has a cell with no effect, an even effect at its own ρ_w(N), an effect carried by one egg and one carried by the 33 events of one year. Otherwise the stress run's size, floors, 450 events and replicate. The carrier egg's shift at ten and sixty-five eggs is thirty eggs' 0.04 SD scaled by √(N/30), which holds the shift of the network score; it was not tuned.

**The readings.** Test D is read as §6.4 reads it since amendment 2026-11-18, by production's `window_robust`. The gate is read five ways: as registered; at a third, the candidate; at a half and at a quarter; and `scaled_half`, a half with a single egg's removal read against what an even pairwise effect keeps at that egg count, ((N − 2)/(N − 1))². Three lines were drawn for the candidate, fourteen cells in all.

**Run.** Vanda, `CFP05-SF-180`, through `scripts/hpc/calibration/study1_gate_share_vanda.pbs` as committed at `2b71c3d`, pinned at `aea08ff`. The clone `~/gcpsig-tree` was at `2b71c3d` and every record names it.

- Pilot `1586575`: one replicate a cell on 14 cores of CN-009, 00:32 to 00:58 +08, exit 0. Each task's elapsed time was its processor time.
- Five jobs of a whole 72-core node each, a fifth of the tasks a job: `1586656` (CN-122, 01:08 to 05:16), `1586657` (CN-093, 01:09 to 05:22), `1586658` (CN-130, 01:15 to 05:26), `1586659` (CN-112, 01:28 to 05:45) and `1586660` (CN-062, 02:50 to 06:54). Every job exit 0.
- 2,200 records, 11,000 replicates. No task failed.
- Seed 2026111802. Plan sha256 `18ccccd7…`, design digest `09ea096f…`, composed `share.json` sha256 `e076314a…`. The plan carries the tree run's 400 null-cell AUCs.
- Cost: 1,344 core-hours of process time, and 1,505 charged for the five jobs and 6 for the pilot. A job took 4 h 04 min to 4 h 18 min and the largest peak RSS was 2.20 GB. A replicate on which Test A rejects cost about 980 core-seconds at ten eggs, 1,160 at thirty and 1,490 at sixty-five.
- The records, the plans, the logs and `share.json` are in `results/study1_gate_share_2026-11-19/`, outside the repository, and in `~/gate_share` on Vanda.

**Result: the 14 lines.** `compose` reads all 14 held. A line is read on the measured share, as fixed beforehand.

| line | cell | measured | 95% Wilson interval | needed | held |
|---|---|---|---|---|---|
| an even effect survives | `window`: thirty eggs, ρ_w in the analysed 900 s | 0 of 340, 0.000 | [0.000, 0.011] | at most 0.05 | yes |
|  | `n10_window`: ten eggs, the same | 13 of 671, 0.019 | [0.011, 0.033] |  | yes |
|  | `n65_window`: sixty-five eggs, the same | 0 of 164, 0.000 | [0.000, 0.023] |  | yes |
| a carried effect is caught | `egg_04`: thirty eggs, one egg at 0.04 SD | 175 of 175, 1.000 | [0.979, 1.000] | at least 0.90 | yes |
|  | `egg_05`: thirty eggs, one egg at 0.05 SD | 193 of 197, 0.980 | [0.949, 0.992] |  | yes |
|  | `year_12`: thirty eggs, 2009 at 12 ρ_w | 133 of 137, 0.971 | [0.927, 0.989] |  | yes |
|  | `year_15`: thirty eggs, 2009 at 15 ρ_w | 188 of 191, 0.984 | [0.955, 0.995] |  | yes |
|  | `n10_egg`: ten eggs, one egg at 0.023 SD | 171 of 171, 1.000 | [0.978, 1.000] |  | yes |
|  | `n10_year`: ten eggs, 2009 at 12 ρ_w | 135 of 137, 0.985 | [0.948, 0.996] |  | yes |
|  | `n65_egg`: sixty-five eggs, one egg at 0.059 SD | 174 of 176, 0.989 | [0.960, 0.997] |  | yes |
|  | `n65_year`: sixty-five eggs, 2009 at 12 ρ_w | 130 of 137, 0.949 | [0.898, 0.975] |  | yes |
| what the gate lets through with no effect | `null`: thirty eggs, no effect | 7 of 4,000, 0.0018; upper tail 1.00 | [0.0008, 0.0036] | an upper tail of at least 0.01 against 0.005 | yes |
|  | `n10_null`: ten eggs, no effect | 8 of 2,000, 0.0040; upper tail 0.78 | [0.0020, 0.0079] |  | yes |
|  | `n65_null`: sixty-five eggs, no effect | 4 of 2,000, 0.0020; upper tail 0.99 | [0.0008, 0.0051] |  | yes |

The first two lines count triggers among the rejections at or above the floor, the ones the gate applies to. The third counts, among all of a cell's replicates, the positive verdicts the candidate does not trigger on.

**Result: the five readings on the same rows.** Triggers among the rejections at or above the floor. Only the candidate's column was held to a line.

| cell | rejections at or above the floor | as registered | a third (the candidate) | a half | a quarter | `scaled_half` |
|---|---|---|---|---|---|---|
| `window` | 340 | 96, 0.282 | 0, 0.000 | 0, 0.000 | 0, 0.000 | 0, 0.000 |
| `n10_window` | 671 | 366, 0.545 | 13, 0.019 | 218, 0.325 | 2, 0.003 | 35, 0.052 |
| `n65_window` | 164 | 35, 0.213 | 0, 0.000 | 1, 0.006 | 0, 0.000 | 1, 0.006 |
| `egg_04` | 175 | 175, 1.000 | 175, 1.000 | 175, 1.000 | 175, 1.000 | 175, 1.000 |
| `egg_05` | 197 | 197, 1.000 | 193, 0.980 | 196, 0.995 | 192, 0.975 | 195, 0.990 |
| `year_12` | 137 | 135, 0.985 | 133, 0.971 | 135, 0.985 | 129, 0.942 | 135, 0.985 |
| `year_15` | 191 | 189, 0.990 | 188, 0.984 | 191, 1.000 | 185, 0.969 | 191, 1.000 |
| `n10_egg` | 171 | 171, 1.000 | 171, 1.000 | 171, 1.000 | 171, 1.000 | 171, 1.000 |
| `n10_year` | 137 | 136, 0.993 | 135, 0.985 | 137, 1.000 | 133, 0.971 | 137, 1.000 |
| `n65_egg` | 176 | 176, 1.000 | 174, 0.989 | 176, 1.000 | 172, 0.977 | 176, 1.000 |
| `n65_year` | 137 | 134, 0.978 | 130, 0.949 | 133, 0.971 | 127, 0.927 | 133, 0.971 |
| `null` | 17 | 13 | 0 | 0 | 0 | 0 |
| `n10_null` | 11 | 10 | 0 | 4 | 0 | 2 |
| `n65_null` | 10 | 8 | 0 | 0 | 0 | 0 |

- **At a half the reading fails at ten eggs again,** 0.325, against 0.276 in the entry above.
- **A quarter triggers on almost no even effect at ten eggs,** 2 of 671, and catches less: 0.927 and 0.942 of the two year carriers nearest the floor at sixty-five and thirty eggs.
- **`scaled_half` reads 0.052 at ten eggs,** over the 0.05 the candidate was held to, and catches 0.971 to 1.000.
- **The registered gate triggers on an even effect** in 0.282 of rejections at thirty eggs, 0.213 at sixty-five and 0.545 at ten.

The share the worst admissible subset's removal leaves, among the same rejections:

| cell | median effect, in floors | least | 5th percentile | median | 95th percentile | most |
|---|---|---|---|---|---|---|
| `window` | 1.80 | 0.56 | 0.63 | 0.73 | 0.80 | 0.86 |
| `n10_window` | 1.79 | 0.20 | 0.39 | 0.54 | 0.66 | 0.73 |
| `n65_window` | 1.79 | 0.41 | 0.67 | 0.79 | 0.84 | 0.86 |
| `egg_04` | 2.11 | −0.17 | −0.14 | −0.05 | 0.10 | 0.15 |
| `egg_05` | 3.18 | −0.09 | −0.08 | −0.03 | 0.21 | 0.67 |
| `year_12` | 1.55 | −0.25 | −0.19 | −0.06 | 0.30 | 0.60 |
| `year_15` | 2.32 | −0.16 | −0.13 | −0.03 | 0.19 | 0.48 |
| `n10_egg` | 2.19 | −0.19 | −0.13 | −0.03 | 0.10 | 0.21 |
| `n10_year` | 1.60 | −0.22 | −0.19 | −0.04 | 0.21 | 0.47 |
| `n65_egg` | 2.08 | −0.18 | −0.14 | −0.05 | 0.15 | 0.45 |
| `n65_year` | 1.59 | −0.23 | −0.19 | −0.03 | 0.46 | 0.64 |

- All 13 triggers on an even effect at ten eggs are a single egg's removal.
- The candidate misses 22 of the 1,321 carried rejections it applies to. The share left in them is 0.34 to 0.67, and in 18 the effect is under two floors.

**Result: the §7.4 outcome,** by production `assemble_base_outcome`, Test D read as §6.4 now reads it. Phase 4's enrichment present gives Outcome 1 where its absence gives Outcome 4, and the two arms differ in nothing else.

| cell | replicates | the gate read | no rejection | Outcome 3 | Outcome 1 or 4 | Outcome 7 | Outcome 12 | §7.5 | unlocalised |
|---|---|---|---|---|---|---|---|---|---|
| `window` | 400 | as registered | 37 | 25 | 239 | 82 | 0 | 16 | 1 |
| | | a third | 37 | 25 | 321 | 0 | 0 | 16 | 1 |
| `n10_window` | 800 | as registered | 46 | 77 | 300 | 327 | 0 | 47 | 3 |
| | | a third | 46 | 77 | 615 | 10 | 1 | 47 | 4 |
| `n65_window` | 200 | as registered | 19 | 9 | 126 | 32 | 0 | 13 | 1 |
| | | a third | 19 | 9 | 158 | 0 | 0 | 13 | 1 |
| `egg_04` | 200 | either | 24 | 11 | 0 | 164 | 0 | 1 | 0 |
| `egg_05` | 200 | as registered | 3 | 1 | 0 | 196 | 0 | 0 | 0 |
| | | a third | 3 | 1 | 0 | 192 | 4 | 0 | 0 |
| `year_12` | 200 | as registered | 62 | 21 | 1 | 114 | 1 | 1 | 0 |
| | | a third | 62 | 21 | 2 | 113 | 1 | 1 | 0 |
| `year_15` | 200 | as registered | 9 | 5 | 2 | 184 | 0 | 0 | 0 |
| | | a third | 9 | 5 | 3 | 183 | 0 | 0 | 0 |
| `n10_egg` | 200 | either | 26 | 5 | 0 | 166 | 0 | 3 | 0 |
| `n10_year` | 200 | as registered | 55 | 16 | 1 | 123 | 0 | 5 | 0 |
| | | a third | 55 | 16 | 2 | 122 | 0 | 5 | 0 |
| `n65_egg` | 200 | as registered | 24 | 9 | 0 | 167 | 0 | 0 | 0 |
| | | a third | 24 | 9 | 0 | 165 | 1 | 0 | 1 |
| `n65_year` | 200 | as registered | 62 | 19 | 3 | 115 | 0 | 1 | 0 |
| | | a third | 62 | 19 | 5 | 112 | 1 | 1 | 0 |
| `null` | 4,000 | as registered | 3,981 | 12 | 0 | 4 | 3 | 0 | 0 |
| | | a third | 3,981 | 12 | 0 | 0 | 6 | 0 | 1 |
| `n10_null` | 2,000 | as registered | 1,984 | 8 | 0 | 6 | 1 | 1 | 0 |
| | | a third | 1,984 | 8 | 0 | 0 | 7 | 1 | 0 |
| `n65_null` | 2,000 | as registered | 1,989 | 7 | 0 | 3 | 1 | 0 | 0 |
| | | a third | 1,989 | 7 | 0 | 0 | 4 | 0 | 0 |

- **An even effect reaches Outcome 1 or 4** in 0.60 of replicates under the registered gate and 0.80 under the candidate at thirty eggs (239 and 321 of 400), 0.63 and 0.79 at sixty-five, and 0.38 and 0.77 at ten.
- **A carried effect reaches it** in 7 of 1,600 replicates under the registered gate and in 12 under the candidate, every one a year carrier. An egg carrier holds no correlation, so Phase 5 does not reject and Outcome 1 is closed to it under either reading.
- **With no effect no replicate of 8,000 reaches Outcome 1 or 4** under either reading.

**What the gate lets through with no effect.** Positive verdicts the gate does not trigger on, in the three null cells together:

| | as registered | a third |
|---|---|---|
| chance rejections at or above the floor that trigger, of 38 | 31 | 0 |
| positive verdicts let through, of 8,000 replicates | 6 | 19 |
| which read Outcome 12 | 5 | 17 |
| which read §7.5 or unlocalised | 1 | 2 |

- The 19 are 0.24% of the replicates, and each cell's count is under Test A's own bound: a positive verdict needs Test A in or near its clean-rejection zone, p under 0.005.
- Seventeen of the eighteen that are clean and robust read a directional locus, which is why they read Outcome 12.
- Under the registered gate the thirteen that trigger read Outcome 7.

**Against the rows that suggested it.** At a third: ten eggs 6 of 326 there and 13 of 671 here, 0.018 and 0.019; thirty-egg carriers 673 of 689 there and 689 of 700 here, 0.977 and 0.984. Nothing shrank.

**What it says.**

- **The reading at a third is confirmed on the lines fixed before the run,** at ten, thirty and sixty-five eggs.
- **It removes the registered gate's cost to a real effect.** The registered gate triggers on a fifth to a half of even effects at the claimed size, by egg count, and the candidate on none of 504 at thirty and sixty-five eggs and 0.019 at ten.
- **It catches a carried effect a little less often than the registered gate:** 1,299 of 1,321 against 1,313, the misses nearly all within two floors.
- **It is not a guard against chance rejections,** and the registered gate was one by accident of the floor: 19 positive verdicts in 8,000 pass, against 6. They read Outcome 12 and none reads Outcome 1 or 4.
- **A third is the cut of the three that holds both lines at ten eggs with room.** A half fails there, a quarter gives up carriers near the floor, and the egg-count scaling reads 0.052.

**The instrument.**

- `compose` read 2,200 records at one commit and one design digest and refused nothing. Composed again on the workstation from the copied records, `share.json` is byte for byte the same. The records' checksums on Vanda and on the workstation agree.
- The thirty-egg `null`'s Test A rejects at 0.05 in 211 of 4,000; the exact two-sided binomial p against 0.05 is 0.42. At ten eggs it is 96 of 2,000 and at sixty-five 114 of 2,000, an upper tail of 0.085.
- The registered gate's verdict recomputed from each row's stored effect sizes is the verdict production gave, on every row.
- A recount written without the driver, with §7.2's verdict and every reading restated from the docstring and the pre-registration (`results/study1_gate_share_2026-11-19/scripts/recount.py`), reproduces every count of the five readings on all 14 cells, every count of what each lets through, and decides each of the 14 lines as `compose` did. It does not recount the outcomes.
- The pilot's 14 rows equal replicate 0 of each cell field for field, timings aside, drawn again from the same seeds on other nodes. In the pilot the smaller year carrier at thirty eggs did not reject at its one replicate; in the run that cell rejects in 186 of 200.
- Each task's elapsed time was 1.003 to 1.004 times its processor time at the median on every node, and 1.006 at most.
- All 2,200 task logs hold one line, the record written.
- Before the run: 45 planted faults in the driver and in the pool function it shares were each caught, two of them only after a test for a line that does not hold was added and the stress driver's tests were run beside this one's; the stress run's, the tree run's and the two Test D runs' records recomposed to their stored results byte for byte.
- The full test suite was not completed at the run's commit: the workstation ran short of memory and the run was stopped at 34% with no failure. The tests of `supervised/`, the audits and the four drivers had passed.

**What this does not establish.**

- **Anything about the archive,** or the floors at lock. Generator (ii)'s draws, the provisional floors of 2026-08-24 used at every egg count, 450 of the calendar's 465 events, one seed.
- **A roster that changes within a set,** or an egg count other than these three. Under ten eggs a single egg is over §6.8.6's tenth and is not admissible.
- **A carried effect of another kind:** two or more eggs, a few years, a carrier beside an even effect, or another size. Each carrier here is one egg or one year within about three floors.
- **Missing data and uneven events on fresh replicates.** On the entry above's rows the reading at a third triggered on none of 320 and none of 670.
- **That 0.05 and 0.90 are the right bars,** or that a third is the best cut. Three cuts were read.
- **That the null's 0.24% is acceptable.** Line 3 bounds it by Test A's own cut; whether a gate should also stop chance rejections is not a measurement.
- **The tree's null rate with Phase 4 run,** Test C under its own label permutation, the gate with re-matched baselines or real integrity metrics.

**What follows.** Nothing is changed by this entry. §6.8.6 stands as written, and the gate's rule is the owner's decision: the reading at a third, the registered rule, or another. A change is a dated amendment of its own, and it would reach §6.8.6's validation plan and Outcome 7's wording with it.

## 2026-11-19 (second entry) — Test C's interval, tier 2: on each replicate's own 1,000 label permutations the permutation-shift interval covers its target in 95 of 100, as wide as its stand-in (median ratio 1.008); the rule reads it confirmed

**Why.** The core tier (2026-11-12) read the permutation-shift interval as the leader. There the null arm's AUCs stood in for each replicate's own label permutations. Tier 2 reads the interval on each replicate's own permutations, under the details fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-12, tier 2, and its note of 2026-11-13). It moves no registered value. The choice of interval is the owner's, as its own amendment (amendment 2026-11-09, decision 2).

**Run.** `scripts/study1_test_c_interval.py` at `f93ccc5`, seed 2026110901, stream 2. The core tier's effect replicates 0–99 were redrawn. Each one's 4,950 labels were permuted 1,000 times, with the full nested 5 × 5 CV run again on each permutation: 1,000 tasks of 100 permutations, on Atlas from the clone `~/gcpsig-testci`.
- **`1040558[]`, from 2026-11-12:** 912 records. 72 tasks were never reached in packs 0, 2 and 3, which were killed at their walltime. 16 ran and were refused by the driver's end-of-task check: 24 tasks ending together on one clone left `git` unable to read the tree in time (the git race; 2026-11-12 entry, run).
- **`1045118[]`, 2026-11-18 to 19:** those 88 tasks as one-core subjobs on the `serial` queue. A parallel retry, `1045114[]`, was held and deleted unrun so that no task ran twice. All 88 wrote their records, and no end check refused, with the tasks ending apart.
- **Records:** written 2026-11-13 01:04 to 2026-11-19 14:38. 9,086 core-hours of recorded task time, at a median 302 s a permutation. The estimate of 2026-11-13 was about 13,000; work lost in the killed packs is not in the figure.
- **Composed 2026-11-19** on Atlas's login node, from the same clone and its environment (`~/gcpsig-mm`), in 182 s. 1,000 records at one commit, every redrawn replicate's fold AUCs equal to the core tier's record of it. `tier2.json` md5 `cd9d405d…` is on `/hpctmp/e1353371/s1_testc_interval`, outside the repository, with copies of it and the core tier's `intervals.json` (`fb34b257…`) in `results/study1_test_c_interval/atlas/`. `/hpctmp` purges after 60 days.

**Result.** The target is the core tier's: each replicate's mean fold-mean AUC over the other 999 effect replicates. Coverage is given with its 95% Wilson interval. Misses are intervals wholly below or wholly above the target.

| on the same 100 effect replicates at ρ* | own null (tier 2) | stand-in (the core tier's null arm) |
|---|---|---|
| covers its target | **0.95** (0.888–0.978) | 0.95 (0.888–0.978) |
| misses below / above | 1 / 4 | 1 / 4 |
| median half-width | 0.0388 | 0.0384 |
| wholly above 0.5 | 0.66 | 0.66 |

- **Width.** The own-null interval's half-width over the stand-in's: median **1.008**, 5th to 95th percentile 0.960 to 1.055.
- **Agreement.** The two agree about lying wholly above 0.5 on 98 of 100 replicates.
- **Centre.** The own nulls' mean centre, less 0.5, is −9.4 × 10⁻⁶.
- **The redraw.** The largest fold-AUC difference between a redrawn replicate and the core tier's record is 0.0; the design allowed 10⁻³.

**The rule's reading.** Coverage holds: 0.95 lies in its Wilson interval, 0.888 to 0.978. Width holds: the median ratio of 1.008 lies in [0.90, 1.10]. **Candidate 4, the permutation shift, is confirmed.**

**Reading it honestly.**
- **The test is consistency with 95%, not precision.** At 100 replicates the Wilson interval spans 0.888 to 0.978, as the design said it would (±0.05).
- **The stand-in was a good proxy.** On these replicates the two intervals are nearly the same interval: the same misses, a width ratio of 1.008, and 98 of 100 agreeing about 0.5. Each replicate's own permutation null centres on 0.5 to within 10⁻⁵, as exchangeability says it should. So the core tier's coverage of 0.949 under the effect carries over to the construction §6.3 would actually run.
- **B differs from the real run.** Here the quantiles come from 1,000 permutations a replicate. On the archive they would come from the 10,000 the label-permutation p runs, which are the same fits. The interval then costs nothing beyond the p, and its Monte Carlo error is smaller than here.

**What follows.** The choice between the two eligible candidates is the owner's, as its own amendment.
- **The permutation shift:** the rule's leader, now confirmed on each replicate's own null.
- **Nadeau–Bengio:** null coverage 0.955 and effect coverage 0.958 in the core tier, with an interval 22% wider. At ρ\* it lies wholly above 0.5 in 39.4% of replicates, against 61.1% for the permutation shift.

Until the choice, the Phase-3 driver reports the per-fold t-interval and labels it as a placeholder (`supervised/phase3/driver.py`). Wiring the chosen construction into the record follows the amendment. For the permutation shift, it would read the quantiles of the label-permutation blocks' AUCs, which `phase3/record.py` already holds.

**What it does not establish.**
- Coverage under the null with each replicate's own permutations; exchangeability gives it, up to the CV's own randomness, and it was not run.
- Coverage at any other ρ, geometry or depth, and the quantiles at B = 10,000.
- The real archive's AUC distribution.

## 2026-11-19 (third entry) — the cut of the gate's share reading across its range: both of its lines hold for cuts from 0.22 to 0.39 on the fresh rows and from 0.23 to 0.38 on the stress run's; a third is inside both and a seventh is not

**Why.** This date's first entry confirmed the share reading of §6.8.6's gate at a third. On 2026-11-19 the owner asked where a third came from and why not a seventh: a cut needs a citation or a reason. No source gives a cut for this statistic. This entry reads the rows already drawn at other cuts, to say what range of cuts a third stands for. It is post hoc. Nothing here was fixed before the rows were drawn, and no replicate was drawn for it.

**How a third was reached.**

1. Before the stress run (2026-11-18) a half was fixed as the share reading, on a round-number judgment.
2. At ten eggs it triggered on 0.276 of even effects.
3. Six cuts were then read on that run's rows, and a third was taken as the round fraction at which both rates looked acceptable (`results/study1_tree_stress_2026-11-18/scripts/share_cuts.log`).
4. The run of this date's first entry held that choice to lines fixed beforehand on fresh replicates, with a half, a quarter and an egg-count scaling beside it.

**What is read.** For each rejection at or above the floor, the share of the effect that the worst admissible subset's removal leaves. A cut triggers on the shares under it. The two lines are that entry's: an even effect triggers in at most 0.05 of such rejections in every even cell, and a carried effect is caught in at least 0.90 in every carrier cell. Its third line does not bound the cut: at a third and at every cut under it the reading triggers on none of the 38 chance rejections.

**Result: the fresh rows** (the first entry's 2,200 records).

| cut | even effect triggers: ten eggs | thirty | sixty-five | weakest carrier caught (`n65_year`) | all eight carriers | lines |
|---|---|---|---|---|---|---|
| a half | 218 of 671, 0.325 | 0 of 340 | 1 of 164 | 133 of 137, 0.971 | 1,314 of 1,321, 0.995 | the even line fails |
| 0.45 | 100, 0.149 | 0 | 1 | 130, 0.949 | 1,307, 0.989 | the even line fails |
| 0.40 | 41, 0.061 | 0 | 0 | 130, 0.949 | 1,305, 0.988 | the even line fails |
| three eighths | 26, 0.039 | 0 | 0 | 130, 0.949 | 1,303, 0.986 | both hold |
| a third | 13, 0.019 | 0 | 0 | 130, 0.949 | 1,299, 0.983 | both hold |
| 0.30 | 9, 0.013 | 0 | 0 | 129, 0.942 | 1,293, 0.979 | both hold |
| a quarter | 2, 0.003 | 0 | 0 | 127, 0.927 | 1,284, 0.972 | both hold |
| a fifth | 1, 0.001 | 0 | 0 | 123, 0.898 | 1,264, 0.957 | the carrier line fails |
| a sixth | 0 | 0 | 0 | 119, 0.869 | 1,241, 0.939 | the carrier line fails |
| a seventh | 0 | 0 | 0 | 116, 0.847 | 1,220, 0.924 | the carrier line fails |
| a tenth | 0 | 0 | 0 | 109, 0.796 | 1,158, 0.877 | the carrier line fails |

**Result: the stress run's rows** (the 2026-11-18 entry's 1,660 records; four carriers, all at thirty eggs).

| cut | even effect triggers: ten eggs | the five other even cells | weakest carrier caught (`year_12`) | all four carriers | lines |
|---|---|---|---|---|---|
| a half | 90 of 326, 0.276 | 2 of 1,659 | 130 of 131, 0.992 | 687 of 689, 0.997 | the even line fails |
| 0.45 | 52, 0.160 | 0 | 129, 0.985 | 684, 0.993 | the even line fails |
| 0.40 | 29, 0.089 | 0 | 128, 0.977 | 681, 0.988 | the even line fails |
| three eighths | 13, 0.040 | 0 | 128, 0.977 | 678, 0.984 | both hold |
| a third | 6, 0.018 | 0 | 125, 0.954 | 673, 0.977 | both hold |
| 0.30 | 2, 0.006 | 0 | 124, 0.947 | 671, 0.974 | both hold |
| a quarter | 1, 0.003 | 0 | 122, 0.931 | 665, 0.965 | both hold |
| a fifth | 0 | 0 | 113, 0.863 | 645, 0.936 | the carrier line fails |
| a sixth | 0 | 0 | 112, 0.855 | 640, 0.929 | the carrier line fails |
| a seventh | 0 | 0 | 107, 0.817 | 629, 0.913 | the carrier line fails |
| a tenth | 0 | 0 | 94, 0.718 | 594, 0.862 | the carrier line fails |

The five other even cells are thirty and sixty-five eggs at ρ_w, the effect in a half and in a quarter of the events, and 8% of each event's seconds unreported.

**The range, exactly.** The even line holds for a cut up to the share at which one more trigger would pass 0.05, and the carrier line for a cut above the share at which one fewer catch would pass under 0.90.

| rows | the even line holds up to | set by | the carrier line holds above | set by |
|---|---|---|---|---|
| fresh | 0.3895 | ten eggs, the 34th smallest of 671 shares | 0.2199 | `n65_year`, the 124th smallest of 137 |
| stress run | 0.3827 | ten eggs, the 17th smallest of 326 | 0.2266 | `year_12`, the 118th smallest of 131 |

- **A third, 0.333, is inside both ranges.**
- **A seventh, 0.143, is outside both,** on the carrier side.
- At thirty and sixty-five eggs the even line would hold up to 0.63 and 0.67 on the fresh rows. Ten eggs sets the upper end, the smallest roster at which one egg is admissible.
- Every carrier but the weakest is caught in 0.90 at any cut above 0.18 on the fresh rows. The weakest sets the lower end.

**Why the range sits there.** The two cases leave different shares, and the cut has to clear each side's noise.

- **A carried effect** leaves about none of itself without its carrier: a median of −0.03 to −0.06 of the effect in every carrier cell. What is left is noise about zero, and its 95th percentile is 0.10 to 0.46 of the effect. A cut of a seventh sits inside that noise.
- **An even effect** keeps about ((N − 2)/(N − 1))² without one egg, 0.79 at ten eggs, 0.93 at thirty and 0.97 at sixty-five, and about all of itself without one year. The gate reads the worst of every admissible removal, so the measured share is lower: a median of 0.54, 0.73 and 0.79, and a 5th percentile of 0.39, 0.63 and 0.67.

**The earlier runs at a third.** The three runs before the stress run drew thirty-egg even effects, edge artefacts and sets with no effect, and no carrier. Their recorded gate verdicts are the floor reading's.

| run | entry | rejections at or above the floor | triggered against the floor | triggered at a third |
|---|---|---|---|---|
| the tree under a true effect | 2026-11-16, second | 2,619 | 323 | 0 |
| Test D's candidate reading | 2026-11-17 | 721 | 120 | 0 |
| Test D's four smallest | 2026-11-17, second | 2,822 | 492 | 0 |

- On §6.8.7's anchor at ρ_w the floor reading triggered on 84 of 335, 81 of 328 and 161 of 663 rejections, 0.24 to 0.25. At a third it triggers on none.
- The same holds in every cell of the three runs: none of 6,162.

**The small two-sided control.** `genuineness_control`'s recorded counts over ten seeds are the same under the share reading: the rule held on 10 of 10 at a carrier shift of 6, on 0 of 10 at 3, on 5 of 10 at eleven eggs and on 1 of 10 at 59 s a window. Where it does not hold, the carrier arm's effect is under the control's own floor, which neither reading reaches.

**What it says.**

- **A third is not derived, and no source is cited for it.** It is one cut of a range that holds both lines, and the range is the reason for it: about 0.22 to 0.39, on two sets of rows drawn under different seeds.
- **A seventh is outside the range.** It catches 0.85 and 0.82 of the weakest carrier, and it gains nothing on an even effect, which a fifth already triggers on once in 671.
- **Within the range the choice is a judgment.** A third leaves room at ten eggs, 0.019 against 0.05, and catches more of the weakest carrier than a quarter does, 0.949 against 0.927.

**The instrument.**

- `cut_range.py` reads the records alone and imports no project code. At a half, a third and a quarter its counts equal the composed `share.json`'s on all 14 cells (42 counts, `check_cut_range.log`), and on the stress rows they equal `share_cuts.log`.
- `reread.py` recomputes each recorded verdict from the row's own effect sizes and stops on a disagreement. It found none among the three runs' 2,979, 990 and 3,274 rejections, nor among the stress run's 3,731.
- **A recorded replicate drawn again.** The measurement drivers now restate the floor reading for their rows, since production reads the share. Replicate 4 of the fresh run's `window` cell is one on which the two differ: its record reads triggered on one egg, whose removal leaves 0.74 floors of an effect of 1.14, 0.65 of it. Drawn again on the workstation at the working tree, it holds the recorded verdict and trigger, every recorded permutation p-value and the recorded locus. Its 22 effect sizes that differ do so by a relative 4 × 10⁻¹¹ at most. The workstation is another machine than the node that drew the record, and which of machine and library accounts for that was not looked into. Production reads the same replicate as survived.
- The five recorded runs (the tree run, the two Test D runs, the stress run and the fresh run) recompose to their stored documents byte for byte at the working tree.
- 26 planted faults in the rule, the control's reading and the drivers' floor reading were each caught by a failing test, after an unmutated run passed.
- The scripts and their logs are in `results/study1_gate_amendment_2026-11-19/`, outside the repository.

**What this does not establish.**

- **That 0.05 and 0.90 are the right bars.** Both are choices. Other bars give another range.
- **A range for the archive.** It is this simulator's: generator (ii), the provisional floors, ten, thirty and sixty-five eggs, and carriers of one egg or one year whose effect is 1.6 to 3.2 floors at the median.
- **The lower end for a weaker carrier.** It is set by the weakest carrier drawn. One nearer the floor leaves a noisier share and would raise it.
- **The upper end under ten eggs.** There a single egg is over §6.8.6's tenth and is not admissible.
- **An effect carried by the integrity sliver.** No run drew one: each draws its integrity metrics independently of the effect.
- **The ends to more than two figures.** Each is one order statistic of 131 to 671 shares, and both sets of rows had been seen when the cuts were read.

**What follows.** On 2026-11-19 the owner adopted the reading at a third (`docs/amendments.md` 2026-11-19, second entry).

## 2026-11-19 (fourth entry) — the rule of a third on the two arms it had not been read on: 11 of 11 lines held; an effect carried by the worst-integrity windows is caught in 185 of 187 and in 200 of 200, an even effect is read as carried in none of 655, and the gate-validation's two arms pass on 200 of 200 each

**Why.** The owner adopted the rule of a third for §6.8.6's gate on 2026-11-19 (`docs/amendments.md` 2026-11-19, second entry). Two things had not been read under it, and the owner's instruction of the same day was to measure both.

- **An effect carried by the worst-integrity windows.** Only the 2026-10-30 run drew one. It read every count against the floor, and its rows were not kept.
- **The gate-validation's two arms** (§6.8.6, §10): a uniform effect at 2ρ_w, which must survive, and a 0.1-SD shift on one egg, which must trigger on that egg. They had not been run at the registered size under either rule.

**Run.** `scripts/study1_gate_third_arms.py`, the driver as of `3235ee6`, run on Vanda from `c76ffd0` with `scripts/hpc/calibration/study1_gate_third_arms_vanda.pbs`.

- Job `1592096`: one whole node, CN-091, 72 cores, 09:42:21Z to 10:16:13Z on 2026-11-19, 33 min 53 s, exit 0. 30.6 core-hours of process time and a peak of 13.1 GB.
- Pilot `1592019`: CN-152, three cores, one replicate a stage, 09:13:01Z to 09:21:00Z, exit 0.
- Charged to `CFP05-SF-180`, as the run of this date's first entry was: about 41 core-hours for the two jobs once the ledger settles. At 18:20 SGT the balance read 56,124.2 of 58,000, with the 364.5 core-hours the two jobs requested still held.

**Part S: the 2026-10-30 run drawn again.** `scripts/study1_genuineness_sliver.py` on its recorded seed tags, `[20261030, 51, r]` and `[20261030, 52, r]`: `windows`, 200 replicates of ten arms, and `eggs`, 20 replicates of six. The geometry is that entry's: 450 event windows against 4,500 baselines, 30 eggs, T = 900 s, τ_s = 3, L = 5, c = 0.5, the floor 2.5866×10⁻⁴ and 15 year groups. A row holds the full effect and what each removal leaves, so both rules are read off the same row.

- The driver holds the 57 counts of that entry's three tables (`RECORDED`), and the read compares them with the floor reading of the new rows. **All 57 are reproduced,** at a later commit and on another machine than the workstation that drew them. These are that entry's rows.

**Part V: the validation's two arms.** Production's `validation_replicate`, 200 replicates an arm, at the registered plan: 450 events, 4,500 baselines, 30 eggs, T = 900 s, L = 5, τ_s = 3, 16 years, the uniform arm at 2ρ_w (ρ = 1.086×10⁻³), the carrier arm a 0.1-SD shift on one egg, and a pass at 190 of 200. The floor is 2.5866×10⁻⁴ and c is 0.5, the 2026-08-24 stage checkpoints. The seed is 2026111901, the measurement's own, fixed in the driver before any replicate.

- **It is not §10's verdict.** The registered driver takes its floor and c from §9's event-set verdict, which does not exist before §9. Under its own seed this run draws none of the control's streams. The registered control still runs after §9.

**The two readings.** Both are read among the replicates whose full effect is at or above the floor.

- `third`, the rule in force: a removal leaves less than a third of the effect.
- `floor`, the rule before the amendment: a removal leaves the effect under the floor.

**Lines, fixed in the driver at `3235ee6`, before the pilot.** All eleven are on `third`.

- The validation's own pass rule, in each arm: at least 190 of 200 (two lines).
- An even effect is not read as carried: the sliver's or the worst year's removal leaves under a third in at most 0.05, in each of the four uniform arms.
- A sliver-carried effect is caught: the sliver's removal leaves under a third in at least 0.90, in each of the five sliver arms.

The floor reading, the half-flagged sliver, the leverage subsets, the null arm and the egg rows are reported and held to no line.

**Result: the lines.** Intervals are Wilson's, at 95%.

| line | bar | count | interval | |
|---|---|---|---|---|
| validation: the uniform arm survives | 190 of 200 | 200 of 200 | 0.981 to 1.000 | held |
| validation: the carrier arm triggers on its egg and on no other | 190 of 200 | 200 of 200 | 0.981 to 1.000 | held |
| an even effect read as carried, ρ\* | at most 0.05 | 0 of 92 | 0.000 to 0.040 | held |
| ρ_w | at most 0.05 | 0 of 163 | 0.000 to 0.023 | held |
| 1.5ρ_w | at most 0.05 | 0 of 200 | 0.000 to 0.019 | held |
| 2ρ_w | at most 0.05 | 0 of 200 | 0.000 to 0.019 | held |
| a sliver-carried effect caught, 30ρ_w in 15 windows | at least 0.90 | 185 of 187, 0.989 | 0.962 to 0.997 | held |
| 60ρ_w | at least 0.90 | 200 of 200 | 0.981 to 1.000 | held |
| 120ρ_w | at least 0.90 | 200 of 200 | 0.981 to 1.000 | held |
| ρ = 0.2 | at least 0.90 | 200 of 200 | 0.981 to 1.000 | held |
| ρ = 0.6 | at least 0.90 | 200 of 200 | 0.981 to 1.000 | held |

**Result: an even effect** (part S). Each count is `third` / `floor`, among the replicates at or above the floor.

| arm (n = 200) | at or above the floor | ES_full median, in floors | integrity sliver | worst year | either | least share either leaves |
|---|---|---|---|---|---|---|
| ρ\* | 92 | 0.90 | 0 / 8 | 0 / 38 | 0 / 38 | 0.559 |
| ρ_w | 163 | 1.57 | 0 / 5 | 0 / 28 | 0 / 28 | 0.582 |
| 1.5ρ_w | 200 | 4.01 | 0 / 0 | 0 / 0 | 0 / 0 | 0.755 |
| 2ρ_w | 200 | 6.78 | 0 / 0 | 0 / 0 | 0 / 0 | 0.762 |

- **None of the 655 is read as carried at a third.** The floor reading triggered on 66 of them: 38 of 92 at ρ\*, 0.41, and 28 of 163 at ρ_w, 0.17.
- The sliver's removal leaves a median of 1.00 to 1.01 of the effect in every arm, and the worst year's 0.79, 0.81, 0.87 and 0.90.
- **The null arm:** 1 of 200 clears the floor. On it the sliver's removal leaves 1.09 of the effect and the worst year's 0.60, so a third triggers on neither and the floor reading triggers on the year.

**Result: an effect carried by the sliver** (part S). Counts are `third` / `floor`.

| arm (n = 200) | at or above the floor | ES_full median, in floors | sliver removed | share it leaves: median, 95th percentile, most | half-flagged sliver removed | share it leaves: median, most |
|---|---|---|---|---|---|---|
| 30ρ_w in 15 windows | 187 | 1.92 | 185 / 186 | −0.03, 0.19, 0.67 | 154 / 162 | 0.19, 0.49 |
| 60ρ_w | 200 | 9.54 | 200 / 198 | −0.01, 0.06, 0.09 | 199 / 17 | 0.21, 0.34 |
| 120ρ_w | 200 | 56.9 | 200 / 199 | 0.00, 0.01, 0.02 | 200 / 0 | 0.22, 0.27 |
| ρ = 0.2 | 200 | 1,701 | 200 / 199 | 0.00, 0.00, 0.00 | 200 / 0 | 0.21, 0.26 |
| ρ = 0.6 | 200 | 88,636 | 200 / 200 | 0.00, 0.00, 0.00 | 200 / 0 | 0.21, 0.26 |

- **The two readings catch a fully flagged sliver about equally,** and differ on seven replicates.
  - A third misses two, both at 30ρ_w and both near the floor: effects of 1.10 and 1.33 floors, of which the sliver's removal leaves 0.67 and 0.46. The floor reading catches both.
  - The floor reading misses five: one at 30ρ_w, two at 60ρ_w, and one each at 120ρ_w and ρ = 0.2. On each, what is left is noise that clears the floor by chance, 1.01 to 1.46 floors, and it is 0.29 of the effect at most. A third catches all of them.
- **A half-flagged sliver is where the readings part.** A metric that flags 8 of the 15 carrying windows leaves about (7/15)² = 0.22 of the effect.
  - A third catches it in 154 of 187 at 30ρ_w, 0.824 (0.763 to 0.871), in 199 of 200 at 60ρ_w and in every replicate above that.
  - The floor reading's catch fades as the effect grows, since 0.22 of a large effect is over the floor: 162, 17, 0, 0 and 0. This was the 2026-10-30 entry's first stated limit.
- One year's removal leaves under a third in 1 of the 187 at 30ρ_w, where it leaves 0.20 and the sliver's removal −0.13, and in none of the other four arms.
- At 30ρ_w 13 of the 200 are under the floor, where neither reading applies.

**Result: subsets chosen by leverage** (part S, the uniform arms; `third` / `floor`). These are not admissible subsets: amendment 2026-10-30, seventh entry, replaced them with the integrity sliver.

| arm | at or above the floor | leverage, 15 windows | leverage, 45 | global decile |
|---|---|---|---|---|
| ρ\* | 92 | 9 / 78 | 89 / 92 | 91 / 92 |
| ρ_w | 163 | 0 / 83 | 150 / 153 | 163 / 162 |
| 1.5ρ_w | 200 | 0 / 0 | 34 / 37 | 199 / 126 |
| 2ρ_w | 200 | 0 / 0 | 0 / 0 | 95 / 3 |

- A subset chosen on the statistic is read as carrying an even effect under either rule, and the global decile more often at a third than against the floor. The replacement of 2026-10-30 is as necessary under the rule in force.

**Result: the egg axis** (part S, n = 20; a carrier arm leaves out the carrier and 5 others). Counts are `third` / `floor`.

| arm | at or above the floor | ES_full median, in floors | carrier removed | an other egg | least share an other egg leaves |
|---|---|---|---|---|---|
| uniform at 2ρ_w | 20 | 7.48 | — | 0 / 0 | 0.78 |
| carrier, δ = 0.02 SD | 6 | 0.45 | 6 / 6 | 0 / 0 | 0.76 |
| δ = 0.05 | 20 | 2.89 | 20 / 20 | 0 / 1 | 0.72 |
| δ = 0.1 | 20 | 14.1 | 20 / 20 | 0 / 0 | 0.91 |
| δ = 0.2 | 20 | 54.4 | 20 / 20 | 0 / 0 | 0.99 |
| δ = 0.5 | 20 | 342 | 20 / 20 | 0 / 0 | 1.02 |

**Result: the validation's two arms** (part V, 200 replicates each). Shares are least, median, most.

| arm | ES_full, in floors | `third`: survived, triggered, not applicable | `floor` | share an egg's removal leaves at worst | a year's | the sliver's |
|---|---|---|---|---|---|---|
| uniform at 2ρ_w | 4.38, 6.98, 11.06 | 200, 0, 0 | 200, 0, 0 | 0.73, 0.83, 0.89 | 0.81, 0.91, 0.95 | 0.90, 1.00, 1.12 |
| carrier, 0.1 SD on one egg | 7.48, 12.97, 25.24 | 0, 200, 0 | 1, 199, 0 | −0.02, −0.01, 0.09 | 0.83, 0.92, 0.96 | 0.90, 1.00, 1.10 |

- **Both arms pass on 200 of 200 at a third.** Every one of the carrier arm's 200 triggers is the carrier egg, and no other egg's removal leaves under 0.88 of the effect.
- **The floor reading passes too, on 200 and 199.** Its one miss is replicate 123, the arm's largest effect: 25.2 floors, of which the carrier's removal leaves 0.062, still 1.57 floors.
- **The room to the cut is wide on both sides.** The nearest shares to a third are 0.73 on the uniform arm and 0.09 on the carrier arm.
- At admissibility caps of 5% and 15% the verdict is the same on all 400.
- Cost: 22.3 core-hours for the 400, a median of 205 s a uniform replicate and 192 s a carrier one, against 257 to 402 s on the workstation (2026-10-30).

**What it says.**

- **The effect carried by the worst-integrity windows is caught under the rule of a third:** in 0.989 at the smallest arm, whose effect is 1.9 floors at the median, and in every replicate of the four larger.
- **Against the floor reading the rule loses nothing on a fully flagged sliver and gains on the other two cases.** No even effect is read as carried, where the floor reading triggered on 66 of 655. A half-flagged sliver is caught in 0.82 to 1.00, where the floor reading caught it in 0.87 at the smallest arm and in none at the three largest.
- **The validation's design passes at the provisional floor and c under either reading,** with every replicate on its own side of the cut and far from it.

**The instrument.**

- **The pilot's rows are the full run's.** Its 18 rows, replicate 0 of every arm, equal the full run's on every field but the process time, on another node.
- **The recorded counts.** All 57 of the 2026-10-30 entry's counts are reproduced (above).
- **Stored verdicts against effect sizes.** The read recomputes each validation row's verdict and its carrier reading from the row's own effect sizes and stops on a disagreement. It found none in 400.
- **An independent recount.** `recount.py` reads the three row files alone, imports no project code, and agrees with the composed `arms.json` on every count and all eleven lines. Before the run it passed a control and failed on each of nine planted disagreements.
- **The read is repeatable.** Read a second time at `65ada2f`, `arms.json` is the same byte for byte (md5 `13e4e4c7…`).
- **The driver's tests.** 44, and 35 planted faults in the driver each caught by a failing test after an unmutated run passed. Three of the 35 were caught only after three tests were added.
- **One pilot flag.** The pilot's check asked that a random sliver's removal leave 0.8 to 1.2 of an even effect. At ρ_w, replicate 0 leaves 0.772 of an effect of 1.14 floors. It was read as chance before the full run. In the full run it is the smallest of that arm's 163 shares, whose 5th percentile is 0.87.
- The rows, the logs and the scripts are in `results/study1_gate_third_arms_2026-11-19/`, outside the repository: `W.jsonl` md5 `a6f4849a…`, `E.jsonl` `1d5a3f42…`, `V.jsonl` `3b776cb0…`.

**What this does not establish.**

- **§10's verdict.** The registered control has not run, and cannot before §9. If §9 locks another floor or c, the arms sit elsewhere: here the uniform arm's effect is 4.4 to 11 floors.
- **A real integrity metric.** A metric here is independent of the effect, tags its 15 windows exactly, or tags 8 of them. By the arithmetic above a metric that flags 6 of the 15 leaves about (9/15)² = 0.36, over a third, so the rule would not be expected to catch it. No such arm was drawn.
- **A sliver-carried effect near the floor.** Both misses at a third are at effects under 1.4 floors, and the smallest arm's 13 replicates under the floor are not read at all.
- **A half-flagged sliver to a line.** Its 0.824 at the smallest arm was held to none.
- **The egg rows at scale.** They are 20 replicates an arm, and a carrier arm reads 5 of the 29 other eggs.
- **Sixteen years in part S.** It ran the recorded 15 groups. Part V ran 16.
- **The bars.** 0.05 and 0.90 are choices, and each part is one seed.

**What follows.** The amendment's Measurements-affected field read `unmeasured` for the 2026-10-30 entry. It is `re-measured` as of this entry. The registered gate-validation is owed after §9, as before.

## 2026-11-27 — the split levels' false-block rate: a calibrated Test A fails §6.8.1's arm in 0.100 of arms against 0.084 for the central stream alone; the Phase-5 arm fails in every arm, its central stream conservative under varying rosters

*Read with the second entry of the same day.* The ± figures below are the arm resampling's error
given the pool, not the pool's own: one pool of 2,000 reads an arm's rate to about ±0.03. The flip
half's excess did not replicate.

**Status of analysis at time of measurement:** none on the archive. Synthetic nulls only; no archive
file read. **This entry measures; it moves no registered value.** Amendment 2026-11-26 (fourth
entry) set a target, a calibrated pipeline failing an arm about as often as before, up to about
0.09 (2026-09-27), and owed this measurement.

**What was run.** Vanda job `1632716`, 100 tasks of 20 replicates at `564d8fe` (the driver
`scripts/study1_null_streams_size.py` at `77bb093`, plan md5 `208f0a6c…`), composed at `c69abce`.
2,000 replicates: the 41 planned tuning events of the 2026-09-26 registry snapshot on the central
battery calibration's tuning rosters (10 to 37 eggs, median 20), 808 period tiles; the central
window cut from each event's own draw of its tiles, five shadows and ten baselines on its roster,
binomial null trials. Test A's central p and both halves' p, and Phase 5's central joint headline
p and period-reading p, each at B = 10,000 and c = 0.5. 20,000 arms of 200 drawn from the pool
without replacement, each read three ways.

**A method correction, made before any reading was recorded.** The driver first drew arms with
replacement. Read on the pool, the central stream alone then failed 0.111 of arms where 200
independent uniform draws fail 0.094 (4,000 arms each): duplicated values in an arm raise the
K–S test's failures. Without replacement it failed 0.082, and the driver was changed to that
(`c69abce`). With replacement the split levels had read 0.143.

### The arms (share of arms failed, resampling standard error)

| arm | split levels (the amendment) | every stream at α | the central stream alone at α |
|---|---|---|---|
| Test A | **0.100** ± 0.002 | 0.296 ± 0.003 | 0.084 ± 0.002 |
| Phase 5 | 1.000 | 1.000 | 1.000 |

The pool's halves of 1,000 read the Test-A arm's split levels at 0.102 and 0.061, and the central
stream alone at 0.060 and 0.071: at half the pool an arm is a fifth of it, so the halves bound the
pool's own error loosely, not tightly.

### The streams

| stream | pool K–S p | share below 0.05 |
|---|---|---|
| central | 0.684 | 0.0505 |
| keep | 0.742 | 0.0545 |
| flip | 0.565 | 0.0580 |
| Phase 5 central | **0.000** | **0.0020** |
| Phase 5 period | 0.883 | 0.0620 |

Spearman correlations between the streams are small: central with keep 0.054, with flip 0.080,
keep with flip 0.016; the largest, keep with Phase 5's period reading, 0.245. Test A's combined
decision p falls below 0.05 in 0.0555 of replicates, Phase 5's in 0.030.

### What it establishes

- **The Test-A arm at the split levels fails a calibrated pipeline in about 0.10 of arms**, 0.016
  above the central stream alone. The excess sits mostly in the flip half: at α/3 it fails 0.052 of
  arms where an independent uniform stream fails 0.026, and its pool's rate below 0.05 is 0.058,
  z ≈ 1.6 against 0.05 on 2,000.
- **The Phase-5 arm fails every arm whatever its levels**, because the central Phase 5 joint
  headline's p is strongly conservative here: 0.2% below 0.05. The events' rosters differ, an event
  and its baselines share one, and the pooled permutation mixes events across rosters while
  Phase 5's summaries move with the egg count, so permuted statistics spread wider than the
  observed one. This is `docs/phase5_diagnostics.md` 2026-11-27's mechanism read on a null
  control: on the real tuning set, whose rosters also vary, the arm would fail under the
  registered construction.

### What it does not establish

- The arm's size on the archive's own substrate (pseudorandom clones of the tuning files), only
  on Gaussian-free binomial nulls with all-valid seconds on the egg-host rosters.
- The Phase-5 arm under the standardised construction, which was not run here.
- Whether the flip half's 0.058 is the half's or the pool's noise.

### What follows

Two owner decisions: whether the Test-A arm's 0.10 against the 0.09 target stands, disclosed; and
the Phase 5 construction (`docs/phase5_diagnostics.md` 2026-11-27), after which the Phase-5 arm
is measured again under it.

## 2026-11-27 (second entry) — the flip half's excess does not replicate, 0.049 on 2,000 fresh replicates; and an arm's rate read from one pool carries the pool's own error, about 0.03 at 2,000, so the Test-A arm's 0.100 and 0.084 sit within reach of the 0.086 that independent calibrated streams give

**Status of analysis at time of measurement:** none on the archive. Synthetic nulls only; no archive
file read. **This entry measures; it moves no registered value.** The owner's decision of
2026-11-27 ("Measure the flip half more"), its reading fixed in the driver before any replicate.

**What was run.**

- *The replication.* Vanda `1635098`, 100 tasks of 20 replicates at `ecf171d` (the driver at
  `02421c6`, design SHA-256 `b2c7f504…`), replicate numbers 2,000 to 3,999: new seeds under the
  first run's scheme, its geometry, B and c. Composed on the workstation at `a9f60f4`, alone and
  with the first pool (`size_rep.json`, `size_both.json`; SHA-256 `06b6bdaf…`, `de29fac5…`).
- *A reference for the arm reading*, added while composing: every stream an independent
  Uniform(0, 1), 24 pools at each of 2,000 and 4,000, each read by the driver's own `arm_rates`
  with 2,000 arms. Seed 2026112702, fixed before any draw. The first entry's ± figures are the arm
  resampling's error given the pool. Arms drawn from one pool share its deviation from uniform, so
  a pool's own error is the spread of its rate from pool to pool, which only this reference shows.

Records, plans, compositions and the reference (`arm_reference.py`, run from the repository root,
and its output `arm_reference.json`): `results/study1_null_streams_size_2026-11-27/`.

### The flip half (the reading fixed before the run)

The fresh pool reads the flip half below 0.05 in **98 of 2,000 (0.049)**, one-sided exact binomial
p = 0.596 against 0.05: **not replicated**. All 4,000 read it in 214 (0.0535, p = 0.164).

The flip stream's whole-distribution K–S p is 0.072 on the fresh pool and 0.049 on all 4,000,
reported with no line. Its largest deviation is the ECDF 0.029 and 0.022 *below* uniform at
p ≈ 0.55 and 0.61: fewer small-to-middle p-values than uniform, a conservative deviation that adds
no rejection. Four streams are read; the keep half's K–S p on all 4,000 is 0.264, the central's
0.953 and Phase 5's period reading's 0.339.

### The streams, fresh pool

| stream | pool K–S p | share below 0.05 |
|---|---|---|
| central | 0.689 | 0.0490 |
| keep | 0.355 | 0.0530 |
| flip | 0.072 | 0.0490 |
| Phase 5 central | 0.000 | 0.0005 |
| Phase 5 period | 0.127 | 0.0470 |

Test A's combined decision p falls below 0.05 in 0.042 of the fresh replicates and 0.0488 of all
4,000; Phase 5's in 0.0245 and 0.0273.

### The Test-A arm against the pool's own error

| pool | split levels | central stream alone | split − central alone |
|---|---|---|---|
| first 2,000 (2026-11-27) | 0.100 | 0.084 | +0.017 |
| fresh 2,000 | 0.084 | 0.066 | +0.018 |
| all 4,000 | 0.097 | 0.078 | +0.019 |
| *uniform reference, 2,000 (mean ± pool SD)* | 0.086 ± 0.028 | 0.096 ± 0.036 | −0.010 ± 0.023 |
| *uniform reference, 4,000* | 0.082 ± 0.016 | 0.086 ± 0.018 | −0.005 ± 0.017 |

The Phase-5 arm fails every arm of every pool under the registered triple (1.000), as the first
entry found.

### What it establishes

- **The first pool's flip-half excess was the pool's noise.** The pre-fixed reading does not
  replicate, and the stream's whole-distribution deviation on 4,000 runs the conservative way.
- **The Test-A arm's false-block rate is not distinguished from what independent, exactly
  calibrated streams give.** Read from one pool, an arm's rate errs by about 0.03 at 2,000
  replicates and 0.016 at 4,000 even when every stream is exactly uniform. That is about ten times
  the ±0.002 the first entry gave. The two independent pools read 0.100 and 0.084 against the
  reference's 0.086 (0.5 and −0.1 pool SDs), and all 4,000 read 0.097 against 0.082 (0.9). Within
  this measurement's resolution, about ±0.02, the arm meets the target of about 0.09.
- **The split levels may cost a little over the central stream alone, and no more than a few
  hundredths.** Each independent pool reads the split levels above the central stream alone (+0.017,
  +0.018). Independent streams read them below it (−0.010 ± 0.023), because at α/3 each stream's
  K–S is more lenient than at α. The two pools' mean excess over the reference is 0.027 ± 0.017
  (the pools' error and the reference mean's), 1.6 SD, consistent with the streams' small positive
  correlations (Spearman, central with each half, 0.05 to 0.09 across the pools) and not
  established.

### What it does not establish

- The reference streams are independent. It gives the scale of a pool's error, not exactly the
  error of three correlated streams.
- The arm on the archive's own substrate, pseudorandom clones of the tuning files.
- The Phase-5 arm under the standardised construction, which runs as Vanda `1636446` and
  `1636447`. It will read against this reference's Phase-5 split rate at 2,000, 0.092 ± 0.026.

### What follows

The first entry's open owner decision, whether the Test-A arm's rate stands disclosed against the
0.09 target, now reads 0.097 ± about 0.016 on 4,000 against 0.082 ± 0.016 for calibrated
independent streams, not 0.100 ± 0.002. *Decided the same day by the owner: the rate stands, disclosed
(amendment 2026-11-26, fourth entry; §6.8.1).* The driver's `se` is the arm resampling's alone, and its
docstring now says so.

## 2026-11-28 — the registered generator-(iv) run: D² detects shared volatility from ω = 0.025 where the linear M_b joint reads chance, and the joint rejects from ω = 0.1 through the spectral radius and the participation ratio

**Why.** §6.8 item 3 and amendment 2026-09-28 (K1) settle §6.7's wording "after the registered run" of generator (iv), purely nonlinear coupling (`s1-section-6-7-nonlinear-reading-settlement`). The owner moved the run forward on 2026-11-14, pilot first. Until now it was measured only at M = 20, B = 199 and 20 replicates (2026-09-28, second and third entries).

**Run.**
- **Driver.** `scripts/study1_generator_battery.py --only iv` at its registered defaults, from the clone `~/gcpsig-pw` at `685fae7` with `src/` clean. Vanda job `1559960` on CN-031, 2026-11-15 14:59–17:20 UTC, 72 workers.
- **Cost.** 165.9 core-hours of process time, against the 170 priced; peak memory 0.81 GB a process.
- **Geometry.** M = 450 events with ten baselines each, N = 30 eggs, T = 900 s, τ_s = 3 s, L = 5, c = 0.5, B = 10,000.
- **Draws.** 800 replicates at each of eight magnitudes, ω from 0.00625 to 0.8, seed 20260506.
- **Output.** `generator_iv.json`, md5 `7a0f202d002280d90bc0eed245f2aa15`, recorded at `685fae7` with its import manifest. A copy is outside the repository in `results/study1_generator_iv_2026-11-16/vanda/`. This entry is its first reading.

**Result.** Power at α = 0.05. The joint is Phase 5's M_b joint; the last three columns are its summaries read alone.

| ω | Test A | M_b joint | D² | off-diagonal mean | spectral radius | participation ratio |
|---|---|---|---|---|---|---|
| 0.00625 | 0.050 | 0.050 | 0.055 | 0.044 | 0.049 | 0.060 |
| 0.0125 | 0.052 | 0.043 | 0.171 | 0.051 | 0.043 | 0.035 |
| 0.025 | 0.052 | 0.051 | 0.981 | 0.059 | 0.040 | 0.051 |
| 0.05 | 0.051 | 0.085 | 1.000 | 0.056 | 0.070 | 0.123 |
| 0.1 | 0.059 | 0.685 | 1.000 | 0.063 | 0.371 | 0.861 |
| 0.2 | 0.221 | 1.000 | 1.000 | 0.056 | 1.000 | 1.000 |
| 0.4 | 1.000 | 1.000 | 1.000 | 0.059 | 1.000 | 1.000 |
| 0.8 | 1.000 | 1.000 | 1.000 | 0.089 | 1.000 | 1.000 |

- **The crossings.** The joint reaches 80% at ω = 0.129 and Test A at 0.335. Both curves are monotone, and the harness is informative.
- **Wilson intervals.** At ω = 0.025, Test A's is 0.039–0.070 and the joint's 0.038–0.069. At ω = 0.1 the joint's is 0.652–0.716.

**What it means.**
- **§6.7's claim does not hold at this geometry.** §6.7 says purely nonlinear coupling "is null in the linear primary M_b by construction". The joint rejects in 0.685 of replicates at ω = 0.1 and in all of them from 0.2. It does so through the spectral radius and the participation ratio. The off-diagonal mean stays at chance, 0.04–0.09, at every magnitude.
- **The reading built on it holds only in a window.** §6.7 reads "a null M_b primary alongside a present D²" as purely nonlinear coupling. That pattern appears only at small magnitudes. At ω = 0.025, D² rejects in 0.981 of replicates while the joint reads 0.051 and Test A 0.052; at 0.0125, D² reads 0.171. From ω = 0.1, coupling of this kind reads in the joint.
- **Test A responds too**, from ω = 0.2 (0.221, and 1.000 at 0.4).

**What this does not establish.**
- **The current construction.** The run predates amendment 2026-11-27, which standardises Phase 5's summaries against each window's own null in both readings.
  - **What the amendment allows.** Where every window has one egg count and every second valid, as here, the standardised triples are the registered ones under one affine map a coordinate, up to each window's draw error. A calibration drawn so "may read the registered triple, the construction's limit, declaring it". This run read the registered triple.
  - **The code since.** The battery at `HEAD` reads the registered triple too (`4d55ecb`). A re-run now would therefore read the same construction.
  - **Not measured:** whether the joint's power moves under that per-coordinate affine map.
- **The main set's event count.** M = 450 is §6.8.3's registered geometry, not the main set's count after the 2015 fold.
- **Missing data.** Every egg reports every second (register S8).

**Decision.** On 2026-11-28 the owner chose to re-run (iv) under the current construction and to settle §6.7 on that run, pricing it first. The pricing found that the current construction, for this calibration, is the one this run read (above), so the choice went back to the owner the same day. The owner chose to settle on this run: amendment 2026-11-28 (fifth entry) rewrites §6.7's claim and reading on it.

## 2026-11-28 (second entry) — §6.8.2's replicate-scheme study, sized: the arms' false-block rate rises by 0.05 at an intra-archive correlation of about 0.0018, which a per-stream ANOVA across 100 archives detects in about 94% of studies

**Status of analysis at time of measurement:** none on the archive. A model only; no archive file
read, no cluster time. **This entry measures; it moves no registered value.** It sized the line of
the study the owner chose on 2026-11-28 (`docs/preregistration_design_notes.md` 2026-11-28, third
entry), and the line was approved on it.

**The model.** An archive-level random effect. In archive i, placement j's p-value on a stream is
Φ(√ρ·aᵢ + √(1−ρ)·e_ij), with aᵢ and e_ij independent N(0, 1). So every p is uniform over archives,
as a calibrated test's is, and ρ is the intra-archive correlation on the probit scale. ρ = 0 is
"overlap does no harm". Streams are independent; the measured correlations between them are 0.05 to
0.09 (2026-11-27, second entry).

**What was run.** For each ρ, on the workstation:
- the arms' false-block rate over 3,000 archives of 200 placements, read by production's arm
  reader (Test A's three streams at α/3, Phase 5's two at α/2);
- the power, over 400 studies of 100 archives, of three per-stream tests across archives, each at
  0.01 for five streams (family 0.05):
  - a one-way ANOVA F-test of the probit p-values;
  - the per-archive count below 0.05, as a dispersion χ² against Binomial(200, 0.05);
  - the K–S of the per-archive K–S p-values.

Seeds 2026112802 and 2026112803 (the finer grid), fixed before any draw. Scripts and outputs:
`results/study1_shuffled_event_study_2026-11-28/sizing/`.

### Result (false-block rates ± about 0.005)

| ρ | Test-A arm | Phase-5 arm | ANOVA | dispersion | K–S of K–S |
|---|---|---|---|---|---|
| 0 | 0.089 | 0.091 | 0.035 | 0.053 | 0.030 |
| 0.0005 | 0.094 | 0.093 | 0.26 | 0.08 | 0.08 |
| 0.001 | 0.108 | 0.117 | 0.61 | 0.12 | 0.13 |
| 0.0013 | 0.122 | 0.119 | 0.82 | 0.16 | 0.24 |
| 0.0016 | 0.121 | 0.123 | 0.90 | 0.20 | 0.27 |
| 0.002 | 0.151 | 0.142 | 0.98 | 0.22 | 0.43 |
| 0.004 | 0.192 | 0.191 | 1.00 | 0.54 | 0.94 |
| 0.01 | 0.371 | 0.337 | 1.00 | 0.99 | 1.00 |

### What it establishes

- **At ρ = 0 the model reproduces the independent reference.** It gives 0.089 for the Test-A arm,
  against 0.082 ± 0.016 for independent calibrated streams and 0.097 measured
  (2026-11-27, second entry). Each test's false alarm stays at or below about 0.05.
- **The arms are very sensitive to shared archive structure.** An intra-archive correlation of
  0.002, an archive effect of 0.045 SD on the probit scale, already adds 0.06 of false blocks. The
  owner's tolerance of 0.05 sits at ρ ≈ 0.0018.
- **The ANOVA is the test that can see it.** It detects ρ = 0.0016 in 90% of studies and ρ = 0.002
  in 98%, where the dispersion test reaches 20% and 22%. It reads only the variance between
  archives, the overlap mechanism, and is blind to whether the streams are calibrated, which is the
  control's own question.

### What it does not establish

- **The real dependence's shape.** Placements in one archive may correlate pair by pair through the
  seconds they share, not through one common effect. The ANOVA's between-archive variance reads
  the average pairwise correlation whatever its shape, but the mapping from that average to false
  blocks is the model's.
- **The discreteness of B = 1,000 permutation p-values.** The study reads each p less half a
  permutation step before the probit, so that p = 1 stays finite.

### What follows

The line (design note 2026-11-28, fourth entry), approved by the owner. Then the driver's
composition, the Vanda run of 100 archives, and the reading.

## 2026-11-28 (third entry) — the Phase-5 arm under the standardised construction: a calibrated pipeline fails it in 0.093 of arms, on the 0.092 independent calibrated streams give; the central stream, conservative under the registered triple, is calibrated

**Status of analysis at time of measurement:** none on the archive. Synthetic nulls only; no archive
file read. **This entry measures; it moves no registered value.** Amendment 2026-11-27 owed this
re-measurement (its "Measurements affected" field). The reading was fixed in the driver before any
replicate: the Phase-5 arm's false-block rate under the split levels, reported against the about-0.09
target, with no line.

**What was run.** Vanda `1636446` and `1636447`, 400 tasks of 5 replicates at `a9f60f4` (the driver
at `30f4397`, design SHA-256 `c3518604…`), replicate numbers 4,000 to 5,999. Each window's Phase 5
triple was read against 1,000 draws of its own null (amendment 2026-11-27), and Test A as before.
The first two pools' geometry, B and c. Composed on the workstation (`size_std.json`, SHA-256
`e63e0c7b…`). Records: `results/study1_null_streams_size_2026-11-27/records_std/`.

### The arms (share of 20,000 arms of 200 failed)

| arm | split levels | every stream at α | the first stream alone | reference, independent streams |
|---|---|---|---|---|
| Phase 5 | **0.093** | 0.176 | 0.103 | 0.092 ± 0.026 |
| Test A | 0.073 | 0.233 | 0.060 | 0.086 ± 0.028 |

The reference is the uniform streams' (2026-11-27, second entry): the mean over 24 pools of 2,000,
± the pool-to-pool SD, the error a pool's own rate carries.

### The streams

| stream | pool K–S p | share below 0.05 | under the registered triple (first pool) |
|---|---|---|---|
| Phase 5 central | 0.875 | 0.0540 | K–S p 0.000, 0.0020 |
| Phase 5 period | 0.681 | 0.0515 | 0.883, 0.0620 |
| central | 0.727 | 0.0455 | |
| keep | 0.173 | 0.0450 | |
| flip | 0.303 | 0.0540 | |

Phase 5's decision p falls below 0.05 in 0.0485 of replicates, and Test A's in 0.0455. The largest
correlation between streams is again the keep half with Phase 5's period reading, 0.184.

### What it establishes

- **The construction fixes the Phase-5 arm.** Under the registered triple it failed every arm,
  because the central joint headline's p was conservative under the tuning set's varying rosters:
  0.2% below 0.05, against 5.4% now. Its false-block rate at the split levels, 0.093, is what
  independent calibrated streams give from a pool this size, 0.092 ± 0.026. That is within the
  amendment's target of about 0.09.
- **The Test-A arm reads as the first two pools did.** It gives 0.073 here, against 0.100 and 0.084
  before, inside the reference's band.

### What it does not establish

- **The arm on the real substrate.** Pseudorandom clones of the tuning files hold the archive's
  real gaps, which these all-valid binomial windows do not.
- **A pool's own error.** The pool's two halves read the Phase-5 arm at 0.143 and 0.052. At half the
  pool an arm is a fifth of it, so the halves bound the pool's error loosely.

### What follows

Nothing changes. Amendment 2026-11-27's "Measurements affected" field now names this entry.
*Decided the same day by the owner: the rate stands, disclosed, and §6.8.1's note gives it as it
gives the Test-A arm's (amendment 2026-11-26, fourth entry).*

## 2026-11-29 — §6.8.2's replicate-scheme study read: overlap fails on Test A's central stream, which carries an archive effect of about 0.002; the period halves and Phase 5's streams carry none

**Status of analysis at time of measurement:** none on the archive. Synthetic archives only; no
archive file read. **This entry reads the study's line; it moves no registered value.** The design
and line were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-28, second
to fourth entries; sizing 2026-11-28, second entry, of this file).

**What was run.** `scripts/study1_shuffled_event_study.py` at `a4e8117` (job pinned `c82557c`, plan
md5 `54f8d532…`): 100 synthetic tuning archives, each with 200 §6.8.2 placements under the owner's
rules, read through production's compositions at B = 1,000. Vanda `1641249` (the null table, 21
keys) then `1641250` and `1641251`, CFP05, all exit 0 on 2026-11-28, 100 records. Composed on the
workstation (`study.json`, SHA-256 `5bcefbd5…`). Records:
`results/study1_shuffled_event_study_2026-11-28/`.

### The line (per stream, a one-way ANOVA of the probit p-values across the 100 archives, at 0.01)

| stream | F | p | intra-archive correlation (95%) | dispersion p | K–S of K–S p |
|---|---|---|---|---|---|
| Test A central | 1.435 | **0.0031** | **0.0022** (0.0005 to 0.0047) | 0.236 | 0.024 |
| Test A keep | 0.949 | 0.626 | −0.0003 (−0.0014 to 0.0014) | 0.174 | 0.527 |
| Test A flip | 1.166 | 0.125 | 0.0008 (−0.0005 to 0.0029) | 0.086 | 0.304 |
| Phase 5 central | 1.119 | 0.198 | 0.0006 (−0.0007 to 0.0026) | 0.080 | 0.035 |
| Phase 5 period | 0.859 | 0.839 | −0.0007 (−0.0017 to 0.0008) | 0.980 | 0.737 |

**Reading: fails.** Test A's central stream rejects; no other stream does.

### Reported

- **The arms' false-block rates over the 100 archives.** Test A 0.13 against 0.097 for independent
  replicates; Phase 5 0.10 against 0.093. Each rate carries about ±0.03 at 100 archives. At ρ = 0.002
  the sizing model gives the Test-A arm 0.151 against 0.089 at ρ = 0, so +0.06; the measured +0.03 is
  within error of that.
- **Redraws a placement:** 1.09 for a real registered window, 0.67 for another placed event, 0.34
  for admission and 0.002 unmatched. Events read on the central rule only: 0.065 a placement. Phase
  5's fallbacks to the ±2 count: 1.73 events a placement.

### What it establishes

- **Two hundred placements of one archive are not independent for Test A's central reading.** Its
  p-values carry an archive effect of about 0.002 on the probit scale, at the size the sizing put at
  the owner's tolerance.
- **The period rule's halves and Phase 5's streams carry none detectable.** Each interval covers 0
  and sits below the tolerance point.

**The matcher it ran.** The study ran at `a4e8117`, before amendment 2026-11-28's sixth §4.5
criterion (`83fa388`: a baseline's share of complete sub-paths within ±0.05) reached this branch.
In these all-valid archives every second is reported, so every window's share is 1 and the criterion
removes nothing, except a window touching 1998-08-01 to 04. The reading stands under it.

### What it does not establish

- **The mechanism.** It is a hypothesis, not measured. Each event keeps its time of day, so its
  central window is always one of about 518 windows, one a day. Its baselines come from the much
  larger ±1-hour pool. Every placement of one archive draws the event from that same small set, so
  the set's chance departure from the pool is shared. The period halves read event tiles and
  shadows at the same time of day, so they share no such set.
- **The size on the real archive.** These archives are stationary binomial nulls; the real one has
  structure of its own.

### What follows

The remedy is the owner's decision (fourth entry's line). Overlapping placements as specified do not
meet the study's line for Test A's central stream.

## 2026-11-29 (second entry) — §6.8.2's archive effect, diagnosed: each event's fixed-time window set does not explain it

**Status of analysis at time of measurement:** none on the archive. Synthetic archives only; no archive
file read. **This entry measures; it moves no registered value.** The owner chose on 2026-11-29 to
diagnose the mechanism before choosing a remedy for the study's failure (this file, 2026-11-29).

**What was run.** `scripts/study1_shuffled_event_mechanism.py` (`ee9cd21`, job pinned `9d47e58`,
plan md5 `903fd00e…`, seed 2026112901). Each of the study's 100 synthetic archives was rebuilt from
its seed. For each of the 41 events it read the fixed set, its T-window at its own time of day on
every day of its shift range, and four pool windows a day at minute offsets within ±1 hour. Each
window's φ-weighted feature is production's. D is the squared norm of the events' mean gap. Vanda
`1645266`, charged to personal-e1353371, exit 0, 100 records. Composed on the workstation against the
study's records (`mechanism_result.json`, SHA-256 in the results folder). Records:
`results/study1_shuffled_event_mechanism_2026-11-29/`.

**The reading, fixed before any archive was rebuilt:** the Spearman correlation across archives
between D and the archive's mean probit central p, supported if negative at one-sided p < 0.01, with
the keep and flip halves as controls.

| stream | Spearman with D | one-sided p | Pearson² |
|---|---|---|---|
| central | −0.041 | 0.34 | 0.013 |
| keep (control) | −0.203 | 0.022 | 0.033 |
| flip (control) | +0.016 | 0.56 | 0.005 |

D averages 1.68e-6 with SD 1.36e-6 across archives.

### What it establishes

- **The fixed-time-set hypothesis is not supported.** The offset accounts for about 1% of the
  central stream's variation between archives, and it does not order the archives' central p-values.

### What it does not establish

- **Another mechanism.** Exact reuse of an event's date across placements predicts an effect of
  about 1/518 too. But it should reach the period halves, whose blocks are reused as often, and they
  show none (this file, 2026-11-29).
- **That the study's rejection is real.** The line false-alarms in about 0.035 of studies on the
  sizing model, and the central stream rejected at p = 0.0031 with the other four streams null. A
  replication would separate a real effect from the line's own false alarm.

### What follows

The remedy, or a replication first, is the owner's decision.

## 2026-11-29 (third entry) — §6.8.2's archive effect does not replicate: on 100 fresh archives Test A's central stream carries none, and overlap stands for it

**Status of analysis at time of measurement:** none on the archive. Synthetic archives only; no archive
file read. **This entry measures; it moves no registered value.** The owner chose on 2026-11-29 to
replicate the central stream before choosing a remedy, the replication's design and line fixed before
any replicate (`docs/preregistration_design_notes.md` 2026-11-29).

**What was run.** `scripts/study1_shuffled_event_study.py` with `plan --replication` (plan md5
`182dd09b…`, seed 2026112801, archive seeds (2026112801, 21, archive), placement seeds on cell code
21, none of the first study's). 100 fresh synthetic archives, 200 placements each, Test A's central
stream alone at B = 1,000 through production's contrast and test. Vanda `1645580` and `1645581`, two
packs of 50 workers, from a clone at `f609106` (the job pinned `197bdeb`, re-pinned to its rebased
equivalent since), charged to CFP05-SF-180: exit 0 both, 360 CPU-hours, 387 core-hours allocated (the
~540 quoted at submission was high). Composed on the workstation with the script's own `compose`
(`rep.json`, SHA-256 `26dcb885…`). Records: `results/study1_shuffled_event_replication_2026-11-29/`.

**The line, fixed before any replicate:** the central stream's one-way ANOVA of its probit p-values
across the 100 archives, at 0.01. It replicates if it rejects.

| | archives | F | p | ρ̂ | 95% interval |
|---|---|---|---|---|---|
| first study (this file, 2026-11-29) | 100 | 1.435 | 0.0031 | 0.0022 | [0.0005, 0.0047] |
| **replication** | 100 | 0.867 | **0.82** | −0.0007 | [−0.0017, 0.0009] |
| pooled | 200 | 1.145 | 0.080 | 0.0007 | [−0.0003, 0.0020] |

Beside it, the replication's central stream: dispersion of the per-archive rejection counts χ² 108.5
(p 0.26), K–S of the per-archive K–S p 0.81, share of placements at p < 0.05 0.051 (first study
0.047). Redraws per placement: 1.10 on a registered window, 0.67 on another placement, 0.33
unadmitted, 0.002 unmatched; 0.066 of a placement's 41 events read on the central rule only.

The pooled row is the script's `anova` on the two studies' central probits (`probit`) stacked as 200
archives × 200 placements, computed inline with the script's own functions (`pooled.json`, SHA-256
`b320aa32…`, in the results folder).

### What it establishes

- **The effect does not replicate.** On the design's reading the first study's rejection is the
  line's own false alarm, which the sizing model put at about 0.035 of studies, and overlap stands
  for the central stream as it does for the keep and flip halves and Phase 5's two readings.

### What it does not establish

- **That the central stream carries no archive effect at all.** The pooled interval's upper end,
  0.0020, lies a little above the 0.0018 at which the sizing model raises the arms' false-block
  rate by 0.05 (this file, 2026-11-28, second entry). The two studies together neither
  find an effect nor exclude one of that size.
- **The first study's Test-A arm false-block rate of 0.13.** It was read on archives this
  replication does not touch, and the replication reads the central stream alone, so it gives no
  arm rate of its own.

### What follows

§6.8.2's replicate scheme, overlap for every stream, goes into the amendment fixing §6.8.2's
specification, with the scheme's open question recorded there: the pooled interval above.


## 2026-12-05 — the pre-R pilots of §6.8.6's period arm and §6.8.7's period reading read: every task ran and its record reads; 15.7 h and 2.2 GiB a §6.8.6 task, 37 min and 0.9 GiB a §6.8.7 task, both inside the lock-in jobs' sizing

**Status of analysis at time of measurement:** none on the archive. This is the dated measurement the owner chose on 2026-12-03, fixed before any replicate in `docs/preregistration_design_notes.md` 2026-12-03 (its purpose, seeds, what is read and what it may change). It gates nothing. It is not §10's verdict for §6.8.6, nor §6.8.7's reading, and it draws none of the lock-in run's streams.

**What ran.**
- **Code:** commit `0e433b9` (the measurement mode), run from Atlas's clone at `71ccc3e` (the pilots' jobs, pinned to it). Both summaries' import manifests are clean.
- **§6.8.6's period arm:**
  - seed 2026120301, the measurement's own (the config echo in the summary names the stream slot);
  - pack 1052890 (one 12-core parallel node): 4 tasks, replicates 0 and 1 of each half;
  - summary 1053312: `/hpctmp/e1353371/s1_gvper_pilot/pilot_summary.json`.
- **§6.8.7's period reading:**
  - seed 2026120302, the measurement's own (likewise);
  - pack 1052891: 8 tasks, replicates 0 and 1 of each of the four points;
  - summary 1053313: `/hpctmp/e1353371/s1_reading_pilot/pilot_summary.json`.
- **The plans were the dry runs':**
  - c = 0.5, N = 30, depth 5, τ_s = 3, B = 10,000, the calendar `6fac79fc…`;
  - §6.8.6 reads 464 events, with #223 left out for "fewer_than_five_weeks", and floors 4.528 × 10⁻⁶ (keep) and 7.403 × 10⁻⁶ (flip);
  - §6.8.7 reads 465 events, the period rule's 464, ten baselines an event, and ρ* = 4.11 × 10⁻⁴.

**Each task's wall time and peak memory.** The in-process figure is `ru_maxrss` of the task's own process. The job-log figure is `/usr/bin/time -v`'s "Maximum resident set size" and "Elapsed", read from each task's `packs/pack_0/task_<k>.out`. The two agree.

| | tasks | wall a task | peak RSS a task (in-process) | peak RSS (`time -v`, KiB) | host |
|---|---|---|---|---|---|
| §6.8.6 period arm | 4 | 56,482–56,713 s (15.69–15.75 h) | 2.217–2.232 GiB | 2,325,208–2,340,560 kB | cnode-33-43-25 |
| §6.8.7 period reading | 8 | 2,126–2,255 s (35.4–37.6 min) | 0.732–0.881 GiB | 767,344–924,072 kB | cnode-33-43-37 |

**The audit.** Every task's record was read by the verdict's own audit of a record:
- §6.8.6: the gate recomposed from the record's subsets through `genuineness_gate`;
- §6.8.7: the decision re-derived from its three p by `pair_p` and `combined_p`.

`record_failures` is empty in both summaries, so every replicate ran end to end at the full construction and its record reads.

**Not read.** These counts are recorded and nothing is learnt from them. Two replicates a half, or a point, learn no pass rate and no power (the 2026-12-03 entry).
- §6.8.6: both uniform replicates survived, and both carrier replicates triggered, on `egg-0`.
- §6.8.7: decision rejections 0, 2, 2 and 0 of 2 at ξ₀ (window), ρ*, ρ_w and ξ₀ (field).

**Against the lock-in jobs' sizing.** The 2026-12-03 entry's rule: a request is re-set at measured + ~50% only if a measured peak reads above the job header's sizing, and the walltime and cost estimates are re-read from the measured hours.

- **§6.8.6** (`scripts/hpc/lockin/study1_genuineness_validation_period.pbs`):
  - **Memory:** sized at 2.5 GB a task (PBS's `gb`, binary), and the measured peak is 2.23 GiB by both readings (`time -v`'s 2,340,560 counts KiB). It is below the sizing, so the request does not move. The margin is thin, about 12%. It is a whole replicate's peak, and it barely varies across the four tasks (2.217–2.232 GiB), so a stage-1 task is not expected to read far above it. The header's 1.5 GB estimate was low by half: the task's accumulated block sums cost more than it priced.
  - **Time:** 15.7 h a replicate, inside the header's 13–20 core-hour budget. Stage 1's 396 replicates are about 6,220 core-hours (budget 5,200–8,000). Five rounds of 15.7 h is about 79 h a 24-core pack, inside its 240-h walltime. A half's stage 2 is about 26,700 core-hours (budget 22,100–34,000). The 48-h walltime of a task covers 3.0× its measured time.
- **§6.8.7** (`scripts/hpc/lockin/study1_period_reading.pbs`):
  - **Memory:** sized at 3 GB a task, and the measured peak is 0.88 GiB. The request does not move.
  - **Time:** 0.59–0.63 h a replicate, below the header's 0.7–0.8 budget. The run's 3,192 replicates are about 1,950 core-hours (budget 2,240–2,560, allocation budgeted at 7,700). Thirty-four rounds of at most 0.63 h is about 21 h a 24-core pack, inside its 96-h walltime.

**What it moves.** No request. Both measured peaks are below their sizing, and every measured time sits inside its budget. The two job headers' estimates now cite this entry beside the workstation figures they were sized from.

**What follows.** The lock-in jobs stay as sized. They run at R, from `RNG_SEED`, as the 2026-12-03 entry fixed. Both pilots' outputs stay on Atlas's `/hpctmp`, and the summaries are copied into no repository path.

## 2026-12-05 (second entry) — §7.8-D2's epochs with a boundary at every up/down instant: 63 to 72 on the main set, so a clean archive would adopt the era-augmented match with probability 0.998

**Status of analysis at time of measurement:** none on the archive. The inputs are three metadata files:
- the egg-host snapshot, `data/auxiliary/egghosts_raw_2026-11-20/markers.xml` (sha256 `55518bd2…`);
- its draft mapping, `configs/device_family_mapping.yaml` (`28810f4d…`);
- the registry snapshot, `data/registry/pred_formal_2026-09-26.html` (`ee5479c1…`).

No archive file and no RNG value was read.
- **Found by:** the build of the era check's driver, which stopped on it (2026-12-05).
- **Re-run here** from the same inputs: scratchpad script, md5 `31e34eb0…`; the steps are below.

**What ran.**
- **Periods:** `gcpsig.alternatives.egghosts.build_periods(parse_markers(markers.xml), load_mapping(mapping))`. That gives 142 egg IDs, 137 of them with an open-ended period.
- **Up and down, two readings:**
  - (a) each egg's first `valid_from` (none: 1998-08-01) and last `valid_to` (none if any period is open);
  - (b) every period's own edges, device changes included.
- **Boundaries:** Study 2's `gcpsig.study2.gdelt.sweep.roster.epochs_from_metadata`, which makes a boundary at every distinct instant. Kept: those strictly inside [2000-01-01, 2016-01-01).
- **Events:** `plan_event_windows(load_event_registry(snapshot), durations=(900,))`, the main set's 468 T = 900 s windows, 3 of them Include-rejected. Every count below is the same with those 3 or without them.
- **Merge:** each epoch's count of window starts, then `merge_small_epochs` on the event-count floor alone. The baseline floors need the valid-cell index, so they are not applied.

**Result.**

| up/down reading | boundaries in 2000–2015 | epochs | after the event-count merge | events an epoch (median, min–max) | P(adopt) on a clean archive, 1 − (1 − 0.0924)^E |
|---|---|---|---|---|---|
| (a) first up, last down | 108 | 109 | 63 | 5, 2–27 | 0.998 |
| (b) every period edge | 130 | 131 | 72 | 5, 2–27 | 0.999 |

The per-epoch failure rate 0.0924 is the 2026-10-01 third entry's. That entry gives 0.384 at 5 epochs and 0.621 at 10, the figures D2's disclosure quotes.

**What it does not establish.**
- **The count is a floor.** The table records almost no down dates, so the archive's own rosters would show more instants than this, not fewer.
- **The baseline floors would merge little more.** A 2-event set with ten baselines a pseudo-event has C(22, 2) = 231 labelings, above the floor of 45.
- **Short epochs.** It does not measure how few distinct placements an epoch of a few weeks allows. The §6.8.2 overlap study covered 518 days and 41 events.

**What it moves.** Nothing registered. It is the basis of the owner's decision of 2026-12-05 to cut coarse epochs (amendment 2026-12-05, second entry).

## 2026-12-06 — the generator routing's pre-R pilot read: every record passes the audit; 250 s and 1.74 GiB a generator task, 147 s a null one; the two bootstraps cost 2.5 s a replicate; the lock-in job stays as sized

**Status of analysis at time of measurement:** none on the archive. This is the dated measurement the owner chose on 2026-12-05 ("Pilot now on Vanda"), fixed before any replicate in `docs/preregistration_design_notes.md` 2026-12-05 (sixth entry): its purpose, seed, tasks, what is read, what is not read, and what it may change.

**What ran.**
- **Code:** commit `8ac067ea` (the pilot's job), whose `src/` and driver are the measurement mode's `92cee29`, from a fresh Vanda clone at that commit (`~/gcpsig-routing-pilot`). The job's guards passed: the pin is an ancestor, the tree is clean, and `gcpsig` resolves to the clone.
- **Job:** 1699150 on `personal-e1353371`, node CN-092, 2026-12-05 21:53:55 → 21:58:30 SGT, exit 0. It used 24 cores × 4 min 36 s, about 1.8 core-hours, of which 0.48 were CPU.
- **The plan:**
  - seed 2026120503, the measurement's own;
  - c = 0.5, typed;
  - tasks 0, 1, 800, 801, 1600, 1601, 2500 and 2501, which are replicates 0 and 1 of the null arm, (ii), (iii) and (v);
  - the lock-in construction otherwise: M = 465, ten baselines an event, N = 30, T = 900 s, τ_s = 3, L = 5, B = 10,000, both bootstraps at 10,000 resamples, and the locus at its B = 100 where Test A's p < 0.05.
- **One departure from the note:** the note fixed "one Vanda job of eight cores". The job was submitted at 24 cores with `-l select=1:ncpus=24:mem=72gb`, with the owner's OK of 2026-12-05, because on 2026-11-29 batch_cpu requests under 24 cores failed to launch, each failed attempt taking a debit. PBS granted 166 GB. The job still ran its eight tasks eight at a time, one a core, as fixed, so the change moves nothing read.
- **Output:**
  - on Vanda: `/scratch/e1353371/s1_routing_pilot/` (records, logs and `pilot_audit.json`);
  - copied, outside the repository: `/home/prayas/gcpsig-work/s1_routing_pilot_1699150/`;
  - `pilot_audit.json` sha256 `0bfbc5fc85c20b679ecbbc53a40c34e2f48dffac340438cd949b80cfaf3524a9`, identical at both ends.

**The audit.** `pilot_audit.json` reads 8 records, one seed (2026120503), one commit (`8ac067ea`), and an empty `record_failures`. Every arm's replicate ran end to end at the full construction, wrote its record, and passes the composer's record audit. That is the note's end-to-end check, passing.

**Each task's wall time and peak memory.** The in-process figures are the record's provenance: `wall_s`, `cpu_s` and `peak_rss_self_gb`, which is `ru_maxrss` in GiB. The job-log figures are `/usr/bin/time -v`'s "Elapsed" and "Maximum resident set size" (KiB), and they include the interpreter's start and the imports, about 18–22 s.

| arm | tasks | wall (in-process) | CPU | peak RSS (in-process) | elapsed (`time -v`) | max RSS (`time -v`, KiB) |
|---|---|---|---|---|---|---|
| null | 0, 1 | 141.6–147.1 s | 141.0–146.4 s | 0.438 GiB | 2:40.0–2:45.3 | 459,152–459,704 |
| (ii) | 800, 801 | 241.3–250.3 s | 240.4–249.3 s | 1.738–1.740 GiB | 4:19.5–4:28.5 | 1,822,880–1,824,424 |
| (iii) | 1600, 1601 | 241.6–246.7 s | 240.7–245.8 s | 1.738–1.740 GiB | 4:19.8–4:24.9 | 1,822,188–1,824,300 |
| (v) | 2500, 2501 | 168.0–245.7 s | 167.3–244.7 s | 0.862–1.738 GiB | 3:06.2–4:23.9 | 904,380–1,822,164 |

CPU time is within 1% of wall time in every task, so nothing else on the node slowed the run (the 2026-11-18 caveat).

**Each piece's wall time** (`piece_wall_s`, seconds, across the replicates that ran the piece):

| piece | null (2) | generators (6) | the lock-in header's figure |
|---|---|---|---|
| draws | 60.7–61.0 | 62.2–63.1 | with Tests A, B and Phase 5: at most 90 |
| Tests A, B and Phase 5 | — | 20.7–22.5 | (above) |
| Test C | 80.4–86.2 | 81.4–94.4 | at most 154 |
| effect bootstrap (linear, 10,000) | — | 0.88–0.95 | unmeasured |
| Phase 5 bootstrap (RBF, 10,000) | — | 1.33–1.52 | unmeasured |
| §7.6 locus (where Test A's p < 0.05) | — | 69.4–72.1 | at most 18 |

- **The bootstraps** were the price's one unmeasured part. Together they cost at most 2.5 s a generator replicate, under 1% of it.
- **The locus** runs about four times the header's 18 s. The header took that figure from the tree pilot, at 450 events. The gap is absorbed by Test C, which runs well under its 154 s, so a generator replicate stays inside the header's bound.

**Not read.** These counts are recorded and nothing is learnt from them. The locus ran in five of the six generator replicates (one of (v)'s two did not run it), so Test A's p fell below 0.05 in five of six. Two replicates an arm learn no power. No record was opened: `pilot_audit.json` carries no p, interval or routing count, and the pilot's records cannot enter `compose`.

**Against the lock-in job's sizing** (`scripts/hpc/lockin/study1_generator_routing.pbs`). The 2026-12-03 rule, which the sixth design note adopts, applies: a request is re-set at measured + ~50% only if a measured peak reads above the header's sizing, and the walltime and cost estimates are re-read from the measured times.
- **Memory:** sized at 3 GB a task (PBS's `gb`, binary), 160 GB for a 36-core pack. The measured peak is 1.74 GiB by both readings (1,824,424 KiB), below the sizing, so the request does not move. 36 tasks at the measured peak are 62.6 GiB.
- **Cost:** a generator replicate is at most 250.3 s in-process and 268.5 s with the interpreter's start, against the header's 262. A null replicate is at most 147.1 s and 165.3 s, against 244. The run's 3,400 tasks at the elapsed maxima come to 800 × 165.3 + 2,600 × 268.5 ≈ 830,000 core-s, about 231 core-hours, inside the header's 245. That figure now includes the bootstraps and the geometry's growth to 465 events, both measured here.
- **Walltime:** 4 h. A pack of 360 tasks is ten waves of 36. At the longest task's 268.5 s that is about 45 minutes, so 4 h is about 5.4 times the measured figure. That margin covers what the pilot did not measure: 36 tasks at once on one node, where it ran 8 on 24 cores. The request does not move.

**What it moves.** No request. The lock-in job header's cost, memory and walltime paragraphs, and the driver's cost paragraph, now cite this entry in place of the figures they were priced from. Nothing registered moves.

**What follows.** The lock-in run stays as built. It runs at R, drawn from `RNG_SEED`, at the event-set verdict's c. The registry entry `s1-generator-routing-at-zones` records the pilot as run and read.

## 2026-12-06 (second entry) — the era check's two engine changes at production scale: its depth-5 features equal production's on 2,035,976 windows; Test A by sufficient sums changes no p in 420 replicates against production; §9.5 re-priced at about 51,000 core-hours

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. This is not a §9.5 replicate: it drew no §9.5 placement, read no P(adopt) and selects nothing. It is the measurement the owner's decision of 2026-12-06 asked for before §9.5 relies on either change (`docs/preregistration_design_notes.md` 2026-12-06, fifth entry, item 3): §7.8-D2's era check, real and in §9.5, builds each window's feature at depth 5 without the whole-window echo (lever ii, `docs/optimization_ledger.md` row 25) and scores Test A by sufficient sums (lever i, row 26). Headline Test A, Test B and every other caller keep production's engine.

**What ran.**
- **Code:** `scripts/study1_era_engine_bench.py` at commit `c78cb7ee`, from the tree `scripts/hpc/gate/vanda_gate.sh --keep-tree` sent to Vanda (`~/gate/runs/c78cb7eef903-20261206T162544/tree`, clean but for an untracked `data/`), with `gcpsig` imported from that tree. "Before" was `features.py`, `era_freeze.py` and `era_check.py` at `9dec75c7`, read from git by the job and run as modules of their own. One later commit touched the bench, for `mypy` only (`bfe7071b`: two annotations, and `_band`'s swap of the module's guard and estimator written through `vars(pm)` instead of attribute assignment, the same two globals swapped and restored), and none touched the code it measures; `e_calibration.py` gained a B-floor guard in `sizing_p`, which the bench does not call.
- **Jobs:** `scripts/hpc/bench/study1_era_engine_vanda.pbs` on `auto_free` (routed to `cpu_parallel`), 28 cores, one BLAS thread a process. 1705153 (task 0 of 2, node IN-001, 16:32 → 18:53 SGT, 2:21:14, max RSS 1,083,160 KiB) and 1705948 (task 1 of 2, node IN-009, 19:03 → 21:23 SGT, 2:19:51, max RSS 1,073,980 KiB). Both exit 0. Task 1 was first submitted beside task 0 and withdrawn while queued, since the free queue runs two jobs a user and other agents' gates were waiting; it ran after task 0, from the same tree.
- **Seed:** 2026120622, the measurement's own, fixed in the script before any replicate.
- **Output:** on Vanda `/scratch/e1353371/s1_era_engine/2026-12-06/` (660 unit records, `summary.json`, logs). `summary` exited 0: complete, no failure.

**The synthetic data.** §9.5's own trial archive (`e_calibration.TrialArchive`), clean at a = 0 and planted at a = 1, on a coverage of the main set's span: 28 eggs from the first day, 37 more joining across 2000–2007, 65 from 2008; on 600 seeded gap days one to five eggs absent for 30 s to 2 h, and on half of them every egg absent for 3 to 60 s. A quarter of the windows start at a gap, so the features include windows with unreported seconds, no echo and fewer complete sub-paths. T = 900 s, τ_s = 3, B = 10,000.

**Part A: lever (ii), and both levers end to end.** 200 replicates on each archive at §9.5's E = 4 epochs (147, 127, 121 and 73 events, ten baselines each, 5% of events six to nine), c = 0.5.
- **Features.** All 3,200 event and baseline arrays of the 1,600 epoch-replicates were equal bit for bit, before and after: 2,035,976 windows, 76,752 of them with unreported seconds. A window cost 16.9 ms after and 81.5 ms before (4.8×). The synthetic trials alone are 4.5 ms of either.
- **p.** The new engine on both feature sets: 1,600 of 1,600 p identical. End to end, the old features on production's engine against the new features on the new engine, on the first 20 replicates an archive: 160 of 160 identical.
- **Verdicts.** Each archive's §7.8-D2 verdict composed from the 200 p an epoch was the same before and after: the clean archive passes, and the planted, at its provisional a = 1 (not a sized plant), fails at every epoch. So the comparison covered both outcomes of the verdict. These are not §9.5's rates.

**Part B: lever (i).** Test A's p by production's engine (`run_test_a_on_features`) and by the era check's (`era_check.epoch_replicate_p`) on the same features and seed, c cycling over 0.5, 1 and 3: 260 replicates at nine geometries, 2.6 M draws.

| events + baselines an event | replicates | p differ | p differ, sum form without its band | comparisons flipped without the band | draws handed back | largest Δ / S | nearest distinct draw / largest Δ | sums | production |
|---|---|---|---|---|---|---|---|---|---|
| 468 + 10 (the E = 1 epoch) | 20 | 0 | 0 | 0 | 9 | 5.5e-16 | 4.8e5 | 9.8 s | 6,646 s |
| 147 + 10 | 30 | 0 | 0 | 0 | 0 | 6.1e-16 | 1.3e6 | 2.7 s | 724 s |
| 73 + 10 | 30 | 0 | 0 | 0 | 1 | 6.0e-16 | 8.9e4 | 1.1 s | 207 s |
| 34 + 10 | 30 | 0 | 0 | 0 | 0 | 6.7e-16 | 1.0e6 | 0.54 s | 54 s |
| 17 + 10 | 30 | 0 | 0 | 0 | 0 | 6.2e-16 | 2.4e6 | 0.29 s | 17 s |
| 5 + 10 | 30 | 0 | 0 | 0 | 0 | 8.0e-16 | 3.2e6 | 0.18 s | 2.4 s |
| 3 + 10 | 30 | 0 | 9 | 14 | 48 | 9.8e-16 | 1.9e7 | 0.15 s | 1.4 s |
| 2 + 10 | 30 | 0 | 21 | 559 | 1,389 | 1.1e-15 | 1.9e9 | 0.16 s | 0.8 s |
| 2 + 4 (the merge floor, 45 labelings) | 30 | 0 | 23 | 2,988 | 6,638 | 1.4e-15 | 7.0e8 | 0.16 s | 0.4 s |

- Baselines vary with gaps: 4,597–4,651 at 468 events, 8 at the merge floor. Times are medians, single-threaded.
- **Every p identical,** every observed statistic bit-equal (it is `linear_mmd_squared(X, Y)` in both), and no comparison with the observed statistic flipped.
- **S** is the band's scale, R_x²/(n(n−1)) + R_y²/(m(m−1)) + 2R_xR_y/(nm) with R a group's sum of row norms, an upper bound on the terms. The largest difference was 1.4e-15 of it, about six machine epsilons, and at most 8.7e-6 of the band. Relative to a draw's own value it reaches 2.9e-5, on a draw near zero, where both forms cancel and neither is the more accurate.
- **Draws handed back** to `linear_mmd_squared` by the band: 8,085. Of these, 8,075 are redraws of the observed labelling at three events or fewer, 4,717 of which tie it bit for bit in production. The other 10 are distinct draws inside the band, at 73 and 468 events. No distinct labelling tied the observed statistic bit for bit.
- **Without the band** the sum form moved 53 of the 90 replicates' p at three events or fewer: a redraw of the observed labelling ties it exactly in production and lands a last place off in the sum form. At five events and more it moved none.

**The workstation probes, re-run for this record** (i7-9750H, one BLAS thread, 20 replicates a shape at d = 1,364, B = 2,000, `default_rng(1)` samples, `permutation_test`'s seeds 0–19; scratch scripts, not committed). The sum form without the band moved 11 of 20 p at 2 + 8, 15 of 20 at 2 + 20, 2 of 20 at 3 + 30 and none at 5 + 50 or 17 + 170. With the band, none moved, the band re-evaluated 876, 177 and 6 draws at the first three shapes, and the largest difference was 3.4e-16 of S.

**Memory.** At most 1.03 GiB a process, at either part.

**The price of §9.5** (core-hours, single-threaded), from these figures and the matcher's 1.38 s plain and 1.59 s exact-set a window (`docs/phase3_diagnostics.md` 2026-12-06). Test A at an epoch size between those measured is interpolated in log-log between the two nearest.
- **One check, one archive** (200 replicates × 468 events × 11 windows, about 1.03 M windows): features 4.84 (production's build 23.3); Test A by sums 0.54 at E = 1 to 0.42 at E = 10, 4.5 summed over the ten E (production's engine 369, 74 and 1,432).
- **Sizing,** the headline's pooled Test A at 468 + 4,680 on production's engine (6,646 s a replicate, with 88 s of features), 400 replicates × 8 reads and 72 core-hours of matching: about 6,060.
- **§9.5 at G = 4, R = 400:** matching 3,089, check features 38,733, check Test A 3,596, sizing 6,057, total about 51,500 (on production's engines about 1.34 M). At G = 1, R = 400 about 49,200; at G = 4, R = 100 about 19,700; at G = 1, R = 100 about 17,400.
- **The pilot** (E = 10, one set, one redraw, 4 sizing replicates at two magnitudes): placements 77, checks 10.5, sizing 15.7, about 103.

**What it moves.** The era check's two engine changes stand as claimed: row 25 byte-identical, row 26 ≤ULP with no p changed. §9.5's design note (`docs/drafts/s9_5_design_note.md`, §10 and §11) and the pilot's job header take these prices in place of the workstation's. Nothing registered moves.

**What it does not show.** Part B's 260 replicates and Part A's 1,600 cover the era check's epoch sizes from the merge floor to the whole main set, not every input; the band's width is an argument plus this measurement. Both parts ran on Vanda's Xeon nodes with OpenBLAS; the observed statistic and every handed-back draw are production's own arithmetic on any CPU. Batching iisignature's per-sub-path calls, which would lower the features, the largest piece, is unmeasured.

## 2026-12-07 — §9.5's pilot read: every piece costs within 16% of the design note's price, so the real run's table stands; its four sizing replicates at the bracket's top (a = 4) gave no rejection, which four cannot tell from the 0.10 target

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. This is §9.5's pilot (`docs/drafts/s9_5_design_note.md` §11): one check per archive at E = 10 and four sizing replicates. It prices the pieces. It selects no E and sizes no plant, and its P(adopt) and sizing rate are reported only.

**What ran.**
- **Code:** `scripts/study1_e_calibration.py` at `f4801d6a`. Vanda clone `~/gcpsig-e-calibration`, environment `~/gcpsig-gates/.venv`. Job `scripts/hpc/calibration/study1_e_calibration_pilot.pbs`, 72 cores, on `batch_cpu` under CFP05-SF-180 (the owner moved it off the free queue, design notes 2026-12-06, ninth entry, correction).
- **Jobs:**
  - 1709210 `STEP=place`: 00:54:55 → 02:43:13 SGT, 1:48:17 wall, 4.2 GB.
  - 1709211 `STEP=run`: 0:08:48, 11.0 GB.
  - 1709212 `STEP=compose`: 25 s, 0.26 GB.
  - Each exited 0.
- **Plan:** kind `pilot`, E = 10, one set, one redraw, magnitude a = 1 (provisional), c = 0.5, 4 sizing replicates, sizing on production's engine (the pilot's kind), seed 2026120621 (the pilot's own).
- **Output:** on Vanda `/scratch/e1353371/s1_e_calibration_pilot/` (4,017 files, 176 MB). Local copies outside the repository: `e_calibration.json` (md5 `85302477…`) and `plan.json` (md5 `c4decf11…`).

**Prices**, from each record's own wall seconds (single-threaded process seconds), against §10 and §11 of the design note:

| piece | units | measured | the note's price | ratio |
|---|---|---|---|---|
| matching (placements, E = 10, one set) | 2,000 | 82.3 core-h (148 s a unit) | 77 core-h | 1.07 |
| features, clean archive | 2,000 | 4.39 core-h (15.5 ms a window) | 4.8 core-h (16.9 ms) | 0.91 |
| features, planted archive | 2,000 | 4.54 core-h (16.1 ms a window) | 4.8 core-h | 0.95 |
| Test A by sums, clean | 2,000 | 0.45 core-h | 0.42 core-h | 1.07 |
| Test A by sums, planted | 2,000 | 0.44 core-h | 0.42 core-h | 1.05 |
| sizing match | 4 | 735 s a replicate | 648 s (72 core-h / 400) | 1.13 |
| sizing features | 4 | 81 s a replicate | 88 s | 0.92 |
| sizing Test A, production's engine | 4 | 5,576 s a replicate | 6,646 s | 0.84 |
| **total** | | **99.2 core-h** | ~103 core-h | 0.96 |

Peak memory was 0.63 GB a process at most (the sizing's production Test A); every other piece used 0.31 GB or less.

**What the prices mean for the real run.** No piece is more than 16% off its price, and the two that dominate are within 7% (matching) and 9% (features). The note's decided table (§10) therefore stands as the real run's price at the pilot's resolution. Matching scaled by 1.07 moves G = 4's total by about +220 core-h.
- G = 4, R = 400: ~45,800.
- G = 1, R = 100: ~11,600.

The sizing's price on the sum engine is not measured here: the pilot sizes on production's engine. The running evidence job (Vanda 1710654) measures it.

**Compose.** It read 4,017 record files in 25 s of job wall time. At the same rate, the real run's at most 4.4 million unit files (R = 400) would compose in about 7.6 h, and 1.1 million (R = 100) in about 1.9 h. Time is not the binding limit. The number of files on `/scratch` may be, and is not measured here.

**The one check.** At E = 10 (ten merged epochs), the clean archive adopted and the planted archive adopted. One check is one draw of P(adopt), and a = 1 is not a sized plant, so it estimates nothing.

**The sizing.** The bisection's first read, at the bracket's top (a_max = 4), on four replicates:
- The four p were 0.294, 0.329, 0.448 and 0.315. None is below 0.05, so the read is 0 of 4, and `sizing_state` reported the target unreachable in the bracket (`reachable: false`, `sized: null`). This is the rule the third entry of 2026-12-07 makes binding for the real run.
- **Four replicates cannot decide it.** At a true rate of 0.10, 0 of 4 has probability 0.656. Under the uniform null, the probability that all four p exceed 0.29 is 0.25. The read is consistent with the target being reachable and with its not being reachable.
- **It is a warning, not a result.** If the real sizing (400 replicates, SE about 0.015 at 0.10) also reads below 0.10 at a = 4, §9.5 selects no E and the decision returns to the owner, before any check is run. The sizing's first read costs about 92 core-h on the sum engine (400 × (735 + 81 + 10) s), against 11,600–45,800 for the whole run.

**What it does not show.** Nothing about P(adopt) at any E; the sizing's rate at any a; and the sum engine's sizing price, which the evidence job (1710654) is measuring.

**Exposed, not fixed:** the real run writes one file per (E, set, redraw, merged epoch, replicate). Whether `/scratch` holds 4.4 million files under the user's inode quota is unmeasured; packing a check's replicates into one file would remove the question.

## 2026-12-07 (second entry) — §9.5's sizing reach probe: the drift plant does not reach the 0.10 target at the bracket's top (0 of 400 at a = 4), and does not at a = 40 or 400 either (1.5%, 3.25%); the event-versus-baseline contrast it makes levels off near 1.4%, because matched baselines sit where their events do on the span

**What ran.** Vanda job `1712269` (`scripts/hpc/calibration/study1_e_sizing_probe.pbs`, `CFP05-SF-180`, 72 cores, 68 GB requested), at `d3bcf9ab` (code `4944dcd7`, agent 38), on the pilot's inputs: the registry snapshot `pred_formal_2026-09-26.html` and the draft egg-host snapshot (sha256 `55518bd2…`, mapping `28810f4d…`). Seed **2026120701**, fixed in code before any replicate (`PROBE_SEED`). It is the sizing's first read alone (`scripts/study1_e_calibration.py plan --sizing-probe`). It reads the headline pooled Test A at c = 0.5, B = 10,000, on the 468 events of 2000–2015 with §4.5 baselines. The plant is `drift_scale(t) = 1 + a·(t − t0)/(t1 − t0)` over the main set's span, on every egg. Each of 400 replicates draws its match once and is read at a = 4, which decides reach (`a_max`), and at a = 40 and 400, which are diagnostic and decide nothing. All three reads share the replicate's trial key and Test A seed. Exit 0. Walltime 1 h 41 m 40 s, CPU time 111 h 07 m, so ≈ 122 core-hours charged (priced at ≈ 121). Output: `/scratch/e1353371/s1_e_sizing_probe/sizing_probe.json`.

**Result.**

| a | rejections | rate | Clopper–Pearson 95% | mean first-order contrast (least, greatest) |
|---|---|---|---|---|
| 4 (decides) | 0 of 400 | 0 | [0, 0.0092] | 0.0093 (−0.0030, 0.0203) |
| 40 (diagnostic) | 6 of 400 | 0.015 | [0.0055, 0.0324] | 0.0131 (−0.0043, 0.0289) |
| 400 (diagnostic) | 13 of 400 | 0.0325 | [0.0174, 0.0549] | 0.0137 (−0.0045, 0.0301) |

`reaches: false`; the sizing's path is `[[4.0, 0, 400]]`, `reachable: false`, nothing sized. The target is 1/10 at a = 4, and the interval's top, 0.0092, is under a tenth of it.

**Why, as far as this measures it.** A window's position on the span is the mean of `(t − t0)/(t1 − t0)` over its seconds, so its mean planted scale is exactly `1 + a·position`. Events average 0.510 of the way along the span and their matched baselines 0.516 (replicate 0). Over the 400 replicates the baselines sit later by a mean 0.0070 of the span (least −0.0023, greatest 0.0154). The relative difference in planted scale between the two sides is `a·(b − e)/(1 + a·e)`, which rises with a but levels off at `(b − e)/e`, about 0.014: it reads 0.0093 at a = 4, 0.0131 at 40 and 0.0137 at 400. So no larger a can give Test A more than about a 1.4% difference in scale to see, and the rejection rate climbs only from 0 to 3.25% across a hundredfold rise in a. This is the first-order cancellation the 2026-12-07 hypothesis named (`docs/drafts/s9_5_design_note.md` §11). It is measured here for the mean scale only. That the higher signature levels cancel too is shown only by the rates, not derived.

**Caveats.**
- The probe's seed is its own. The real run's sizing reads at its registered seed, so this forecasts that read but is not it.
- The egg-host snapshot is the draft mapping's, as in the pilot.
- `type_i` is the rejection rate under the plant, by the headline's own decision rule, as the harness defines it. That it reads 0 of 400 at a = 4, below a nominal 5%, is not explained here, and is owed a check before this rate is compared with any α.
- The sum engine's agreement with production at this geometry rests on the 2026-12-06 (second entry) measurement. Evidence job `1710654`, which extends it, is not yet read.

**What it decides.** Nothing by itself. Under amendment 2026-12-07 (third entry), a plant out of reach at a_max selects no E, writes nothing to `configs/registered.yaml` for E, and lock-in waits for the owner. The probe forecasts that outcome for the real run, and that a wider bracket would not change it. Both go to the owner.

**Cost.** Work by piece (wall-seconds summed): matching 80.9 h, features 9.0 h at a = 4 and 18.1 h for the two diagnostic reads, Test A 1.2 h and 2.3 h. That is ≈ 111.5 core-hours, against the ≈ 112 priced.

## 2026-12-07 (third entry) — the sum engine at §9.5's sizing geometry: across 100 sizing replicates, every c and plants from a = 0.5 to 4, no p differs from production's; the largest draw difference is 7.2e-16 of the scale, and the nearest distinct draw sits 191,569 times that away

**What ran.** Vanda job `1710654` (charged queue, `CFP05-SF-180`), seed **2026120634**, with plan sha256 `9c1cfa01…`. Part C scored 100 sizing replicates at the real sizing's geometry: 468 events of 2000–2015, 4,660 baselines, the headline pooled Test A at B = 10,000 with φ-weighted depth-5 features. Each replicate was scored twice, once on the sum engine (`controls.runners.e_calibration.sizing_p`, `engine="sum"`) and once on production's (`run_test_a_on_features`), with the same features, seed and B. Replicate r was planted at magnitude `[4, 2, 1, 3, 0.5][r % 5]`, and c cycled over the six grid values (16–17 replicates each). Host CN-008. Exit 0. Walltime 7 h 50 m, CPU time 197 h 37 m. Output: `/scratch/e1353371/s1_sizing_engine/2026-12-07/sizing_summary.json`, with `sizing_units/C_000.json` … `C_099.json`.

**Result.**
- **Every p identical:** `p_differ` 0 of 100, and 0 in every c and every magnitude cell. The observed statistic is equal on both engines (`observed_equal: true`), and no comparison with it flipped, guarded or not (`flips_guarded` 0, `flips_sum_form` 0, `p_differ_sum_form_unguarded` 0).
- **The draws.** The largest difference in a draw was 7.2e-16 of the terms' scale, which is 5.4e-7 of the guard band. The nearest distinct draw to the observed statistic sat 191,569 times that difference away, and 0.090 of the band.
- **The band** handed 16 draws back to production's evaluation. None was a redraw of the observed labelling, and none tied it bit for bit in production.
- **Relative and ULP measures.** `max_rel_delta` is 7.5e-7 and `max_ulps` 4.3e9. Both are measured on draws whose value sits near zero, where ULPs and relative error say nothing about a comparison. The scale- and band-relative figures above are the ones that decide one.
- **Cost a replicate (median):** matching 679 s, features 76.5 s, Test A on the sum engine 8.9 s, Test A on production's engine 6,476 s. Peak memory 0.68 GB.

**What it settles.** Optimization ledger row 26's extension to §9.5's sizing was "pending measurement". It is now **≤ULP with no p changed**, measured at the sizing's own geometry, every c, and plants from 0.5 to 4. This is the measurement the second entry above leaned on when it read the probe's rates through the sum engine.

**Caveats.** There are 100 replicates, against the real sizing's 400 a read. The plants stop at a = 4, so the probe's diagnostic reads at a = 40 and 400 are outside what this covers. Those reads decide nothing.

## 2026-12-08 — the §7.6 / §7.8-C2 follow-up read: where Test A rejects, generator (ii) at ρ* reads directional in 2 of 172 (0.0116, above the 1 in 200 §7.6 quotes; 95% interval 0.0014–0.0414), and the ρ*-sized sign-mixed push and the random-sign push in none; the replicates the persistence conjunct removes read DECAYING in 0 of 649; the period rule's lag reading meets all four of 1009207[]'s criteria; 2,042 core-hours

**Status of analysis at time of measurement:** none on the archive. Synthetic injections only. The one input from outside the harness is the pinned main-set calendar's tile counts, which come from the event registry, not from any RNG value. This is the dated measurement fixed before any replicate in `docs/preregistration_design_notes.md` 2026-12-05 (second entry): its four measurements, cells, seed, reading rule, and what it may change. It gates nothing. The summary is written under the measurement's own id, `§7.6 / §7.8-C2 follow-up measurement (dated, 2026-12-05)`, never a control's, so the lock-in gate refuses it among the verdicts.

**Why.** Four registry entries owed it, each a reported number that gates nothing:
1. **Conditional specificity** (`s1-level-locus-conditional-specificity`; amendment 2026-10-01, second entry, K4). How often §7.6 reads a direction-free injection as directional, among the replicates where Test A rejects. The persistence verification (1008810[]) counted every live replicate and recorded no Test A: generator (ii) at ρ* read directional on 4 of 198, and the sign-mixed push at the matching size on 2 of 157.
2. **The random-sign push** (`s1-level-locus-random-sign-push`; amendment 2026-10-01, third entry, C2). The directional rate when each event window's sign is an independent fair coin, at the netvar-matched size. The directional verification's sign-mixed cell was an exactly balanced split, the most favourable case.
3. **The removed population** (`s1-lag-reading-removed-population`; amendment 2026-10-01, third entry, C1). The §7.8-C2 lag reading among the replicates the persistence conjunct actually removes: the 2026-08-24 correlation region holds, with its cuts frozen at level-2 share ≥ 0.25 and level-5 share ≤ 0.15, and the persistence share is ≥ 0.5. The 2026-09-19 entry could only bound it: at most 694 removed, 0 or 1 of them DECAYING.
4. **The lag reading under the period rule** (`s1-lag-structure-reading`; the owner's decision of 2026-12-04). 1009207[] verified the reading on the central Test B only. Here its sixteen cells are read through the period rule's construction: one row a schedule, with a covariance that treats an event's five shadows as independent rows.

**What ran.**
- **Code:** commit `0e29b54`, from Atlas's clone `~/gcpsig-followup`, detached at it. The summary's import manifest is clean. It lists 72 files, the driver `scripts/study1_level_locus_followup.py` among them, and each blob equals `0e29b54`'s (checked for this entry with `git rev-parse 0e29b54:<path>`). Thirty of the 72 have changed in later commits; this record is of `0e29b54`.
- **Seed:** 2026120501 (`level_locus_followup.SEED`), the measurement's own, fixed in code before any replicate (amendment 2026-10-08). It is distinct from the three verifications' seeds and from `RNG_SEED`. A replicate's root is `[2026120501, arm (1 central, 2 period), blake2b-32(label), replicate]`.
- **Jobs,** on Atlas, submitted 2026-12-05:
  - plan `1053912`: 5,000 tasks. The period arm has 464 events (#223 is left, amendment 2026-11-25, item 2) and 23,235 tiles, from the calendar `6fac79fc…`;
  - central array `1053927[]`: four packs, tasks 0–1,799;
  - period array `1053928[]`: eight packs, tasks 1,800–4,999, six of them re-run as `1054540` (below);
  - summary `1055547`: exit 0, 2026-12-08 20:22 SGT (the summary's timestamp is 12:22:35 UTC).
- **Construction,** as the design note fixed it:
  - *Central, nine cells.* Each replicate has 465 event windows and 4,650 baselines, N = 30, T = 900 s, and the §5.1 feature at τ_s = 3 and L = 5. Test B runs through its own entry point at c = 0.5, B = 100. Test A is the event-set engine's linear level permutation at B = 10,000, read at every c of §9.1's grid from one pass.
  - *Period, sixteen cells.* Each event's tiles are drawn from the cell's generator, and each tile of its five shadow schedules from the binomial null. Test B reads one row a schedule, 464 event rows against 2,320 shadow rows, at c = 0.5 and τ_s = 3. There is no Test A.
  - *Operating points:* generator (ii) at ρ* = 4.11 × 10⁻⁴; the sign-mixed push at the size matched to it, δ = 0.012750 SD; the netvar-matched pushes at δ = 0.02291 SD.
- **Output:** on Atlas, `/hpctmp/e1353371/s1_level_locus_followup/` (plan, records, logs and `followup_summary.json`). A copy of the summary is kept outside the repository at `~/.claude/jobs/followup-record/followup_summary.json`, sha256 `4ea0d07ca81d6c7285ebf97a281b5e5d6a9f56053d37a47effaf1c86f9f0ec68`. It is copied into no repository path.

**Completeness.** The summary step composes only when all 5,000 tasks have a record, each cell's replicates are exactly 0–199, and every record passes `record_failures` (`level_locus_followup._check_complete`). It exited 0, so all 25 cells have their 200 replicates and every record reads.

**The six re-run tasks.** The driver's end check (`_verdict.unmoved`) refused six period tasks when its git call timed out; the clone's commit had not moved. They are tasks 2600, 2632, 2648, 2656 and 2664 (pack 0: replicates 0, 32, 48, 56 and 64 of the double blend) and 3700 (pack 4: replicate 100 of factor AR 0.2 at ρ_w). In `cmd_run` the end check comes after the replicate is drawn and before its record is written, and the record's locus and lag reading are printed only after the write. So a refused attempt leaves no record and shows no reading. Job `1054540` ran the six again from the same clone at `0e29b54`. A replicate's draws are fixed by its root, so the re-run drew the same replicates, and there was nothing to choose between. The summary does not mark which records came from `1054540`; the task list is the re-run's pack file, `packs_rerun.txt`.
- Two earlier summary jobs were withdrawn. `1053929` was withdrawn because the refusals left its dependency on the whole period array unmeetable. `1054541` was withdrawn from the `serial` queue and resubmitted to `parallel` as `1055547`.
- `write_verdict` refuses to overwrite a summary, and `1055547` wrote it, so no earlier summary stood at that path.

### 1. Conditional specificity

Directional reads among the replicates whose Test-A p is below α, at every c of §9.1's grid. α = 0.05 is §6.1's level. α = 0.025 is the level at which the combined decision rejects when the central rule carries it. The headline is c = 0.5 at α = 0.05 (bold c). The last row is the unconditional rate over live replicates (a positive Test-B total), as 1008810[] counted it. Every interval is the summary's two-sided 95% Clopper–Pearson.

**Generator (ii) at ρ\*** (`coherence_rho_star`; 200 replicates, 200 live):

| c | α = 0.05: directional of rejections | rate | 95% CP | α = 0.025: directional of rejections | rate | 95% CP |
|---|---|---|---|---|---|---|
| 0.25 | 2 of 76 | 0.0263 | 0.0032–0.0918 | 2 of 34 | 0.0588 | 0.0072–0.1968 |
| **0.5** | 2 of 172 | 0.0116 | 0.0014–0.0414 | 2 of 154 | 0.0130 | 0.0016–0.0461 |
| 1 | 2 of 144 | 0.0139 | 0.0017–0.0493 | 2 of 110 | 0.0182 | 0.0022–0.0641 |
| 1.5 | 2 of 107 | 0.0187 | 0.0023–0.0659 | 2 of 70 | 0.0286 | 0.0035–0.0994 |
| 2 | 2 of 85 | 0.0235 | 0.0029–0.0824 | 2 of 45 | 0.0444 | 0.0054–0.1515 |
| 3 | 2 of 60 | 0.0333 | 0.0041–0.1153 | 2 of 33 | 0.0606 | 0.0074–0.2023 |
| live, unconditional | 2 of 200 | 0.0100 | 0.0012–0.0357 | | | |

**The sign-mixed push at the ρ\*-matched size** (`mixed_push_rho_star_equivalent`; 200 replicates, 164 live):

| c | α = 0.05: directional of rejections | rate | 95% CP | α = 0.025: directional of rejections | rate | 95% CP |
|---|---|---|---|---|---|---|
| 0.25 | 0 of 2 | 0 | 0–0.8419 | 0 of 0 | — | — |
| **0.5** | 0 of 92 | 0 | 0–0.0393 | 0 of 77 | 0 | 0–0.0468 |
| 1 | 0 of 95 | 0 | 0–0.0381 | 0 of 65 | 0 | 0–0.0552 |
| 1.5 | 0 of 58 | 0 | 0–0.0616 | 0 of 33 | 0 | 0–0.1058 |
| 2 | 0 of 39 | 0 | 0–0.0903 | 0 of 24 | 0 | 0–0.1425 |
| 3 | 0 of 27 | 0 | 0–0.1277 | 0 of 15 | 0 | 0–0.2180 |
| live, unconditional | 0 of 164 | 0 | 0–0.0222 | | | |

At c = 0.25 and α = 0.025 no replicate rejects, so that cell has no rate.

**Read against the design note.**
- **Generator (ii) at ρ\*: above the figure §7.6 quotes, as a point estimate.** The headline is 2 of 172 (0.0116; 0.0014–0.0414).
  - §7.6 quotes the pre-adoption verification's "at most 1 replicate in 200 (0.5%)" for every direction-free injection it ran. That verification gated specificity at ≤ 1%, with generator (ii) at ρ_w and 5·ρ_w, not at ρ*.
  - The headline rate is above both 0.005 and 0.01. Its interval contains both, so this run cannot place the true rate above or below either.
  - It is below 1008810[]'s unconditional 4 of 198 (0.020; 0.0055–0.0509), which §7.6 discloses, and each rate lies inside the other's interval.
- **Conditioning on Test A did not lower the rate.** The cell has exactly two directional reads in its 200 replicates, and both are among the rejections at every c and both α: every conditional k is 2, and so is the live count. Every conditional rate is therefore the same two over a smaller denominator, from 2 of 172 at the headline to 2 of 33 (0.0606; 0.0074–0.2023) at c = 3 and α = 0.025. The headline follows the c that K locks, so the column read at lock is that c's.
- **The sign-mixed push at the ρ\*-matched size: none.** It reads 0 of 92 at the headline (0–0.0393) and 0 of 164 live (0–0.0222), against 1008810[]'s 2 of 157 (0.0127). Both are below 0.005 and 0.01 as point estimates. Neither interval excludes 1008810[]'s rate.
- **Not read:** the rejection counts, the denominators, are Test A's rejection rates at these operating points. The design note fixed no reading of them, and none is made here.

### 2. The random-sign push

`random_sign_push_netvar_matched`: 200 replicates, all live. Each event window's sign is an independent fair coin, at δ = 0.02291 SD.

| c | α = 0.05: directional of rejections | rate | 95% CP | α = 0.025: directional of rejections | rate | 95% CP |
|---|---|---|---|---|---|---|
| 0.25 | 0 of 193 | 0 | 0–0.0189 | 0 of 188 | 0 | 0–0.0194 |
| **0.5** | 0 of 200 | 0 | 0–0.0183 | 0 of 200 | 0 | 0–0.0183 |
| 1 | 0 of 200 | 0 | 0–0.0183 | 0 of 200 | 0 | 0–0.0183 |
| 1.5 | 0 of 200 | 0 | 0–0.0183 | 0 of 200 | 0 | 0–0.0183 |
| 2 | 0 of 200 | 0 | 0–0.0183 | 0 of 200 | 0 | 0–0.0183 |
| 3 | 0 of 200 | 0 | 0–0.0183 | 0 of 200 | 0 | 0–0.0183 |
| live, unconditional | 0 of 200 | 0 | 0–0.0183 | | | |

- **Odd share,** over the 200 live replicates: minimum −0.364, 5th percentile −0.210, median −0.075, 95th percentile 0.277, maximum 0.605. It straddles zero, as amendment 2026-10-01 (third entry) says it does under independent signs, where §7.6's identity puts the odd part's expectation at exactly zero. The balanced split of 1008732[] ran −0.305 to −0.072, all 200 negative.
- **Rising windows,** of 465: minimum 202, 5th percentile 212, median 232, 95th percentile 249, maximum 256. A balanced split would give 232 every time. Binomial(465, ½) has 5th and 95th percentiles 215 and 250 (computed for this entry). The signs spread as independent coins, as built.

**Read against the design note.**
- **None, at every c and α:** 0 of 200 at the headline (0–0.0183). Test A rejects all 200 at every c from 0.5, so there conditioning changes nothing.
- **Consistent with the estimate it was owed against.** The review lens estimated a rate near 0.4%, analytically (amendment 2026-10-01, third entry, C2). At 0.004, 0 of 200 happens with probability 0.449.
- **Below §7.6's 1 in 200 and the 1% criterion as a point estimate.** The interval's upper end, 0.0183, excludes neither.
- **At least one live replicate had an odd share ≥ 0.5** (the maximum, 0.605), yet none read directional. Under `classify_level_locus` at `0e29b54`, a replicate with a positive total and an odd share ≥ 0.5 reads *neither* only when the level-share region also holds: §7.6's tie-break. So each such replicate was read neither by the tie-break. The summary carries no locus counts for this cell, so it cannot say how many there were.

### 3. The removed population (central arm)

The seven push-like cells, the FLAT cells of 1009207[]. "Removed" is §7.6's conjunct as the registry states it: the frozen 2026-08-24 region holds and the persistence share is ≥ 0.5. The last column counts the replicates where the live level-share predicate and the frozen region disagree.

| cell | persistence share ≥ 0.5 | removed | FLAT | DECAYING | UNRESOLVED | predicates disagree |
|---|---|---|---|---|---|---|
| `mixed_push_netvar_matched` | 200 | 200 | 140 | 0 | 60 | 0 |
| `push_netvar_matched` | 200 | 0 | 0 | 0 | 0 | 0 |
| `push_0.1` | 200 | 0 | 0 | 0 | 0 | 0 |
| `coherence_rho_w_plus_mixed_push_equal` | 100 | 100 | 78 | 0 | 22 | 0 |
| `coherence_rho_w_plus_mixed_push_double` | 200 | 200 | 199 | 0 | 1 | 0 |
| `coherence_rho_w_plus_mixed_push_half` | 8 | 8 | 3 | 0 | 5 | 0 |
| `mixed_push_rho_star_equivalent` | 183 | 141 | 8 | 0 | 133 | 0 |
| **pooled** (rate; 95% CP) | | **649** | **428** (0.6595; 0.6216–0.6959) | **0** (0; 0–0.0057) | **221** (0.3405; 0.3041–0.3784) | |

**Read against the design note.**
- **DECAYING in 0 of 649 removed replicates** (0–0.0057). §7.8-C2 states that among the profiles the conjunct removes, FLAT indicates a window-long push. For these push-like cells DECAYING is therefore the misreading, and it did not occur. This is the rate the 2026-09-19 entry owed, whose bound was "at most 694, with 0 or 1 read DECAYING". It is a fresh draw at M = 465 and this run's seed, not a recount of 1009207[]'s replicates.
- **The consistent pushes are never removed.** Every replicate of both has persistence share ≥ 0.5, and none lies in the frozen region. The 2026-10-01 correction inferred this from the directional verification; this run records it.
- **The two counts the correction distinguished differ in one cell.** In the sign-mixed push at the ρ*-matched size, 183 replicates have persistence share ≥ 0.5 and 141 are removed. The other 42 lie outside the frozen region.
- **FLAT** among the removed: 428 of 649 (0.6595; 0.6216–0.6959). By cell it runs from 199 of 200 in the double blend down to 8 of 141 in the ρ*-sized push. The rest read UNRESOLVED.
- **The live predicate never disagrees with the frozen region,** 0 in every cell, as it must while the cuts are 0.25 and 0.15.

### 4. The lag reading under the period rule

The sixteen cells of 1009207[], 200 replicates each. "Gate" is how 1009207[] gated the cell. "Persistent" is persistence share ≥ 0.5, and "removed" adds the frozen region. F / D / U are FLAT / DECAYING / UNRESOLVED. The contrast z is d / SE(d), with d = γ̂₂ − γ̂₁/2.

| cell | expected | gate | F / D / U | persistent: n; F / D / U | removed: n; F / D / U | §7.6 locus: correlation / directional / neither | contrast z, 5th / 50th / 95th percentile |
|---|---|---|---|---|---|---|---|
| `mixed_push_netvar_matched` | flat | misread + resolution | 200 / 0 / 0 | 200; 200 / 0 / 0 | 200; 200 / 0 / 0 | 0 / 0 / 200 | 5.70 / 7.49 / 8.87 |
| `push_netvar_matched` | flat | misread + resolution | 200 / 0 / 0 | 200; 200 / 0 / 0 | 0; 0 / 0 / 0 | 0 / 200 / 0 | 5.75 / 7.59 / 9.59 |
| `push_0.1` | flat | misread + resolution | 200 / 0 / 0 | 200; 200 / 0 / 0 | 0; 0 / 0 / 0 | 0 / 200 / 0 | 114.39 / 126.99 / 138.51 |
| `coherence_rho_w_plus_mixed_push_equal` | flat | misread + resolution | 200 / 0 / 0 | 104; 104 / 0 / 0 | 104; 104 / 0 / 0 | 96 / 0 / 104 | 5.82 / 7.46 / 9.08 |
| `coherence_rho_w_plus_mixed_push_double` | flat | misread + resolution | 200 / 0 / 0 | 200; 200 / 0 / 0 | 200; 200 / 0 / 0 | 0 / 0 / 200 | 12.68 / 14.67 / 17.16 |
| `coherence_rho_w_plus_mixed_push_half` | flat | misread | 190 / 0 / 10 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | 2.12 / 3.72 / 5.42 |
| `mixed_push_rho_star_equivalent` | flat | misread | 132 / 0 / 68 | 200; 132 / 0 / 68 | 200; 132 / 0 / 68 | 0 / 0 / 200 | 0.56 / 2.43 / 4.01 |
| `temporal_ar_0.02` | decaying | misread + resolution | 0 / 200 / 0 | 200; 0 / 200 / 0 | 200; 0 / 200 / 0 | 0 / 0 / 200 | −11.17 / −9.33 / −7.42 |
| `coherence_5rho_w_factor_ar_0.2` | decaying | misread | 0 / 198 / 2 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −6.18 / −4.45 / −2.78 |
| `coherence_rho_w_factor_ar_0.2` | decaying | misread | 0 / 30 / 170 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −2.39 / −1.05 / 0.60 |
| `coherence_rho_star` | fresh | fresh | 0 / 0 / 200 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −1.44 / 0.10 / 1.72 |
| `coherence_rho_w` | fresh | fresh | 0 / 0 / 200 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −1.62 / 0.09 / 1.45 |
| `coherence_5rho_w` | fresh | fresh | 0 / 2 / 198 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −1.70 / −0.07 / 1.49 |
| `variance_inflation_1.03` | fresh | fresh | 0 / 1 / 199 | 0; 0 / 0 / 0 | 0; 0 / 0 / 0 | 200 / 0 / 0 | −1.72 / −0.01 / 1.51 |
| `coherence_rho_w_factor_ar_0.5` | none | reported | 3 / 1 / 196 | 13; 2 / 0 / 11 | 13; 2 / 0 / 11 | 187 / 0 / 13 | −1.40 / −0.03 / 1.39 |
| `coherence_rho_w_factor_ar_0.9` | none | reported | 200 / 0 / 0 | 200; 200 / 0 / 0 | 200; 200 / 0 / 0 | 0 / 0 / 200 | 4.02 / 5.55 / 7.42 |

In every cell the live level-share predicate and the frozen region disagree in 0 replicates.

**1009207[]'s four criteria, read on these sixteen cells:** `would_pass: true`, no failure. They decide nothing here.
1. *No misreading (≤ 1%):* 0 in every gated cell. No flat cell read DECAYING and no decaying cell read FLAT. Centrally, 1009207[] had 1 in 200 and 2 in 200, the second on the bound.
2. *Resolution (≥ 50%):* 200 of 200 in all six resolution-gated cells. Centrally, 71–100%.
3. *Fresh stays unlabelled (≤ 5% a cell):* 3 of 800 labelled, all DECAYING: 2 in 200 at 5·ρ_w and 1 in 200 at variance inflation 1.03. Centrally, 0 of 800.
   - The 2026-09-19 entry predicted 0.0028 labelled a fresh cell, on the central construction and with correct standard errors (`lag_structure_verification`, criterion 3): 2.24 expected in 800. At that rate, 3 or more has probability 0.39.
   - None of the three has persistence share ≥ 0.5, so none is among the profiles whose FLAT or DECAYING §7.8-C2 interprets.
4. *Completeness:* 200 replicates in every cell.

**Read against the design note.**
- **The reading behaves as verified, and resolves far more.** Every resolution-gated cell reads its expected label in all 200 replicates. The weakest flat cells resolve too: the ρ*-sized push reads FLAT in 132 of 200, against 17 centrally. The period arm reads about fifty times the central arm's windows: 23,235 event tiles and 116,175 shadow tiles, against 465 events and 4,650 baselines.
- **Disclosure: fresh profiles are labelled under the period rule.** §7.8-C2's verification sentence says fresh-each-second profiles were "never labelled". That is true of the central run it describes. Under the period rule this run labelled 3 of 800, inside the criterion and near the rate the central prediction gives.
- **The shadows' covariance, where this run can see it.** Five cells have a contrast whose population value is zero: the four fresh cells, and factor AR 0.5, on the threshold. In them the contrast z's 5th to 95th percentiles lie within −1.72 and 1.72, against ±1.645 for a standard normal. A two-fold under-statement of SE(d) would put them near ±3.3; one of a few per cent would not show at 200 replicates. Every shadow tile here is an independent draw, so this speaks to the period rule's row structure, not to any dependence among an event's shadows on the archive.
- **The removed population under the period rule,** summed here over the seven push-like cells (the summary pools only the central arm): 704 removed, FLAT 636, DECAYING 0, UNRESOLVED 68. Within-egg AR 0.02 is removed in all 200 and reads DECAYING in all 200.
- **The §7.6 locus, unconditional.** There is no Test A in the period arm (fork 4).
  - The two consistent pushes read directional in 200 of 200 each.
  - The fourteen direction-free cells read directional in 0 of 2,800 (0–0.0013, computed for this entry with the harness's `clopper_pearson`).
  - The four fresh cells, both factor-AR 0.2 cells and the half blend read correlation in every replicate. The equal blend reads correlation in 96 and neither in the 104 it removes, and factor AR 0.5 reads correlation in 187.
  - The persistent cells read neither in every replicate: the two sign-mixed pushes, the double blend, within-egg AR and factor AR 0.9.
- **The reported cells behave as §7.8-C2's "What it cannot do" says.** Factor AR 0.9 reads FLAT in 200 of 200 ("flat by definition"; 90 of 200 centrally). Factor AR 0.5, on the threshold, reads UNRESOLVED in 196 ("mostly UNRESOLVED").

### Cost

| arm | tasks | core-hours | wall a task: median (min–max) | peak RSS a task (`ru_maxrss`, GiB) | hosts | the design note's figures |
|---|---|---|---|---|---|---|
| central | 1,800 | 142.8 | 293 s (166–395 s) | 1.73–1.77 | cnode-33-43-20, -28, -52 | about 400 Atlas core-hours; 264 s and 1.79 GB a replicate on the workstation |
| period | 3,200 | 1,899.4 | 2,140 s, 0.59 h (0.53–0.68 h) | 0.715–0.753 | cnode-33-43-20, -33, -36, -37, -38, -46 | 8,900–14,500 Atlas core-hours; 0.93–1.51 h and 0.51 GB a replicate on the workstation |
| **total** | 5,000 | **2,042.1** | | | | about 9,500–15,100 charged |

- **What the core-hours count.** They are each task's in-process wall seconds summed, one core a task (the driver's `arm_cost`). They leave out the packs' idle cores, the interpreter's start-up, the plan and summary steps, and the six refused first attempts. Atlas's charge for the run is not in the summary and is not given here.
- **Against the forecast.** The work came to 0.36 of the central arm's Atlas forecast and 0.13–0.21 of the period arm's. The forecast scaled the workstation by three. These tasks ran at 1.1 times the workstation's central figure (median) and at 0.39–0.64 of its period range. The period arm sits nearer the note's Vanda-based figure, about 2,500.
- **Memory.** The period arm's peak, 0.753 GiB, is about 1.5 times the note's 0.51 GB. The run is finished and nothing is sized from it, so it is recorded, not diagnosed.

### Caveats

- **ρ\* is provisional.** Generator (ii)'s cell, and the push sized to match it, run at ρ* = 4.11 × 10⁻⁴, the value every pre-lock harness uses. It was measured at M = 450, and §9's calibration fixes the 465-event ρ* only at lock. The owner chose on 2026-12-05 to run now, and a re-run at K's ρ* stays open.
- **The seed is provisional in the same sense.** 2026120501 is the measurement's own, and every rate here is one draw at it. A re-run at K's ρ*, if taken, draws its own replicates.
- **The headline c is provisional.** c = 0.5 is §9.1's provisional selection. Every c is recorded, so the column read at lock is the one K locks, with no re-run.
- **Synthetic injections.** Every rate is a rate on the generators named, at the production geometry. None is a statement about the archive, and none bounds a rate at another operating point.
- **Two hundred replicates a cell.** A count of 2 in 172 has an interval from 0.0014 to 0.0414, and 0 in 200 reaches 0.0183. The run places no rate against 0.005 or 0.01 except as a point estimate.
- **The six re-run tasks,** described above. They are the same draws, and the first attempts left no record.
- **Exposed, not fixed:** the end check refuses a computed replicate when git does not answer in time, and there is no retry. Here it cost six period replicates' work and a second job.

### What the summary cannot answer

- **Intervals for the per-cell counts of measurements 3 and 4.** The design note's rule reports every count with its interval. The summary carries intervals for measurements 1 and 2 and for measurement 3's pooled counts only. The one interval above marked "computed for this entry", for 0 of 2,800, uses the harness's own `clopper_pearson`; no other is given.
- **How many random-sign replicates the tie-break read neither,** and which ones (§2 above).
- **How many of a conditional cell's rejections had a non-positive Test-B total.** Such a replicate reads neither by rule and still counts in the conditional denominator. The sign-mixed push at the ρ*-matched size has 36 such replicates in all.
- **The period rule's conditional rate.** There is no Test A in the period arm (fork 4), so its locus counts are unconditional.
- **Atlas's charged core-hours,** and which records came from `1054540`.

### What it moves

Nothing, by itself. Every rate is reported and none gates. Two go to the owner as disclosures:
- §7.6's conditional rate at ρ*, 2 of 172, sits above the 1 in 200 that §7.6 quotes, as a point estimate.
- The period rule labels 3 of 800 fresh profiles, where §7.8-C2 says "never labelled" of the central run.

Neither is a re-cut. Any change to a cut or a region would be a separate, dated amendment, made after the mechanism is diagnosed, and none is proposed here. Three documents still call these rates owed, and this entry edits none of them: the registry's four entries ("run owed"), §7.6's two "owed as a reported measurement" sentences, and amendment 2026-10-01 (third entry), whose measurement field reads the 2026-09-19 entry as `unmeasured`.

## 2026-12-11 — the joint Outcome-1 run's 400 pass read: V1–V4 hold; Outcome 1 is reached in 0.5375 of replicates with the claimed effect in the central window (about half) and 0.70 with it spread (most), in 0.21 and 0.33 at ρ*, and in none of 400 null replicates; the phases are positively dependent in every cell; and in the null cell the period rule's Test A rejects 0.0925 at 0.05, which is under diagnosis

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. The one input from outside the harness is the pinned 465-event calendar (`calendar.json`, sha256 `6fac79fc…`), which comes from the event registry, not from any RNG value. This is the dated measurement whose cells, cost and reading rule were fixed before any replicate in `docs/drafts/outcome1_joint_reach_design.md` (Part 4; V3 as Part 9.5 reads it). That note and its harness were merged into integration at `e47f735e`.

**Why.** Outcome 1 needs Phase 3/5 and Phase 4 to reject on one event set. Until this run, their rates under a true effect had only been measured apart: R35 for Phase 3/5 with Phase 4 taken present, and `docs/phase4_diagnostics.md` 2026-10-09 for Phase 4. Lock-in reminder 34 multiplied them, giving ≈ 0.42 window and ≈ 0.62 spread. The owner chose the 400-replicate pass, with the exact Phase-4 refit and without the N = 10 and N = 65 cells, on 2026-12-07. On 2026-12-09 the owner chose to run it on Vanda as one multi-node job.

**What ran.**
- **Code.** Every record was written at `49c97bac`, whose `src/` and drivers are `d93510a1`'s (the job's pin by step). The compose ran `99dd34a6`'s driver from a clone of its own, at `257dcd85`, on Vanda (`~/gcpsig-o1joint-compose`). The result records `compose_dirty: false`.
- **Seed:** 2026120741 (`study1_outcome1_joint.SEED`). It was fixed in code before any replicate and is recorded in every record and in the result.
- **Jobs.**
  - The pilot: replicates 0–2 on Atlas (Part 9.3).
  - The 400 pass: Vanda `1727944`, the 794 Phase-3 and Phase-4 tasks the pilot did not record. One job of 8 × 16 cores × 72 GB, `place=free`, on `auto_free` with a 168-h limit, launched by `pack_multinode.pbs` at `8050923b`. It started 2026-12-09 19:51 SGT and exited 0 after 41 h 53 min, with every task exit 0.
  - The compose: Vanda `1738399`, 1 core on `auto_free`, 2026-12-11 16:27–16:28 SGT, exit 0.
- **Construction,** as Parts 1 and 3 fix it:
  - one synthetic Gaussian archive a replicate, read by every phase, with the per-egg data derived from it by Matheron's rule;
  - five cells paired by replicate, at N = 30 on the 465-event calendar: `null`; `window_1` and `spread_1` at the claim; `window_star` and `spread_star` at ρ* = 0.757×;
  - Phase 4 as the exact refit, with M3's shortcut beside it;
  - the provisional floors at c = 0.5.
- **Output.** On Vanda, in `~/s1_outcome1_joint/`: the plan (`f3c6c023…`), records, logs and `result.json`. A copy of the result is kept outside the repository at `~/.claude/jobs/orchestrator/tmp/o1v3/result/result_400.json`, sha256 `2830bfa4b7e1f2fd3cb3109555e967fd799b92fed098ae6e3249f1457a0dc7cb`. It is copied into no repository path.

**Validity, read first (Part 4, V).** All four hold.
- **V1.** Every record holds every cell and step: 0 failures.
- **V2.** The derived eggs sum to the archive's network z to 4.0 × 10⁻¹⁵ over 1.08 × 10¹² seconds read (tolerance 10⁻⁹).
- **V3.** 15 recomputations (five cells × three replicates) match production's `aggregate_enrichment`. The p's, `significant` and `n_shifts` match exactly; the statistics match to a relative 1.3 × 10⁻¹⁵ (tolerance 10⁻¹²).
- **V4.** The null cell's Outcome-1 count is 0 of 400. The limit is 1 at 400 replicates (`v4_limit`, 3 of 1,100 scaled down).

**Result (R1–R4, S1–S2).** Every rate is of 400 replicates, with its 95% Wilson interval. R3's carrier column counts the rejections carried by the `full` rule, the `central` rule and both. Δ = R1 − R2·R3, with a paired bootstrap 95% interval (10,000 resamples).

| cell | R1: Outcome 1 | S1 | R2: Phase 3/5 conjuncts | R3: Phase 4 at 0.01 (full / central / both) | R2·R3 | Δ | S2 |
|---|---|---|---|---|---|---|---|
| `null` | 0 [0, 0.0095] | fewer than half | 0 | 3, 0.0075 [0.0026, 0.0218] (2 / 1 / 0) | 0 | 0 | no dependence resolved |
| `window_1` | 215, **0.5375** [0.489, 0.586] | about half | 323, 0.8075 [0.766, 0.843] | 240, 0.600 [0.551, 0.647] (4 / 230 / 6) | 0.4845 | +0.053 [0.033, 0.073] | positively dependent |
| `spread_1` | 280, **0.700** [0.653, 0.743] | most | 349, 0.8725 [0.836, 0.902] | 312, 0.780 [0.737, 0.818] (304 / 3 / 5) | 0.6806 | +0.019 [0.004, 0.036] | positively dependent |
| `window_star` | 85, 0.2125 [0.175, 0.255] | fewer than half | 161, 0.4025 [0.356, 0.451] | 136, 0.340 [0.295, 0.388] (5 / 131 / 0) | 0.1369 | +0.076 [0.053, 0.098] | positively dependent |
| `spread_star` | 131, 0.3275 [0.283, 0.375] | fewer than half | 203, 0.5075 [0.459, 0.556] | 209, 0.5225 [0.474, 0.571] (203 / 3 / 3) | 0.2652 | +0.062 [0.038, 0.086] | positively dependent |

**R5: the base outcomes, and Outcome 1's losses by the first conjunct that fails** (§7.4's order):

| cell | none | O1 | O3 | O4 | O12 | §7.5 | undetermined | lost at: verdict / gate / locus / Phase 5 / Phase 4 |
|---|---|---|---|---|---|---|---|---|
| `null` | 395 | 0 | 2 | 0 | 3 | 0 | 0 | 397 / 0 / 3 / 0 / 0 |
| `window_1` | 57 | 215 | 10 | 108 | 0 | 7 | 3 | 67 / 7 / 3 / 0 / 108 |
| `spread_1` | 21 | 280 | 6 | 69 | 8 | 2 | 14 | 27 / 1 / 22 / 1 / 69 |
| `window_star` | 203 | 85 | 25 | 76 | 4 | 7 | 0 | 228 / 6 / 4 / 1 / 76 |
| `spread_star` | 134 | 131 | 15 | 72 | 12 | 14 | 22 | 149 / 0 / 34 / 14 / 72 |

**R6, R7, S3.**
- **R6.** M3's shortcut and the exact Phase 4 disagree in 0, 0, 0 and 1 of 400 replicates (`window_1`, `spread_1`, `window_star`, `spread_star`).
- **R7, the null cell.** Phase 4 at 0.01 rejects 3 of 400 (0.0075 [0.0026, 0.0218]). The period reading's pair at 0.05 rejects 39 of 400 (0.0975 [0.072, 0.131]). Both are reported, as the rule says, and neither is read as §6.8.5 or as a calibration of the period rule.
- **S3.** R2 against R35 at the claim. `window_1` reads 0.8075 against 0.8425, a difference of −0.035 (SE 0.027). `spread_1` reads 0.8725 against 0.8225, +0.050 (SE 0.025). Neither is beyond three standard errors, so nothing is flagged. The archive-keyed construction reproduces R35's Phase-3/5 rates.

**Cost.**
- **Per replicate.** Phase 3 averaged 9.16 h of process time (largest 18.2 h) and Phase 4 3.12 h (largest 4.47 h). That is 12.3 core-h a replicate, against the design's ≈ 11.5 (Part 5), 7% over.
- **Phase 3 by step** (mean seconds a replicate, all five cells): the period gate 17,324; Test D 10,733; events 1,601; shadows 1,469; Test C 1,254; the central gate 433; the tests 134; central baselines 59.
- **Memory.** Peak resident memory was 3.65 GB for Phase 3 and 2.16 GB for Phase 4.
- **The job.** About 4,860 core-h of CPU time on `auto_free`, so nothing was charged.

**Reading.**
- **Part 7's findings by construction hold.**
  - At the claimed size nothing zeroes Outcome 1: it is reached in about half the window replicates and in most of the spread ones.
  - At ρ*, Outcome 1 sits well below one half (0.21 and 0.33), as Part 7.2 said the floors make it.
- **The phases are positively dependent.** Outcome 1 is reached more often than the product of the two phases' rates, by 2–8 points in every effect cell. This is why lock-in reminder 34's products (≈ 0.42, ≈ 0.62) sit below the measured 0.5375 and 0.70.
- **Where Outcome 1 is lost.**
  - At the claim, Phase 4 loses the most: 108 window and 69 spread replicates meet every Phase-3/5 conjunct, fail enrichment at 0.01, and read Outcome 4.
  - At ρ*, the §7.2 verdict loses the most.
- **Phase 4's carrying rule follows the shape.** The `central` rule carries a window effect and the `full` rule a spread one, as §6.6's two rules were built to do.

**An observation outside the reading rule: the period rule in the null cell.** R7 reports the period pair's null share. The figures below go further. They were read from the stored null-cell records by an orchestrator's script on 2026-12-11. The reading rule did not name them, so they are reported as an observation, not as a reading.

| null cell, 400 replicates | p < 0.05 | 95% Wilson | p < 0.01 | KS against uniform, p |
|---|---|---|---|---|
| period rule, Test A whole | 37, 0.0925 | [0.068, 0.125] | 11, 0.0275 | 0.0008 |
| period rule, even half | 33, 0.0825 | [0.059, 0.114] | | 0.082 |
| period rule, odd half | 29, 0.0725 | [0.051, 0.102] | | 0.13 |
| period rule, max-t | 39, 0.0975 | [0.072, 0.131] | | 0.0002 |
| period rule, Test B | 41, 0.1025 | [0.077, 0.136] | | 0.0002 |
| central rule, Test A | 17, 0.0425 | [0.027, 0.067] | 2, 0.005 | 0.34 |
| central rule, Test B | 27, 0.0675 | [0.047, 0.096] | | 0.50 |

- **What is new about this cell.** It is the first reading of the period rule with shadows two events share and with events that overlap (Part 1.3). 16.5 M of the 104.6 M shadow tile-seconds (19% of their union) are covered by two or more events' shadows, and 6.9% of registered seconds belong to two or more events. R35's tree drew every event's shadows independently.
- **The halves.** Their p's are uncorrelated (Spearman 0.005).
- **Verdicts.** Three of the 400 null replicates reached a positive §7.2 verdict, all lost at the locus (Outcome 12). R35 read the candidate's level on the tree's independent draws at 2 of 1,200. At these counts the two are not resolved apart.
- **The suspected mechanism** comes from the estimator's form and is untested. `block_statistics` removes each tile's own squared norm once. Tiles that share seconds and sit on one side are not corrected, while the block permutation splits them. That would bias the observed statistic above its permutation null.
- **The diagnosis.** The owner chose one on 2026-12-11, and its design is fixed before any replicate in `docs/drafts/outcome1_null_period_diagnosis.md` (`a3b2e476`). It is the null cell read again in four arms, events and shadows each shared or not, with a feature-free companion.
- **What this observation is not.** It is not the period rule's level, whose registered checks are §6.8.1 and §6.8.2. No cut, rule or construction moves on it.

**What it supersedes (Part 8).**
- **§6.6's stated power.** The 0.748 (spread) and 0.525 (concentrated) of `docs/phase4_diagnostics.md` 2026-10-09 were measured on 409 events. For the 465-event calendar they are *superseded* by R3 at the claim: 0.78 spread and 0.60 window. The pre-registration's sentence is the owner's to amend, and it is not amended here.
- **Lock-in reminder 34's products** are *superseded* by R1.
- **R35** (`docs/phase3_diagnostics.md` 2026-11-25) stays the Phase-3 record, *unaffected*. Its use as an Outcome-1 rate, with Phase 4 taken present, is *superseded*. S3 flagged nothing, so R35 is not re-measured.
- **This file's 2026-11-19 entry** (the gate read by share; Outcome 1 or 4 with Phase 4 taken present) is treated as R35 is.
- **The register.** R37 records this run. S13 moves, S11 moves (the data are Gaussian throughout), S6 partly moves (null baselines positioned in the archive), and P4 is re-measured on the 465-event calendar for power, not level.

**What it cannot tell (Part 6).**
- It reads a synthetic Gaussian archive with ideal devices, one roster, no outages and no seasonal or burst structure.
- It covers two shapes at two sizes, with the effect in every event.
- R1 is read at the provisional floors and c = 0.5, so a different locked c re-owes it. R1 is Outcome 1's rate given that §6.8.1, §6.8.2 and §6.8.5 pass, that §9.1's gate passes, and that §7.7's battery attributes nothing.
- The gate and Test C keep the tree's stand-ins (S14, S15).
- It is not a test of the hypothesis.

**Decides.** Nothing. Every rate is reported and none gates. The period rule's null figure goes to the owner as an observation under diagnosis.

## 2026-12-12 — the period rule's null excess, tier B read: D1 and D2 hold; with no seconds shared between schedules the rule holds its level (0.055 at 0.05), and both shared shadows and overlapping events add to the excess (+0.035 and +0.0425); each kind alone reads near 0.05; the harness predates the read-once rule

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. The one input from outside the harness is the pinned 465-event calendar (`calendar.json`, sha256 `6fac79fc…`), which comes from the event registry, not from any RNG value. This is the dated measurement of `docs/drafts/outcome1_null_period_diagnosis.md`, whose arms, validity checks, readings and statements (D, R, S) were fixed before any replicate.

**Why.** The joint Outcome-1 run's null cell (this file, 2026-12-11) read the period rule rejecting in 37 of 400 at 0.05 (0.0925), with non-uniform p's (KS p = 0.0008). It was the first reading of the rule with shadows that events share and events that overlap. The owner chose this diagnosis on 2026-12-11.

**What ran.**
- **Code.** Records written by `6dc50216`'s driver (`scripts/study1_outcome1_null_diag.py`) from a clone of its own on Vanda (`~/gcpsig-o1diag-b`). The compose ran `2061f0f9`, whose D1 reads statistics by host (the owner's rule of 2026-12-11, §5 of the design note), from a second clone (`~/gcpsig-o1diag-b-compose`). The result records `compose_dirty: false`.
- **Seed:** 2026121141, fixed in code before any replicate. It keys every fresh archive and the bootstraps. The replicates' own archives are the joint run's, at its seed 2026120741 and plan `f3c6c023…`.
- **Jobs.** The pilot: Vanda `1738649` (replicates 0–2). The D1 control: `1738775` (replicates 3–5, whose stored records Vanda wrote). The lever-1 check: `1738982` (§5 of the design note). The 400 pass: Vanda `1742472`, the 394 replicates those two did not record, 10 × 5 cores × 8 GB on `auto_free`, 2026-12-12 11:14–17:16 SGT, exit 0, every task exit 0. The compose: Vanda `1743459`, 2 cores on `auto_free`, 17:29–17:30 SGT, exit 0.
- **Output.** On Vanda, `~/s1_o1_null_diag/` (records, logs, `result.json`). A copy of the result is kept outside the repository at `~/.claude/jobs/orchestrator/tmp/o1diag/tierB_result_400.json`, sha256 `0a4fb9995a23df7a868d00be6411c2eacccbba960a11de962745322ad23c366f`. It is copied into no repository path.
- **Cost.** A replicate took a median 2,403 s (1,813–2,757) and 1.08 GB; about 270 core-hours in all, on the free queue. Reading the archives is nearly all of it: about 200 s for events and 1,000 s for shadows, per source. The four arms' tests take 5 s each.

**Validity, read first.** Both hold.
- **D1.** Arm AA reproduces the stored record of all 400 replicates: every p (`whole`, `even`, `odd`, `maxt`, `test_b_p`) exactly. The statistic is gated on the 298 replicates whose stored and diagnosis records were both written on Vanda IN nodes, with offset 0 on every one. On the 99 CN/IN pairs it is reported with offset 0; on the 3 cnode/IN pairs, the Atlas records, the largest offset is 1.1 × 10⁻⁸ relative and 2.7 × 10⁻¹⁶ absolute, as the pilot showed. 0 failures.
- **D2.** Every record holds all four arms with all five p's and the statistics. 0 failures.

**Result (R1).** Rejection shares of 400, with 95% Wilson intervals. X is where events are read, Y where shadows are read: A the replicate's archive, F an archive of the schedule's own.

| arm | sharing kept | whole, 0.05 | whole, 0.01 | pair, 0.05 | Test B, 0.05 | whole p's: KS p, mean |
|---|---|---|---|---|---|---|
| AA | both kinds (the joint run as it ran) | 37, **0.0925** [0.068, 0.125] | 11, 0.0275 | 39, 0.0975 | 41, 0.1025 | 0.0008, 0.452 |
| AF | events' overlap only | 23, **0.0575** [0.039, 0.085] | 5, 0.0125 | 27, 0.0675 | 31, 0.0775 | 0.17, 0.484 |
| FA | shadows' sharing only | 20, **0.050** [0.033, 0.076] | 3, 0.0075 | 22, 0.055 | 21, 0.0525 | 0.14, 0.472 |
| FF | none between schedules | 22, **0.055** [0.037, 0.082] | 5, 0.0125 | 23, 0.0575 | 22, 0.055 | 0.36, 0.495 |

**R2.** Paired differences of the whole at 0.05, with paired bootstrap 95% intervals (10,000 resamples):
- r_AA − r_AF (the shadows' sharing, with events as they are): **+0.035** [0.0075, 0.0625].
- r_AA − r_FA (the events' overlap, with shadows as they are): **+0.0425** [0.0075, 0.075].
- r_AF − r_FF: +0.0025 [−0.030, 0.035]. r_FA − r_FF: −0.005 [−0.025, 0.015].

**R3.** The whole statistic's standardised excess over its own permutation null, mean over replicates with a bootstrap 95% interval: AA **0.228** [0.110, 0.352]; AF 0.091 [−0.015, 0.199]; FA 0.071 [−0.024, 0.171]; FF 0.020 [−0.076, 0.123]. Positive in AA and near 0 in FF, as the hypothesis predicts.

**The statements, as fixed.**
- **S1:** "Shared shadows add to the excess." r_AA − r_AF's interval lies above 0.
- **S2:** "Overlapping events add to the excess." r_AA − r_FA's interval lies above 0.
- **S3:** "With no seconds shared between schedules the rule holds its level." r_FF's interval contains 0.05.

**Beside the statements (observations; the reading rule states nothing more).**
- **Neither kind alone moves the rate.** AF and FA read 0.0575 and 0.050, and their differences from FF are near 0. The excess appears only in AA.
- **What the arms cannot separate.** AA is the only arm in which one event's tile can also be another event's shadow, since only there are events and shadows read from one archive. The arms do not tell that cross-kind sharing apart from the two kinds acting together.
- **The harness predates the read-once rule.** The joint run's period harness (the parity tree's `run_set` with `scripts/study1_period_rule.py`'s estimator, at `8050923b`) does not apply §5.3's read-once rule (amendment 2026-12-09, seventh entry; `gcpsig.supervised.period_rule.read_once`, first committed in `6340c323` that day, which is not in `8050923b`'s history). Production's rule takes out every position one of whose six tiles is a tile already read, identical 900 s, before any trial value; on the pinned registry it takes out 5,359 of the main set's 23,317 positions. It keeps tiles that only partly overlap. So this diagnosis, and the joint run's null figure, read a sharing that production's rule has since partly removed. How much of the excess survives read-once is not measured.

**What it supersedes.** Nothing. The joint run's null-cell figure stands as that harness's reading.

**What it cannot tell.**
- It reads the harness's period rule on a synthetic Gaussian archive, without read-once. The rule's registered level checks are §6.8.1 and §6.8.2, on the archive's clone, after registration.
- No fix is chosen here. A fix is a separate design, measured on its own, and the protocol text is the owner's.
- Tier A, the signature-free companion, failed its validity check A1 (2026-12-11, §5 of the design note) and was not read.

**Decides.** Nothing. The readings go to the owner, who decides the response.

## 2026-12-12 (second entry) — the GCP's network-variance statistic on the joint Outcome-1 run's archives, paired by replicate: V1–V3 hold; it rejects at 0.05 in 0.6175 of replicates with the claimed effect in the central window and in all 400 with it spread, against Outcome 1's 0.5375 and 0.70; at 0.01, Phase 4 (0.600) reads twice its 0.305 in the window cell

**Status of analysis at time of measurement:** none on the archive. Synthetic data only: the joint run's plan (`f3c6c023…`, on the pinned 465-event calendar, sha256 `6fac79fc…`) and its records.

**Why.** The owner asked on 2026-12-12 how a correctly guessed "template" statistic, the GCP's own, compares with the project's tests on the same archives. It replaces a rough estimate given in conversation ("about an eighth of the information") with a measurement. It is exploratory: it decides nothing and moves no cut.

**What ran.**
- **Code.** `scripts/study1_outcome1_template.py` at `a2104792` (the job's pin `f21bdb1d`), from a clone of its own on Vanda (`~/gcpsig-o1template`). It joins the joint run's decisions through that run's own `read_records`, `check_task_code` and `classify_cells` (records at `49c97bac`). The result records `compose_dirty: false`.
- **Seed:** none of its own. Every draw is the joint run's archive at its seed, 2026120741, regenerated by the run's `network_z`. Replicate 0's record written on Vanda matches the workstation's recomputation in every cell.
- **The statistic,** per replicate and cell: per second, the network Stouffer Z (the archive's network z; all 30 eggs report every second); per event, χ² = ΣZ² over the union of its registered windows on df = its seconds, and Z the normal score of the upper-tail p, by the reproduction module's route (`gcpsig.acquisition.reproduction`; GCP's `recipe.html`, Recipe #1 and step 6); the Stouffer over all 465 events, and over Phase 4's 429 headline events beside it. A rejection is the Stouffer's p below 0.05 or 0.01, one-sided, on the plain χ²/normal null.
- **Jobs.** The pilot: Vanda `1743605` (replicates 0–2) and its compose `1743606`. The 400 pass: `1743610`, the 397 remaining replicates, 4 × 10 cores × 6 GB on `auto_free`, 3 min 31 s, every task exit 0. The compose: `1743611`, exit 0.
- **Output.** On Vanda, `~/s1_o1_template/` (records, logs, `result.json`). A copy of the result is kept outside the repository at `~/.claude/jobs/o1template/result_400.json`, sha256 `6c5a1c2c20956d0c7d105dbea777b1b577a18d3d578ed6c6cb3666a4373c086f`. It is copied into no repository path.
- **Cost.** A replicate took a median 15.9 s and 0.24 GB. About 2 core-hours in all, on the free queue.

**The analytic value, fixed before any replicate.** To first order an event's Z is Σa(t)/√(2S), where a(t) is the planted excess of Z² in second t. Where events overlap their excesses add, since 6.9% of registered seconds belong to two or more events. The Stouffer over 465 events is then 7.711 and 5.837 (spread, at 1× and ρ*) and 1.820 and 1.378 (window). Each event's own plant alone gives 7.204, 5.453, 1.732 and 1.311. The second-order shortfall is at most 0.011. 24 pairs of events share seconds, so the 465-event Stouffer's null SD is 1.035 and its expected null rate at 0.05 is 0.056; over the 429 it is 1.003.

**Validity, read first.** All three hold.
- **V1.** Every record is whole, with the plan's events and their df. 0 failures.
- **V2.** The joined decisions reproduce the joint run's recorded counts exactly in every cell (Outcome 1, R2, R3: null 0/0/3, `window_1` 215/323/240, `spread_1` 280/349/312, `window_star` 85/161/136, `spread_star` 131/203/209).
- **V3.** Each cell's mean Stouffer lies within 4 standard errors of its analytic value: null 0.034 (0.67 SE from 0), `window_1` 1.851 (0.62), `spread_1` 7.733 (0.43), `window_star` 1.410 (0.64), `spread_star` 5.864 (0.53). The SD is 1.016–1.018 in every cell.

**Result.** Rejection shares of 400, with 95% Wilson intervals for the GCP statistic over all 465 events. The joint run's rates are its own (this file, 2026-12-11), each at its registered levels.

| cell | GCP statistic, 0.05 | GCP statistic, 0.01 | over the 429, 0.05 | analytic, 0.05 | Outcome 1 | Phase 3/5 conjuncts | Phase 4 at 0.01 |
|---|---|---|---|---|---|---|---|
| `null` | 20, 0.050 [0.033, 0.076] | 0.0175 | 0.0525 | 0.056 | 0 | 0 | 0.0075 |
| `window_1` | 247, **0.6175** [0.569, 0.664] | 0.305 | 0.5325 | 0.567 | 0.5375 | 0.8075 | 0.600 |
| `spread_1` | 400, **1.000** [0.990, 1.000] | 1.000 | 1.000 | 1.000 | 0.700 | 0.8725 | 0.780 |
| `window_star` | 165, **0.4125** [0.365, 0.461] | 0.1675 | 0.3475 | 0.398 | 0.2125 | 0.4025 | 0.340 |
| `spread_star` | 400, **1.000** [0.990, 1.000] | 1.000 | 1.000 | 1.000 | 0.3275 | 0.5075 | 0.5225 |

**Paired against Outcome 1** (the GCP statistic at 0.05; both / it alone / Outcome 1 alone / neither): `window_1` 143 / 104 / 72 / 81; `window_star` 44 / 121 / 41 / 194; `spread_1` 280 / 120 / 0 / 0; `spread_star` 131 / 269 / 0 / 0. In the window cells each catches replicates the other misses.

**Reading.**
- **With the effect spread over the registered period, the template wins outright.** It rejects in every replicate at both sizes, where Outcome 1 reaches 0.70 and 0.33. Its Stouffer is 7.7 at the claim and 5.8 at ρ*. Here the template is the statistic that matches a variance-excess plant on the very seconds it reads.
- **With the effect in the central 15 minutes, it does not.** The statistic reads each event's whole registered period, which averages 12.5 hours, so a 900-s effect is diluted: 0.6175 at 0.05 and 0.305 at 0.01 at the claim. At the same level, 0.01, Phase 4 reads 0.600 and 0.340 at ρ*, about twice the template's 0.305 and 0.1675. The Phase 3/5 conjuncts read 0.8075 at the claim. Outcome 1, which needs every phase, is below the template at 0.05 in both window cells.
- **So the rough "about an eighth" held only for the spread shape.** For an effect where the window rule looks, the project's tests match or beat the template; for one spread over the period, the template's advantage is large.
- **The template's null holds** (0.050 at 0.05), inside its analytic 0.056.

**What it cannot tell.** The same as the joint run's: a Gaussian archive, ideal devices, one roster, the effect in every event, two shapes at two sizes. And the GCP statistic is exactly matched to a variance-excess plant, so its power here is an upper bound for a correctly guessed template, not a description of the GCP's analysis on real data. The period rule's readings inside Outcome 1 predate §5.3's read-once rule (this file, 2026-12-12).

**Decides.** Nothing.

## 2026-12-12 (third entry) — the period rule's null excess under §5.3's read-once rule (arm AA_RO): D1–D3 hold; with production's read-once pass in front of it the rule rejects in 27 of 400 at 0.05 (0.0675 [0.047, 0.096]), so it holds its level as fixed; read-once lowers the rate by 0.025 [0.0025, 0.0475] from the same archives without it

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. The one input from outside the harness is the pinned 465-event calendar (`calendar.json`, sha256 `6fac79fc…`), which comes from the event registry, not from any RNG value. This is the dated measurement of Part 6 of `docs/drafts/outcome1_null_period_diagnosis.md`, committed in `8770f284` before any replicate, which fixed the arm, the checks D1–D3, the readings and the statement S4.

**Why.** Tier B (this file, 2026-12-12, first entry) found that the joint Outcome-1 run's period harness predates §5.3's read-once rule (amendment 2026-12-09, seventh entry), so the null-cell excess it diagnosed (0.0925 at 0.05) was read on sharing that production's rule partly removes. The owner asked on 2026-12-12 for the arm that measures how much of it survives read-once.

**What ran.**
- **Code.** `scripts/study1_outcome1_null_diag.py` with `--arms read_once`, at `cc8e4cfd` (the job's pin), run and composed from `262d9750` (the pin's job-file commit) in a clone of its own on Vanda (`~/gcpsig-o1diag-ro`). The result records `compose_dirty: false`. Merged into integration as `cdd6747f`.
- **The arm.** AA_RO is tier B's arm AA, events and shadows read from the replicate's own archive, with production's `gcpsig.supervised.period_rule.read_once` applied to the period rule's positions before the statistic. It is called as `period_floors.read_once_positions` calls it, on the joint plan's period schedules (`schedule_tile_starts`, the shadows moved by the plan's weeks, then `positions_in_span`). Each tile is read once and summed twice, over every position for AA and over the kept ones for AA_RO. AA_RO weights each block by its kept tiles, drops a block the pass empties, and draws its permutations on the kept blocks under AA's seed.
- **Seed:** 2026121141, fixed in code before any replicate; the bootstrap under `SeedSequence([2026121141, 24])`, 10,000 resamples. The archives are the joint run's, at its seed 2026120741 and plan `f3c6c023…`.
- **Jobs.** The pilot: Vanda `1743807` (replicates 0–2), composed by `1743993`. The 400 pass: Vanda `1743994`, the 397 replicates the pilot did not record, 10 × 5 cores × 8 GB on `auto_free`, 2026-12-12 18:46–22:02 SGT, exit 0, every task exit 0. The compose: Vanda `1743996`, 2 cores on `auto_free`, exit 0.
- **Output.** On Vanda, `~/s1_o1_null_diag_ro/` (records, logs, `result.json`). A copy of the result is kept outside the repository at `~/.claude/jobs/orchestrator/tmp/o1diag/ro_result_400.json`, sha256 `613028fb2d766eb611947e49572942d7c7e17b90a998601d028ab0af61963fb9`. It is copied into no repository path.
- **Cost.** A replicate took a median 1,204 s (906–1,505) and 1.1 GB: about 134 core-hours in all, on the free queue. The archive reads are nearly all of it (194 s for events, 967 s for shadows, on average); the pass takes 33 s and each test 4–5 s.

**Validity, read first.** All three hold.
- **D1.** Arm AA reproduces the joint run's stored record of all 400 replicates, every p exactly. The statistic is gated on the 269 replicates whose stored and diagnosis records were both written on Vanda IN nodes, with offset 0 on every one. On the 128 CN/IN, IN/CN and CN/CN pairs it is reported with offset 0; on the 3 cnode/IN pairs, the Atlas records, the largest offset is 1.1 × 10⁻⁸ relative and 2.7 × 10⁻¹⁶ absolute, as in tier B. AA therefore reads tier B's AA again: 37 of 400 at 0.05.
- **D2.** Every record holds both arms with every p and the statistics. 0 failures.
- **D3.** The pass made again at compose on the plan gives the counts fixed in the design: 464 blocks and 23,235 positions, all in the set; 5,277 taken out (1,324 for an event tile, 3,953 for shadow tiles only); 17,958 kept in 414 blocks; 50 blocks emptied. Every record names the same pass (kept masks' sha256 `cf81bb65…`). These are the pinned calendar's counts; the amendment's 5,359 of 23,317 with 52 emptied also hold #66's and #81's 82 positions, which the calendar step rejected (`docs/phase3_diagnostics.md` 2026-12-09, third entry). Recorded, not gated: 4 positions taken out because two blocks read them first, 274 because their own block did; 44 pairs of positions overlap partly, in 3,705 tile pairs and 1,667,473 shared seconds, and are kept.

**Result (R1).** Rejection shares of 400, with 95% Wilson intervals.

| arm | whole, 0.05 | whole, 0.01 | pair, 0.05 | Test B, 0.05 | whole p's: KS p, mean |
|---|---|---|---|---|---|
| AA (no read-once; tier B's AA again) | 37, **0.0925** [0.068, 0.125] | 11, 0.0275 [0.015, 0.049] | 39, 0.0975 | 41, 0.1025 | 0.0008, 0.452 |
| AA_RO (production's read-once) | 27, **0.0675** [0.047, 0.096] | 6, 0.015 [0.007, 0.032] | 28, 0.070 [0.049, 0.099] | 28, 0.070 [0.049, 0.099] | 0.25, 0.478 |

**The paired difference.** r_AA − r_AA_RO of the whole at 0.05: **+0.025** [0.0025, 0.0475], paired bootstrap.

**R3.** The whole statistic's standardised excess over its own permutation null, mean over replicates with a bootstrap 95% interval: AA **0.228** [0.108, 0.351]; AA_RO **0.078** [−0.024, 0.184].

**The statement, as fixed.**
- **S4:** "With the read-once rule the period rule holds its level." r_AA_RO's Wilson interval (whole, 0.05), [0.047, 0.096], contains 0.05.

**Beside the statement (observations; the reading rule states nothing more).**
- **The point estimate is still above 0.05.** 0.0675 sits between tier B's FF (0.055, nothing shared between schedules) and AA (0.0925). At the point estimates read-once removes about three fifths of the excess over 0.05 (0.025 of 0.0425), and R3 falls by about two thirds. The interval leaves room for a residual excess of up to about 0.046; 400 replicates cannot tell it from none.
- **What read-once keeps.** The pass takes out identical tiles only. The 44 partly overlapping pairs stay, read from one archive as they are; this arm does not separate their part of whatever excess remains.
- **The joint run's period figures predate read-once.** Its null cell is AA, and its power cells were read by the same harness, without the pass. Under read-once, which takes out 23% of the positions and empties 50 of 464 blocks, the period rule's power on that design is not measured.

**What it supersedes.** Nothing. Tier B's readings stand as the harness's without read-once, and the joint run's null figure as that run's.

**What it cannot tell.**
- It reads the harness's period rule, the tree's estimator, on a synthetic Gaussian archive, with production's read-once pass in front of it. The rule's registered level checks are §6.8.1 and §6.8.2, on the archive's clone, after registration.
- No fix is chosen here, and no protocol text moves; both are the owner's.

**Decides.** Nothing. The reading goes to the owner, who decides the period rule's response.

## 2026-12-13 — the period rule's power, and Outcome 1's, in the joint run's four planted cells under §5.3's read-once rule: P1–P4 hold; read-once lowers the period rule's rejection share in every cell (by 0.04–0.09 at 0.05); the window cells' verdict and Outcome 1 do not move, and the spread cells' do: Outcome 1 0.70 → 0.6625 at the claim and 0.3275 → 0.2475 at ρ*

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. The one input from outside the harness is the pinned 465-event calendar (`calendar.json`, sha256 `6fac79fc…`), which comes from the event registry, not from any RNG value. This is the dated measurement of Part 7 of `docs/drafts/outcome1_null_period_diagnosis.md`, committed in `b828960e` before any replicate, which fixed the cells, the recombination with the stored records, the lower and upper fills, the checks P1–P4 and the readings. It states nothing beyond the figures.

**Why.** The third entry of 2026-12-12 found that the period rule holds its level with production's read-once pass in front of it, and noted that the joint run's power cells had been read without the pass. The owner decided on 2026-12-12 to change nothing in the period rule and to measure its power with read-once in place. This is that measurement for the joint run's four planted cells. The ξ₀ cell, the second half of the decision, is a separate run (`docs/drafts/outcome1_joint_reach_design.md` Part 10).

**What ran.**
- **Code.** `scripts/study1_outcome1_null_diag.py` with `--arms planted_read_once` (`90ae8683`), run and composed from `28402b25` (the job's pin) in a clone of its own on Vanda (`~/gcpsig-o1-ro-power`). The result records `compose_dirty: false`. Merged into integration as `1f2a9fbd`.
- **The arms.** In each planted cell, AA reads the period rule over every position and AA_RO over the positions production's `read_once` keeps, from the replicate's own regenerated archive (`joint.Archive(r)`, the joint run's plants and permutation seeds). The pass is made once a replicate on the plan's schedules, the same for every cell. For the tree and Outcome 1, each planted cell's stored period `p`, `statistic`, `groups` and `test_b_p` are replaced by AA_RO's, and the rows are read by the joint run's own `classify_cells`. Everything else is as stored.
- **Seed:** 2026121141, fixed in code before any replicate; the bootstrap under `SeedSequence([2026121141, 25])`, 10,000 resamples, one draw for every difference. The archives are the joint run's, at its seed 2026120741 and plan `f3c6c023…`.
- **Jobs.** The pilot: Vanda `1745110` (replicates 0–2), composed by `1745114`. The 400 pass: Vanda `1746007`, the 397 replicates the pilot did not record, 10 × 5 cores × 8 GB on `auto_free`, 2026-12-13 04:10–08:49 SGT, exit 0, every task exit 0. The compose: Vanda `1746008`, 2 cores on `auto_free`, exit 0.
- **Output.** On Vanda, `~/s1_o1_ro_power/` (records, logs, `result.json`). A copy of the result is kept outside the repository at `~/.claude/jobs/o1ropower/result.json`, sha256 `27c9563ebe260dde82447c19867867e3e7af60dc60a7dfe848dcdb6dd2999ea3`. It is copied into no repository path.
- **Cost.** A replicate took a median 1,939 s (1,468–2,201) and 1.16 GB: about 215 core-hours in all, on the free queue. The shadows are about half of it (1,009 s on average), each cell's events 203 s, the pass 34 s and each cell's tests 10 s.

**Validity, read first.** All four hold.
- **P1.** Arm AA reproduces the joint run's stored period reading of all 1,600 cell-replicates, every p and `test_b_p` exactly. The statistic is gated on the 1,192 whose stored and diagnosis records were both written on Vanda IN nodes, with offset 0 on every one. It is reported elsewhere: offset 0 on the 396 CN/IN pairs; on the 12 cnode/IN pairs, the Atlas records, at most 8.0 × 10⁻¹⁰ relative and 5.0 × 10⁻¹⁶ absolute.
- **P2.** The recombination is exact: fed the stored period fields, and fed arm AA's, both readings reproduce `classify_cells` on the stored records in every field of every cell, and the stored counts are the joint run's composed result (sha256 `2830bfa4…`). 0 failures.
- **P3.** The pass is the plan's, as the third entry's D3: 464 blocks, 23,235 positions, 5,277 taken out, 17,958 kept in 414 blocks, 50 emptied, kept masks' sha256 `cf81bb65…`, the same in every record.
- **P4.** Every record holds every planted cell's both arms. 0 failures.
- **Short replicates: 0 in every cell.** The lower and upper fills of the fields the stored records lack give the same tree and Outcome-1 reading on every replicate, so the figures below are not bounds but values.

**Result: the period rule.** Rejection shares of 400, without read-once (AA) and with it (AA_RO); the whole at 0.05 with its 95% Wilson interval.

| cell | arm | whole, 0.05 | whole, 0.01 | pair, 0.05 | pair, 0.01 | Test B, 0.05 | Test B, 0.01 |
|---|---|---|---|---|---|---|---|
| `window_1` | without | 64, **0.16** [0.127, 0.199] | 0.06 | 0.1825 | 0.08 | 0.2025 | 0.075 |
| `window_1` | with | 42, **0.105** [0.079, 0.139] | 0.04 | 0.1425 | 0.045 | 0.1275 | 0.0325 |
| `spread_1` | without | 395, **0.9875** [0.971, 0.995] | 0.925 | 0.995 | 0.98 | 0.9925 | 0.9575 |
| `spread_1` | with | 379, **0.9475** [0.921, 0.965] | 0.8375 | 0.9775 | 0.9275 | 0.97 | 0.8975 |
| `window_star` | without | 48, **0.12** [0.092, 0.156] | 0.0475 | 0.1475 | 0.0625 | 0.1575 | 0.06 |
| `window_star` | with | 30, **0.075** [0.053, 0.105] | 0.0275 | 0.095 | 0.0325 | 0.1 | 0.03 |
| `spread_star` | without | 345, **0.8625** [0.825, 0.893] | 0.6325 | 0.925 | 0.8025 | 0.9075 | 0.745 |
| `spread_star` | with | 308, **0.77** [0.726, 0.809] | 0.4225 | 0.845 | 0.63 | 0.805 | 0.5825 |

**The paired differences, without − with**, paired bootstrap 95% intervals:

| cell | whole, 0.05 | whole, 0.01 | pair, 0.05 | pair, 0.01 | Test B, 0.05 | Test B, 0.01 |
|---|---|---|---|---|---|---|
| `window_1` | +0.055 [+0.025, +0.085] | +0.02 [+0, +0.04] | +0.04 [+0.01, +0.07] | +0.035 [+0.0125, +0.06] | +0.075 [+0.0425, +0.1075] | +0.0425 [+0.0225, +0.065] |
| `spread_1` | +0.04 [+0.0225, +0.06] | +0.0875 [+0.06, +0.1175] | +0.0175 [+0.005, +0.03] | +0.0525 [+0.0325, +0.075] | +0.0225 [+0.01, +0.0375] | +0.06 [+0.0375, +0.085] |
| `window_star` | +0.045 [+0.0175, +0.0725] | +0.02 [+0.0025, +0.0375] | +0.0525 [+0.025, +0.08] | +0.03 [+0.0125, +0.05] | +0.0575 [+0.03, +0.085] | +0.03 [+0.0125, +0.05] |
| `spread_star` | +0.0925 [+0.06, +0.1275] | +0.21 [+0.1675, +0.255] | +0.08 [+0.0525, +0.1075] | +0.1725 [+0.1325, +0.2125] | +0.1025 [+0.0725, +0.135] | +0.1625 [+0.1225, +0.2025] |

**Result: the Phase 3/5 tree and Outcome 1.** The share with a positive §7.2 verdict, the joint run's R2 (every Phase-3/5 conjunct of Outcome 1) and R1 (Outcome 1), without read-once (the stored records) and with it (the recombination, lower reading; the upper is identical), each with its paired difference.

| cell | verdict without | verdict with | difference | R2 without | R2 with | difference | Outcome 1 (R1) without | with | difference |
|---|---|---|---|---|---|---|---|---|---|
| `window_1` | 333, **0.8325** [0.793, 0.866] | 335, **0.8375** [0.798, 0.870] | -0.005 [-0.0125, +0] | 323, **0.8075** [0.766, 0.843] | 325, **0.8125** [0.771, 0.848] | -0.005 [-0.0125, +0] | 215, **0.5375** [0.489, 0.586] | 215, **0.5375** [0.489, 0.586] | +0 [+0, +0] |
| `spread_1` | 373, **0.9325** [0.904, 0.953] | 342, **0.855** [0.817, 0.886] | +0.0775 [+0.0525, +0.105] | 349, **0.8725** [0.836, 0.902] | 324, **0.81** [0.769, 0.845] | +0.0625 [+0.0375, +0.0875] | 280, **0.7** [0.653, 0.743] | 265, **0.6625** [0.615, 0.707] | +0.0375 [+0.02, +0.0575] |
| `window_star` | 172, **0.43** [0.382, 0.479] | 171, **0.4275** [0.380, 0.476] | +0.0025 [+0, +0.0075] | 161, **0.4025** [0.356, 0.451] | 161, **0.4025** [0.356, 0.451] | +0 [+0, +0] | 85, **0.2125** [0.175, 0.255] | 85, **0.2125** [0.175, 0.255] | +0 [+0, +0] |
| `spread_star` | 251, **0.6275** [0.579, 0.673] | 186, **0.465** [0.417, 0.514] | +0.1625 [+0.125, +0.2025] | 203, **0.5075** [0.459, 0.556] | 151, **0.3775** [0.331, 0.426] | +0.13 [+0.0975, +0.165] | 131, **0.3275** [0.283, 0.375] | 99, **0.2475** [0.208, 0.292] | +0.08 [+0.0525, +0.1075] |

**Beside the figures (observations; the reading rule states nothing).**
- **The period rule loses power in every cell and at every level.** At 0.05 the whole's share falls by 0.055 and 0.045 in the window cells, 0.04 at `spread_1` and 0.0925 at `spread_star`; at 0.01, by 0.0875 at `spread_1` and 0.21 at `spread_star`. Every interval excludes 0 except the whole at 0.01 in `window_1`, whose lower end is 0. In the null cell, at the same level, read-once lowered the rate by 0.025 (the third entry of 2026-12-12).
- **The window cells' tree and Outcome 1 do not move.** Their Test A is carried by the central rule (385 and 386 of 400 at `window_1`, 293 and 297 at `window_star`), so the period rule rarely decides their verdict. The verdict moves by −0.005 and +0.0025, R2 by −0.005 and 0, and Outcome 1 by 0 in both.
- **The spread cells' do.** There the period rule carries nearly every Test-A rejection (397 → 386 at `spread_1`, 356 → 304 at `spread_star`). The verdict falls by 0.0775 at the claim and 0.1625 at ρ*, R2 by 0.0625 and 0.13, and Outcome 1 by 0.0375 (0.70 → 0.6625) and 0.08 (0.3275 → 0.2475).
- **Where the replicates go.** At `spread_star`, the replicates with no outcome rise from 134 to 203; the first failing conjunct is the verdict in 214 against 149, and Phase 4 in 52 against 72 (base outcomes and first failing conjuncts in §7.7's order are in the result).

**What it supersedes.** Nothing. The joint run's figures stand as that run's, read without the pass. These are the same cells read with it, in Test A and Test B.

**What it cannot tell.**
- **Read-once stands in front of Test A and Test B only.** Test D's period p's, the period gate and locus, and the period's Phase 5 and Test C are the joint run's, read without the pass. Production would read them on the kept positions too. So the Outcome-1 figures are Outcome 1 with read-once in the period rule's Test A and Test B.
- **The floors are the joint run's**, set without read-once.
- It reads the harness's estimator on a synthetic Gaussian archive, at the two planted sizes and two shapes of the joint run.

**Decides.** Nothing. The figures go to the owner.

## 2026-12-14 — Outcome 1's power with the effect at ξ₀ spread over every registered second, the period rule under §5.3's read-once rule: X1–X5 hold; Outcome 1 is reached in 3 of 400 (0.0075 [0.003, 0.022]), "fewer than half"; Phase 4 rejects at 0.01 in 0.15; the period rule's Test A rejects at 0.05 in 0.2925 with read-once and 0.3825 over every tile, so read-once lowers it (−0.09 [−0.125, −0.055])

**Status of analysis at time of measurement:** none on the archive. Synthetic data only. The inputs from outside the harness are the pinned 465-event calendar (`calendar.json`, sha256 `6fac79fc…`), which comes from the event registry, not from any RNG value, and ξ₀ = 4.26 × 10⁻⁵ (`gcpsig.controls.anchor.GCP_ANCHOR_XI0`, Bancel 2015's published value). This is the dated measurement of Part 10 of `docs/drafts/outcome1_joint_reach_design.md`, committed before any replicate (Part 10, `b8fbf5e9`), which fixed the cell, read-once's reach, the checks X1–X5, the readings R1–R6 and the statements S1–S3. X5 was restated before the 400 pass from the pilot's reading (Part 10.9, `4d343ba8`), and the owner accepted the restatement on 2026-12-13 before any record of the pass existed (`5344b709`). It states nothing beyond the figures.

**Why.** The owner decided on 2026-12-12 to change nothing in the period rule and to measure its power with read-once in place. The joint run's four planted cells were the first half (the entry of 2026-12-13). This is the second: Outcome 1's power with the effect at the GCP's own measured size, ξ₀, spread over every registered second, the field cell `field_xi0` of Part 10.1.

**What ran.**
- **Code.** `scripts/study1_outcome1_xi0.py` and the joint driver's cell, selector and read-once switch (`0d372d20`), run from a clone at `f0564e86` whose job file pins it. Composed from a clone at `72126513`, whose job file pins `1f5bc665` (X5 as restated); the result records `compose_dirty: false`. Merged into integration as `2da8fa0e`.
- **The cell.** ρ(t) = ξ₀ at every second of the union of the calendar's registered windows and 0 elsewhere, planted as the joint run's cells are (Part 10.1). Read-once is applied to the field cell's whole period reading: Test A, Test B, Phase 5, Test C, Test D's moved readings, the gate and the locus (Part 10.3). Every tile's features also give the period rule's Test A and Test B over every tile, recorded beside the read-once reading on the same seeds, so the rule's effect is paired by archive.
- **Seed:** 2026121241, fixed in code before any replicate, for the bootstraps only (`SeedSequence([2026121241, tag])`, 10,000 resamples, one draw for Δ and for every paired difference). The archives are the joint run's, at seed 2026120741 and plan `f3c6c023…`.
- **Jobs.**
  - The pilot: Vanda `1745183` (replicates 0–2 and X1 on 0–3), composed by `1745184` and composed again under the restated X5 by `1746035`.
  - The 400 pass, moved to Atlas at the owner's request (Vanda `1746019` was deleted while queued, before it started): Atlas `1057655[0–2]`, 3 × 24 cores, 2026-12-13 10:40–2026-12-14 06:51 SGT; the fourth pack, never started, split as `1058184[0–3]`, 4 × 12 cores, 2026-12-14 11:52–20:07 SGT. Every job and every one of the 794 tasks exited 0.
  - The 794 records were copied Atlas → workstation → Vanda `~/s1_o1_xi0/records`, every sha256 equal on arrival, beside the pilot's 30.
  - The compose: Vanda `1753914`, one core on `auto_free`, exit 0.
- **Output.** On Vanda, `~/s1_o1_xi0/` (records, logs, `result.json`). A copy of the result is kept outside the repository at `~/.claude/jobs/o1xi0/result/result_400.json`, sha256 `22d874aeae0a5a93442a341bd2a6f5f14392e0dd3a69032ba3170571448d0b82`. It is copied into no repository path.
- **Cost.** A Phase-3 task took a median 2,778 s (1,965–16,644) at a peak of 3.3 GB, a Phase-4 task a median 9,531 s (1,543–12,740) at 1.8 GB: about 1,370 core-hours of task time by the medians. Atlas reserved 1,706 core-hours (24 × 57.9 h and 12 × 26.5 h).

**Validity, read first.** All five hold.
- **X1.** The existing cells are unchanged: 424 readings checked on replicates 0–3, 0 failures, every p, string and integer equal. The host rule gates the statistic on replicate 3's IN/IN pairs, offset 0 on every one. On replicates 0–2, whose records were written on an Atlas node and an IN node, it is reported: at most 1.1 × 10⁻³ relative on the Phase-3 cells and 1.7 × 10⁻¹⁵ on Phase 4, the size of the Test C AUC difference measured between the two environments before the pass (Part 10.9's addendum). On every replicate of the pass, the null cell's period reading over every tile reproduces the joint run's stored one, the statistic within 3.3 × 10⁻⁷ relative at most, reported where the hosts differ.
- **X2.** The plant is ξ₀: 19,609,445 registered seconds in 487 merged rows, ρ within 10⁻¹² of ξ₀ at every one (largest offset 0) and 0 at every other second; 65,399 touched blocks; the eggs sum to the network z within 4.0 × 10⁻¹⁵.
- **X3.** The pass is the plan's: 464 blocks, 23,235 positions, 5,277 taken out, 17,958 kept in 414 blocks, 50 emptied, kept masks' sha256 `cf81bb65…`.
- **X4.** Every record is complete: 800 checked, 0 failures.
- **X5**, as restated: on all 400 replicates the null cell's period Test A and Test B under read-once reproduce the read-once diagnosis's arm AA_RO (Vanda 1743994). Every p and Test B's p are exact; the statistic within 8.3 × 10⁻¹⁶ and the groups within 6.7 × 10⁻¹⁶ absolute (atol 10⁻¹⁴).

**Result.** Shares of 400, with 95% Wilson intervals.

| reading | count | share |
|---|---|---|
| **R1: Outcome 1** | 3 | **0.0075** [0.003, 0.022] |
| R2: every Phase-3/5 conjunct of Outcome 1 | 5 | 0.0125 [0.005, 0.029] |
| R2: a positive §7.2 verdict | 22 | 0.055 [0.037, 0.082] |
| R3: Phase 4 rejects at 0.01 | 60 | 0.15 [0.118, 0.188]; the full rule carried 59, the central 1 |
| R4: R2 · R3 = 0.0019; Δ = R1 − R2 · R3 | | 0.0056, paired bootstrap [−0.0007, 0.0134] |

- **R5, base outcomes:** none 358; Outcome 3, 20; undetermined 11; Outcome 1, 3; Outcome 12, 3; §7.5, 3; Outcome 4, 2. **The first conjunct that fails**, in §7.7's order: the verdict in 378, the locus in 14, Phase 5 in 3, Phase 4 in 2, the gate in none.
- **R6, the period rule**, with read-once and over every tile:

| | 0.05, read-once | 0.05, every tile | 0.01, read-once | 0.01, every tile | paired difference at 0.05 (read-once − every tile) |
|---|---|---|---|---|---|
| Test A, whole | 117, **0.2925** [0.250, 0.339] | 153, **0.3825** [0.336, 0.431] | 0.0875 | 0.1675 | **−0.09** [−0.125, −0.055] |
| Test A, pair | 0.36 | 0.47 | 0.17 | 0.2575 | −0.11 [−0.1475, −0.0725] |
| Test B | 0.31 | 0.425 | 0.1525 | 0.23 | −0.115 [−0.1525, −0.08] |

  Beside them: the central rule's Test A rejects in 0.045 at 0.05 and 0.0075 at 0.01; Test A's combined p (the candidate reading) in 0.2675 at 0.05 and 0.12 at 0.01.

**Statements, as fixed.**
- **S1:** Outcome 1 at ξ₀ spread over every registered second is reached in **fewer than half** of replicates (R1's interval lies below 0.5).
- **S2:** **no dependence resolved** between Phase 3/5 and Phase 4 (Δ's interval contains 0).
- **S3:** **read-once lowers the period rule's rejection at ξ₀** (the paired difference for Test A's whole at 0.05 lies below 0).

**Beside the figures (observations; the reading rule states nothing).**
- **The verdict is where Outcome 1 is lost.** 378 of the 400 replicates fail at the §7.2 verdict, before any other conjunct; a positive verdict is reached in 0.055.
- **Phase 4's rejections are the full rule's** (59 of 60), as the field is spread over whole periods.
- **For comparison only, not read** (Part 10.1, computed before the run): the GCP's own statistic, netvar, at this plant reads a mean Stouffer of 3.42 over the 465 events, with an analytic power of 0.957 at 0.05 and 0.856 at 0.01 (0.934 and 0.797 over Phase 4's 429 headline events).
- **For comparison only, not read:** the joint run's Outcome 1 at the claim's size spread is 0.70 without read-once and 0.6625 with it in Test A and Test B (2026-12-13), and 0.3275 and 0.2475 at ρ*. The field's per-event total is 0.475 of the claim's (Part 10.1), with per-event multiples from 0.020 to 2.34 and a median of 0.384.

**What it supersedes.** Nothing.

**What it cannot tell** (Part 10.7, and the run's own).
- **Synthetic, not production.** A synthetic Gaussian archive with ideal devices, read through the tree's stand-ins for the gate and Test C, and the harness's period statistic (R37).
- **ξ₀ is an average.** It is a time average over Bancel's events, spread here evenly over every registered second, the field model's simplest form. Bancel's minutes-long fluctuations about it are not modelled.
- **The floors predate read-once.** They are the joint run's provisional ones at c = 0.5, measured without the rule.
- **Two environments.** 794 of the 824 records were written on Atlas nodes. The X1 offsets above are the measured size of that difference; every p was equal wherever both were compared.

**Decides.** Nothing. The figures go to the owner.

## 2026-12-16 — §9.1 and §9.2 at lock-in: c = 0.5 is selected, ρ\* = 4.111×10⁻⁴, the threshold is 2.516×10⁻⁴, and power at ρ_w is 0.994; the Outcome-8 set finds no clean window

**Status of analysis at time of measurement:** after R (`0ff8ad6b`) and the header commit recording it (`fea3f11b`), before R′ and before K. No main-set file has been requested. Synthetic data only, at the main set's size (§6.8.7's synthetic main-set replication): no archive file is read.

**Why.** §9.1 selects c and §9.2 measures ρ\*, the threshold and the floors that K registers. The same run carries §6.8.3's set-level power gate on generator (ii) and the §6.8(v) Outcome-8 set. The lock-in gate reads both verdicts at K. This is their registered run, at R.

**What ran.**
- **Code.** The clone `~/gcpsig-eventset` on Vanda, at R `0ff8ad6b`. The job file `scripts/hpc/lockin/study1_event_set_calibration.pbs` has one working-copy edit: `PRECOMMIT_SHA="set-at-R"` became `"0ff8ad6ba30a9ffdba5a7b8c8bbab646f9c24409"`. The header asks for project `CFP05-SF-180`, 72 cores, 96 GB and 24 h. Its recipe submits the Test-C and write steps at 1 core and 8 GB, and the Outcome-8 step at 12 h.
- **Jobs.** All exit 0, all on Vanda's charged nodes.

  | job | step | node | start–end (+08, 2026-12-16) | wall | CPU use | peak RSS |
  |---|---|---|---|---|---|---|
  | `1767911` | calibrate (pass 1, selection, final curve, threshold, Phase-5 floor) | GN-A40-067 | 17:25:01–21:22:07 | 3 h 57 min | 7,107% | 1.24 GB |
  | `1767912` | Test-C floor | CN-148 | 21:22:13–22:02:33 | 40 min | 1 worker | 0.50 GB |
  | `1767913` | Outcome-8 set | GN-A40-059 | 21:22:15–22:55:10 | 1 h 33 min | 7,101% | 0.90 GB |
  | `1767914` | write the verdicts | GN-A40-076 | 22:55:21–22:55:36 | 15 s | | |

  Stage times in the logs: pass 1 5,965 s, selection 1,864 s, final curve 5,972 s, threshold 106 s, Phase-5 floor 309 s, Test C 2,405 s, Outcome 8 5,563 s.
- **Cost.** About 397 core-hours, charged to `CFP05-SF-180`: 284.5 for the calibrate job and 111.5 for the Outcome-8 job, at 72 cores each, and under 1 for the Test-C and write jobs at 1 core each. The requested cores of the Test-C and write jobs (`1767912`, `1767914`) come from the job file's recipe, since PBS's job history has expired.
- **Outputs.** Both written at `0ff8ad6b`, import manifest clean (36 files, every blob equal to R's), timestamp 2026-12-16 14:55:36 UTC. Nothing is copied into a repository path.
  - `~/s1_event_set_calibration/verdicts/event_set.json`, sha256 `db097fb2850ada487fc56cb66f437db74fa99df64eca854d819e7bc14a46284e`.
  - `~/s1_event_set_calibration/verdicts/outcome8_set.json`, sha256 `d576399b175f34fac74c53fee9d9f58261c8f400d95364fc25174caf7537bc77`.

**Result.**
- **Geometry.** B = 10,000, T = 900 s, L = 5, τ_s = 3 s, M = 467 events, 10 baselines an event, N = 30 eggs, seed 20260506, polynomial features (digest `67d2b0fe…`). Anchors: ξ₀ = 4.26×10⁻⁵ and ρ_w(30, 900 s) = 5.429×10⁻⁴.
- **Pass 1 (c = 1).** ρ\*₍c₌₁₎ = 4.500×10⁻⁴. This is the selection point.
- **Pass 2: selection at ρ\*₍c₌₁₎**, 1,900 replicates an arm. A c is excluded at 112 or more Type-I rejections; none is.

  | c | power | SE | Type-I |
  |---|---|---|---|
  | 0.25 | 0.4289 (815) | 0.0114 | 0.0421 (80) |
  | **0.5** | **0.9174 (1,743)** | 0.0063 | 0.0453 (86) |
  | 1.0 | 0.8042 (1,528) | 0.0091 | 0.0453 (86) |
  | 1.5 | 0.6105 (1,160) | 0.0112 | 0.0411 (78) |
  | 2.0 | 0.4963 (943) | 0.0115 | 0.0426 (81) |
  | 3.0 | 0.3942 (749) | 0.0112 | 0.0432 (82) |

  The tie set is {0.5}. **Selected c = 0.5.** The selection did not fail.
- **(a) Final curve at c = 0.5**, 800 replicates a point.

  | ρ | Test A | Phase 5 joint |
  |---|---|---|
  | 1.42×10⁻⁵ | 0.0538 (43) | 0.0438 |
  | 2.569×10⁻⁵ | 0.0513 (41) | 0.0388 |
  | 4.26×10⁻⁵ (ξ₀) | 0.0650 (52) | 0.0575 |
  | 4.647×10⁻⁵ | 0.0500 (40) | 0.0650 |
  | 8.407×10⁻⁵ | 0.0850 (68) | 0.1063 |
  | 1.521×10⁻⁴ | 0.1463 (117) | 0.3275 |
  | 2.751×10⁻⁴ | 0.4375 (350) | 0.8050 |
  | 4.977×10⁻⁴ | 0.9725 (778) | 1.0 |
  | 5.429×10⁻⁴ (ρ_w) | 0.9938 (795) | 1.0 |
  | 9.004×10⁻⁴ | 1.0 | 1.0 |
  | 1.629×10⁻³ | 1.0 | 1.0 |

  The verdict records the curve monotone.
- **(b) ρ\* = 4.111×10⁻⁴**, not at the grid's floor. ρ\*/ρ_w = 0.757. Phase 5's 80% point on this curve, ρ\*_P5, is 2.734×10⁻⁴.
- **(c) Threshold = 2.516×10⁻⁴**, the median set-level MMD² over 200 replicates at ρ\*. IQR [1.577, 3.487]×10⁻⁴. Rejection rate there 0.895, Wilson [0.845, 0.930].
- **(d) Power at the anchors**, with 95% Wilson intervals: at ξ₀ 0.065 [0.050, 0.084]; at ρ_w 0.994 [0.986, 0.997].
- **(e) Level shares at ρ\*** (median c-scaled share, levels 1–5): c = 0.5 (−0.021, 0.471, 0.075, 0.397, 0.042); unscaled (−0.001, 0.046, 0.033, 0.645, 0.267). Two replicates are degenerate. The per-replicate level MMDs are recorded for all 200 replicates.
- **Test-C AUC floor.** Median 0.5363 over 15 replicates at ρ\*, each a nested 5 × 5 cross-validation, at c = 0.5.
- **Phase-5 floor.** At ρ\*_P5 = 2.734×10⁻⁴, 400 replicates: joint power 0.8075 [0.766, 0.843], median joint MMD² 2.3530×10⁻³. Test A's power there is 0.325. The block is drawn at c = 1.0, the fixed `PHASE5_FLOOR_C_PHI`: M_b reads no c, and c enters only the replicate seeds (amendment 2026-09-30, second entry).
- **§6.8.3's set-level power gate (generator (ii) at ρ_w).** Passes: 0.994 against 0.80.
- **Beside the provisional values** (§9.1 and §9.2, 2026-08-24): ρ\*₍c₌₁₎ 4.500 against 4.59 (×10⁻⁴); power by c {0.43, 0.92, 0.80, 0.61, 0.50, 0.39} against {0.44, 0.92, 0.82, 0.65, 0.53, 0.41}; the same c; ρ\* 4.111 against 4.11 (×10⁻⁴); threshold 2.516 against 2.59 (×10⁻⁴); rejection rate at the threshold 0.895 against 0.835.
- **The Outcome-8 set (§6.8(v)).** c = 0.5, sign-balanced injection, 900 replicates a point.

  | ρ / ρ_w | ρ | Phase 5 joint | Test A |
  |---|---|---|---|
  | 0.2 | 1.086×10⁻⁴ | 0.0444 | 0.0567 |
  | 0.5 | 2.715×10⁻⁴ | 0.0544 | 0.0567 |
  | 1 | 5.429×10⁻⁴ | 0.0489 | 0.0467 |
  | 3 | 1.629×10⁻³ | 0.1189 | 0.0744 |
  | 9 | 4.886×10⁻³ | 1.0 | 0.1633 |
  | 27 | 1.466×10⁻² | 1.0 | 0.9822 |
  | 81 | 4.398×10⁻² | 1.0 | 1.0 |

  - Phase 5 reaches 0.80 at ρ = 3.808×10⁻³ (7.01 ρ_w). Test A passes the 0.10 bar at ρ = 2.234×10⁻³ (4.11 ρ_w). The verdict records `clean_window_exists` false.
  - The harness is informative, and Phase 5's curve is monotone.
  - Routing at ρ_w, of 900: both reject 5, Test A only 37, Phase 5 only 39, neither 819.
  - The c = 1 pole: at ρ_w, Test A 0.0478 and Phase 5 0.0467; at 27 ρ_w, Test A 0.9422 and Phase 5 1.0.

**Limits.**
- **Synthetic data only.** Every number is a Monte Carlo estimate on the synthetic main-set replication. None is a statement about the archive.
- **The §7.6 lock check is not read here.** The per-replicate record it needs is in the verdict. The share-region count is the lock-in gate's to read at K.
- **Two core counts are from the recipe.** See Cost.

**Decides.** §6.8: "A failure of the §9.1 φ-selection or §9.2 effect-size calibration **blocks** the tests that consume it, which are the Phase-3 tests, and so blocks lock-in." Neither failed. K registers c = 0.5, ρ\* = 4.111×10⁻⁴, the threshold 2.516×10⁻⁴, the Test-C floor 0.5363 and the Phase-5 floor 2.3530×10⁻³ (§9.2's deliverables). Under §10's map:
- §6.8.3's set-level power gate passes, so it does not block lock-in.
- The §6.8.3 Phase-5 arm on generator (ii) reads 1.0 at ρ_w on a monotone curve, so its row demotes nothing.
- The verdict records the §6.8(v) harness informative and the set-level verdict is present, so its row demotes nothing. The finding reported is that no clean window exists. Outcome 8 is already demoted by §6.8.2's Phase-5 arm (amendment 2026-12-18, second entry).

## 2026-12-18 — §6.8.2 at lock-in: 10 of the 200 seeded placements cannot be drawn, each on event 25, a registered window of 30 days; the other 190 draw, matching included

**Status of analysis at time of measurement:** after registration (R = `0ff8ad6b`, OSF 2026-12-16), before K. No main-set file has been requested. The tuning set is fetched and cleaned (`docs/phase1_diagnostics.md` 2026-12-16). §6.8.2's lock-in run had read 59 of its 200 placements and stopped. This diagnostic reads the registry's windows and the tuning archive's valid-cell index only, never a trial value.

**Why.** §6.8.2's lock-in run, Vanda array `1772358[0–1]` (free queue, 2 × 12 cores, from the clone `~/gcpsig-shuffled` at `fea3f11b`), stopped with both tasks refused: "PlacementNotDrawnError: event 25 was drawn 10000 times without a place". Its pilot (`1771930`) had drawn placements 0 and 1 without trouble, and the replicate-scheme study (entries of 2026-11-28 and 2026-11-29) drew 200 placements on each of 100 synthetic archives, twice, with its own plan. Before any change was proposed, the owner needed to know which placements fail, whether a seed's failure is a property of the seed or of chance, and what the event is.

**What ran.**
- **Code.** `diag.py` (sha256 `64f47a54…`) and its job file `diag.pbs` (sha256 `b8231948…`), written for this diagnostic and kept outside the repository: on Vanda in `~/s1_shuffled_diag/`, and copied to the workstation at `~/.claude/jobs/s682diag/`. They import the clone's own modules at `fea3f11b` (`gcpsig.controls.runners.shuffled_event` and the run's driver) and read the run's own `plan.json`: its registry snapshot (sha256 `ee5479c1…`), its 41 planned tuning events and its span.
- **Two readings.**
  - Each event alone: `shuffled_event.admissible_shifts` over every whole-day shift the span allows, with no other event placed.
  - Each of the 200 placements: its PLACE stream exactly as the run draws it (`lock_in_seeds(p)(PLACE)`), first through `draw_placement` itself, and, where that gives up, again step by step through the draw's loop. That second reading notes which event gave up, how many events were placed before it, and the refusal cause of every shift the span allows that event given those placements.
- **The job.** Vanda `1775396`, `cpu_parallel` at charge 0, 8 cores, 2026-12-18 08:58–09:03 SGT, 26.9 core-minutes, 0.6 GB, exit 0.
- **Output.** `out/alone.json` (sha256 `73c83f83…`) and `out/placements.json` (sha256 `b97d2ea2…`), counts and causes only, beside the script in both places. Nothing is copied into a repository path.

**Result.**
- **Event 25 alone.** It is the 23rd of the 41 events in registry order, its registered window 1999-04-03 20:00 to 1999-05-03 19:01:59 (719 hours). Of the 488 shifts that keep its schedule inside the span, 64 clear every real registered window. Every other event has at least 436 of 517 or 518 (events 17, 42 and 43 are the next fewest, at 436 of 517).
- **The ten placements that cannot be drawn:** 25, 105, 117, 138, 142, 145, 152, 153, 194 and 198. In each, the 22 events placed before event 25 cover all 64 of its clear shifts: of its 488, 424 are refused as "registered" and 64 as "placement", and none is free. Its 10,000 draws then all redraw, and the draw gives up (in each, 8,662 to 8,755 "registered", 1,252 to 1,340 "placement", and up to 4 "admission"). The seed fixes the 22 placements before it, so each of the ten gives up again every time it is drawn.
- **The other 190** draw in full, the matching included. 17 of them redraw an event as "unmatched" along the way.
- **The run that stopped.** Each task read the placements whose number mod 2 is its own, 100 each, of which the pilot had recorded 0 and 1.
  - Task 0 (even placements) recorded 57, the last 8,204 s after it started, then none in the 1.4 hours to its end at 3 h 41 min. Its failing placements are 138, 142, 152, 194 and 198.
  - Task 1 (odd) recorded none in 3 h 41 min. Its first failing placement is 25.
  - The driver raised on the first failed placement that `as_completed` yielded. Leaving the pool's `with` block then waited for every placement already submitted, and their results were discarded.

**Limits.**
- **Why the study met no give-up is not traced.** Its plan held events 1–44 without 19, 20 and 25. The lock-in plan holds 1–43 without 19 and 20, with 25 (44 is read once, beside 43). Why the study's plan lacked event 25 is not established here.
- **The diagnostic's step-by-step reading is its own loop.** It counts the refusal causes of event 25's shifts with the module's private `_refusal`, called as the draw calls it. That it reproduces the draw is shown only by its outcome: it gives up on exactly the placements `draw_placement` gives up on, and on the same event.
- **The working copy.** `~/gcpsig-shuffled`'s job file had one uncommitted edit, `PRECOMMIT_SHA` set to R in place of the committed placeholder `set-at-R`, as the Lock-in clause has `.pbs` edits after R made in the working copy only. The diagnostic did not read that file.

**Decides.** Nothing by itself. It is the basis of amendment 2026-12-18 (first entry): §6.8 item 2's whole-placement redraw, and the Lock-in clause's route for a lock-in control R's code cannot complete.

## 2026-12-18 (second entry) — §6.8.2's re-run at R′: the cleaning remade byte-identical, and 27 tests that read the live header, fixed in tests/ only

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry), filed on OSF as the registration's first update, and after the header commit recording it (`2acecc6a`). Before K. No main-set file has been requested.

**Why.** R′ moves §6.8.2's code, so its verdict is re-run at R′, on a tuning-set cleaning made at its own commit (amendment 2026-12-18, first entry, "What carries over, and what is re-run"). Before the re-run, the header commit's tests were run, and 27 failed.

**What ran.**
- **The copies.** `~/gcpsig-p1run-rp` and `~/gcpsig-shuffled-rp` on Vanda, cloned at `2acecc6a` by git bundle (Vanda's read-only deploy key reaches the old repository only). Each has its own `uv sync --frozen` environment, with the same 40 packages as the first runs' copies. Each job file has one uncommitted edit, `PRECOMMIT_SHA` set to R′ in place of `set-at-R`, as the Lock-in clause has `.pbs` edits after R made in the working copy only.
- **The cleaning.** Vanda `1776726` (charged, 1 core, 7 min 9 s, exit 0), the tuning span from the raw files fetched on 2026-12-16 (`~/s1_phase1_run/raw`), into `~/s1_phase1_run_rp/tuning_archive`.
- **The plan.** Vanda `1776727` (charged, 1 core, 11 s, exit 0): 41 tuning events, 200 placements, at c = 0.5 from the event-set verdict.
- **The run.** Vanda `1776728[0–1]`, the free queue, 2 × 12 cores, after the plan.
- **The tests.** The header commit's own selection (`scripts/hpc/gate/affected_tests.py --base origin/main`, 66 files) on Vanda gate at `2acecc6a`: 27 failed, 5,206 passed.

**Result.**
- **The cleaning is byte-identical to the first.** `1998.parquet`, `1999.parquet` and both metadata files have the same SHA-256 as the cleaning made at `fea3f11b` on 2026-12-16. Its record differs from that one's only in the copy's path, the commit and the registration commit it names.
- **The plan is identical** to the first run's, but for the cleaned archive's path.
- **The 27 failures had one cause.** They are in `tests/controls/runners/test_lock_k_driver.py` (26) and `tests/supervised/test_demotion_drafts.py` (1), both through the `tied` fixture, which stands this repository's HEAD for R. It pointed the K driver's header reading at HEAD, but not the gate's own, which reads the real `docs/pre_registration.md`. With R′ recorded there, the gate applied the carry-over reading to the made-up verdicts (`git_commit` "deadbeef") and refused each one. Before the header commit, they passed: with R alone recorded, there is no carry-over to read. The gate was right; the fixture had a gap. `tests/conftest.py`'s `gate_before_r` closed the same gap for R's own header commit (215 tests, 2026-12-16).
- **The fix, tests only.** The `tied` fixture now points the gate at a copy of the pre-registration whose header records HEAD alone, as R. Locally, at `2acecc6a`, `test_demotion_drafts.py` passes 33 and `test_lock_k_driver.py` 72. On Vanda gate `1776815`, the 66 files with the nine below, 75 in all, from the working tree at `2acecc6a` with the fix: 6,082 passed, 8 skipped, 3 xfailed. No result imports a test file, and the K check holds only `src/gcpsig/` and `configs/` between R′ and K. The owner decided on 2026-12-18 that this fix goes on main without a further registration commit, which waives, for `tests/` alone, the working rule of nothing outside `docs/` between R′ and K.

**Limits.**
- **The selection missed nine files.** The 66 did not include nine test files that also reach the gate or the K step: `test_battery_rederive.py`, `test_carry_over.py`, `test_lock_record.py`, `test_phase4_anomaly_scan.py`, `test_phase4_enrichment_control.py`, `test_pseudorandom_control_driver.py`, `test_shuffled_event_control_driver.py` (under `tests/controls/runners/`), `tests/controls/test_phase4_run_driver.py` and `tests/supervised/test_lock_in_demotions.py`. The selection does not see that the gate reads `docs/pre_registration.md` while it runs. The fix's own run, above, includes them. The selection script is not changed here: it is outside `docs/` and `tests/`.
- **No full suite has run at `2acecc6a`** (the owner's rule of 2026-12-15).

**Decides.** That the 27 failures are a test-fixture gap and not a defect of the gate, and so the fix is confined to `tests/`. It moves no registered value and no verdict.

## 2026-12-18 (third entry) — §6.8.2's lock-in verdict at R′: the Test-A arm passes; the Phase-5 arm fails on its central joint stream, K–S p 0.020 against 0.025

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. The tuning set is cleaned at `2acecc6a`, byte-identical to the 2026-12-16 cleaning (second entry above).

**Why.** §6.8.2's shuffled-event control is one of the null controls the lock-in gate reads at K (§6.8 item 2, §10). This is its registered run, at R′.

**What ran.**
- **Code.** The clone `~/gcpsig-shuffled-rp` on Vanda at `2acecc6a`. Its job file's one working-copy edit sets `PRECOMMIT_SHA` to R′; `src/` and the driver equal R′'s.
- **Jobs.**
  - Plan `1776727`: 41 events, 200 placements, c = 0.5 (`plan.json` sha256 `1562ac0bb6ec68adfbe491de9474ebe42c3beacd57907a0dbaea71e1fa041f4d`).
  - Run `1776728[0–1]`, on Vanda's free queue (`cpu_parallel`, charge 0), 2 × 12 cores: 4 h 41 min and 4 h 31 min wall, 99.3 core-hours of CPU in all, 5.0 GB peak each, exit 0.
  - Compose `1779218`, 1 core, 14 s, exit 0.
- **Output.** `~/s1_shuffled_event_rp/shuffled_event.json`, sha256 `a0db93e1d892eaa50952ef6c778dff72af17f13deabca8c6e6aa0580ee817599`, at `2acecc6a`. All 200 placements are recorded at that commit, on the real tuning archive (`synthetic_stand_in` false). Nothing is copied into a repository path.

**Result.**
- **Placements.** Every placement holds all 41 events. 190 drew on their own seed. The other 10 (25, 105, 117, 138, 142, 145, 152, 153, 194 and 198, the ten the first entry of this date named) each drew once more, on a seed derived from their own. Redraws by cause, over all 200: registered 12,014 (in all 200 placements), placement 1,816 (in 190), admission 300 (in 154), unmatched 23 (in 21).
- **Test-A arm: passes.** Each stream is read at α/3; 18 or more of 200 below 0.05 fails.

  | stream | K–S D | K–S p | below 0.05 | |
  |---|---|---|---|---|
  | central window | 0.0538 | 0.589 | 16 | passes |
  | period, sign-keeping | 0.0579 | 0.495 | 12 | passes |
  | period, sign-flipping | 0.0431 | 0.837 | 9 | passes |

- **Phase-5 arm: fails.** Each stream is read at α/2 = 0.025; 17 or more of 200 below 0.05 fails.

  | stream | K–S D | K–S p | below 0.05 | |
  |---|---|---|---|---|
  | central M_b joint headline | 0.1063 | 0.0201 | 8 | **fails** (K–S) |
  | period reading | 0.0418 | 0.861 | 8 | passes |

  The exact K–S cut-off at n = 200 and 0.025 is D = 0.1038 (`scipy.stats.kstwo`).
- **D⁽²⁾:** K–S p = 0.859. Reported; gates nothing.
- **Where the central stream departs.** The largest gap is at p = 0.314: 84 of the 200 p-values lie at or below it, where 62.7 are expected. By tenths of [0, 1]: 19, 28, 28, 23, 15, 12, 12, 21, 23, 19, against 20 each. Only 8 lie below 0.05, against 10 expected. The excess is between 0.1 and 0.4, not at the smallest p-values.
- **Beside it.** §6.8.1's Phase-5 arm passed at `fea3f11b` on the pseudorandom clone: central K–S p = 0.446 (9 of 200), period 0.782 (7 of 200).

**Limits.**
- **One archive.** Every placement re-reads the 1998–1999 tuning archive, which holds about ten placements disjointly. The 200 p-values are therefore not independent, and the shape cannot separate chance from a real departure of Phase 5's null on real data. The registered expectation is that a calibrated pipeline fails this arm about 1 time in 10 (2026-11-29, first to third entries).
- **Nothing more is read.** No re-run and no further test of the stream is made. The verdict is the registered one.

**Decides.** Under §10's map, the Phase-5 arm's failure demotes Outcomes 1, 4, 6 and 8, and Phase 5 to exploratory supplementary analysis. The Test-A arm's pass leaves lock-in unblocked. The owner accepted the demotion as registered on 2026-12-18. It is recorded in amendment 2026-12-18 (second entry).

## 2026-12-18 (fourth entry) — §6.8.1 at lock-in: both arms pass on the pseudorandom clone; every stream's K–S p is above 0.44, and no stream has more than 10 of 200 below 0.05

**Status of analysis at time of measurement:** after R (`0ff8ad6b`) and the header commit recording it (`fea3f11b`), before R′ and before K. No main-set file has been requested. The tuning set's archive files (1998-08-01 to 1999-12-31) are read, as §6.8.1's clone construction requires.

**Why.** §6.8.1's pseudorandom control is one of the null controls the lock-in gate reads at K (§6.8 item 1, §10). This is its registered run.

**What ran.**
- **Code.** The clone `~/gcpsig-pseudorandom` on Vanda at `fea3f11b`, whose `src/` and drivers equal R's. The job file's one working-copy edit sets `PRECOMMIT_SHA` to R `0ff8ad6b`. The header asks for project `CFP05-SF-180`, 50 cores, 200 GB and 24 h.
- **Plan.** Real archive, c = 0.5 from the event-set verdict, registry snapshot `ee5479c1…`, the tuning archive under `~/s1_phase1_run/`, 200 replicates, 41 events, B = 10,000, 1,000 Phase-5 null draws. `plan.json` sha256 `10cc54356982281e11c0f86e1ebddc16bfc68dbf4feae3af7ba628b5282946dc`. Event 44 is read once, by event 43.
- **Jobs.** All exit 0.
  - Plan `1771927`, CN-148, 2026-12-17 11:09:11–11:09:33.
  - Pilot `1771928`, GN-A40-076, 2 workers, 56 min wall. It recorded replicates 0 and 1, about 3,354 s each. Its requested core count, and so its cost, is not known: PBS's job history has expired and the log does not record it.
  - Run `1772359[0–1]`, 12 workers each, on Vanda's free queue (charge 0). The queue comes from the run's working notes (not in the repository), since PBS's job history has expired; the nodes, IN-015 and IN-008, are free-pool nodes. Each read 99 replicates beside the one the pilot recorded. Subjob 0: 17:31:54 on 2026-12-17 to 00:16:21, 6 h 44 min. Subjob 1: 19:35:22 to 03:01:36, 7 h 26 min. About 1.0 GB peak each.
  - Compose `1775397`, IN-006, 2026-12-18 08:59:29–08:59:48. It recorded 200 replicates at `fea3f11b`.
- **Cost.** The run: 170 core-hours on the free queue (12 cores × 14.18 h), 150 core-hours of CPU. Plan and compose are under a core-hour each. The pilot's is not recorded (above).
- **Output.** `~/s1_pseudorandom/pseudorandom.json`, sha256 `787ea4c091d1a547366285c11067b40e3e066e7c67f8573a47c331f7de59224b`, at `fea3f11b`, import manifest clean (87 files). `synthetic_stand_in` is false. Nothing is copied into a repository path.

**Result.**
- **Test-A arm: passes.** Each stream is read at α/3; 18 or more of 200 below 0.05 fails.

  | stream | K–S D | K–S p | below 0.05 | binomial p | |
  |---|---|---|---|---|---|
  | central window | 0.0437 | 0.824 | 7 | 0.876 | passes |
  | period, sign-keeping | 0.0471 | 0.748 | 10 | 0.545 | passes |
  | period, sign-flipping | 0.0482 | 0.724 | 6 | 0.938 | passes |

  Test A's combined decision p rejects in 6 of 200 (0.030). Reported.
- **Phase-5 arm: passes.** Each stream is read at α/2 = 0.025; 17 or more of 200 below 0.05 fails.

  | stream | K–S D | K–S p | below 0.05 | binomial p | |
  |---|---|---|---|---|---|
  | central M_b joint headline | 0.0602 | 0.446 | 9 | 0.673 | passes |
  | period reading | 0.0456 | 0.782 | 7 | 0.876 | passes |

  The combined Phase-5 rejection rate is 0.035. Reported.
- **D⁽²⁾:** K–S D = 0.0925, p = 0.0613. Reported; gates nothing.
- **Streams:** match 6811, Test A 6812, Phase-5 match 6813, Phase 5 6814.
- **The clones.** Each replicate's clone holds 514 files. The clone means run from 99.99926 to 100.00073 (median 99.999975), against 100 for Binomial(200, ½). The χ² against Binomial(200, ½) runs from 585,532,620 to 585,709,998 (median 585,620,989). The verdict does not record its degrees of freedom.
- Replicate 0 read 39 events and 390 baselines.

**Limits.**
- **One archive.** Every replicate draws a fresh clone, but every clone keeps the 1998–1999 tuning archive's files, eggs, seconds and gaps. The control tests the pipeline on that structure, with random values, and not on any other span.
- **Before R′.** The verdict was written at `fea3f11b`, before R′. Its import tie passes against R′ and against R″, and no fix since R changes a file under `configs/`. Under the Lock-in clause (amendment 2026-12-18, first entry) it carries over. This is the gate's to confirm at K.

**Decides.** Under §10's map, the Test-A arm's pass means "§6.8.1 or §6.8.2, Test-A arm | lock-in blocked (Phase 3)" is not met by §6.8.1. The Phase-5 arm passes here. §10's row "§6.8.1 or §6.8.2, Phase-5 arm | demotes 1, 4, 6, 8" is already met by §6.8.2's failure (2026-12-18, third entry), so Outcomes 1, 4, 6 and 8, and Phase 5, stay demoted (amendment 2026-12-18, second entry).

## 2026-12-18 (fifth entry) — §6.8.3's generators (i), (iii) and (iv) at lock-in: (iii) separates from (ii), with Phase 5 at most 0.064 against its 0.10 bar; Phase 5 does not detect (i); D⁽²⁾ and Phase 5 both detect (iv)

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic data only, at the main set's size: no archive file is read.

**Why.** §6.8.3's set-level verdicts for generators (i), (iii) and (iv) are read by the lock-in gate at K (§10). Generator (ii)'s gate is in the event-set verdict (2026-12-16). This is their registered run, at the locked c = 0.5.

**What ran.**
- **Code.** The clone `~/gcpsig-genbattery` on Vanda at `2acecc6a`, whose `src/` and driver equal R′'s. The job file's one working-copy edit sets `PRECOMMIT_SHA` to R′ `b38e5a44`. The header asks for project `CFP05-SF-180`, 72 cores, 96 GB and 12 h.
- **Jobs.** All exit 0, 72 workers, c = 0.5.

  | job | generator | node | start–end (+08, 2026-12-18) | wall | peak RSS |
  |---|---|---|---|---|---|
  | `1776856` | (iv) | CN-142 | 13:03:43–14:21:29 | 1 h 18 min | 0.87 GB |
  | `1777226` | (i) | CN-057 | 16:20:22–18:00:27 | 1 h 40 min | |
  | `1777227` | (iii) | CN-044 | 16:22:18–18:24:19 | 2 h 2 min | 0.90 GB |

- **Cost.** About 360 core-hours, charged to `CFP05-SF-180`, at 72 cores a job: 93 for (iv), 120 for (i), 146 for (iii).
- **Outputs.** At `2acecc6a`, each import manifest clean (35 files). M = 467, N = 30, 10 baselines an event, seed 20260506, B = 10,000. Nothing is copied into a repository path.
  - `~/s1_generator_battery/generator_i.json`, sha256 `9e81fa53469c293f36794158080ba6bcd3fe1e61673ec21dd431347d27cd283f`.
  - `~/s1_generator_battery/generator_iii.json`, sha256 `b894aa71acd2aa3fabd983a094c7c4504b94b150e675b68e96318d2dd6f12b91`.
  - `~/s1_generator_battery/generator_iv.json`, sha256 `305440141586443670ee708af9951c703bf4aec485f344d54896238b3f950ca4`.

**Result.**
- **(i) Network mean shift**, 800 replicates a point. The grid is δ = (N−1)ρ/√(2N) over the bracket's 11 ρ (design notes, accepted by the owner on 2026-12-05).

  | bracket ρ | δ | Test A | Phase 5 joint |
  |---|---|---|---|
  | 1.42×10⁻⁵ | 5.316×10⁻⁵ | 0.0575 | 0.0463 |
  | 2.569×10⁻⁵ | 9.617×10⁻⁵ | 0.0500 | 0.0488 |
  | 4.26×10⁻⁵ (ξ₀) | 1.595×10⁻⁴ | 0.0788 | 0.0400 |
  | 4.647×10⁻⁵ | 1.740×10⁻⁴ | 0.0675 | 0.0550 |
  | 8.407×10⁻⁵ | 3.147×10⁻⁴ | 0.1463 | 0.0475 |
  | 1.521×10⁻⁴ | 5.694×10⁻⁴ | 0.3888 | 0.0513 |
  | 2.751×10⁻⁴ | 1.030×10⁻³ | 0.8900 | 0.0550 |
  | 4.977×10⁻⁴ | 1.863×10⁻³ | 1.0 | 0.0600 |
  | 5.429×10⁻⁴ (ρ_w) | 2.033×10⁻³ | 1.0 | 0.0500 |
  | 9.004×10⁻⁴ | 3.371×10⁻³ | 1.0 | 0.0613 |
  | 1.629×10⁻³ | 6.098×10⁻³ | 1.0 | 0.0463 |

  Test A reaches 0.80 at δ = 9.260×10⁻⁴. Phase 5's largest power is 0.0613, and the verdict records that Phase 5 does not detect (i). Both curves are monotone; the harness is informative.
- **(iii) Individual-egg variance inflation**, 900 replicates a point, at the magnitudes s the verdict records.

  | s | Test A | Phase 5 joint |
  |---|---|---|
  | 1.000412 | 0.0389 | 0.0544 |
  | 1.000745 | 0.0511 | 0.0478 |
  | 1.001235 | 0.0556 | 0.0544 |
  | 1.001348 | 0.0467 | 0.0489 |
  | 1.002438 | 0.0644 | 0.0522 |
  | 1.004410 | 0.1500 | 0.0644 |
  | 1.007978 | 0.4467 | 0.0467 |
  | 1.014433 | 0.9633 | 0.0433 |
  | 1.015745 | 0.9878 | 0.0444 |
  | 1.026110 | 1.0 | 0.0567 |
  | 1.047235 | 1.0 | 0.0522 |

  Test A reaches 0.80 at s = 1.01239. Phase 5's largest power is 0.0644, against the 0.10 separation bar. The positive control, generator (ii) at ρ_w on the same harness (900 replicates), reads Test A 0.990 and Phase 5 1.0 [0.9957, 1.0]: Phase 5 is live. Both curves are monotone. **Separation passes.**
- **(iv) Nonlinear shared-volatility coupling**, 800 replicates a point, at the magnitudes ω the verdict records.

  | ω | Test A | Phase 5 joint | D⁽²⁾ |
  |---|---|---|---|
  | 0.00625 | 0.0488 | 0.0513 | 0.0475 |
  | 0.0125 | 0.0438 | 0.0363 | 0.1750 |
  | 0.025 | 0.0550 | 0.0413 | 0.9838 |
  | 0.05 | 0.0475 | 0.0850 | 1.0 |
  | 0.1 | 0.0575 | 0.7025 | 1.0 |
  | 0.2 | 0.2438 | 1.0 | 1.0 |
  | 0.4 | 1.0 | 1.0 | 1.0 |
  | 0.8 | 1.0 | 1.0 | 1.0 |

  Test A reaches 0.80 at ω = 0.333, Phase 5 at ω = 0.1255. The verdict records that D⁽²⁾ detects (iv) and Phase 5 detects (iv). Both curves are monotone.

**Limits.**
- **Synthetic data only.** None of these is a statement about the archive.
- **The job file's header comments are stale.** They give M = 465, and call generator (i)'s grid "BUILT, NOT REGISTERED, the owner's to decide before this runs". The verdicts record M = 467. The design notes record that the owner accepted every fork as built on 2026-12-05, before any replicate. The comments changed nothing that ran.

**Decides.** Under §10's map:
- "§6.8.3 generators (i) and (iv) | none: (i) is a reference, (iv) calibrates the exploratory §6.7 decomposition; (iv)'s set-level findings are reported". (iv)'s findings are the D⁽²⁾ and Phase-5 detections above.
- "§6.8.3 generator (iii), Test A's or Phase 5's curve not monotone | demotes 6": both are monotone.
- "§6.8.3 generator (iii), Phase-5 joint power above its 0.10 separation bar, a Test A that never reaches 0.80 on the grid, a Phase 5 that does not reach 0.80 on its generator-(ii) point at ρ_w, or the set-level verdict missing | demotes 1, 4, 6": none of these holds.

  Neither (iii) row demotes. Outcomes 1, 4 and 6 are already demoted by §6.8.2's Phase-5 arm (amendment 2026-12-18, second entry).

## 2026-12-18 (sixth entry) — §6.8.4 at lock-in: the XOR ablation passes; level 1 detects the marginal bias in 0.918 of 400 simulations, and levels 2..L detect the temporal correlation in 0.970

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic data only: no archive file is read.

**Why.** §6.8.4's XOR ablation is one of the controls the lock-in gate reads at K (§10). This is its registered run, at the registered magnitudes and the locked c.

**What ran.**
- **Code.** The clone `~/gcpsig-xorverdict` on Atlas at `2acecc6a`, whose `src/` and driver equal R′'s. The job file `scripts/hpc/calibration/study1_xor_verdict.pbs` has one working-copy edit: `PRECOMMIT_SHA` is set to R′ `b38e5a44`.
- **Job.** `1061170`, project `gcp_gdelt_probe`, 12 cores requested, node cnode-33-43-44. Submitted 2026-12-18 13:06:21, ran 18:19:16–18:38:36 (+08), 19 min 22 s wall, 17 min 28 s of CPU, 131 MB of memory, exit 0. The log reports 1,110 s.
- **Cost.** About 3.9 core-hours at the 12 cores requested, under Atlas's `gcp_gdelt_probe`. The CPU time shows about one core busy.
- **Output.** `/hpctmp/e1353371/s1_xor_verdict_r/verdicts/xor_ablation.json`, sha256 `5fddc489c70f617be999d0a666a856398a3b59ef7ecc32cde9877a37306bd64b`, at `2acecc6a`, import manifest clean (38 files). Nothing is copied into a repository path.

**Result.**
- **Geometry.** 400 simulations a substrate, 20 + 20 paths, N = 30 eggs, c = 0.5, B = 10,000, α = 0.05. Construction as recorded: "sub-path expected signature (tau_s=3s; amendment 2026-07-11)".

  | substrate | magnitude | read | rate | |
  |---|---|---|---|---|
  | (i) marginal bias | offset 2.32267×10⁻⁴ | level 1 | 0.9175 (367 of 400) | passes |
  | (ii) temporal correlation | AR coefficient 0.0743254 | smallest p over levels 2..L | 0.9700 (388 of 400) | passes |
  | (ii) temporal correlation | AR coefficient 0.0743254 | level 1 | 0.0500 (20 of 400) | reported |

- The verdict records no failure reason, and `passed` is true.

**Limits.**
- **Synthetic data only.** The ablation shows which level carries each substrate on synthetic paths. It says nothing about the archive.
- **The verdict is on Atlas's `/hpctmp`.** It is not yet in project storage.

**Decides.** §6.8.4: "Required (directional, as enforced): level-1 MMD detects (i); at least one level n ≥ 2 detects (ii), each at a rejection rate of at least **0.80** over at least 400 simulations". Both hold. §10's row "§6.8.4 | demotes 1, 4, 6, 12" is therefore not met. Outcomes 1, 4 and 6 are already demoted by §6.8.2's Phase-5 arm (amendment 2026-12-18, second entry); Outcome 12 is not demoted by this control.

## 2026-12-19 — §6.8.6's gate-validation at lock-in: both arms pass at the first stage, every half 200 of 200; the uniform effect survives the gate and the carrier egg triggers it, in the central arm and the period arm

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic data only: no archive file is read.

**Why.** §6.8.6's gate-validation writes two verdicts, the central arm's and the period arm's, and the lock-in gate requires both at K (§10). This is their registered run, at the locked c, threshold and period floors.

**What ran.**
- **Central arm, on Atlas.**
  - **Code.** The clone `~/gcpsig-genuineness` at `2acecc6a`, whose `src/` and driver equal R′'s. The job file `scripts/hpc/calibration/study1_genuineness_validation.pbs` has one working-copy edit: `PRECOMMIT_SHA` is set to R′ `b38e5a44`.
  - **Job.** `1061169`, project `gcp_gdelt_probe`, 12 cores, cnode-33-43-44, 2026-12-18 18:08:53–18:19:07 (+08). 10 min 15 s wall, 1 h 28 min of CPU, 3.87 GB, exit 0. The log reports 554 s.
  - **Cost.** About 2 core-hours at 12 cores, under `gcp_gdelt_probe`.
  - **Output.** `/hpctmp/e1353371/s1_genuineness/verdicts/genuineness_validation.json`, sha256 `fcd1093e568f0d35a49687b57624e67d0b627e58f56207ddd79d7c2f88e368c5`, at `2acecc6a`, import manifest clean (38 files).
- **Period arm, on Vanda.**
  - **Code.** The clone `~/gcpsig-gvper` at `2acecc6a`, whose `src/` and driver equal R′'s. The job file `scripts/hpc/lockin/study1_genuineness_validation_period.pbs` has one working-copy edit: `PRECOMMIT_SHA` is set to R′ `b38e5a44`. Its header is Atlas's (`-P gcp_gdelt_probe -q serial`, 1 core, 4 GB, 48 h). On Vanda it was submitted to the free queue (`auto_free`, project `personal-e1353371`, charge 0), with `CAL_VENV=~/gcpsig-gvper/.venv` (in every log's command line). The queue and project come from the run's working notes (not in the repository), since PBS's job history has expired; the tasks ran on IN-* nodes and on CN-159 and CN-161, which are free-pool nodes.
  - **Plan.** `1780096`, IN-001, 2026-12-18 22:41:24–22:42:11. Floors 6.110×10⁻⁶ (sign-keeping) and 1.029×10⁻⁵ (sign-flipping), c = 0.5, N = 30, 414 events. `plan.json` sha256 `d931c99995bd4d4b4dcd62ed8bd1dfdf4fdf494a0f65db6b4c04093e50495116`.
  - **Pilots.** `1780113[0,1]` and `1780114[1900,1901]`, 21–25 min and about 2.06 GiB each.
  - **Stage 1.** `1780222[2–199]` (the uniform half) and `1780223[1902–2099]` (the carrier half): 396 tasks, all exit 0. Wall 15.6 / 22.8 / 26.6 min (least / median / most), 150.2 h in all; 2.07 GiB at most.
  - **Compose.** `1782600`, IN-001, 2026-12-19 14:26:03–14:26:56, exit 0, with nothing due.
  - **Cost.** About 152 core-hours, at 1 core a task, on the free queue.
  - **Output.** `~/s1_gvper/genuineness_validation_period.json`, sha256 `aaead27e9f9c2ef58076fd6e935704d41a22ea83cc4eaae1677ea4ea1082f41d`, at `2acecc6a`, import manifest clean (93 files). 400 records.
- Nothing is copied into a repository path.

**Result.**
- **Central arm.** ρ = 1.08586×10⁻³ (2ρ_w), floor 2.516092×10⁻⁴, carrier shift 0.1 SD, M = 467, N = 30, 16 calendar years; streams 120 (uniform) and 121 (carrier).
- **Period arm.** On the arm's own random stream (`genuineness_validation_period.STREAM`), carrier egg 0, uniform multiple 2.0, M = 414. The verdict records year 2011 as cap-excluded: it holds 43 of the 414 events, a share of 0.104, over the 10% cap.

  | arm | half | replicates | passing | ES_full / floor (least / median / most) | |
  |---|---|---|---|---|---|
  | central | uniform (survives) | 200 | 200 survived; 0 triggered, 0 not applicable | 3.73 / 7.16 / 12.47 | passes |
  | central | carrier (triggers on that egg) | 200 | 200 held | 7.15 / 13.82 / 22.06 | passes |
  | period | uniform (survives) | 200 | carried by the sign-keeping half in 200; 200 survived | 3.40 / 8.05 / 14.56 | passes |
  | period | carrier (triggers on that egg) | 200 | carried by the sign-flipping half in 200; 200 triggered; 200 held | 312.3 / 338.5 / 374.9 | passes |

- Every half passes at the first stage (197 or more of 200), so no half runs on to 1,900. Both verdicts record `passed` true.

**Limits.**
- **Synthetic data only.** The control reads the gate on two synthetic effects, a uniform one at 2ρ_w and a 0.1-SD shift on one egg. It says nothing about the archive, or about effects of other sizes or shapes.
- **The period carrier half is far above its floor.** Its ES_full/floor runs from 312 to 375, against 7 to 22 in the central arm. This is recorded, not analysed here.
- **The central verdict is on Atlas's `/hpctmp`.** It is not yet in project storage.

**Decides.** §6.8.6: "**Both arms are counted in two stages:** 200 replicates a half; a half passes at 197 or more and fails at 181 or fewer, and otherwise runs on to 1,900 and passes at 1,805 or more." All four halves pass, and both verdicts exist. §10's row "§6.8.6 gate-validation, either half of either arm (central or period), or either verdict missing | demotes 1, 4, 6, 7, 12" is therefore not met. Outcomes 1, 4 and 6 are already demoted by §6.8.2's Phase-5 arm (amendment 2026-12-18, second entry); Outcomes 7 and 12 are not demoted by this control.

## 2026-12-20 — §10's Test B trigger on §7.6's six directional cells at lock-in: no cell fires; in every cell both maxT and Bonferroni reject the read level in all 200 replicates

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic data only: no archive file is read.

**Why.** §10's Test B trigger is read on each §9 injection, including "each directional cell of §7.6's verification" (amendment 2026-11-14, third entry). The owner decided on 2026-11-29 that the cells are re-run at lock-in and write a verdict the gate reads. This is that run, at c = 0.5 and M = 467.

**What ran.**
- **Code.** The clone `~/gcpsig-cells` on Vanda at `2acecc6a`, made by `~/s1_lockin_inputs/setup_reading_cells.sh` as the period reading's was (2026-12-20, second entry). The job file `scripts/hpc/lockin/study1_directional_cells_trigger.pbs` has one working-copy edit: `PRECOMMIT_SHA` is set to R′ `b38e5a44`. Its header is Atlas's (`-P gcp_gdelt_probe -q parallel`, 12 cores, 32 GB, 24 h).
- **Run.** `1787329[0–5]`, one subjob a cell, on IN-* nodes of Vanda's free queue (charge 0), 1 worker each, about 1.8 GB each, all exit 0. Started 2026-12-19 from 21:53. The queue comes from the run's working notes (not in the repository), since PBS's job history has expired; IN-* are free-pool nodes.

  | subjob | cell | wall |
  |---|---|---|
  | 0 | mean-z-matched | 1 h 9 min |
  | 1 | netvar-matched | 1 h 7 min |
  | 2 | push 0.1 | 1 h 22 min |
  | 3 | push 0.3 | 1 h 9 min |
  | 4 | push 0.5 | 1 h 22 min |
  | 5 | push 1.0 | 1 h 8 min |

  The working notes say subjob 5 was requeued once. Its log shows one run only, starting 21:53:21.
- **Compose.** `1789923`, GN-A40-074, 1 core, 2026-12-20 06:33:19–06:33:30, exit 0. GN-A40-074 is a charged node, and the working notes say the compose was sent to `-q auto`. They also say that two earlier composes chained to the run, `1787581` and `1789913`, were deleted; no log of either exists to check this against.
- **Cost.** About 7.3 core-hours on the free queue; the compose under 0.01.
- **Output.** `~/s1_directional_cells/directional_cells_trigger.json`, sha256 `b9bb6f91aff14f7a3a1af5cfc2f769609be1e4260b361279e83ab6f019207b38`, at `2acecc6a`, import manifest clean (38 files). Per-cell records beside it (`push_*.jsonl`). Nothing is copied into a repository path.

**Result.**
- **Geometry.** Stream 7601, 467 event and 4,670 baseline windows, N = 30, 200 replicates a cell, c = 0.5, B = 10,000, McNemar level 0.05. The cells are generator (i)'s consistent push.

  | cell | push (σ per egg) | level read | maxT rejects | Bonferroni rejects | discordant (B only / maxT only) | McNemar p | fires |
  |---|---|---|---|---|---|---|---|
  | mean-z-matched | 0.0020327 | 1 | 200 | 200 | 0 / 0 | 1.0 | no |
  | netvar-matched | 0.0229092 | 1 | 200 | 200 | 0 / 0 | 1.0 | no |
  | push 0.1 | 0.1 | 3 | 200 | 200 | 0 / 0 | 1.0 | no |
  | push 0.3 | 0.3 | 5 | 200 | 200 | 0 / 0 | 1.0 | no |
  | push 0.5 | 0.5 | 5 | 200 | 200 | 0 / 0 | 1.0 | no |
  | push 1.0 | 1.0 | 5 | 200 | 200 | 0 / 0 | 1.0 | no |

- No replicate has a non-positive level total, so every cell reads all 200. `any_fired` is false.

**Limits.**
- **Synthetic data only.** Nothing here is a statement about the archive.
- **Saturated cells.** In every cell both procedures reject in every replicate, so there are no discordant replicates for McNemar's test to read. The trigger cannot fire on a cell where both reject everywhere. This is recorded, not analysed.
- **Half of the trigger.** The trigger is also read on generator (ii)'s bracket curve, which is in the event-set verdict (2026-12-16). That reading is not part of this verdict and is not made here.

**Decides.** §10: "If any injection fires, K registers Bonferroni as Test B's family-wise control." No directional cell fires. K's writer composes `test_b_family_wise` from these readings and the curve's. The lock-in gate blocks lock-in on a missing or failing cells verdict; §10 names no demotion for it (the runner's docstring). The verdict is present; whether the gate's audit accepts it is read at K.

## 2026-12-20 (second entry) — §6.8.7's period reading at lock-in: Test A's decision p rejects in 0.764 of replicates at ρ\* and 0.974 at ρ_w on the window placement, and in 0.233 at ξ₀ on the field placement

**Status of analysis at time of measurement:** after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`), before K. No main-set file has been requested. Synthetic data only: no archive file is read.

**Why.** §6.8.7: "The replication also reports, gating nothing, the power of Test A's decision p (§5.3: twice the smaller of the central rule's p and the period rule's pair, at most 1) at ξ₀, ρ\* and ρ_w on the window placement the central curve uses, and at ξ₀ on a field placement". This is that reading, at the locked c, ρ\* and period floors.

**What ran.**
- **First attempt, on Atlas: failed before reading anything.** Plan `1061168`, project `gcp_gdelt_probe`, 1 core, cnode-33-43-49. Submitted 2026-12-18 13:06:21; ran 2026-12-19 15:08:17 for 22 s; exit 1. `ModuleNotFoundError: No module named 'requests'`, through `study1_period_reading.py:104` → `period_floors.py:97` → `phase1_run.py:225` → `download.py:46`. Atlas's environment had no `requests`. No record was written.
- **Code, on Vanda.** The clone `~/gcpsig-reading` at `2acecc6a`, made by `~/s1_lockin_inputs/setup_reading_cells.sh`. The script clones the repository, detaches at `2acecc6a`, sets `PRECOMMIT_SHA` to R′ `b38e5a44` in `scripts/hpc/lockin/study1_period_reading.pbs` (the one working-copy edit), builds the environment with `uv sync --frozen`, checks that `src/` equals R′'s and checks that `requests` imports. The job file's header is Atlas's (`-P gcp_gdelt_probe -q serial`, 1 core, 4 GB, 24 h). On Vanda the jobs ran on the free queue (charge 0) with `CAL_VENV=~/gcpsig-reading/.venv` (in every log's command line). The queue comes from the run's working notes (not in the repository), since PBS's job history has expired; the nodes, IN-* and CN-158, CN-159 and CN-161, are free-pool nodes.
- **Jobs.**
  - Plan `1787328`, IN-002, 2026-12-19 21:53:00–21:53:43. `plan.json` sha256 `9e56229ff530c7fe4c617bf873b37f380c694178c22ef2322fc23077deddfb62`.
  - Pilots `1787336[0,800,1600,2400]` and `1787337[1,801,1601,2401]`: 5.2–6.0 min and 0.92–1.02 GB each.
  - Full run `1787338[0–3199]`, 2026-12-19 22:00:41 to 2026-12-20 11:36:39. The eight pilot tasks were recorded already. 314.5 h of wall in all, 0.97 GiB at most.
  - **Task 2115 failed**, on IN-006 at 08:06:33, in about 10 s, exit 1: "refused: Expecting value: line 1 column 1 (char 0)". Its cause was not diagnosed.
  - Compose `1789914`, IN-001, 11:37:19: refused, "1 tasks still due, from task 2115". `window_rho_w` held 799 records.
  - Rerun `1791785[2115–2116]`: task 2115 recorded, 13:28–13:34 (5 min 56 s); task 2116 was recorded already.
  - Compose `1791786`, IN-002, 2026-12-20 13:34:43–13:35:40, exit 0, nothing due.
- **Cost.** About 315 core-hours, at 1 core a task, on the free queue. The Atlas plan used 22 s.
- **Output.** `~/s1_period_reading/period_reading.json`, sha256 `07955330cda10b1a62d67ec20b6bf62dcf594789552a7ec7a4c345601fd24b0d`, at `2acecc6a`, import manifest clean (94 files). Nothing is copied into a repository path.

**Result.**
- **Geometry.** Each arm on its own random stream (`_ARM_PERIOD_READING_WINDOW` and `_ARM_PERIOD_READING_FIELD` in `event_set_calibration`), 800 replicates a point, M = 467, of which the period rule reads 414. The verdict carries no pass flag; it reports.

  | point | ρ | Test A's decision p < 0.05 | 95% Wilson | central rule alone | period pair alone | carried by central / period |
  |---|---|---|---|---|---|---|
  | window, ξ₀ | 4.26×10⁻⁵ | 37 (0.0463) | [0.034, 0.063] | 40 (0.050) | 38 | 470 / 330 |
  | window, ρ\* | 4.111×10⁻⁴ | 611 (0.7638) | [0.733, 0.792] | 684 (0.855) | 66 | 778 / 22 |
  | window, ρ_w | 5.429×10⁻⁴ | 779 (0.9738) | [0.960, 0.983] | 794 (0.9925) | 87 | 798 / 2 |
  | field, ξ₀ | 4.26×10⁻⁵ | 186 (0.2325) | [0.205, 0.263] | 48 (0.060) | 252 (0.315) | 178 / 622 |

  "Carried by" counts, of 800, which rule's p entered Test A's decision p.
- **Beside it.** On the window placement at ρ\*, the central rule alone rejects in 684 of 800 (0.855, Wilson [0.829, 0.878]). ρ\* is the 0.80 crossing of the event-set curve, interpolated between its grid points at 2.751×10⁻⁴ (0.4375) and 4.977×10⁻⁴ (0.9725). The event-set verdict's threshold run at ρ\* read 0.895 over 200 replicates [0.845, 0.930] (2026-12-16).

**Limits.**
- **Synthetic data only.** These are powers on synthetic sets. None is a statement about the archive.
- **Task 2115's refusal is not explained.** The message is Python's JSON error for an empty input; the log does not say which file the task read. Its rerun recorded normally, and the composed verdict holds every task once.
- **The reading gates nothing.** Nothing in it is compared with a cut.

**Decides.** Nothing at lock-in. §6.8.7: "The reading writes a verdict of its own; the event-set verdict is unchanged." The lock-in gate (`gcpsig.controls.runners.aggregator`) reads it as a warning only. Its powers are reported.

## 2026-12-23 — the generators' routing at the zones, at lock-in: at ρ_w, (ii) reads Outcome 1 in 748 of 800 replicates with Phase-4 enrichment and Outcome 4 in the same 748 without; (iii) reads Outcome 6 in 679 of 900; (v) reads Outcome 8 in 4 of 900

**Status of analysis at time of measurement:** the replicates ran after R′ (`b38e5a44`, amendment 2026-12-18, first entry) and the header commit recording it (`2acecc6a`). They were routed after R″ (`b124f83e`) and before K. No main-set file has been requested. Synthetic data only: no archive file is read.

**Why.** The routings recorded until now count a rejection at α = 0.05 on each test, while §7.4's outcomes are read on §7.1's zones. §7.4 has the generators' routings at the zones measured before lock and reported beside the ones at 0.05. They gate nothing (amendments 2026-11-12, decision 4, and 2026-11-14, third entry).

**What ran.**
- **Code.** The clone `~/gcpsig-routing` on Vanda at `2acecc6a`. The one working-copy edit sets `PRECOMMIT_SHA` to R′ `b38e5a44` in `scripts/hpc/lockin/study1_generator_routing.pbs`. R″ changed one source file and two test files, and none of the 67 `gcpsig` files the routing's driver imports. No file under `src/`, `scripts/` or `configs/` has changed since R″.
- **Replicates.** 3,400: 800 of the complete null, 800 of (ii), 900 of (iii) and 900 of (v), at the lock-in seed and geometry. The generators are drawn at c = 0.5 and the null arm at c = 1.

  | arm | magnitude | which is |
  |---|---|---|
  | (ii) | ρ = 5.429×10⁻⁴ | ρ_w |
  | (iii) | s = 1.0157 | the point whose network variance matches (ii)'s at ρ_w |
  | (v) | ρ = 5.429×10⁻⁴ | ρ_w |

- **Jobs.** On Vanda, 36 cores and 160 GB a pack, 36 replicates at a time.

  | job | step | start–end (+08) |
  |---|---|---|
  | `1776854` | check: replicates 0 and 1 equal the control's own | 2026-12-18 13:03:33–13:03:47 |
  | `1776855` | the first eight replicates | 2026-12-18 13:04:22–13:09:04 |
  | `1777225[0-9]` | the other replicates, in ten packs of 20 to 59 minutes | 2026-12-18 14:46:45–16:29:43 |
  | `1818279` | compose | 2026-12-23 15:05:14–15:05:37 |

- **Cost.** About 296 core-hours at the cores requested; 278 of CPU time in the records. The longest replicate took 591 s, and the largest peak was 1.76 GiB.
- **The zones' values** are the ones K registers, composed from the lock-in verdicts by the writer of `registered.yaml` at `1001db9c`:
  - Test A's clean-rejection threshold 2.516×10⁻⁴;
  - Test C's floor 0.5363, its interval by permutation shift;
  - Phase 5's floor 2.353×10⁻³;
  - Test B's family-wise p by the max statistic.
- **Outputs,** in `~/s1_generator_routing/`. Nothing is copied into a repository path.
  - `routing.json`, sha256 `b5c350cfead3777ea29ecfb4de421a19c5e2f54c308295c1e74998bf2fb33a07`.
  - `zones.json`, sha256 `0bec0e752c917c6490ecbb14c273c28b8a0225cace08311e7f7d1dea9cc57397`.

**Result: the outcome each replicate reads.** Each replicate is routed twice, with Phase-4 enrichment present and absent, because these replicates have no Phase-4 scan.

| outcome | (ii), n = 800: enriched | not enriched | (iii), n = 900: enriched | not enriched | (v), n = 900: enriched | not enriched |
|---|---|---|---|---|---|---|
| 1, strong confirmation | **748** | 0 | 3 | 0 | 0 | 0 |
| 2, full null | 0 | 0 | 0 | 0 | 0 | **558** |
| 4, localised to correlation, no enrichment | 0 | **748** | 0 | 3 | 0 | 0 |
| 6, deviation without coordination | 0 | 0 | **679** | **679** | 0 | 0 |
| 8, structure invisible to the aggregate | 0 | 0 | 0 | 0 | 0 | 4 |
| 11, insufficient resolution | 0 | 0 | 0 | 64 | 0 | 330 |
| 12, directional shift | 0 | 0 | 1 | 1 | 1 | 1 |
| 13, enrichment without a supervised rejection | 5 | 0 | 11 | 0 | **854** | 0 |
| §7.5, mixed patterns | 44 | 49 | 202 | 149 | 44 | 6 |
| undetermined | 3 | 3 | 4 | 4 | 1 | 1 |

- **(ii), the effect Bancel and Nelson describe,** reads Outcome 1 or 4 in 0.935 of replicates, 95% Wilson [0.916, 0.950].
- **(iii), inflated single-egg variance,** reads Outcome 6 in 0.754 [0.725, 0.781]. It reads Outcome 1 or 4, the relational ones, in 3 of 900.
- **(v), correlation that cancels in the aggregate,** is not seen at this size. It reads Outcome 8 in 4 of 900, 0.004 [0.002, 0.011], and Outcome 2 or 11 in 888.
- **§7.5's cell of a clean Phase 5 beside a weak Test A** (amendment 2026-11-12, decision 1) takes 49 of (ii)'s 800 without enrichment. It takes none of (iii)'s or (v)'s.
- **Most of (iii)'s mixed patterns** come from Phase 5: 128 of them are a clean Test A beside a Phase 5 that gives no verdict.
- **Undetermined** is a rejection whose §7.6 locus reads as neither a directional shift nor a correlation.

**The zones behind it.**

| test | zone | (ii) | (iii) | (v) |
|---|---|---|---|---|
| Test A | clean rejection | 688 | 758 | 1 |
| | marginal | 107 | 131 | 41 |
| | indeterminate | 5 | 11 | 144 |
| | clean null | 0 | 0 | 714 |
| Test B | clean rejection | 687 | 758 | 0 |
| | marginal | 109 | 138 | 37 |
| | indeterminate | 4 | 4 | 146 |
| | clean null | 0 | 0 | 717 |
| Test C | clean rejection | 687 | 772 | 7 |
| | marginal | 97 | 101 | 47 |
| | indeterminate | 15 | 24 | 133 |
| | clean null | 1 | 3 | 713 |
| Phase 5 | relational | 800 | 3 | 4 |
| | null | 0 | 729 | 697 |
| | no verdict | 0 | 168 | 199 |

**Beside it, the same replicates at α = 0.05.**

| | (ii) | (iii) | (v) |
|---|---|---|---|
| Test A and Phase 5 both reject | 795 | 38 | 5 |
| Test A alone | 0 | 851 | 37 |
| Phase 5 alone | 5 | 2 | 39 |
| neither | 0 | 9 | 819 |

**Checks.**
- A separate script, reading the raw records without the project's code, gives the same counts at α = 0.05 and the same clean rejections of Test A.
- At α = 0.05 the counts are those of the controls whose replicates these are: (ii) at ρ_w and (v) at ρ_w in the entry of 2026-12-16 above, and (iii) at s = 1.0157 in the fifth entry of 2026-12-18.

**Limits.**
- **What is taken as given.** Test D is robust, and the §6.8.6 gate is survived on a rejection. Outcome 5's anomalies are absent. Phase 5 is read by its central joint test alone, and Tests A to C on the central window alone, without the period rule.
- **One size each.** Each generator is drawn at one magnitude.
- **Test C's p** is read against the 800 null replicates, not against its own permutations.
- **Synthetic data only.** None of this is a statement about the archive.

**Decides.** Nothing. It is reported beside the routings at α = 0.05. Outcomes 1, 4, 6 and 8 left the confirmatory set when §6.8.2's Phase-5 arm failed (amendment 2026-12-18, second entry), and this does not bring them back.
