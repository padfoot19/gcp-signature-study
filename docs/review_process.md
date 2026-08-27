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

### Governance documents are read from `main`, never put on the branch

`amendments.md` (2,964 lines) + `pre_registration.md` (1,029) + `commitment_registry.yaml`
(1,115) is **5,108 lines against an 8,000-line budget**. Putting them on the branch is not
viable and mis-frames context as surface.

```
git rev-parse main          # record once per round; every doc quote carries this sha
git show main:docs/amendments.md
```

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

## 6. Record what the round got wrong

Every write-up carries a *what this round got wrong* section, matching
`docs/test_provenance_audit.md` §6. Baseline to beat: **2 of 15 = 13%** wrong findings on the
generic pass. Without tracking it there is no way to tell whether the lenses beat the generic
pass, and "we added more reviewers" is not evidence.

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
