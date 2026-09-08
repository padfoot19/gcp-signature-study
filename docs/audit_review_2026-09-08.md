# `src/gcpsig/audit/` review round — 2026-09-08

The first round under the pipeline restructured on 2026-09-07 (`64c2c7c`): **no review branch, no
generic `/code-review max` pass, and the agents run one at a time** — launch, verify by re-running,
fix, commit, then the next. It is also the first review of `audit/`, the surface holding the CI
gates that report green for everything else.

**Chunk:** `src/gcpsig/audit/` + `tests/audit/` at `40d38a7`, 3,484 lines (1,411 src, 2,073 tests).
At close: 5,514 lines (1,896 src, 3,618 tests), 170 → 249 tests.

**Commits, in order:**

| | lens | commit | src+tests |
|---|---|---|---|
| 1/6 | `review-claims` | `0c531d8` | +275 −26 |
| 2/6 | `review-invariants` | `64c2784` | +814 −65 |
| 3/6 | `review-seams` | `da787d8` | +431 −17 |
| 4/6 | `review-reuse` | `8d509b2` | +308 −56 |
| — | mutation campaign | `e36f77a` | +282 |
| 5/6 | `review-test-vacuity` | `757a7c5` | +136 −30 |
| 6/6 | `review-linear` | `dd152f9` | +190 −36 |

`review-commitments` and `review-conformance` did not fire: their preconditions were computed
before anything was spent, per `review_process.md` §2. `audit/` implements no published numerical
method (conformance) and makes no pre-registered commitment of its own (commitments) — it *checks*
the register rather than appearing in it.

## 0. Summary

**The surface's failure mode is silence, and that is what the round found.** A gate that stops
checking looks exactly like a gate with nothing to report, and five separate instruments each found
an instance:

- Two cascade gates that **disarmed each other** — an author correctly declaring "No measurement
  cascade" thereby discharged the *document* cascade rule (round 1).
- A B ≥ 10,000 floor gate that **could not see two of the five pre-registered tests**. Deleting
  §6.4 Test D's guard left every assertion in its file green (round 2).
- The E1 burn-down's classification universe restricted to *numbered* headings, so **Appendix A —
  the Locked Hyperparameter Table, 40+ pre-committed values** — was outside the denominator
  entirely: not reconciled, not unreconciled, not counted (round 2).
- `check_registry`'s **eight violation branches, each replaceable by `pass` with the suite green**
  (mutation campaign).
- **Seven assertions that could not fail**, four of them written earlier in this same round
  (round 5).

## 1. Findings by class

**45 findings from the six lens agents**, each verified by re-running it before adoption:

| lens | findings |
|---|---|
| `review-claims` | 8 (5 code, 3 stale doc claims) |
| `review-invariants` | 8 |
| `review-seams` | 8 (7 fixed, 1 deferred to round close) |
| `review-reuse` | 6 (from 19 candidates; 13 declined with the reason) |
| `review-test-vacuity` | 7 |
| `review-linear` | 8 |

The mutation campaign is counted separately below: it is a coverage *measurement*, not a finding
list, and expressing it as "n findings" would double-count the branches it shares with round 1's
`BUILT_STATUSES` fix.

Against `docs/finding_taxonomy.md` the round is overwhelmingly **E4 (verification)** — gates that
could stop checking without anything failing — with **E5 (record)** second and a tail of **E3**
boundary reads. That distribution is what a first review of a gate surface should look like, and it
is the class the taxonomy says never converges. **The countable class is E1, and there are exactly
two.**

**Both E1s are under-specifications the protocol is silent on, and both were decided rather than
invented around.** Neither changes a reported number; both were blocking something.

- **The classification universe.** `pre_registration.md` §13 does not say whether an appendix is a
  "section" for the registry's scope statement. Decided: every `##`–`####` heading outside a fenced
  block is in the universe, keyed by number where it has one and by label where it does not.
  Appendix A and `## Lock-in clause` were classified `carries_commitments` — under-counting is the
  error with a track record, and the registry's own policy says so — and `E1_SURFACE_CEILING` was
  **raised 33 → 35** with the argument written into the constant.
- **The citation form.** Having put those two into the burn-down, nothing could take them out:
  `check_section_scope` requires every `reconciled` section to be cited by a Study-1 entry, and the
  citation pattern was `§` + digits. They were **unreconcilable by construction** — moving either to
  `reconciled` produced a failure clearable only by moving it back. Decided: `§Appendix A`, with the
  `§` required so a bare mention in prose is not a filing claim. The rejected alternative (a
  structured `sections:` field on all 57 entries) is recorded beside it.

