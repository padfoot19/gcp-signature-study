# The rest of `controls/` — review, opened 2026-10-29

The round over the ten `controls/` modules no round had read as a surface. It opened at `9757d6f`
in three chunks by dependency, leaves first, with a roster the owner reduced on 2026-10-29 (18 lens
passes and one mutation campaign, against 24 and three). The plan, the stake profile and each
chunk's preconditions are in `docs/review_process.md`, "OPEN: the rest of `controls/`".

Classes are `E<class> · <stake> · <latent|actual>` (`docs/finding_taxonomy.md`,
`docs/review_process.md` §5a).

## 1. Chunk 1: the generators, the calibration criteria and the anchor (3,515 lines)

`synthetic.py`, `calibration_utils.py`, `anchor.py` and their four test files, at full roster.

### Lens 1 — commitments (at `cf5f66b`)

**Eight findings: 1 E1, 1 E4, 5 E5, 1 E3. Two owner decisions** (amendment 2026-10-30). I re-ran
each finding before adopting it: the quarantine walk and a simulated anchor import in the main-set
runner (K1), the history of §6.8.6's paragraph (K2), the generators' docstrings against §6.8 and
§9.1 (K3), the registry for every rule symbol (K4), the derivation of the 0.05 allowance and the
seeding claim (K5), and each registry sentence (K6, K8). No finding reaches a recorded verdict or
number.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | §7.8-D3's quarantine used `controls/` as its boundary, and two modules inside it run on the main set (`runners/phase4_anomaly_scan.py`, `genuineness.py`). Neither was a root of the walk, so an anchor import in the runner passed the test. `scripts/`, where the real-data driver will live, was never walked; 29 scripts reach the anchor | `E1 · record · actual` + `verdict · latent` [M] | **owner: widen the test, D3 names the boundary.** Both modules are roots; `scripts/` is walked and a script may reach the anchor only if listed (29, an exact list). D3's sentence and `s1-anchor-quarantine` say so |
| K2 | amendment 2026-07-29 corrected §6.8.6's gate-validation (a single-egg mean shift must trigger, with that egg the trigger; the egg axis is inoperative for N < 10), and its commit never touched §6.8.6, which still read "build deferred" with the old generator-(ii) arm | `E5 · record · actual` [M] | **owner: carried into §6.8.6** with a dated note. New entry `s1-genuineness-gate-validation` (`implemented_unwired`); `s1-genuineness-gate`'s "NOT built" corrected; both docstrings that quoted the old paragraph corrected |
| K3 | `BinomialNullGenerator` called itself the substrate of §6.8.1 and §6.8.2, and offered a substitution recipe with no hook; `MeanShiftGenerator` called itself the substrate of §6.8.3 and §9.1, which selects "*not* the mean-shift injection"; the registry note "nothing binding does" was stale since 2026-09-25 | `E5 · record · actual` [M] | docstrings state the registered roles; the registry note is annotated |
| K4 | the replicate-resolution rule and the 0.05 monotone rule had no registry entry; §6.8's map pointed them at `s1-lock-in-gate`, which records the wired producer half as unwired | `E4 · record · actual` [M] | new entries `s1-replicate-resolution-rule` and `s1-power-monotone-rule`, both `implemented`; census 69 → 71 implemented |
| K5 | `calibration_utils` said its runners were "still to land" and that `power_curve` serves §6.8.3 and §9 (no production path calls it); it gave the 0.05 as two SEs at n = 400 (the protocol's is a step's two SEs at n ≥ 800); and it said a new delta never moves existing seeds, which holds only for an appended one | `E5 · record · actual` [M] | docstrings corrected, the test's too |
| K6 | `s1-phase5-joint-rbf-es-floor`'s statement carried the superseded 2.82e-3; its note had the 2.239e-3 | `E5 · record · actual` [M] | statement corrected |
| K7 | `PseudoArchiveEmitter` wrote `out_of_support: []` under a comment that its generator draws Binomial(200, ½), untrue of five generators, and never applied §4.2's nulling | `E3 · none · unreachable` [M] | the emitter refuses a trial sum that is NaN or outside 0–200 (`ValueError`), from the base generator or an overlay. 5 mutants killed |
| K8 | `s1-injection-generators`' note said "§6.8 names no marginal", and item 5(b) registers generator (ii)'s integer form, which no entry listed | `E5 · record · actual` [M] | note narrowed to item 3; `SharedCoinInterEggGenerator` added to `s1-phase4-enrichment-control` |

**Dismissed with a measurement, by the lens.** §6.8.4's pure-temporal-correlation arm draws
Gaussian sums. Against binomial baselines at the registered geometry the rejection rate on levels
2–5 is 0.1175 against 0.10875 binomial-against-binomial (z = 0.55), and level 1 0.060 against
0.051 (z = 0.76), at 800 simulations an arm and B = 999. The marginal does not bias the registered
(ii) magnitude.

**What I got wrong while fixing.** K7's first refusal also refused a non-whole sum, and five
`TestSecondOverlay` tests failed: they plant `InterEggCorrelationGenerator`'s continuous sums so a
planted second can be told from the integer null. §4.2 nulls only sums outside 0–200, so the check
was narrowed to that and to NaN (the sidecar's `null_trials` is 0). I also first counted K1's
mutant that deletes the new roots from the test as a survivor; it removes the guard, not a defect,
and passes because nothing leaks at HEAD.

**Mutants at the call sites.** K7: refusal removed, either bound dropped, NaN admitted, and the
planted second exempted, each killed. K1: an anchor import added to the runner, to the gate and to
an unlisted script, and a stale list entry, each killed; the runner's import passed the test before
the fix.

**Orchestrator note (X1, `E4 · record · latent`), for the round's gate.** The binding-quote gate
(`tests/audit/test_binding_quotes.py`) reads a docstring's quotations only when the docstring names
`pre_registration.md`. `genuineness_control.py` quoted §6.8.6 at length as "the spec", so when
§6.8.6 changed the gate stayed green; I found the quotation by grep. The gate's attribution rule is
by document name by design (a quotation belongs to the nearer document); whether §-attributed
quotations should be read is for the round's gate step.

**Handed on.**
- To chunk 3: `TwoSidedControlResult.discriminates` does not require the trigger to be the carrier
  egg, as §6.8.6 now says; only the test asserts it.
- To lens 2 (claims): `synthetic.py`'s module docstring lists "four data substrates", and the module
  also serves (v), §6.8.5's emitter and the integer form.
- Outside the surface: `tests/audit/test_appendix_a.py`'s docstring says 72 rows, and Appendix A
  has 105; `check_section_scope` cannot see row growth inside a reconciled section.
