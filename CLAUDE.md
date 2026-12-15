# CLAUDE.md

Project-specific context for Claude Code working on the **GCP Signature Reanalysis** project. Read at the start of every session.

---

## This repository holds Study 1 only

Study 2's code and own documents were split out on 2026-12-15 and stay in the private, undivided
repository. Where this file names `gcpsig.study2`, `proposal_study2.tex` or a `docs/study2_*` file,
that is where it is. Nothing here may import Study 2.

Every commit hash changed in the split. One written before it, in any document, job file or commit
message, is looked up in `docs/commit_map.tsv`.

---

## What this project is

A signature-method reanalysis of the Global Consciousness Project (GCP) data archive (1998–2015), using **truncated path signatures**, signature-MMD two-sample testing, level-by-level MMD decomposition, and unsupervised anomaly detection.

The full specification is in `docs/proposal_v2.pdf`. The pre-registered protocol is in `docs/pre_registration.md`. Both are binding. Where they conflict, the pre-registration wins — it is a tightening of the proposal.

## Compute model

**Compute is chosen for the most accurate, robust result, and is bounded only by the compute access NUS provides — there is no laptop, portability, or hardware constraint on either study.** Where a more accurate method costs more (finer permutation, untruncated kernels, more configurations, GPU signature computation), provision the compute; never trade the result down to fit a smaller machine.

- **Study 1 (retrospective GCP reanalysis)** uses truncated-signature MMD (Chevyrev & Oberhauser 2022) on its methodological merits — a mature, statistic-free, geometry-aware nonparametric two-sample test that answers the analytical-flexibility critiques — not because of any hardware target. Its locked test spec (iisignature, truncated depths) is a *method* choice; the untruncated PDE-kernel variant is used where it sharpens the result.
- **Study 2 (exploratory GDELT reanalysis)** runs at scale on institutional cluster + GPU. `proposal_study2.tex` §Compute + Appendix D size the current NUS provisioning (~10,000 CPU-hr + ~1,000 GPU-hr; the ~385k-bin signatures, dimension 1364, precomputed once on the GPU and reused across the sweep; brute-force full sweep benched at 14,000–85,000 CPU-hr). GPU/CUDA is first-class. Acquisition already runs on NUS HPC (the GDELT pull; `scripts/hpc/`).

Determinism is retained as engineering hygiene, not as a portability claim: one seed (`gcpsig.config.RNG_SEED`), a pinned environment, and recorded compute provenance make a result re-derivable *in the same environment* — needed for the permutation tests to mean anything, and never traded against accuracy. The pre-registration discipline (below, and `docs/study2_unblinding_discipline.md`) is about determinism and disclosure, independent of what hardware runs it.

## What makes this project methodologically sensitive

This is not a typical ML project. The scientific claim being investigated has been challenged on grounds of analytical flexibility — event-window selection, post-hoc event curation, experimenter-linked selection effects, cumulative Stouffer Z inflation, and the XOR-cancellation critique (Bancel 2017). Our methodological pitch is that signature methods sidestep these concerns by being statistic-free, geometry-aware, and label-independent in the unsupervised phase. The codebase must reflect that discipline.

Concretely:

- **No analytical flexibility after pre-registration is locked.** All hyperparameters — signature truncation depths L ∈ {4, 5, 6}, φ-scaling grid, permutation count B = 10,000, window sizes, decision thresholds — live in `configs/registered.yaml` (written at §9 calibration and committed as the calibration commit K, after the OSF registration commit R and before any main-set file is read, with K's hash filed on OSF — the pre-registration's Lock-in clause, amendment 2026-11-13, third entry; **absent pre-lock by design**, so pre-lock the values are read from the pre-registration/Appendix A). They are not modified ad hoc.
- **Amendments are a documented process.** If the pre-registered protocol must change, an entry goes in `docs/amendments.md` with date, reason, and the exact modification, **before** any new run on the real archive.
- **Blinding is structural, not conventional.** Modules under `src/gcpsig/anomaly/` must not have any import path that reaches the event registry, except the one enrichment step (`enrichment.py`) where labels enter (§3.2, §6.6), and that module's score-field half reads no event. Pytest tests enforce all of it — do not work around it.
- **Pseudorandom control comes first.** All new analysis code is exercised on synthetic data first. The GCP's own algorithmic pseudorandom dataset no longer exists (GCP's reply of 2026-11-10), so §6.8.1's pseudorandom control runs on a clone the project builds by GCP's published construction (`gcpsig.controls.pseudorandom_clone`) from the archive's tuning-set files, after registration and before any main-set run (`docs/amendments.md` 2026-11-10, fifth entry). Real-archive runs of Phases 3–5 are gated on Phase 6 calibration passing on synthetic data and on that clone.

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
2. Apply φ-scaling to the truncated signature: weight signature level n by φ_n. The scaling parameter c is selected from a synthetic-injection calibration grid **c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}** at §9 calibration, on synthetic data at the main set's size (§6.8.7's synthetic main-set replication, which reads no archive file), prior to any real-archive analysis. The selected c is locked into `configs/registered.yaml` before unblinding.

   > *History (2026-08-12):* this line read `c ∈ {1.0, 1.5, 2.0, 3.0}` — the **pre-amendment** grid — for a month after `docs/amendments.md` (2026-07-11) extended it below 1. The extension is not cosmetic: under the sub-path construction the informative coordinates sit at levels 2/4, and mild down-weighting of the top levels measurably recovers pooled power (0.40 → 0.80 at τ_s = 5). The code has always agreed with the amendment — `LOCKED_PHI_C_GRID` in `paths/signature.py:72`, `PHI_C_GRID` in `study2/gdelt/sweep/phi.py:104`, both pinned by `tests/paths/test_phi_c_grid.py`. Only this file was stale, and that staleness had already caused one real failure: Study 2's grid was once silently copied from these superseded values and, in the project's own words, "failed confidently, not loudly". A binding document that disagrees with its own amendment is a defect with a track record — see `docs/test_provenance_audit.md` §5.
   >
   > *History (2026-11-21):* this line read "on the tuning set". Since the anchor amendment of 2026-07-10, c and the §9.2 threshold have been calibrated on synthetic data at the main set's size and fitted to no archive data. The tuning set's files are read by the null controls of §6.8.1 and §6.8.2, and §9.4's battery calibration moved off it to synthetic data at the main set's geometry the same day (`docs/amendments.md` 2026-11-21, first and second entries).
3. MMD test statistic: standard unbiased estimator on the φ-weighted truncated signature as a finite-dimensional feature vector. Both linear and RBF (σ from median heuristic) inner-product kernels are computed; the linear-kernel result is the headline, the RBF result is the robustness check.
4. Null calibration: **B = 10,000 permutations**.
5. Level-by-level decomposition (Test B) is computed at the same truncation depths and reports the relative MMD² contribution from each level n ∈ {1, ..., L}.
6. The **L = 5** result is the headline; L = 4 and L = 6 are reported as robustness checks.

Reporting all three depths addresses the reviewer concern that the result depends on a specific truncation choice.

## Library hierarchy

> **Scope:** this hierarchy is **Study 1's** (iisignature-primary, truncated). **Study 2** follows `proposal_study2.tex` §Compute — signatures are precomputed once on the **GPU (pySigLib / CUDA)** and reused across the sweep, so the GPU signature libraries listed as "optional/supplementary" below are **first-class for Study 2**.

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

A cross-library check runs in CI as a **secondary** guard — `tests/paths/test_cross_library.py`, installed via the `crosslib` extra and its own CI job. iisignature is the reference where the two disagree. It is secondary because two libraries implementing the same recursion can share a misreading of a convention, so agreement alone would confirm nothing; the identities above remain the primary validation. What it does cover is the one hazard they cannot see: **Study 1 computes `d = 4, L = 5` signatures on the CPU via iisignature and Study 2 computes the same frozen configuration on the GPU via pySigLib**, so a word-ordering or level-0 disagreement would silently split the two studies. The check is guarded against becoming vacuous — a `TestCheckHasPower` case fails if the tolerance is widened enough to stop catching a reordering.