**The 33 → 35 raise is the third correction to that count and the second of its kind.** 30 → 43 was
a bad count corrected; 43 → 33 was work; 33 → 35 is a bad *denominator* corrected. The surface did
not grow. The count cascaded to `CLAUDE.md`, `finding_taxonomy.md` and `review_process.md`, all
updated; `review_coverage.tex` is regenerated at round close.

## 2. Mutation campaign

300 mutants over the five modules, no covering-test cap, five shards with separate workdirs.

| | killed | rate |
|---|---|---|
| first run | 241/300 | **80.3%** |
| after 19 new tests | 267/300 | **89.0%** |

The four prior campaigns scored 93%, 91%, 92% and 92%. Eight points lower is the expected shape for
code never reviewed, and the deficit sat in one place: `check_registry`. Several of its properties
*were* tested — by looping over `load_registry()` directly rather than through the gate, which is
`testing_instructions.md` §2.5 verbatim. That rule was written after this happened twice in one
round; this is the third and fourth time, in the module that polices everyone else.

The 33 survivors left alive are adjudicated in `docs/test_provenance_audit.md`: 21 message text, 10
equivalent with the argument given for each, 2 deliberately not killed. Two were adjudicated against
a **ruling already in that document** rather than closed — `frozen=True` on `AmendmentEntry` and
`Commitment` — and the test written for them was deleted on finding the ruling.

## 3. What this round got wrong

**Four of the seven vacuity findings were tests this round itself wrote.** Rounds 2, 3, 4 and the
mutation campaign each produced at least one assertion that could not fail:

- `test_the_terminator_changes_nothing_on_the_live_log` (round 4) — the name claims a measurement
  and the body computed no comparison, asserting instead a strict subset of what `check_all()`
  already runs over the same population. Removing the terminator entirely left it green.
- `test_no_live_entry_over_collects_its_source_sections` (round 4) — asserted a set difference that
  is *identically empty for every possible entry*, both sides calling the same helper with the
  second given a superset of the first's text. The code under test compared against itself.
- `test_appendix_text_is_kept_under_its_label_for_the_location_hint` (round 3) — asserted only the
  absence of a wrong answer, which a sibling test already forces. Making the location hint blind to
  every label-keyed section left the whole 248-test suite green.
- `test_the_two_sentinel_comparisons_agree` (round 3) — its fixture was `str(MISSING)`, and `str()`
  on an object of exact type `str` returns the same object, so it never built the non-interned
  sentinel the test is about.

**Round 6 then found six more in the same class, including two in round 5's own repairs.** Of its
eight findings, six are in code written in the last six commits:

- `check_unclassified_citations` still keyed on `(file, date)` — round 2 fixed that exact collapse
  in the sibling function one screen away, wrote down why, and **the repair did not reach the
  second call site.** Naming the second entry of a day in the field and citing the third in prose
  discharged both gates: the 2026-08-19 incident shape, reached through the checker written to
  prevent it.
- **Round 5's repair of the location-hint assertion was broken a second time.** Its replacement,
  `not location[0].isdigit()`, is True for a numbered location too, because the message renders one
  as `§7.3` — so the conjunct was decoration and reinstating the defect left all 249 tests green.
  The first repair had been broken by `rpartition`; the second by the `§`.
- Round 5's repair of the wiring test pointed it at the same file, entry id, symbol and assertion
  as its sibling, **collapsing the two into duplicates** while the sibling's docstring still
  explained its existence by citing the weakness that repair had removed.
- Two committed docstrings pin "all 57 entries", a count taken against a **dirty working tree**
  carrying another session's uncommitted work. The registry at HEAD holds 55.

That is the pipeline working as designed rather than an argument against it: **serial ordering is
what made all of this visible**, because none of it existed when the round began and every agent
after the first reads the fixed tree. It is also the round's sharpest standing caution — **a fix
written under review pressure gets less reading than the code it replaces, and a repair of a repair
gets less still.** Two of the three cases above are second-order: a fix to a fix, wrong again.

**Four orchestrator errors, all mine:**

