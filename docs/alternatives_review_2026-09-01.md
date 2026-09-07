# `src/gcpsig/alternatives/` review round — 2026-09-01

Surface: `src/gcpsig/alternatives/` (1,133 src lines) + `tests/alternatives/` (1,706).
Review branch `review/study1-alternatives` (`e08d458`), built from `main` at `f004937`.
2,839 lines against an 8,000-line budget — no split needed.

Instruments: all three lens agents (`review-claims`, `review-commitments`,
`review-test-vacuity`) plus the mutation harness (267 mutants; 266 on the first generation, before the gap-closing fixes added a line — §4 reports the final pass).

## 0. Summary

This is the **§6.9 mundane-origin battery** — the nine coordinates that ask whether a headline
signal is an artefact of device families, population density, event category, archive
data-handling, day-of-week, spectral leakage, local time, distance, or mask-family structure.
Three of the nine are built (§6.9.4 primary, §6.9.5/§6.9.6 exploratory); six are not.

Two things make this round different from the four before it.

**It is the first reconciliation of §6.9** — 10 of what were 43 commitment-bearing
pre-registration sections. Per the burn-down's own prediction, that is exactly where E1 should
appear, and it did: **3 E1 findings**, the most since the `proposal_v2` document review. That
is the mechanism working, not a regression. E1 shows up when a protocol section is read for the
first time, not when code is re-reviewed.

**And it found the round's one defect that would have corrupted a reported number.** C1: the
production seam for §6.9.4 zeroed the archive's out-of-bound mask, so coordinate 2 of a
*primary* test's 3-vector would have been identically zero on both arms the moment the archive
returned — a 2-vector test wearing a 3-vector's name, with nothing in the suite to say so.

E1 burn-down: **43 → 33**.

## 1. Findings by class

| # | lens | class | finding |
|---|---|---|---|
| K1 | commitments | **E1** | §6.9.9 is a primary test but §9.4 scoped power to "§6.9.1–§6.9.4", so its §10 demotion trigger was unreachable; §7.7's Bonferroni divisor was α/4 for a five-primary battery |
| K5 / C4 | both | **E1** | the §6.9 preamble binds *every* test to α = 0.05, uncorrected p-values and a verdict envelope — four subsections state they have no sharp null |
| K8 | commitments | **E1** | §6.9.4's missing-trial denominator ("active-egg × second") is self-referential and identically zero under one reading; the roster it must mean was never named |
| C1 | claims | **E2** | `timing_archive`'s docstring said `out_of_bound` is "not carried on `Window`"; it had been since `7330123` (2026-08-25). The only real-archive hookup wired `np.zeros_like` in its place |
| K6 / C6 | both | **E2** | §6.9.5's mandated event-category composition is unimplemented **and** undisclosed; `phase5_diagnostics.md` records §6.9.5's auxiliary need as "none" |
| K7 | commitments | **E2** | `run_day_of_week_analysis` defaulted `depth=5, c_phi=1.0` — and `c_phi=1.0` is *no φ-scaling at all*, against §9.1's selected c = 0.5 |
| K2 / C3 | both | **E3** | `spectral_band`: an all-masked egg makes the periodogram undefined (silent); Nyquist excluded when `f_hi ≥ nyquist`; DC (the window mean) counted as a periodicity |
| K4 | commitments | **E4** | the registry gate I wrote the previous day froze its own ratchet — `assert {"6.7","6.9.4"} <= bearing` made those sections permanently unreconcilable |
| K3 / C2 | both | **E5** | all three records that enumerate the battery omit §6.9.9 — a primary test |
| C7 | claims | **E5** | the §9.4 positive control's docstring states "≥80% power" as achieved; the calibration has not run and the parameter has no calibrated value |
| C8 | claims | **E5** | `_NOT_YET_IMPLEMENTABLE` — the symbol is `_NOT_YET_IMPLEMENTABLE_OUTCOMES` |

**3 E1 · 3 E2 · 1 E3 · 1 E4 · 3 E5** — lens findings only. The mutation campaign (§4) closed
a further **19 E4** gaps, which is the class behaving exactly as `finding_taxonomy.md` says it
does: drawn from the test suite, regenerating whenever tests are written, and measured by an
instrument rather than counted as review yield. None of the 19 threatens a reported number;
they are statements about what the suite would notice.

