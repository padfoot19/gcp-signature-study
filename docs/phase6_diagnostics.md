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