1. **My first repair of a vacuity finding was itself vacuous.** `str.rpartition` returns the whole
   string in element `[2]` when the separator is absent, so a *missing* location hint still
   satisfied the new assertion. Caught only by re-running the perturbation — not by reading it.
2. **I fabricated a golden digest** rather than reading it off the implementation. The test failed
   on its first run, which is what a golden is for, but the value should never have been invented.
3. **I committed a `ruff` error together with a commit message claiming "ruff clean repo-wide".**
   Fixed and amended; the claim was false for one commit.
4. **I measured two docstring numbers against the dirty working tree** rather than against HEAD,
   so a committed record cited an entry count that does not reproduce from the commit it sits in.
   The other session's uncommitted registry entries were in the tree the whole round; the staging
   discipline kept them out of every commit, and did not stop me *counting* them.

**One agent claim was corrected on re-verification.** The vacuity lens reported that repairing
`test_a_view_matches_its_materialised_equal` would catch `np.asarray` in place of
`np.ascontiguousarray`. It does not: `ndarray.tobytes()` already emits C-order bytes for a strided
view, so NumPy delivers that property, not the line under test. What `ascontiguousarray` actually
contributes is 0-d promotion, now pinned by a scalar golden, and the docstring says so plainly
rather than implying more. The seams lens also corrected *my* brief, which had named
`theme_bundles.py` as a consumer of `byte_identity` on the strength of a docstring mention.

## 4. Two fixes that measurement changed

Recorded because in both cases the obvious remedy was wrong and only a measurement said so.

- **The two field extractors.** They were byte-identical twelve-line copies differing only in a
  terminator, and had drifted twice in one day. The obvious fix is one shared rule. Measured:
  swapping the broad terminator onto the sections side makes the live `2026-08-24 (second entry)`
  **fail** the document gate — its disclosure genuinely lives in a `**Cascade — …:**` continuation
  marker — and swapping the narrow one onto the measurements side reopens the defect round 3 had
  just closed. So the *mechanism* is shared and the terminator stayed a parameter, with both
  constraints pinned by a test so the policies cannot be unified by tidiness later.
- **`_references_any`.** The obvious fix for a composition claim discharged by a docstring mention
  is to tighten the check to code identifiers. Measured first: `sweep/engine.py` composes the
  signature object through the `SignatureProvider` / `StatisticReducer` **protocols**, never by
  concrete name, so tightening alone would have produced a false failure — the outcome that
  function's own docstring calls worse than a false pass. Both halves shipped: the gate tightened,
  and the registry entry made to name what actually justifies its claim.

## 5. Calibration against the recorded baseline

`review_process.md` §6 sets the wrong-finding baseline at the `mmd/` round's **2 of 14 ≈ 14%**.

This round: **45 lens findings adopted, 1 corrected on re-verification** (the `asarray` claim
above), plus 1 error in my own brief corrected by an agent. That is **1 of 45 ≈ 2%**, inside the
baseline — but the comparison is weak and should not be read as a lens improvement. The reason is
structural: every finding this round was re-run by the orchestrator before adoption, and the
`Demonstration:` field is mandatory in all six briefs, so a finding that could not be executed never
became one. The honest reading is that the verification step is doing the work, not that the agents
got better.

**The two silent lenses.** `review-test-vacuity` had recorded **0 findings in its one previous run**
and `review_process.md` put it on probation. It returned **7, all verified**, and four of them were
in code written hours earlier — so its probation ends here. `review-conformance` still has never
fired; its precondition remains real and it stays on probation.

## 6. What remains on this surface

- ~~The three modules in `PENDING`~~ — **adjudicated the same day; `PENDING_CEILING` 3 → 0.** All
  three resolved under the two existing exemptions rather than needing a new principle, and the
  partition the gate draws came out clean: code that *reports* a verdict is guarded, control and
  calibration machinery feeding an aggregate is exempt with the protocol section that makes it so.
  `genuineness_control` at B = 50 cannot be bound by the floor at all — §6.8.6's rule is
  `ES_without_s < the §9.2 floor`, so the gate reads an effect size and never a p-value (verified
  in `controls/genuineness.py`); `uniformity` is `era_uniformity`'s p-value-stream-into-K-S case one
  section over; `power_sweep` is `event_set_calibration`'s "sets the thresholds a verdict is read
  against", and §6.8.3's pass/fail is a power *curve* aggregated over simulations.
  **What the adjudication also had to add:** two of the three were running at `B = 10_000` with
  nothing enforcing it, and declaring the guard inapplicable would have left the default free to
  fall. `test_exempt_calibration_runners_still_default_to_the_floor` pins it — not a guard on a
  verdict, a ratchet on a constant.
