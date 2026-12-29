# CLAUDE.md

Project-specific context for Claude Code working on the **GCP Signature Reanalysis** project. Read at the start of every session.

---

## This repository holds Study 1 only

Study 2's code and own documents were split out on 2026-12-15 and stay in a private repository. Some documents here still name `gcpsig.study2`, `proposal_study2.tex` or a `docs/study2_*` file: that is where it is. Nothing here may import Study 2.

Every commit hash changed in the split. One written before it, in any document, job file or commit message, is looked up in `docs/commit_map.tsv`.

## Where the study stands

**The registered analysis is finished and its results have been read.**

- **Registered** on OSF on 2026-12-16 (DOI 10.17605/OSF.IO/Z8UCJ). The header of `docs/pre_registration.md` lists every registration commit (R) and calibration commit (K). In force: R⁗ `9a8f2fc1` and K″ `ed6192cd`.
- **The main set, 2000 to 2015, was analysed** at `a9ae39b4` (K″ with `configs/era_freeze.json` added) on 2026-12-27 and 2026-12-28. The results were first read on 2026-12-28.
- **The outcome is a mixed pattern (§7.5).** It is in `docs/main_set_results.md`.

What follows from that, for any work from here on:

- **New analysis is post hoc.** What the pre-registration does not specify is exploratory (§3.4), and anything chosen after 2026-12-28 was chosen knowing the results. Say so wherever it is reported. It is not evidence for or against the hypothesis.
- **Every report of a result says that §11's check 2 failed.** §11 ("What every report says") lists what to give: 6.932 against 7.126 over 445 events with a limit of 0.05, each period's part of the gap, that the three tests were written after the failure and two were not met, that the cause is not known, and when the decision to go on was made.
- **A positive result is reported with its rival in the same paragraph** (§7.8-D4): it is as consistent with a goal-oriented effect, that is, one that comes from the experimenters' own choices, as with the target hypothesis.
- **Phase 5, §6.9.1, §6.9.3 and §6.9.9 are exploratory.** Each failed a control, a validation or a power requirement at lock-in, before the main set was read (`docs/amendments.md` 2026-12-18 to 2026-12-23).
- **The code and configuration behind the results do not change.** Each lock-in verdict is tied to the git blobs of the modules it imported, so even a comment edit in one of them breaks the tie. `tests/audit/test_phase4_control_freeze.py` pins 33 files in the same way, and the jobs refuse if a path under `configs/` differs from K's. New code goes in new files.
- **An amendment made now** says that it is made knowing the results, and carries "What the unamended protocol would have produced" (§13).

## What this project is

A signature-method reanalysis of the Global Consciousness Project (GCP) data archive (1998–2015), using **truncated path signatures**, signature-MMD two-sample testing, level-by-level MMD decomposition, and unsupervised anomaly detection.

The full specification is in `docs/proposal_v2.pdf`. The pre-registered protocol is in `docs/pre_registration.md`. Both are binding. Where they conflict, the pre-registration wins — it is a tightening of the proposal.

## Compute model

**Compute is chosen for the most accurate, robust result, and is bounded only by the compute access NUS provides. There is no laptop, portability, or hardware constraint.** Where a more accurate method costs more (finer permutation, more replicates, more configurations), provision the compute; never trade the result down to fit a smaller machine.

The study uses truncated-signature MMD (Chevyrev & Oberhauser 2022) on its methodological merits: a mature, statistic-free, geometry-aware nonparametric two-sample test that answers the analytical-flexibility critiques. Its locked test spec (iisignature, truncated depths) is a *method* choice. The lock-in controls and the main-set analysis ran on the CPU nodes of two NUS clusters, Atlas and Vanda; no GPU was used.

Determinism is retained as engineering hygiene, not as a portability claim: one seed (`gcpsig.config.RNG_SEED`), a pinned environment, and recorded compute provenance make a result re-derivable *in the same environment*. The permutation tests need that to mean anything, and it is never traded against accuracy.

## What makes this project methodologically sensitive