> *History (2026-08-04):* this line previously claimed such a check ran in CI. It never did — no comparison test existed and there was no CI at all. Both are now true; the sentence was made accurate before it was made true again.

## Code conventions

- **Python 3.11+.** The floor was 3.10 until 2026-08-04, when CI's advisory job showed the claim was false: `ProcessPoolExecutor(max_tasks_per_child=…)` in the staged reducer is 3.11-only and fails 16 tests on 3.10, while three `type: ignore[call-overload]` comments had been silencing the same fact for mypy. Raising the floor changed no installed version. Study 1's locked method (truncated sig-MMD via iisignature) runs on CPU; Study 2 uses GPU at scale (`proposal_study2.tex` §Compute). Compute is provisioned for accuracy, not constrained to any target machine.
- **Type hints everywhere;** `mypy --strict` in CI.
- **Formatting:** `ruff format` and `ruff check --fix`. No exceptions.
- **Docstrings:** NumPy style. Functions implementing a published method include a `References` section citing the source (e.g. Chevyrev & Oberhauser 2022 in the MMD module, Alden et al. 2025 for φ-scaling, Morrill et al. 2021 for lead-lag).
- **Tests** mirror the `src/gcpsig/` layout. Every public function has a smoke test; every signature/MMD function has a numerical correctness test against an analytical reference or a mathematical identity. **Read `docs/testing_instructions.md` before writing tests** — it is the distilled pitfall list from the 2026-08 audit, and every rule in it names the incident that earned it. The short version: name your oracle before you write the assertion, make sure the test's *name* has an assertion that makes it true, never let a test's reference computation read the output it is checking, and **test every guard through its real entry point, not just the validator directly** — mutate the *call site* to check, because a guard nothing calls is decoration and a green suite cannot tell the difference (§2.5; it happened twice in one review round). And a pattern that scans a real document must be exercised **against that document**, not against the single-line fixture you wrote in the shape the pattern expects — §2.8, also twice, also on the same file.
- **An exception's type is behaviour; its message text is not.** Assert the type — a caller can branch on it, and a guard that raises the wrong class is a real defect. Do not assert message wording with `pytest.raises(..., match=...)` merely to close a mutant: that pins prose and turns every clarifying reword into a failure. Three independent reviewers converged on this line during the 2026-08 mutation audit before it was written down (`docs/test_provenance_audit.md` §11.4). It has a cost worth naming: our diagnostics are usually far better than a mutant's, and this rule declines to defend that in tests. If a message genuinely carries contract — a value a caller *parses*, not prose a human reads — promote it to a typed field rather than pinning the string.
- **One reproducibility seed.** `gcpsig.config.RNG_SEED` is the single source of truth. All randomness — permutation tests, train/test splits, window sampling, anomaly-scan bootstrap — flows through it. The one exception, by the owner's decision (amendment 2026-10-08): a dated measurement recorded in `docs/*_diagnostics.md` carries its own seed, fixed in code before any replicate and recorded with the result.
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
| Test fixtures | `tests/fixtures/` — small synthetic arrays only, with **one named exception** (below) |

When notebook code starts being reused, refactor it into `src/gcpsig/` before the next merge. Notebook code does not become library code by copy-paste.

### The one real-data fixture

`tests/fixtures/basketdata-1998-08-21.csv` **is genuine GCP archive data** — 2.3 MB, 86,409 rows, real 1998-08-21 timestamps, four eggs reporting. It has been in the repository since the initial scaffold (`aac943c`, 2026-05-04) and is read by `tests/conftest.py`, the Phase-1 parser/pipeline tests, and the pseudorandom clone generator's tests (`tests/controls/test_pseudorandom_clone.py`, since 2026-11-11; what the generator takes from the file is recorded in `docs/freeze_provenance.md` §3).

