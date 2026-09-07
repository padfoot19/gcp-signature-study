# How a code-review round is run

Written 2026-08-25, after the `src/gcpsig/paths/` round, so the protocol is not re-derived
per surface. Every rule below names the measurement or incident that produced it.

## The shape of a round

1. Rebuild the review branch from current `main`.
2. Run `/code-review max` (generic) **and** whichever lens agents pass their preconditions.
3. Adjudicate. Fix. Mutation-check each fix.
4. Convert the round's recurring class into a `tests/audit/` gate.
5. Write up, including what the round got wrong.

## 1. The branch

`scripts/prepare_review_branch.py` builds it backwards from a base commit so the diff *is* the
surface. Non-negotiables it enforces: faithful subset of `main`, import/collection/typecheck
closures resolved, secret scan, ~8,000-line budget.

**Rebuild every round.** A branch is stale the moment `main` moves, and a stale branch
re-reports closed defects — which has cost this project a wasted finding before.

**Split anything over budget.** `acquisition/` is 3,100 src + 4,477 tests; `controls/` is
10,606 + 9,504. `parse.py` + `clean.py` is the natural first cut of `acquisition/`.

### The closure was resolved against the wrong tree until 2026-09-07

`gcpsig` is installed editable, and its `.pth` hard-codes the **original** source tree. The
script's import and collection probes ran a bare `.venv/bin/python -c "import gcpsig.x"`, so on
any machine with that install they answered from the developer's main checkout rather than from
the half-built branch — and reported the closure complete for modules the branch did not carry.

Measured 2026-09-07, building `alternatives/` in a clean worktree: the script announced a
resolved closure, and the branch then failed on `gcpsig.paths.features` the moment `PYTHONPATH`
pointed at its own `src`. **The only honest probe was mypy**, which takes paths rather than
imports — so the single visible symptom was "type-check closure did not converge", which reads
as a mypy quirk rather than as the closure being genuinely incomplete.

Two consequences worth stating plainly:

- **Branches built before this date may not import on their own.** Nobody noticed because a
  reviewer working in the main checkout has the same editable install, so *their* imports also
  silently resolved to `main` — and for a faithful-subset branch the values agree, so nothing
  looked wrong.
- **The honest closure is much larger than the old one looked.** With the probes corrected,
  `alternatives/` pulls in the aggregator, `power_sweep`, `network/phase5` and `supervised/test_a`
  — the eager package `__init__` re-exports `--no-closure` already documents. A branch that
  looked tidy was tidy because the resolution was fake. Prefer `--no-closure` and a brief that
  says the branch is a *reading* surface, over a closure that quietly swallows the codebase.

Fixed by pinning every probe to `PYTHONPATH=src` and asserting provenance before resolving, the
same guard and the same reason as `scripts/mutation/run_slice.py`'s `assert_import_provenance`.
This is the third instrument in this repository found reporting success while measuring nothing —
see `docs/testing_instructions.md` §6 for the other two, a stale `.pyc` and two mutation shards
sharing a working copy. The family resemblance is worth internalising: **when an instrument's
result looks clean, ask what it would have said had it been measuring nothing at all.**

### Governance documents are read from `main`, never put on the branch

`amendments.md` (2,964 lines) + `pre_registration.md` (1,029) + `commitment_registry.yaml`
(1,115) is **5,108 lines against an 8,000-line budget**. Putting them on the branch is not
viable and mis-frames context as surface.

```
git rev-parse main          # record once per round; every doc quote carries this sha
git show main:docs/amendments.md
```

**Name every ledger that has already adjudicated something on the surface.** The `mmd/` brief
listed `pre_registration.md`, `commitment_registry.yaml` and the round's own write-up, and
omitted `optimization_ledger.md` — where two of the generic pass's fourteen findings had
already been measured, priced and **declined** on 2026-08-24. The reviewer re-derived a 22×
measurement the ledger records as 22×. That section exists to prevent exactly that, and it
cannot work if the brief does not point at it. Cost: 2 findings of a 14-finding budget.