This is not a typical ML project. The scientific claim being investigated has been challenged on grounds of analytical flexibility — event-window selection, post-hoc event curation, experimenter-linked selection effects, cumulative Stouffer Z inflation, and the XOR-cancellation critique (Bancel 2017). Our methodological pitch is that signature methods sidestep these concerns by being statistic-free, geometry-aware, and label-independent in the unsupervised phase. The codebase must reflect that discipline.

Concretely:

- **No analytical flexibility after lock-in.** All hyperparameters (signature truncation depths, φ-scaling, permutation count, window sizes, decision thresholds) are fixed in the pre-registration's Appendix A, and those the calibration set are in `configs/registered.yaml`. That file was absent before the calibration commit K by design, and has not changed value since. They are not modified ad hoc.
- **Amendments are a documented process.** If the protocol must change, an entry goes in `docs/amendments.md` with date, reason, and the exact modification, **before** any new run on the real archive.
- **Blinding is structural, not conventional.** Modules under `src/gcpsig/anomaly/` must not have any import path that reaches the event registry, except the one enrichment step (`enrichment.py`) where labels enter (§3.2, §6.6), and that module's score-field half reads no event. Pytest tests enforce all of it; do not work around it.
- **Synthetic data comes first.** All new analysis code is exercised on synthetic data before it reads the archive. GCP's own pseudorandom dataset no longer exists, so §6.8.1's pseudorandom control ran on a clone the project builds by GCP's published construction (`gcpsig.controls.pseudorandom_clone`; `docs/amendments.md` 2026-11-10, fifth entry).

## Phase structure

| Phase | Module | Gate | What happened |
|-------|--------|------|---------------|
| 1. Acquisition & QA | `gcpsig.acquisition` | §11's two checks: GCP's published event values compose to its published Z = 7.31, and the pipeline matches them within 0.05 | Check 1 passed. **Check 2 failed** on 2026-12-26, and the study went on with the failure disclosed (`docs/amendments.md` 2026-12-27, second entry) |
| 2. Path construction | `gcpsig.paths` | Brownian level-1 and level-2 signature checks match the analytical reference | Passed; the checks are in the test suite |
| 3. Supervised tests A–D (E was removed, §6.5) | `gcpsig.supervised` | Phase 6's sig-MMD controls pass | Passed; suggestive null |
| 4. Unsupervised anomaly scan | `gcpsig.anomaly` | §6.8.5's enrichment control passes | Passed; enriched |
| 5. Cross-egg network correlation | `gcpsig.network` | Phase 6's controls of the joint test pass | §6.8.2's Phase-5 arm **failed**, so the phase is exploratory; clean-rejection zone |
| 6. Controls & validation | `gcpsig.controls` | Ran first, and gated all real-data analyses | Finished before any main-set file was read, except the scan of the main set's pseudorandom clone, which gates nothing (§6.8.5) |

A phase that failed its calibration was demoted to exploratory or amended, by the map in the pre-registration's §10. Both paths are documented; neither is silently skipped. The tests of other explanations (§6.9) are in `gcpsig.alternatives`.

## Test specification (locked in pre-registration)

The primary test is the **truncated signature MMD with permutation calibration** (§6.1; Appendix A has every value):

1. A window's feature is its §5.1 sub-path expected signature: the mean truncated signature over its complete 3-second sub-paths, at depths **L ∈ {4, 5, 6}**.
2. φ-scaling weights signature level n by cⁿ. The scaling parameter was selected at §9 calibration, on synthetic data at the main set's size, from the grid **c ∈ {0.25, 0.5, 1.0, 1.5, 2.0, 3.0}**. The locked value is **c = 0.5**.

   > *History:* this file carried the grid without its values below 1 for a month after the amendment of 2026-07-11 added them, and that staleness caused one real failure (`docs/test_provenance_audit.md` §5). A document that disagrees with its own amendment is a defect with a track record here. The code's grid is `LOCKED_PHI_C_GRID` in `gcpsig.paths.signature`.
3. The statistic is the standard unbiased MMD² estimator on the φ-weighted features. The linear kernel is the headline; RBF (σ from the median heuristic) is the robustness check.
4. The null is calibrated with **B = 10,000 permutations**.
5. The headline is **L = 5, T = 900 s, linear kernel**. The other 23 combinations of window, depth and kernel are reported and decide nothing.
6. Test A's p combines two window rules, the central 900 s and the whole registered period: twice the smaller of the two p-values.
7. Test B splits the same statistic by signature level and reports each level's part.