It is kept, deliberately, because **the thing it validates cannot be validated synthetically**: it checks the parser against the real CSV format documented at `global-mind.org/basket_CSV_v2.html`. A synthetic equivalent would be generated by our own understanding of that format, so it could only ever confirm that the parser agrees with the writer — it could not catch a format we had misread. That is the one job real bytes do here.

Why it does not compromise the pre-registration claims (argued in full, with its limits, in `docs/freeze_provenance.md` §3 — read that before making any blinding claim in a write-up):

- **Study 2 is untouched.** Its analysed span is 2015-02-19 → 2026-04-03; a 1998 file lies outside it entirely and contributes no bin, no signature, no RNG value.
- **For Study 1 it is one day in roughly ten thousand**, used for format validation. It cannot indicate where an effect sits, and the Phase-1 gate it serves — reproducing the published Stouffer Z = 7.31 — is a whole-archive check that no single day could satisfy.

The scope is exactly this file. Any *other* real GCP data stays out of the repository, and extending the exception requires the same treatment this one got: named, justified in writing, and reconciled across `CLAUDE.md` and `docs/freeze_provenance.md` together.

`configs/rotten_eggs_source.txt` is not a second exception. It is GCP's published error list, egg IDs and date ranges with no trial value in it, the same class of document as the event registry's override table; `docs/freeze_provenance.md` §3 records it (2026-11-05).

## Do-not list