The doc is then current by construction, so the staleness hazard that motivated
`reconcile_stale`'s `docs/` drop cannot recur.

**The mirror hazard, stated so it is not discovered later:** a current doc read against branch
code could report a divergence `main` does not have. That is possible only if the branch code
is stale, which step `[4/6]`'s faithful-subset check already forbids for every file present.
Put that sentence in the branch's commit message, and tell reviewers not to report "`docs/` is
absent" as a finding.

## 2. Lenses, and the precondition each must pass

Compute the precondition **before** spending anything. All three are free.

| lens | precondition | cadence |
|---|---|---|
| `/code-review max` (generic) | always | every surface |
| `review-claims` | always — it is the largest class | every surface |
| `review-conformance` | the surface cites a paper absent from `test_provenance_audit.md` §12.1, **or** has uncited numerical method code | when it fires |
| `review-commitments` | `pre_registration.md` headings name the surface's module | every third surface, and after any amendment |
| `review-test-vacuity` | always, but **after** the mutation harness has run | every surface |

Typically **3 agents**, not five. `review-commitments` scored 1 of 15 last round and the
registry already has a CI gate; its yield spikes when the *protocol* changes, not when code
does.

**The generic pass is not redundant.** It owns a class no lens covers: boundary and invariant
defects — a guard reading a quantity computed at a different pipeline stage than the invariant
it protects (`egg_ids` computed before a reindex, `valid_mask` after). That was 3 of 15
findings, 20% of the yield, and it is why this is *supplement*, not *replace*. Set lens yield
expectations against the 7-claim slice, not against 15.

Run the mutation harness **once per surface**, not per round — it is the expensive instrument
and its result is stable until the surface changes.

## 3. Adjudication

Two of fifteen findings last round were **wrong**, and both had the same shape: they proposed
a *change* without checking what depends on the thing. One would have deleted code an existing
test deliberately defends, trading one defect for another. That is a missing-precondition
problem, and it has a mechanical fix.

- **`Dependents checked:` is mandatory** on any finding proposing a deletion or a tightening —
  the search command and its **full** output. A finding without it is returned, not
  adjudicated. In both wrong cases the defending test would have appeared in the grep.
- **Pre-committed prediction** per finding, before any fix: *"if this is real, `<command>`
  passes now and fails after."* `scripts/mutation/adversarial_bugs.py` proves the discipline
  works here — its round 2 had predictions wrong 7 of 12, which was the informative result.
- **Before accepting any "remove this" proposal, check what defends the current behaviour.**

### Verification tiers

| tier | meaning |
|---|---|
| `[M]` | mechanical — ships with a command and its output; re-runnable in seconds |
| `[V]` | orchestrator reproduced it independently. **Mandatory** for anything proposing a code change |
| `[A]` | agent's evidence alone; carried, re-checked at fix time |

`[V]`/`[A]` are inherited from `docs/proposal_v2_review_2026-08-16.md`; `[M]` is new, and most
lens findings should reach it.

### Caps

**8 findings per agent, ranked, with an explicit cut list.** State the ranking criterion — *a
claim whose falsity would change a reported number outranks one that would not*. Caps cost
real work: commit `8abe18b` is literally "the four items the review's 15-item cap cut". A cut
list is cheap for the agent and lets the round reopen selectively instead of re-running.

## 4. Output layout

- Per axis → `.review-wip/review_<axis>.md` (gitignored). Header naming authorities and the
  `main` sha, a method note, severity counts, then findings.
- Triage → `docs/<surface>_review_<date>.md`: §0 one-paragraph summary; §1 Tier 0 blocking
  (full prose, `[V]`); §2 Tier 1 substantive (table: `# | Defect | Sources | Authority`); §3
  Tier 2 completeness.

The **Sources** column (`C8 · S3 · M10`) tracks cross-axis corroboration — a finding three
lenses hit independently carries more weight than one that appears once.

## 5. Convert as we go

A persona finds a defect once; an audit test finds it forever. After each round, promote the
recurring class into `tests/audit/`, which CI runs **by name**.