## Library hierarchy

| Library | Role |
|---------|------|
| **iisignature** | **Primary.** All signature computation goes through here. Mature C extension, CPU-only, stable. |
| **NumPy / SciPy** | MMD computation, permutation tests, kernel matrices on finite-dimensional features. |
| **scikit-learn** | Test C logistic regression, nested cross-validation, RBF kernel utilities. |
| **pandas / pyarrow** | Data layer; parquet for processed archive. |
| **Matplotlib / seaborn** | Visualization. |
| **pytest** | Test framework. |

Optional, and used by nothing in the registered analysis:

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

A cross-library check, `tests/paths/test_cross_library.py`, is a **secondary** guard, installed via the `crosslib` extra. iisignature is the reference where the two disagree. It is secondary because two libraries implementing the same recursion can share a misreading of a convention, so agreement alone would confirm nothing. It does cover one hazard the identities cannot see: Study 2 computes the same `d = 4, L = 5` signatures via pySigLib, so a word-ordering or level-0 disagreement would silently split the two studies.

## Code conventions

- **Python 3.11 or 3.12.** Never pass `max_tasks_per_child` to a `ProcessPoolExecutor`: on 3.11 the pool hangs once each worker has done that many tasks. Start the pool once and do not recycle its workers.
- **Type hints everywhere;** `mypy --strict` over `src` and `tests`.
- **CI is started by hand** (`.github/workflows/gates.yml`, since 2026-12-06). The merge gate is the full suite on Vanda (`scripts/hpc/gate/vanda_gate.sh`).
- **Formatting:** `ruff format` and `ruff check --fix`. No exceptions.
- **Docstrings:** NumPy style. Functions implementing a published method include a `References` section citing the source (e.g. Chevyrev & Oberhauser 2022 in the MMD module, Alden et al. 2025 for φ-scaling, Morrill et al. 2021 for lead-lag).
- **Tests** mirror the `src/gcpsig/` layout. Every public function has a smoke test; every signature/MMD function has a numerical correctness test against an analytical reference or a mathematical identity. **Read `docs/testing_instructions.md` before writing tests** — it is the distilled pitfall list from the 2026-08 audit, and every rule in it names the incident that earned it. The short version: name your oracle before you write the assertion, make sure the test's *name* has an assertion that makes it true, never let a test's reference computation read the output it is checking, and **test every guard through its real entry point, not just the validator directly** — mutate the *call site* to check, because a guard nothing calls is decoration and a green suite cannot tell the difference (§2.5; it happened twice in one review round). And a pattern that scans a real document must be exercised **against that document**, not against the single-line fixture you wrote in the shape the pattern expects — §2.8, also twice, also on the same file.
- **An exception's type is behaviour; its message text is not.** Assert the type — a caller can branch on it, and a guard that raises the wrong class is a real defect. Do not assert message wording with `pytest.raises(..., match=...)` merely to close a mutant: that pins prose and turns every clarifying reword into a failure. (`docs/test_provenance_audit.md` §11.4.) If a message genuinely carries contract — a value a caller *parses*, not prose a human reads — promote it to a typed field rather than pinning the string.
- **One reproducibility seed.** `gcpsig.config.RNG_SEED` is the single source of truth. All randomness — permutation tests, train/test splits, window sampling, anomaly-scan bootstrap — flows through it. The one exception, by the owner's decision (amendment 2026-10-08): a dated measurement recorded in `docs/*_diagnostics.md` carries its own seed, fixed in code before any replicate and recorded with the result.
- **Hyperparameters belong in `configs/`,** never inline. Code reads `configs/registered.yaml` at runtime.

## Where things go

| Concern | Location |
|---------|----------|
| Reusable analysis logic | `src/gcpsig/<phase>/` |
| Programs that run a step | `scripts/`; their cluster jobs in `scripts/hpc/` |
| Locked hyperparameters | `configs/registered.yaml` |
| Synthetic / control data generation | `src/gcpsig/controls/` |
| Protocol and its changes | `docs/pre_registration.md`, `docs/amendments.md` |
| Results | `docs/main_set_results.md`, dated entries, newest last |
| A measurement that steered a decision | a dated entry in `docs/<area>_diagnostics.md` |
| Archive files and run records | `data/` and `results/`, never committed; the run's records are in the figshare record (`README.md`) |
| Test fixtures | `tests/fixtures/`: small synthetic arrays only, with **one named exception** (below) |

