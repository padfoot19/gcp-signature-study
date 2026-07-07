# CLAUDE.md

Project-specific context for Claude Code working on the **GCP Signature Reanalysis** project. Read at the start of every session.

---

## What this project is

A signature-method reanalysis of the Global Consciousness Project (GCP) data archive (1998–2015), using **truncated path signatures**, signature-MMD two-sample testing, level-by-level MMD decomposition, and unsupervised anomaly detection.

The full specification is in `docs/proposal_v2.pdf`. The pre-registered protocol is in `docs/pre_registration.md`. Both are binding. Where they conflict, the pre-registration wins — it is a tightening of the proposal.

## Compute model

**This project runs entirely on a single laptop CPU.** No GPU, no HPC cluster, no cloud rental.

This is a deliberate methodological choice, not a workaround. Truncated-signature MMD is a well-established nonparametric two-sample test on path space (Chevyrev & Oberhauser 2022) and addresses every sceptical objection the proposal targets. Restricting to truncated signatures buys substantial reproducibility — anyone with a laptop and Python can replicate the entire analysis without GPU drivers or cluster access. For a project whose central claim is *independent verification*, that reproducibility is a feature, not a compromise.

If a reviewer or collaborator wants the untruncated PDE-kernel variant later, it can be added as a clearly marked supplementary analysis. The primary protocol does not depend on it.

## What makes this project methodologically sensitive

This is not a typical ML project. The scientific claim being investigated has been challenged on grounds of analytical flexibility — event-window selection, post-hoc event curation, experimenter-linked selection effects, cumulative Stouffer Z inflation, and the XOR-cancellation critique (Bancel 2017). Our methodological pitch is that signature methods sidestep these concerns by being statistic-free, geometry-aware, and label-independent in the unsupervised phase. The codebase must reflect that discipline.

Concretely:

- **No analytical flexibility after pre-registration is locked.** All hyperparameters — signature truncation depths L ∈ {4, 5, 6}, φ-scaling grid, permutation count B = 10,000, window sizes, decision thresholds — live in `configs/registered.yaml` (written at §9 tuning-set calibration and committed at OSF lock-in; **absent pre-lock by design**, so pre-lock the values are read from the pre-registration/Appendix A). They are not modified ad hoc.
- **Amendments are a documented process.** If the pre-registered protocol must change, an entry goes in `docs/amendments.md` with date, reason, and the exact modification, **before** any new run on the real archive.
- **Blinding is structural, not conventional.** Modules under `src/gcpsig/anomaly/` must not have any import path that reaches the event registry. A pytest test enforces this — do not work around it.
- **Pseudorandom control comes first.** All new analysis code is exercised on the GCP's algorithmic pseudorandom dataset first. Real-archive runs of Phases 3–5 are gated on Phase 6 calibration passing on synthetic / pseudorandom data.

## Phase structure (work proceeds in order)

| Phase | Module | Gate to next |
|-------|--------|--------------|
| 1. Acquisition & QA | `gcpsig.acquisition` | Reproduce GCP's published Stouffer Z = 7.31 on cleaned data |
| 2. Path construction | `gcpsig.paths` | Brownian level-1 & level-2 signature checks match analytical reference |
| 3. Supervised tests A–E | `gcpsig.supervised` | Phase 6 sig-MMD calibration passes on synthetic |
| 4. Unsupervised anomaly scan | `gcpsig.anomaly` | Phase 6 anomaly-scan calibration (block bootstrap) passes |
| 5. Cross-egg network correlation | `gcpsig.network` | Phase 6 matrix-level MMD calibration passes |
| 6. Controls & validation | `gcpsig.controls` | Runs first on synthetic; gates all real-data analyses |

Per proposal §7.5, a phase that fails its calibration is either demoted to exploratory supplementary analysis or amended via the pre-registration amendment process. Both paths are documented; neither is silently skipped.

## Test specification (locked in pre-registration)

The primary test statistic is the **truncated signature MMD with permutation calibration**:

1. Compute the truncated signature S^{≤L}(X) for each path X at depths **L ∈ {4, 5, 6}**.
2. Apply φ-scaling to the truncated signature: weight signature level n by φ_n. The scaling parameter c is selected from a synthetic-injection calibration grid c ∈ {1.0, 1.5, 2.0, 3.0} on the tuning set, prior to any real-archive analysis. The selected c is locked into `configs/registered.yaml` before unblinding.
3. MMD test statistic: standard unbiased estimator on the φ-weighted truncated signature as a finite-dimensional feature vector. Both linear and RBF (σ from median heuristic) inner-product kernels are computed; the linear-kernel result is the headline, the RBF result is the robustness check.
4. Null calibration: **B = 10,000 permutations**.
5. Level-by-level decomposition (Test B) is computed at the same truncation depths and reports the relative MMD² contribution from each level n ∈ {1, ..., L}.
6. The **L = 5** result is the headline; L = 4 and L = 6 are reported as robustness checks.

Reporting all three depths addresses the reviewer concern that the result depends on a specific truncation choice.

## Library hierarchy

| Library | Role |
|---------|------|
| **iisignature** | **Primary.** All signature computation goes through here. Mature C extension, CPU-only, stable. |
| **NumPy / SciPy** | MMD computation, permutation tests, kernel matrices on finite-dimensional features. |
| **scikit-learn** | Test C logistic regression, nested cross-validation, RBF kernel utilities. |
| **pandas / pyarrow** | Data layer; parquet for processed archive. |
| **Matplotlib / seaborn** | Visualization. |
| **pytest** | Test framework. |

Optional — install only if extending to a supplementary analysis later:

| Library | Role |
|---------|------|
| pySigLib | Faster signature computation. Optional cross-check on iisignature outputs. |
| sigkernel | PDE-based untruncated kernel; supplementary only. |
| KSig | Random Fourier Signature Features; supplementary only. |

**Cross-validation strategy.** Since iisignature is primary rather than a check on something else, validation is via mathematical identities and analytical references, not cross-library comparison:

- **Chen's identity:** S(X)_{s,t} = S(X)_{s,u} ⊗ S(X)_{u,t} for any s < u < t. Tested on the signature module.
- **Brownian reference:** for Brownian paths of duration T, level-1 expected signature is 0; level-2 diagonal terms equal T/2 in expectation; Lévy area follows Yor's distribution. Tested on synthetic samples.
- **Time-reversal:** signatures of reversed paths satisfy a known sign / permutation relation. Tested on synthetic.
- **Shuffle product identity:** S^I(X) · S^J(X) = Σ_{K ∈ I ⧢ J} S^K(X). Tested as an algebraic invariant.

If pySigLib is installed, an optional cross-library check runs in CI; iisignature is treated as the reference if they disagree.

## Code conventions

- **Python 3.10+.** No GPU, no CUDA dependency in the primary pipeline.
- **Type hints everywhere;** `mypy --strict` in CI.
- **Formatting:** `ruff format` and `ruff check --fix`. No exceptions.
- **Docstrings:** NumPy style. Functions implementing a published method include a `References` section citing the source (e.g. Chevyrev & Oberhauser 2022 in the MMD module, Alden et al. 2025 for φ-scaling, Morrill et al. 2021 for lead-lag).
- **Tests** mirror the `src/gcpsig/` layout. Every public function has a smoke test; every signature/MMD function has a numerical correctness test against an analytical reference or a mathematical identity.
- **One reproducibility seed.** `gcpsig.config.RNG_SEED` is the single source of truth. All randomness — permutation tests, train/test splits, window sampling, anomaly-scan bootstrap — flows through it.
- **Hyperparameters belong in `configs/`,** never inline. Code reads `configs/registered.yaml` at runtime.

## Where things go

| Concern | Location |
|---------|----------|
| Reusable analysis logic | `src/gcpsig/<phase>/` |
| Exploration & figures | `notebooks/` — never reusable logic |
| Locked hyperparameters | `configs/registered.yaml` |
| Exploratory hyperparameters | `configs/exploratory.yaml` (gitignored) |
| Synthetic / control data generation | `src/gcpsig/controls/` |
| Pre-registration documents | `docs/pre_registration.md`, `docs/amendments.md`, `docs/preregistration_design_notes.md` |
| Test fixtures | `tests/fixtures/` — small synthetic arrays only; never raw GCP data |

When notebook code starts being reused, refactor it into `src/gcpsig/` before the next merge. Notebook code does not become library code by copy-paste.