The `scripts/` round's recurring class was not a code defect at all: **a recorded conclusion
whose harness was amended underneath it**, three times off one amendment. It became
`tests/audit/test_measurement_cascade.py`. Note what that gate does *not* claim — it makes the
affected-measurement list enumerable, not complete — and note that it fired on the very
amendment entry that adopted it, which is the cheapest power test a gate ever gets.

Every new gate must **kill a constructed instance** of the defect it targets, and must carry a
power test proving its own discovery step is not vacuous — the pattern
`test_the_walk_finds_the_known_array_dataclasses` already uses. A roster-driven gate whose
roster silently narrows is this project's most-rediscovered defect.

**State each gate's honest limit in its docstring.** The single-implementation registry entry
proves its four named consumers exist; it cannot see a fifth that inlines the arithmetic, and
one such copy is known (`scripts/study1_phase5_instrument_comparison.py::build_subpaths`).

**Some classes are not mechanically checkable, and saying so is part of the job.** You cannot
compare prose to an assertion, so "this gate asserts something narrower than its docstring
claims" has no gate — the only instrument is mutating the gate itself. Guard-input-provenance
(the `egg_ids` class) needs to know which variables are semantically paired, which is the
analysis itself; it belongs in the generic reviewer's brief as a hint, not in CI.

## 5a. Classify every finding, and report E1 as the headline

Each finding in a write-up carries a class from `docs/finding_taxonomy.md` — E1 protocol, E2
conformance, E3 robustness, E4 verification, E5 record. The round's headline convergence number
is its **E1 count**, not its total.

This exists because the totals were producing the wrong feeling. The `mmd/` round found 20
things and **11 were E4** — tests that could not fail. None of those made a reported number
wrong; they made one unguarded. Counted together with E1 they read as "the science is still
broken", which was not what the evidence said. Measured trend across rounds: E1 went
**4 → 1 → 1 → 0 → 0 → 1** (`docs/finding_census_2026-08.md`). The trailing 1 is the informative one: it came from a lens walking the *protocol*, not from re-reading code, which is why E1 tracks the reconciliation burn-down rather than the review calendar.

**Know the E1 exposure before the round starts.** Check which of the surface's pre-registration
sections are in `commitment_registry.yaml`'s `e1_surface.carries_commitments`; that is where an
E1 or E2 can be, and it is knowable in advance. The `mmd/` round's two E2s were at §6.7 and
§6.9.4 — both on that list. The protocol was right and nobody had read it against the code.

**A surface is E1-closed** when all its sections are reconciled and the round yields 0 E1.
Re-reviewing an E1-closed surface should yield E3 and E4 only. If it yields an E1, that is a
genuine surprise and worth stopping for.

### The burn-down is what makes this terminate

`e1_surface.carries_commitments` is the ~30 commitment-bearing sections still unreconciled —
the whole remaining E1/E2 surface. `E1_SURFACE_CEILING` in `gcpsig.audit.commitments` pins the
count so it can only decrease, and `check_section_scope` asserts the partition is exact so a
section cannot leave by being unclassified rather than by being worked.

Reconciling a section either finds an E1/E2 or proves none is there. Both shrink the bound.
That is the difference between review that ends and review that does not, and it is why the
containers and narrative prose are separated out: 21 of the 51 unreconciled sections carry no
rule *by their own labels*, so counting them was making the job look 70% larger than it is.

## 5b. Regenerate the coverage map when the round *completes*

`docs/review_coverage.tex` → `review_coverage.pdf` is the one-page picture of which surfaces
have been reviewed, which were only carried as a dependency, and which have never been on a
branch at all.

**The trigger is a status change, not a fix.** Regenerate when a red or amber entry turns
green — i.e. a surface has been fully reviewed and its findings closed — *and the next branch
has not yet been built*. Deliberately not after each finding is fixed: a round is not finished
because its findings are closed, and a coverage map updated mid-round claims a surface is done
while its own write-up is still open. The gap between rounds is also the only moment the
answer is stable, since building the next branch immediately re-opens the question.