- The residual hole `INLINE_PERMUTATION_MODULES` states plainly: a *new* module running an inline
  permutation loop with no guard and no import of the guard is invisible to every mechanism in that
  file. Closing it needs a declared marker on the module, which is a protocol decision.
- `Appendix A` and `Lock-in clause` are now reconcilable and unreconciled. Reconciling Appendix A is
  a row-by-row diff of the Locked Hyperparameter Table against each section it cites — the defect
  class CLAUDE.md already records a month of, in its own copy of the φ-c grid.

---

## 7. Appendix A, reconciled the same day

Reconciling Appendix A was impossible before this round and became the obvious next task once it
was not. The round made it *classifiable* (the heading universe, §1) and then *dischargeable*
(the `§Appendix A` citation form, round 3) — and a burn-down item that cannot be discharged is
worse than one nobody has started, because the gate's own remedy is to undo the work.

**Method.** The table was extracted mechanically — 72 data rows of `| Parameter | Symbol | Value
| Section |` — and each row's value checked against the section it cites. A token-presence pass
put 70 of 72 "clean", which is *not* a reconciliation: a number appearing somewhere in a section
does not mean the section fixes that value for that parameter. So the real pass surfaced the
backing sentence for every row and read it, and the rows where the scorer picked a heading or the
wrong sentence — 14 of them — were read against their sections directly.

**Result: 71 rows agree. Every row cites a section, and every citation resolves to a real
heading** — a check `tests/audit/test_amendment_cascade.py` has run for amendment entries since
2026-08-27 and had never been run on this table.

**The 72nd row was one end of a cascade that stopped three sections short.** Appendix A said the
battery's Bonferroni fallback was `α/4 = 0.0125`; §7.7 said `α/5 = 0.010`. The 2026-09-01
amendment had made §6.9.9 the fifth primary test and moved the divisor — and its own "Sections
affected" field records `§9.4 … "four" → "five"`. §9.4's scope and power statements were updated;
its **fallback parenthetical was not**, so §9.4 contradicted §7.7 numerically inside the section
that adopts the fallback. §10's contingency, §7.7's justification prose and §7.7's attribution
rule 4 were also still on the old count.

**And the value the cascade was propagating was itself wrong.** §7.7 defines the divisor as "the
count of primary tests entering the attribution rules" and then fixed it at 5 — but §6.9.9 is
"engaged only for a base Outcome 8", so the count is 4 in general and 5 for a base Outcome 8. The
clause contradicted its own definition one sentence later. Propagating α/5 into the other three
places would have spread a wrong number *correctly*, which is why the round stopped and put the
choice up rather than patching: **the do-not list's rule is to diagnose the mechanism before
moving the number, and here the mechanism was that the number should not be a constant.** The
divisor is now conditional (`docs/amendments.md` 2026-09-08), and rule 4 reads "every *engaged*
primary test not-supported" rather than "all four", which was under-specified exactly where it
named Outcome 8 as its example.

**A false claim caught in the amendment before it was committed.** The entry's cascade statement
first read that `proposal_v2.tex` "carries neither the divisor nor the primary-test count". It
carries the count — "The five primary verdicts are \emph{not} Bonferroni-corrected as independent
tests", line 331 — and that sentence is correct before and after, because the battery still has
five primary tests; what changed is how many are *engaged*. The no-cascade conclusion survived;
the reason given for it did not, and the reason is what a future reader would have checked.

**Made durable.** `tests/audit/test_appendix_a.py` holds the table's structure — every row cites
a resolvable section — and pins the specific invariant that broke: wherever the divisor is
stated, both arms are stated. Both halves are power-tested by reinstating the defect. What the
gate deliberately does *not* do is check values against prose, because the values are prose
("linear on φ-weighted signature", "_selected on tuning set_"); that stays a reading, and this
section is the record of it.

**`E1_SURFACE_CEILING` 35 → 34.** The first move in that direction that is *work* since 43 → 33 —
the two in between were a corrected count and a corrected denominator. Five Study-1 entries
already derived from Appendix A and named it in their `source`; all five cited it by bare label,
which the new citation form does not accept, so converting them was the honest cascade of round
3's decision rather than a new entry invented to satisfy the gate.