Two lenses converged independently on three of the eleven (K5/C4, K2/C3, K3/C2 and K6/C6 —
four, counting the last). Code→docs and docs→code arriving at the same defect from opposite
directions is the strongest corroboration this process has produced.

## 2. The E1 trend

| round | E1 | note |
|---|---|---|
| `proposal_v2` document review, 2026-08-16 | 4 | 43 of 47 findings were transcription |
| `paths/`, 2026-08-25 | 1 | §4.5 gains a coverage criterion |
| `scripts/`, 2026-08-25 | 0 | the §7.6 amendment changed provenance, not the cut |
| `mmd/`, 2026-08-27 | 0 | "Sections affected: none — tooling and log discipline" |
| **`alternatives/`, 2026-09-01** | **3** | **first reconciliation of §6.9 — 10 sections** |

The count went **up**, and that is the prediction holding rather than failing. The burn-down's
claim was never "E1 per round falls monotonically"; it was "E1 is drawn from a finite pool, and
a section yields its E1 the first time somebody reads it against the code." Four rounds of
zero-to-one were rounds over *already-reconciled* sections. This round opened ten new ones and
got three. **33 sections remain.** That number is the bound, it is CI-pinned, and it only goes
down.

The practical read-out: `E1 per section first-reconciled` ≈ 0.3, and the surface is 33 sections.

## 3. What this round got wrong

- **I froze my own ratchet (K4).** The gate written the previous day to make the burn-down
  monotone asserted `{"6.7", "6.9.4"} <= bearing` — pinning two sections *into* the
  unreconciled set, so reconciling either would fail CI. A ratchet that cannot turn is not a
  ratchet. Replaced with a power check that asserts the sections are *classified somewhere*
  (`bearing | reconciled`) and absent from `no_rules`.
- **I wrote a false no-cascade claim and it survived on luck.** The amendment's Sections-affected
  field said `proposal_v2.tex` "carries no battery composition, no per-test power gate". It
  carries both — lines 331 and 373 — and they are already *correct*, which is the only reason
  the "no cascade" conclusion held. Corrected in place with the verified reason and the
  retraction left visible.
- **My first cascade-field draft tripped the gate, and the gate was right.** Listing
  pre-registration section numbers inside a sentence about the proposal made
  `test_amendment_cascade.py` attribute them to the proposal. It flagged three. The prose was
  ambiguous; the rule was not.
- **Three failed attempts at YAML text surgery** on `commitment_registry.yaml` before switching
  to `yaml.dump` re-serialisation, and one simulation of the fix that was wrong about its own
  indentation.

## 4. Mutation campaign

267 mutants over the `alternatives/` modules, selected against a broad covmap (every test file
referencing `gcpsig.alternatives`, plus the audit, aggregator and window tests — 6 files).

**85% → 93% kill rate; 40 survivors → 18, all 18 adjudicated equivalent.** Full adjudication,
per-file rates and the equivalence table are in `docs/alternatives_diagnostics.md`
(2026-09-01 entry). Three things from it belong here:

- **The first run measured nothing and reported 98%.** Two `run_slice.py` processes shared a
  `--workdir`, and the corruption *inflates* kill rate: one process's live mutation fails the
  other's tests, recorded as `killed`. Six `span mismatch` errors were the only signal, and
  they existed by luck. `run_slice.py` now takes an exclusive `flock` on its workdir.
- **The campaign found a real defect in a test written the day before** — the `f_hi >= nyquist`
  band-edge guard, whose test checked only the reading true under both the code and the mutant.
- **One fix was written against the wrong input** and did not kill its own mutant; the second
  campaign pass is what caught it. Re-running after fixing is not a formality.

Nineteen real gaps closed. The three worth naming: the §6.9.6 band partition was a protocol
constant nothing pinned; `config_echo["seed"]` echoed `RNG_SEED` rather than the seed used
under a one-character mutation, which makes a result unreproducible while looking
reproducible; and three metadata claims were literals typed beside constants they could have
read — fixed in the source, not the tests, so they cannot drift again.

## 5. Registry

Nine new entries, one per battery subsection plus the preamble: `s1-battery-preamble`,
`s1-battery-device-family`, `s1-battery-population-density`, `s1-battery-event-category`,
`s1-battery-timing-archive`, `s1-battery-day-of-week`, `s1-battery-spectral-band`,
`s1-battery-local-time-and-distance`, `s1-battery-mask-family-pairwise`. Six are `absent` —
that is the backlog, honestly annotated, which is what the gate is built to accept.