- **Do not** modify pre-registered hyperparameters in `configs/registered.yaml` without an amendment entry.
- **Do not** let a decision cut move as a side effect of the measurement that exercised it. §9 calibration is licensed to *set* the §7.6 level-share cuts and the §9.1 gates on synthetic injections — and that same licence is the one that could be abused. In the log, a cut that moved because a run made its margin uncomfortable is indistinguishable from a cut chosen after seeing the answer; the diff cannot show motive. **Measuring a cut and re-cutting it are two acts**, and the second is separately dated and argued in `docs/amendments.md`. When a margin does look wrong, **diagnose the mechanism before moving the number** — the fix often is not the number. Refused on this basis twice, both disclosed and left as decisions of their own: §9.1's Type-I sitting at exactly 0.0500, passing `≤ 0.05` by one rejection in 2,000 (2026-08-24 — the permutation test is super-uniform, so replicates cannot resolve it and it sits on the boundary by construction); and §7.6's correlational level-5 share crossing its own ≲ 0.15 conjunct in the tail (2026-08-26). **That second one is the worked example of why the rule pays.** Shares are a ratio, so the crossing could have been a near-zero *denominator*; the plausible fix was a guard on the total. The diagnosis (2026-09-01, job 994645) settled it the other way — Spearman(total, share) = **+0.272**, where the denominator story predicts a strong *negative*, against **+0.779** for the numerator — so the guard would have been the wrong fix, adopted confidently. The same run showed the cut as written costs 2% abstention and **zero** misclassification in 800 replicates, and that widening level 5 buys the same 99.25% at ≲ 0.20 as at ≲ 0.30, because the residual failures are on the *other* conjunct. Diagnosing first changed the answer, not just the paperwork.
- **Do not** import event labels into `src/gcpsig/anomaly/` modules other than the enrichment step (`enrichment.py`), nor into its score-field half. The blinding tests will fail; the analysis is invalidated.
- **Do not** use B < 10,000 for any pre-registered permutation test. (B = 1,000 is fine in unit tests; mark the test accordingly.) An exact enumeration of a complete finite null group satisfies the rule — it has no resampling error for B to bound (`docs/amendments.md` 2026-09-25, fifth entry: Phase 4's 5,478 whole-day shifts).
- **Do not** commit raw GCP data, processed parquet files, results, or any contents of `data/` or `results/` — with the **single, closed** exception of `tests/fixtures/basketdata-1998-08-21.csv` (see "The one real-data fixture" below). Do not add a second one; a carve-out that grows is not a carve-out.
- **Do not** run Phases 3–5 on the real archive before Phase 6 calibration on the pseudorandom control (§6.8.1, on the project's clone) passes.
- **Do not** silently change a function's signature or output shape without updating the corresponding test.
- **Do not** silently swap **Study 1's** locked signature backend — its pre-registered test spec is truncated-signature MMD via iisignature; a GPU/PDE-kernel variant lives in a clearly marked separate supplementary module and is reported separately. **Study 2 is GPU-provisioned by design** (`proposal_study2.tex` §Compute) — GPU/CUDA signature computation (e.g. pySigLib) is first-class there, not supplementary.
- **Do not** add new dependencies without updating `pyproject.toml` and noting the rationale in the PR description.
- **Do not** edit a `docs/*.tex` without rebuilding its `.pdf` in the same commit and refreshing the reading copy in `Downloads/files` (see "Building the LaTeX documents"). Both committed proposal PDFs went stale exactly this way. Likewise, do not commit an edit to `docs/pre_registration.md` or `docs/amendments.md` without refreshing its reading copy there.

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

> **Status (pre-lock):** the `just` recipes and `configs/registered.yaml` below describe the intended §9-lock-time single-command reproduction interface. The `justfile` and `registered.yaml` are materialised at the §9 calibration, after OSF registration (`registered.yaml` is the calibration commit K), and are **not present pre-lock** — treat this block as the target interface, not a description of what runs today.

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

These Study-1 recipes run on a single machine; total wall-clock for `just reproduce-all` is on the order of hours to a small number of days. Study 2's pipeline runs at scale on institutional cluster + GPU (`proposal_study2.tex` §Compute) and has its own reproduction interface.

## Building the LaTeX documents

`docs/proposal_v2.tex`, `docs/proposal_study2.tex` and `docs/route_c_report.tex` are built **locally**, with `latexmk -pdf`. Do not hand-copy them into Overleaf: that round-trip is what let both committed PDFs fall behind their sources (`proposal_v2.pdf` was missing two recorded amendments; `proposal_study2.pdf` was 30 pages against a 39-page source). Toolchain, package list and the measured Overleaf-equivalence result are in `docs/latex_toolchain_diagnostics.md`.

Two rules, both because a document that disagrees with its own source is the defect class this project already has a track record with:

1. **Rebuild the PDF in the same commit as the `.tex` edit.** The `.pdf` is tracked; a source change that leaves it stale is not a finished change. Check the final pass is clean — no `??` (unresolved `\ref`) and no `[?]` (unresolved `\cite`) in the built PDF; undefined-reference warnings in *earlier* passes are normal and are resolved by latexmk's rerun.
2. **Refresh the reading copy.** On the local WSL workstation all four tracked PDFs — both proposals, `route_c_report.pdf` (tracked 2026-08-24, when its superseding addendum made the built copy worth committing) and `review_coverage.pdf` (tracked 2026-08-27; it had been living *only* in the reading directory, untracked and already stale against its own `.tex` — regenerate it when a review round completes, per `docs/review_process.md` §5b) — are mirrored at `C:\Users\ASUS\Downloads\files` (`/mnt/c/Users/ASUS/Downloads/files` from WSL) for reading outside the repo. Any agent that rebuilds a PDF must copy it there in the same session and verify the md5 against the committed blob. A stale reading copy is the same defect as a stale committed PDF, moved one directory over — and it is the copy that actually gets read. Skip only where that path does not exist (e.g. the HPC clone); do not create it there.

   **The two binding Markdown documents are mirrored too:** `docs/pre_registration.md` and `docs/amendments.md` sit in the same directory, and any agent that commits an edit to either must copy it there in the same session and verify the md5 against the committed blob, exactly as for the PDFs. *(Added 2026-09-26 at the project lead's instruction. Both copies had been left at 2026-09-18 while 23 commits amended the protocol under them — every 2026-09-25 entry and both of 2026-09-26's — so the copies being read described a Phase-4 test that no longer existed.)* The other Markdown files in that directory are not under this rule.

## Reference documents

- `docs/testing_instructions.md` — **read before writing tests.** The pitfall list from the 2026-08 test-provenance audit, each rule tied to the incident and measurement that produced it: assertions that cannot fail, saturated fixtures, guards tested through the validator rather than the path that calls them, self-consistency mistaken for conformance, transcription tests that miss a construction's purpose, goldens that detect change rather than wrongness, and the numerical traps that cost real time here. The largest single finding — a control gating Phases 3–5 whose verdict no test ever read, despite the control separating clean from broken by 562× — is the worked example in §2.1.
- `docs/test_provenance_audit.md` — the audit itself, and the evidence behind the above: oracle provenance for every test (§2), the mutation campaign and survivor adjudication (§10–11), spec conformance against the cited literature (§12), and two rounds of adversarial bug injection (§13). Read this when you need the measurement; read `testing_instructions.md` when you need the rule.
- `docs/finding_taxonomy.md` — **read before triaging review findings.** Classifies findings by the one property that decides whether review can end: **the size of the pool they are drawn from.** E1 (protocol) is finite and frozen by pre-registration, so it converges and is countable; E3 (robustness) and E4 (verification) are drawn from the input space and the test suite, so they never will — and neither threatens a reported number. Counting them together is what made five weeks of hardening look like five weeks of discovering the science was broken. The remaining E1 surface is **0 commitment-bearing pre-registration sections: every one is reconciled** (5 until §1.3 and §2–§2.3 were reconciled together on 2026-10-08, with one E1 the owner decided; 8 until §3.2, §3.3 and §3.4 were, the same day, with one; 10 until §5.2 and §5.3 were, the same day, with two; 13 until §4.1, §4.2 and §4.4 were, the same day, with six; 15 until §9.3 and §9.4 were, the same day, with two; 16 until §8 was, the same day, with one; 18 until §13 and the Lock-in clause were, the same day, with one; 20 until §12 and §12.1 were, the same day, with one; 21 until §11 was reconciled the same day, with two E1s the owner decided; 22 until §10 was reconciled the same day, with none; 23 until §7.8 was reconciled on 2026-10-07, with one E1 the owner decided; 24 until §7.5 was reconciled the same day, with none; 25 until §7.1 was reconciled the same day, with one E1 the owner decided; 26 until §6.5 was reconciled the same day, with one finding the owner decided; 27 until §6.2 was reconciled the same day, with none; 28 until §6.4 was reconciled the same day, with two E1s the owner decided; 29 until §6.1 was reconciled the same day, with none; 30 until §6.8.7 was reconciled the same day, with one E1 the owner decided; 31 until §6.8 was reconciled the same day, with one; 32 until §6.6 was reconciled the same day, with none; 33 until §7.6 was reconciled on 2026-10-06, with two E1s the owner decided; 43 before §6.9 was reconciled on 2026-09-01, and 30 before an audit found that count 43% too low), pinned by `E1_SURFACE_CEILING` and CI-gated so it only shrinks. **It went 33 → 35, then 35 → 34, then 34 → 33 across 2026-09-08.** The first move is a third correction to the count rather than protocol growth: the classification universe was *numbered* headings, so `## Appendix A — Locked Hyperparameter Table` (40+ pre-committed values, and the table an implementer actually transcribes) and `## Lock-in clause` sat outside the denominator entirely — neither classifiable nor countable, while a future `## 14.` would have failed loudly. Raising the ceiling costs an argument by design; the argument is in the registry's `e1_surface` block. The second move is *work*: Appendix A was reconciled row by row the same day, all 72 rows against the sections they cite, and the 72nd found an amendment cascade that had stopped three sections short (`docs/amendments.md` 2026-09-08). Measured trend: E1 per round **4 → 1 → 1 → 0 → 0 → 1 → 3 → 3**. The trend is not monotone and was never claimed to be: the trailing rounds are the informative ones, because the 1 and the 3 both came from reconciling protocol sections **for the first time** — §6.2/§10, then §6.9's ten — while the zeros were rounds over already-reconciled sections. The trailing **3** is `network/` opening §6.7 — the primary object of a primary phase, which had **zero** registry entries of any status when the round began and finished with seven. Its three E1s are all coverage- or estimator-under-specification: one closed by amendment the same day, two open and deferred to §9. **E1 tracks the burn-down, not the review calendar** (`docs/finding_census_2026-08.md`, `docs/alternatives_review_2026-09-01.md`). Expect ≈0.3 E1 per newly-reconciled section, and expect a round that opens many to score high.
- `docs/review_process.md` — **read before running a code-review round.** How a round is run and why each rule exists. **Restructured 2026-09-07: no review branches and no generic `/code-review max` pass. Restructured again 2026-12-07, at the owner's request: lenses run in two parallel waves** — wave 1's six lenses together on a frozen commit S0, then, after their fixes merge, fix-review (`review-fix-diff`, reading the round's own fix diff) and test-vacuity, then the line-by-line lens last. Up to three disjoint surfaces are open at once, with **at most 12 agents in all** (owner, 2026-12-07). The orchestrator re-runs every E1 and every `number` or `verdict` finding; a verifier agent reproduces `record` findings; `none`-stake findings are logged, not chased. Serial order's four reasons are kept in that document, each beside what now does its job. A round is an explicit file list at a named commit on `main`, budgeted at ~3,000–3,500 lines. Also: which agents fire on which precondition (`.claude/agents/review-*.md`, computed *before* spending anything — two of the eight did not fire on `audit/`); the `[M]`/`[V]`/`[A]` verification tiers; the mandatory `Dependents checked:` field on any finding proposing a deletion, which is the shape both wrong findings of the 2026-08 round shared; and the standing blind spots (the ungated ledgers, and the 8 unreconciled pre-registration sections, none of which carries a commitment).
- `docs/commitment_registry.yaml` — every pre-committed protocol item mapped to the code that implements, exercises and *composes* it. CI-gated by `tests/audit/test_commitment_registry.py`. **Add an entry when a commitment is made, not when it is built**; `absent` entries are the backlog. The gate fails on false claims, never on honest, annotated absence. Its `coverage.section_scope` block is machine-checked too: every numbered pre-registration section must be classified `reconciled` or `unreconciled`, so a section added later cannot silently escape the registry's own scope statement.
- `docs/optimization_ledger.md` — every performance change to code computing pre-committed quantities, with its **claim class** (byte-identical / ≤ULP / accepted-risk), the evidence, and the *scale* that evidence was gathered at. **Add a row when a performance change lands** — and a row to *Declined* when one is offered and refused, with the number that refused it. A change that provably cannot alter output cannot have been steered toward an answer, but only if that is verified and collected in one place. **Price an optimisation before implementing it** (saving × occurrences × unit cost): this project has no efficiency pressure, so a change that buys cents is not worth any risk to exactness — and check byte-identity of *every* output it touches, not the headline one. **An algebraic identity is not a numerical one:** a reformulation exact in ℝ can lose most of its digits in float64, and `‖a‖² + ‖b‖² − 2⟨a,b⟩` has cost this project twice — a true `0` returned as `+inf` in the Phase-4 hoist, and 1.7e-11 against 6e-15 agreement in the RBF Gram hoist. Derive the claim class from a measurement at production scale, never from the algebra.
- `docs/freeze_provenance.md` — evidence record for *what was fixed before the outcome data could be seen* (the GCP archive was unavailable from the repository's start to at least 2026-05-22: a 404 on 2026-05-06, then GCP's director's written word. Its daily files were found served again on 2026-11-07, so after 2026-05-22 the record shows the outcome was not read, not that it could not be), its stated limits, and the one disclosed real-data fixture. Read before making any blinding / pre-registration claim in a write-up.
- `docs/conceptual_model_notes.md` — **interpretive, binding on nothing.** The mental models of what the hypothesis says is happening — currently the project lead's LED-table / collimated-photodetector picture and its paramagnet-versus-ferromagnet reading (2026-09-17) — with each picture's falsifiable predictions and the test that would refute each. It is kept because these discussions were living only in chat transcripts, and because this one produced real protocol work: the sign-flip parity, §7.6's directional rebuild and its persistence conjunct, and §7.8-C2's lag reading all started here. Read it for *why* a rule has the shape it does; read `pre_registration.md` and `amendments.md` for what the rule **is**.
- `docs/proposal_v2.pdf` — research proposal, binding specification.
- `docs/pre_registration.md` — pre-registered analytical protocol (OSF mirror).
- `docs/amendments.md` — log of post-registration changes with date, reason, and modification. **Every entry's "Sections affected" field must either name the binding proposal (`proposal_v2.tex` / `proposal_study2.tex`) explicitly, or state that there is no cascade.** CI-gated by `tests/audit/test_amendment_cascade.py`, which also checks that any `§N.M` an entry attributes to `proposal_v2.tex` exists there, and that any text it quotes from a named section is actually in that section. The rule exists because a 2026-07-08 entry recorded a cascade as discharged while citing the wrong section; the claim stopped anyone looking again for five weeks. Entries predating the rule are pinned in `GRANDFATHERED` — that list only ever shrinks.

  **An amendment has a second cascade, into the *measurements*.** Every entry dated 2026-08-19 or later also carries a **"Measurements affected"** field naming each dated `docs/*_diagnostics.md` entry the change disturbs, with a disposition — `re-run`, `re-measured`, `unaffected`, `superseded`, `unmeasured`, or `basis` — or stating there are none. CI-gated by `tests/audit/test_measurement_cascade.py`, which validates that each date resolves to a real entry in that file, that each measurement carries its own verdict, and that **any dated diagnostics entry cited anywhere in the amendment appears in the field** — prose is where the failure hid. A change to a *construction* silently invalidates every number already recorded under the old one, and those numbers stay on the page reading as current. **`unmeasured` passes, deliberately:** a conclusion whose harness was amended underneath it is neither still-true nor refuted, and a gate accepting only `re-run` and `unaffected` would push you to claim the second when the truth is the fourth. The rule exists because the 2026-08-19 §5.1 amendment disturbed at least three recorded results, named one of them and called it "independent of this entry" — false — and none was re-run for six days. Entries in range whose cascade nobody has analysed are pinned in `PINNED`, each with what is owed written out; that list is the backlog and only ever shrinks.
- `docs/preregistration_design_notes.md` — pre-lock decision log for `pre_registration.md`: decisions made under uncertainty and reasoning for under-specified points while the protocol is in DRAFT status (pre-OSF-lock). Analogous to `phase{N}_diagnostics.md` for implementation phases. Post-lock changes go to `docs/amendments.md` per §13, not here.
- GCP raw archive — `https://global-mind.org/extract.html` (GPL-licensed). The project's live host is `global-mind.org`; `noosphere.princeton.edu` is a legacy name that no longer resolves. As of 2026-11-07 the daily files at `data/eggsummary/<year>/basketdata-<date>.csv.gz` are served again: 9,679 days, 33.3 GB, with 429 of 1998-08-01 to 2026-04-03 missing. The wget manifests are gone except 2018's. The old extract form's CGI (`eggdatareq.pl`) answers 500, and a new form, dated 2026-08-02, posts to `eggdatareq.py` (`docs/phase1_diagnostics.md` 2026-11-07, `docs/freeze_provenance.md` §2). **Fetching a day before lock-in is RNG contact**, even for a test.

## Project values

**The one value that overrides any individual result is the accuracy and robustness of the result** — the most defensible answer the data and method support. Provision whatever compute NUS can supply to reach it; never trade it down for portability, convenience, or a smaller machine. There is no laptop-reproducibility goal, in either study.

Two integrity rules keep that honest, and are non-negotiable:

1. **Pre-registration discipline.** A sceptical reader should be able to tell, line by line, which decisions were locked before unblinding and which are post-hoc discussion.
2. **Honest reporting of negative or inconclusive results.** Per proposal §7.3, "inconclusive" is a valid outcome and is reported as such — not massaged into a rejection or a null.

These are the standards the project is held to. Code that compromises accuracy, or either rule, is wrong regardless of whether it runs.