So the sequence at the end of a round is: suite green → commit → push → **regenerate the
coverage map** → rebuild the next review branch.

Rebuild with `latexmk -pdf` in `docs/`, commit the `.pdf` in the same commit as the `.tex`,
and refresh `/mnt/c/Users/ASUS/Downloads/files`, verifying the md5 — the same rule CLAUDE.md
sets for the proposals. Until 2026-08-27 this file lived **only** in that reading directory,
untracked, with a `.tex` already newer than its own `.pdf`: the exact staleness the LaTeX rule
exists to prevent, sitting one directory outside the repo where the rule could not reach it.

Two things it must keep doing, both learned the hard way:

- **Derive status from each branch's file *tree*, never from its name.** The 2026-08-24
  revision called `sweep/` unreviewed because `review/study2-sweep-inference` did not say so
  in its title.
- **Amber is not coverage.** "Carried" means a reviewer *could* have read the file, not that
  anyone did. `controls/` gates Phases 3–5 and has only ever been amber.

## 6. Record what the round got wrong

Every write-up carries a *what this round got wrong* section, matching
`docs/test_provenance_audit.md` §6. Baseline to beat: **2 of 15 = 13%** wrong findings on the
generic pass. Without tracking it there is no way to tell whether the lenses beat the generic
pass, and "we added more reviewers" is not evidence.

**Read the corrections list back off the files before writing it.** A write-up's "what this
round fixed" is a *claim about the repository*, not a record of intent, and it is checked by
nobody: on 2026-09-02 the §6.9 write-up listed a stale docstring among its corrections when the
edit had never run — its script aborted on an unrelated assertion earlier in the same file. The
string then sat unchanged through two commits, in the definition-of-record for a primary test's
first coordinate, and was found five days later by the angle that had been rate-limited out of
the round.

That is worse than the defect it claimed to close. A stale docstring is found by the next
reader; **a stale docstring recorded as fixed is not looked at again** — the write-up
actively redirects attention away from it. This is the same failure `docs/amendments.md`'s
cascade gate exists to prevent for section citations (a 2026-07-08 entry recorded a cascade as
discharged against the wrong section, and the claim stopped anyone looking for five weeks), now
observed in review write-ups, which have no gate. Until they do, `grep` each claim before
committing the write-up.

**Run the line-by-line angle last, not first.** Of the eight findings it returned on
2026-09-07, five were in code written during the round it belonged to, and the two that changed
a reported number were regressions introduced by that round's own fixes. New code has had the
least reading, and a scan that runs before the fixes exist cannot see them.

## Known blind spots

- **`scripts/`** — 220 KB, outside `scripts/mutation/generate.py`'s `src/gcpsig` root, outside
  CI's `mypy src tests`, and outside every review branch built so far. It produced the
  diagnostics the amendments cite. It has one confirmed live finding already.
- **Ledgers with no CI gate** — `optimization_ledger.md`, `freeze_provenance.md`,
  `study2_unblinding_discipline.md`. Only `amendments.md` and `commitment_registry.yaml` are
  machine-checked.
- **Measurements an amendment invalidated but nobody re-ran.** Closed as a *disclosure* rule on
  2026-08-27 (`tests/audit/test_measurement_cascade.py`) after it produced three recorded
  conclusions off one amendment. Still a blind spot in the part that matters: the gate checks
  that the list is *declared*, never that it is *complete*, and both mechanical discovery routes
  were rejected for cause — import closure would have missed the sharpest case, since the
  Phase-5 harness inlines its own copy of the lift instead of importing it. **Treat "which
  recorded measurements does this surface feed?" as a standing question for the reviewer.**
  `PINNED` was worked to zero on 2026-08-27, so all ten entries under the rule are live — which
  also means its three pin-guard tests are now vacuous by construction, and only
  `test_the_rule_is_actually_checking_entries` carries weight there.
- **Sections nobody has reconciled** — `commitment_registry.yaml`'s
  `coverage.section_scope.unreconciled` lists 51 of 64 pre-registration sections. The gate
  catches the *second* occurrence of a missing commitment there, never the first.