### The one real-data fixture

`tests/fixtures/basketdata-1998-08-21.csv` **is genuine GCP archive data**: 2.3 MB, 86,409 rows, real 1998-08-21 timestamps, four eggs reporting. It has been in the repository since the initial scaffold (`0f5f5cce`, 2026-05-04) and is read by `tests/conftest.py`, the Phase-1 parser/pipeline tests, and the pseudorandom clone generator's tests (`tests/controls/test_pseudorandom_clone.py`; what the generator takes from the file is recorded in `docs/freeze_provenance.md` §3).

It is kept, deliberately, because **the thing it validates cannot be validated synthetically**: it checks the parser against the real CSV format documented at `global-mind.org/basket_CSV_v2.html`. A synthetic equivalent would be generated by our own understanding of that format, so it could only ever confirm that the parser agrees with the writer; it could not catch a format we had misread.

It does not compromise the pre-registration claims. It is one day in several thousand, it lies outside the main set (2000 to 2015), and it cannot indicate where an effect sits. `docs/freeze_provenance.md` §3 argues this in full, with its limits; read that before making any blinding claim in a write-up.

The scope is exactly this file. Any *other* real GCP data stays out of the repository, and extending the exception requires the same treatment this one got: named, justified in writing, and reconciled across `CLAUDE.md` and `docs/freeze_provenance.md` together.

`configs/rotten_eggs_source.txt` is not a second exception. It is GCP's published error list, egg IDs and date ranges with no trial value in it (`docs/freeze_provenance.md` §3).

## Do-not list

- **Do not** change `configs/registered.yaml` without an amendment entry that names it. `tests/audit/test_post_lock_freeze.py` and the jobs check this.
- **Do not** let a decision cut move as a side effect of the measurement that exercised it. **Measuring a cut and re-cutting it are two acts**, and the second is separately dated and argued in `docs/amendments.md`. In the log, a cut that moved because a run made its margin uncomfortable cannot be told from a cut chosen after seeing the answer. When a margin looks wrong, **diagnose the mechanism before moving the number**; the fix often is not the number. The worked example is §7.6's level-5 share (`docs/phase6_diagnostics.md` 2026-09-01), where the diagnosis ruled out the fix that had looked plausible.
- **Do not** import event labels into `src/gcpsig/anomaly/` modules other than the enrichment step (`enrichment.py`), nor into its score-field half. The blinding tests will fail; the analysis is invalidated.
- **Do not** use B < 10,000 for any pre-registered permutation test. (B = 1,000 is fine in unit tests; mark the test accordingly.) An exact enumeration of a complete finite null group satisfies the rule, since it has no resampling error for B to bound: Phase 4 enumerates its 834 whole-week shifts (§6.6).
- **Do not** commit raw GCP data, processed parquet files, results, or any contents of `data/` or `results/`, with the **single, closed** exception of `tests/fixtures/basketdata-1998-08-21.csv`. Do not add a second one; a carve-out that grows is not a carve-out.
- **Do not** run code on the real archive that the pre-registration does not specify, unless the owner has agreed to it as post hoc work.
- **Do not** silently change a function's signature or output shape without updating the corresponding test.
- **Do not** silently swap the locked signature backend. The pre-registered test is truncated-signature MMD via iisignature; any other variant lives in a clearly marked separate module and is reported separately.
- **Do not** add new dependencies without updating `pyproject.toml` and `uv.lock` and noting the rationale in the PR description.
- **Do not** edit a `docs/*.tex` without rebuilding its `.pdf` in the same commit and refreshing the reading copy (see "Building the LaTeX documents"). Likewise for an edit to `docs/pre_registration.md` or `docs/amendments.md` and its reading copy.

## Working with this codebase

When asked to implement something:

1. Locate the relevant phase. Nearly every task maps to one of the six phases above.
2. Check whether the file is frozen ("Where the study stands"), and the pre-registration's Appendix A for any parameter constraining the implementation.
3. Write tests against synthetic data **first**.
4. Validate signature outputs against a mathematical identity (Chen, shuffle, time-reversal) or an analytical reference (Brownian).
5. Reference the protocol section in the docstring (e.g. `# Implements §6.1 Test A — truncated sig-MMD primary test`).

When debugging:

- Numerical mismatches between signature implementations → trust iisignature unless there's a specific documented reason not to.
- Permutation test giving non-uniform p-values under the null → this is a **calibration failure**, triggers the pre-registration's §10 contingencies, and goes in `docs/amendments.md`.
- Slow signature computation → check whether the path is over-resolved. The proposal already specifies downsampling; revisit `gcpsig.paths` resolution rather than reaching for a faster library.
- Memory pressure on the anomaly scan → stream signatures rather than holding the full feature matrix in memory; do not switch libraries.

## Common recipes

```bash
# Install the pinned environment
uv sync --locked --extra dev

# Tests: name the part you touched; the full suite is large
uv run pytest tests/paths
uv run pytest -m "blinding or quarantine"

# Format, lint, types
uv run ruff format --check . && uv run ruff check . && uv run mypy src tests

# What a step's program takes
uv run python scripts/study1_phase1_run.py --help
```

The main-set analysis ran these programs, in about this order (the clone's scan came before §11's second check, as the Lock-in clause requires):

| Step | Program in `scripts/` | Job in `scripts/hpc/` |
|------|-----------------------|-----------------------|
| Fetch the archive | `study1_phase1_run.py fetch` | none; run on a login node |
| Build the pseudorandom clone | `study1_phase4_run.py` | `phase4/study1_phase4_run.pbs` |
| Clean, then §11's two checks | `study1_phase1_run.py` | `phase1/study1_phase1_run.pbs` |
| §11's three conditions for going on | `study1_failure_disclosed_release.py` | none; the jobs after it check its record |
| Era check (§7.8-D2) | `study1_era_check.py` | `lockin/study1_era_check.pbs` |
| Tests A to D | `study1_phase3_run.py` | `phase3/study1_phase3_run.pbs` |
| Anomaly scan, the clone's first | `study1_phase4_run.py`, `study1_phase4_arms.py` | `phase4/` |
| Network correlation | `study1_phase5_run.py` | `phase5/study1_phase5_run.pbs` |
| Other explanations (§6.9) | `study1_battery_run.py` | `battery/study1_battery_run.pbs` |
| Supplementary analyses | `study1_supplementaries_run.py` | `supplementaries/study1_supplementaries_run.pbs` |
| The final report | `study1_outcome.py` | none |

The header of each job file gives its steps, inputs and memory. The final report can be composed again without the archive, from the public records (`README.md`, "Checking the result").

**There is no `justfile`.** §11 promised a single command, `just reproduce-all`, and it was never written. Say so wherever reproduction is described.

## Building the LaTeX documents

`docs/proposal_v2.tex`, `docs/route_c_report.tex`, `docs/review_coverage.tex` and `docs/phase4_overhaul_report.tex` are built **locally**, with `latexmk -pdf`, not in Overleaf. Toolchain and package list are in `docs/latex_toolchain_diagnostics.md`. A document that disagrees with its own source is a defect this project has had before, hence two rules:

1. **Rebuild the PDF in the same commit as the `.tex` edit.** The `.pdf` is tracked; a source change that leaves it stale is not a finished change. Check the final pass is clean: no `??` (unresolved `\ref`) and no `[?]` (unresolved `\cite`) in the built PDF. Undefined-reference warnings in *earlier* passes are normal.
2. **Refresh the reading copy.** On the owner's workstation those four PDFs, `docs/pre_registration.md` and `docs/amendments.md` are mirrored at `/mnt/c/Users/ASUS/Downloads/files` for reading outside the repository. After committing a change to one of them, copy it there in the same session and verify the md5 against the committed blob. Skip this only where that path does not exist; do not create it.

## Reference documents

**The study**