## Do-not list

- **Do not** modify pre-registered hyperparameters in `configs/registered.yaml` without an amendment entry.
- **Do not** import event labels into `src/gcpsig/anomaly/` modules. The blinding test will fail; the analysis is invalidated.
- **Do not** use B < 10,000 for any pre-registered permutation test. (B = 1,000 is fine in unit tests; mark the test accordingly.)
- **Do not** commit raw GCP data, processed parquet files, results, or any contents of `data/` or `results/`.
- **Do not** run Phases 3–5 on the real archive before Phase 6 calibration on the pseudorandom control passes.
- **Do not** silently change a function's signature or output shape without updating the corresponding test.
- **Do not** introduce GPU or CUDA dependencies in the primary pipeline. The locked protocol is laptop-CPU; if a supplementary analysis using PDE kernels is ever added, it lives in a clearly marked separate module and is reported separately.
- **Do not** add new dependencies without updating `pyproject.toml` and noting the rationale in the PR description.

## Working with this codebase

When asked to implement something:

1. Locate the relevant phase. Nearly every task maps to one of the six phases above.
2. Check `configs/registered.yaml` for any pre-registered parameters constraining the implementation.
3. Write tests against synthetic / pseudorandom data **first**.
4. Validate signature outputs against a mathematical identity (Chen, shuffle, time-reversal) or an analytical reference (Brownian).
5. Reference the proposal section in the docstring (e.g. `# Implements §5.1 Phase 3 Test A — truncated sig-MMD primary test`).

When debugging:

- Numerical mismatches between signature implementations → trust iisignature unless there's a specific documented reason not to.
- Permutation test giving non-uniform p-values under the null → this is a **calibration failure**, triggers proposal §7.5 contingencies, and goes in `docs/amendments.md`.
- Slow signature computation → check whether the path is over-resolved. The proposal already specifies downsampling; revisit `gcpsig.paths` resolution rather than reaching for a faster library.
- Memory pressure on the anomaly scan → stream signatures rather than holding the full feature matrix in memory; do not switch libraries.

## Common recipes

> **Status (pre-lock):** the `just` recipes and `configs/registered.yaml` below describe the intended §9-lock-time single-command reproduction interface. The `justfile` and `registered.yaml` are materialised at calibration / OSF lock-in and are **not present pre-lock** — treat this block as the target interface, not a description of what runs today.

```bash
# Reproduce GCP's published Stouffer Z = 7.31 (Phase 1 sanity check)
just reproduce-z

# Run the Phase 6 calibration suite on synthetic + pseudorandom data
just calibrate

# Phase 3 supervised tests under the locked config
just phase3 --config configs/registered.yaml

# Phase 4 unsupervised anomaly scan (blinded)
just phase4

# Phase 5 cross-egg network correlation
just phase5

# Full single-command reproduction (final deliverable per proposal §9)
just reproduce-all
```

All recipes run on a single laptop CPU. Total wall-clock for `just reproduce-all` is expected to be on the order of hours to a small number of days, not weeks.

## Reference documents

- `docs/proposal_v2.pdf` — research proposal, binding specification.
- `docs/pre_registration.md` — pre-registered analytical protocol (OSF mirror).
- `docs/amendments.md` — log of post-registration changes with date, reason, and modification.
- `docs/preregistration_design_notes.md` — pre-lock decision log for `pre_registration.md`: decisions made under uncertainty and reasoning for under-specified points while the protocol is in DRAFT status (pre-OSF-lock). Analogous to `phase{N}_diagnostics.md` for implementation phases. Post-lock changes go to `docs/amendments.md` per §13, not here.
- GCP raw archive — `https://noosphere.princeton.edu/extract.html` (GPL-licensed).

## Project values

Three things matter more than any individual result:

1. **Reproducibility.** A reader with a single command and a laptop should regenerate every figure and table.
2. **Pre-registration discipline.** A sceptical reader should be able to tell, line by line, which decisions were locked before unblinding and which are post-hoc discussion.
3. **Honest reporting of negative or inconclusive results.** Per proposal §7.3, "inconclusive" is a valid outcome and is reported as such — not massaged into a rejection or a null.

These are the standards the project is held to. Code that compromises any of them is wrong, regardless of whether it runs.