- `docs/pre_registration.md`: the protocol, mirrored on OSF. Binding.
- `docs/amendments.md`: every change to it, with date, reason and modification. An entry's fields are listed in the pre-registration's §13, and tests check them. The ones most often got wrong:
  - **"Sections affected"** names the binding proposal (`proposal_v2.tex`) or states that there is no cascade; any `§N.M` attributed to the proposal must exist there, and any text quoted from it must be in that section (`tests/audit/test_amendment_cascade.py`).
  - **"Measurements affected"** names each dated `docs/*_diagnostics.md` entry the change disturbs, with a disposition: `re-run`, `re-measured`, `unaffected`, `superseded`, `unmeasured` or `basis` (`tests/audit/test_measurement_cascade.py`). A change to a construction invalidates numbers already recorded under the old one, and they stay on the page reading as current. `unmeasured` passes deliberately, so that nobody has to claim `unaffected` when the truth is that nobody looked.
  - **After lock-in,** "What the unamended protocol would have produced".
- `docs/main_set_results.md`: the results. The registered ones come first, and the post hoc ones are kept apart.
- `docs/proposal_v2.pdf`: the research proposal. Binding, below the pre-registration.
- `docs/freeze_provenance.md`: evidence for what was fixed before the outcome data could be seen, and its limits. **Read before making any blinding or pre-registration claim in a write-up.**
- `docs/commitment_registry.yaml`: every pre-committed protocol item mapped to the code that implements, exercises and composes it, gated by `tests/audit/test_commitment_registry.py`. Add an entry when a commitment is made, not when it is built. The gate fails on false claims, never on honest, annotated absence.
- `docs/preregistration_design_notes.md`: the decision log from before registration. Later changes go to `docs/amendments.md`.
- `docs/conceptual_model_notes.md`: **interpretive, binding on nothing.** The mental pictures behind some of the rules, each with the predictions that would refute it. Read it for *why* a rule has its shape; read the protocol for what the rule **is**.

**Working on the code**

- `docs/testing_instructions.md`: **read before writing tests.** The pitfall list from the 2026-08 audit, each rule tied to the incident that produced it.
- `docs/test_provenance_audit.md`: the audit itself, with the measurements behind those rules.
- `docs/review_process.md`: **read before running a code-review round.** How a round is run and why. The roster in force is its section "Reduced roster (owner, 2026-12-08)"; the lenses are in `.claude/agents/review-*.md`.
- `docs/finding_taxonomy.md`: **read before triaging review findings.** It sorts them by the size of the pool they come from. Protocol findings (E1) come from a finite one, and every commitment-bearing section of the pre-registration has been reconciled with the code (`E1_SURFACE_CEILING` = 0). Robustness (E3) and test (E4) findings never run out, and neither threatens a reported number.
- `docs/optimization_ledger.md`: every performance change to code computing pre-committed quantities, with its claim class (byte-identical, ≤ULP or accepted-risk) and the evidence. Add a row when one lands, and one under *Declined* when one is refused. Derive the class from a measurement at production scale, never from the algebra: a reformulation exact in ℝ can lose most of its digits in float64, and `‖a‖² + ‖b‖² − 2⟨a,b⟩` has done so here twice.

**The archive**

- GCP's daily files are at `https://global-mind.org/data/eggsummary/<year>/basketdata-<date>.csv.gz`, under the GPL. `noosphere.princeton.edu` is a legacy name that no longer resolves. The days GCP does not serve are in `docs/archive_days_not_held.csv`; §4.1 leaves out two more. Before lock-in, fetching a day counted as contact with the outcome data, even for a test; several programs' headers still say so.

## Project values

**The one value that overrides any individual result is the accuracy and robustness of the result** — the most defensible answer the data and method support. Provision whatever compute NUS can supply to reach it; never trade it down for portability, convenience, or a smaller machine. There is no laptop-reproducibility goal.

Two integrity rules keep that honest, and are non-negotiable:

1. **Pre-registration discipline.** A sceptical reader should be able to tell, line by line, which decisions were locked before unblinding and which are post-hoc discussion.
2. **Honest reporting of negative or inconclusive results.** Per proposal §7.3, "inconclusive" is a valid outcome and is reported as such — not massaged into a rejection or a null.

These are the standards the project is held to. Code that compromises accuracy, or either rule, is wrong regardless of whether it runs.
