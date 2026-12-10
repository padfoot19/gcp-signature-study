# How a code-review round is run

Written 2026-08-25 after the `src/gcpsig/paths/` round, so the protocol is not re-derived per
surface. Restructured 2026-09-07: **no review branches, no generic pass, agents run one at a
time.** Restructured again 2026-12-07, at the owner's request: **the lenses run in two parallel
waves, and up to three disjoint surfaces are open at once** (§"Parallel rounds"). Cut on
2026-12-08, at the owner's request, after the first batch's measurements: **two lenses a round,
no wave 2, no linear pass, at most 4 agents at once** (§"Reduced roster"). On 2026-12-09, also at
the owner's request: **agents stop running the full suite on their own branches** (§"Fewer full
runs"). Every rule below names the measurement or incident that produced it.

## The shape of a round

*(Since 2026-12-07. From 2026-09-07 until then, step 2 ran the whole roster one agent at a
time; that shape and its reasons are kept below, under "Why one at a time", with what now
replaces each reason.)*

1. Name the **chunk** (an explicit file list) and the commit sha, **S0**. No branch is built.
2. **Wave 1.** Launch together, all on S0, every lens from 1 to 6 that passes its precondition
   (§2). Start the mutation campaign at S0, on the clusters, at the same time.
3. **Adjudicate and fix as each lens reports**, without waiting for the rest. Merge duplicates,
   classify (§5a), verify by stake (§3, "Verification tiers"), and take every E1 to the owner. One
   fixer agent per surface commits the fixes on a branch from S0, one commit per lens; the
   orchestrator merges it, giving **S1**. Re-run the campaign on the functions the fixes touched.
4. **Wave 2.** Fix-review (`review-fix-diff`, reading `git diff S0..S1`) and test-vacuity run
   together on S1. Merge their fixes, giving **S2**. Then the line-by-line lens runs last, on S2.
5. Orchestrator reading pass over the chunk.
6. Convert the round's recurring class into a `tests/audit/` gate.
7. Write up, including what the round got wrong — with every corrections claim grepped back off
   the files before it is written.

## Parallel rounds (owner, 2026-12-07)

The owner asked for review to run in parallel two ways at once: several disjoint surfaces at a
time, and several lenses on one surface at a time. Agent 39's sizing of the pre-R verdict path
(`docs/drafts/review_plan_pre_r.md`: 14 rounds, 42,409 plan lines) put the serial process at
about 42 review-days. Each reason serial order was adopted for is kept below with what now
does its job (§"What replaces each reason"). The rules:

- **At most 12 agents at once, of every kind together**: finders, verifiers, fixers, fix-review,
  vacuity, linear, and build agents. **At most 3 rounds open**, on disjoint file lists, each with
  its own named S0. Launches go a few minutes apart. *(Owner, 2026-12-07: 8 when the plan was
  approved, raised to 12 the same afternoon. Fan-outs of ten and eleven agents lost every finder
  in the `scripts/` round and five of eleven on 2026-09-02, which is why findings are written to
  file as they are verified and a cut-off agent is resumed, not relaunched.)*
- **A lens writes each finding to its file the moment it is verified**, at
  `.review-wip/<round>/review_<lens>.md`, not at the end. An agent cut off by a session limit is
  resumed by SendMessage from that file, never relaunched blind. A round stops between waves with
  everything before it committed.
- **Each wave-1 brief names the other lenses' remits in one line each**, so a lens stays in its
  lane. A finding in another lens's remit goes to the cut list as `→ <lens>`, not into the eight.
- **Verification is split by stake** (owner, 2026-12-07; §3, "Verification tiers"). The
  orchestrator reproduces every E1 and every finding whose stake is `number` or `verdict` (`[V]`).
  A verifier agent that did not find it reproduces each `record` finding (`[R]`), and the
  orchestrator spot-checks about one in five; a wrong `[R]` sends that verifier's whole batch
  back to `[V]`.
- **`none`-stake findings are logged, not chased.** §5a already says the class does not converge.
  A lens gives each one a single line in a none-stake log outside its cap; it is not verified,
  fixed or written up beyond a count, and the cap of 8 goes to `record`, `number` and `verdict`.
  The exception is test-vacuity on a test that guards a verdict slot: that is pinning work, and
  stays under the cap.
- **Pipeline, not barrier.** A lens's verified findings go to the fixer as soon as that lens
  reports. One commit per lens, so a bad fix stays revertible on its own. Commitments' fixes land
  first when it has any, because protocol fixes ripple into code; the rest land in the order their
  lenses report.
- **The mutation campaign starts at S0, alongside wave 1.** After the fixes it re-runs only on the
  functions they touched. Its wall time leaves the critical path, and its survivors reach
  test-vacuity and the slot pins sooner.
- **Every lens gets the coverage map up front**: which of the chunk's lines run under which
  production entry point, and which under none (the review plan's measurement, Vanda job
  1711087). Lenses spend their reading on executed code. The unexecuted branches go to invariants
  as a priority list.
- **E1s come to the owner in a daily batch**, with options and a recommendation. A round closes on
  its code once every non-E1 finding is fixed. Its open E1s stay in the burn-down and block R,
  not the next batch, unless the fix they imply changes code another open round reads.
- **Seams that cross surfaces.** Wave 2 of a round runs on an integration commit that holds the
  other open rounds' merged fixes. Once a surface's round has closed, any later merge that touches
  its files gets a fix-review agent on that merge's diff before main moves. One delta round
  before R reads whatever is left: every line changed after its round's S0 that no fix-review read.
- **Shared files are the orchestrator's.** `docs/commitment_registry.yaml` is edited only by the
  orchestrator, and the binding documents only on the owner's decision about the text. Fixers
  propose registry edits in their reports.
- **A linear pass over a chunk well past budget is split.** Two linear agents read the two halves
  at once, and both read the function on the boundary. The first is round 3's composer, at 4,851
  plan lines.

### Measuring whether it pays

The project's rule is to revert a change that misses its measured goal. Record for each round:

- days from S0 to close;
- the duplicate share in wave 1;
- how many findings wave 2 makes against the round's own fixes;
- agents cut off and resumed;
- `[R]` spot-check failures.

The first batch is the pilot, and its measures go to the owner before the second starts. If
duplicates eat most of wave 1's budget, or wave 2 stops catching regressions in the round's own
fixes, adjust the shape; if it does not deliver, go back to serial.

### Which model reviews (round 11 pilot, 2026-12-07; owner's decision)

Round 11 (Phase 1, S0 `4f6b437c`) ran all six wave-1 lenses on both Fable 5.2 (effort `high`) and Opus 5.5. The two sets used the same brief and the same frozen tree, and each set was blind to the other. Every number- and verdict-stake finding was reproduced by the orchestrator; every record-stake finding was checked by a verifier of the other model.

- **Results, after matching duplicates:**
  - 17 distinct number- or verdict-stake defects;
  - 8 found by Opus alone and 8 by Fable alone, so the models overlapped on **1**;
  - none refuted on either side.
  - One scope caveat: two of Fable's eight came from reading the pinned registry snapshot, which the brief did not list. The overlap is 1 in 15 without them.
- **The rule fixed before the pilot** gave Fable for every finder, since it found verified number- and verdict-stake defects Opus missed.
- **The measurement says more than the rule:** at this surface, one model alone misses about half of what two find.
- **The owner's decision, 2026-12-07: Opus 5.5 for every review agent**, for simplicity and economy, under a tight schedule and token budget. The build process had been thorough.

The finding counts and the match table are in round 11's write-up. The cost of the choice is the measurement above: expect a single-model round to leave findings of the kind the other model would have caught.

## Reduced roster (owner, 2026-12-08)

Batch 1 (rounds 1, 8 and 11) ran the full parallel roster on Opus 5.5. In about 12 hours it hit the 5-hour usage limit three times, and each time every running agent was cut off. The owner asked for the workload to come down. Batch 1 was the pilot that §"Measuring whether it pays" said would be measured, so the cut follows its numbers.

**What batch 1 measured.** Token figures are each agent's total as reported when it finished.

| | round 1 | round 8 |
|---|---|---|
| wave 1, six lenses | 1.08 M tokens | 1.47 M tokens |
| findings in the caps | 19 | 24 |
| duplicates across lenses | 2 (11%) | 6 (25%); one defect was found by four lenses |

Wave 2 ran only on round 11:
- fix-diff found **nothing in the cap** and cost 357 k tokens;
- test-vacuity found three E4 test gaps and no code defect, at 330 k.

Unique E1, number and verdict findings by lens, rounds 1 and 8 together (`.review-wip/R1/adjudication.md`, `.review-wip/R8/adjudication.md`):

| lens | unique E1, number and verdict findings | tokens, both rounds |
|---|---|---|
| commitments | 6 | 0.46 M |
| seams | 3 | 0.53 M |
| invariants | 3 | 0.60 M |
| reuse | 3: one E3, and two E4 test gaps (the class the campaign measures) | 0.20 M |
| conformance | 1; every method named in round 8 checked conformant | 0.56 M |
| claims | 0: one stale binding text (E5 · record), the rest docstrings | 0.20 M |

A round run in full cost about 2.5 M tokens. The eleven rounds left, plus the delta round, came to about 28 M at that rate.

**The roster since 2026-12-08:**

- **Wave 1 is two lenses,** launched together on S0, with merged remits written into the brief:
  - **protocol** (`review-commitments`, plus the binding-text half of `review-claims`): it walks protocol → code over the sections the round touches. It flags binding text left stale by an amendment, such as round 1's "five criteria" against six;
  - **behaviour** (`review-invariants` plus `review-seams`): degenerate inputs, guards and cross-file contracts on the verdict path. It reads the coverage map's executed functions first, and gives the not-executed ones a reachability verdict only. The precondition script's duplicate-name list goes into its brief as leads, in place of a reuse lens.
- **Conformance runs only for a method not yet checked.** The brief lists the methods already checked so the lens does not re-derive them. As of rounds 1, 8 and 11 these are:
  - the MMD estimator and the permutation engines;
  - the event bootstrap;
  - Test B's Westfall–Young and Test C's label permutation;
  - HC3, κ, the delta method and the percentile bootstrap.
- **Stake rule:** a lens reports only E1, `number` and `verdict` findings, plus a `record` finding where the protocol itself requires the record item ("…is reported"). Everything else gets one line in the none-stake log and is not verified. **The cap is 6.**
- **No wave 2 and no linear pass.** Each is replaced:
  - *fix-diff:* the fixer shows each fix's test failing under a mutated call site (exit 1) with an unmutated control passing. The orchestrator reads the fixer's diff before merging, and the full Vanda gate runs on the merge;
  - *test-vacuity:* the mutation campaign measures source-side vacuity exactly. Its coverage map is extended to `scripts/`, so the drivers are mutated too;
  - *linear:* pinning a slot needs an independent oracle, a mutation kill and a degenerate-input battery (`docs/verdict_surface_audit_2026-11-09.md`). The behaviour lens and the campaign supply these.
- **Campaigns** stay one per round, started at S0, priced in two stages: coverage and baseline first, then the mutant stage at its measured price. *Superseded 2026-12-09: one end-of-review campaign (below).*
- **Survivor adjudication:** one agent per batch, not per round. *Superseded 2026-12-09 with the campaigns.*
- **Verification:** the orchestrator re-runs every E1, `number` and `verdict` finding (`[V]`). `record` findings are carried on the lens's evidence (`[A]`). No `[R]` verifier agents run.
- **At most 4 agents run at once,** of every kind together (owner, 2026-12-08). Two rounds are open at once, at two lenses each. A round's fixer takes a slot as its lenses finish.
- **The delta round** reads every fixer diff since its round's S0, with one protocol lens and one behaviour lens. This is where the dropped fix-diff work goes, so the delta round grows, but it runs once.

**Expected cost:** about 1.0 M tokens a round (0.6 M wave 1, 0.3 M fixer, 0.1 M adjudication), so about 11–12 M for what is left.

**What the cut gives up, and how it is watched:**

- Claims at docstring stake, and reuse's latent duplicates, go unfound. Neither moved a number or a verdict in batch 1.
- Fix-diff's regression check now rests on the fixer's mutants and the gate.
- After batch 2, measure the same tables and compare them with batch 1. If the two-lens roster misses a class that batch 1's dropped lenses caught, that goes to the owner before batch 3.

The sections above and §2's table are kept as the record of what ran until 2026-12-08.

### Why one at a time (2026-09-07 → 2026-12-07)

Agents were run as a parallel fan-out until 2026-09-07. Serial is better for four reasons,
three of them measured:

- **Each agent reads the fixed code.** The line-by-line scan found that *both* of its
  number-changing findings were regressions introduced by that same round's fixes. Parallel
  agents all read the pre-fix tree and structurally cannot see that class; serial makes every
  agent after the first a check on the preceding fixes.

  *Measured most clearly on `l2/` chunk 2, 2026-09-13* (`docs/l2_chunk2_review_2026-09-13.md` §3).
  14 of 52 findings targeted code written by an earlier round of the same chunk, and they rose
  by round — `0, 4, 0, 1, 1, –, 3, 5` — so **the last two lenses found 8 of the 14**: a guard
  that suppressed the invariant beside it, a flag that blocked the job that writes the artifact,
  a test pinning a sentence that was false. State the comparison carefully, because it is easy to
  state wrongly: a fan-out over the opening commit would not have *missed* those 14 — they did not
  exist yet. It is that **in a fan-out every fix lands after every lens has run, so no lens ever
  reads a fix**, and all 14 would have shipped as written.
- **Duplicate suppression becomes real.** 4 of 11 findings in the 2026-09-01 round were
  cross-lens duplicates — 36% of the budget against a hard cap of 8 per agent. Each brief
  carries the running closed-findings list, so the cap buys eight *new* findings.
- **No fan-out cliff.** Session limits killed all ten finder agents in the `scripts/` round and
  five of eleven on 2026-09-02. Serial cannot lose a round to a burst limit; at worst it stops
  between agents with everything before it committed.
- **One angle per commit**, so a bad fix is revertible without unpicking a round. A round's
  `git log --oneline` reads as the roster in order, and a skipped agent is visible without
  reading the write-up.

The cost, stated plainly: serial destroys **cross-lens convergence**, which the 2026-09-01
write-up called "the strongest corroboration this process has produced". Once agent 1's finding
is fixed, agent 2 cannot independently confirm it. That is accepted because convergence was a
*confidence* signal rather than a finding-generation mechanism, and it is replaced by something
stronger — the orchestrator re-runs every finding before adopting it, a check that has already
retracted three agent claims two agents agreeing would have waved through.

### What replaces each reason (2026-12-07)

| what serial order protected | measured as | what does that job now |
|---|---|---|
| every later lens reads the earlier lenses' fixes | `l2/` chunk 2: 14 of 52 findings were in code the same round had just written, and the last two lenses found 8 | wave 2 runs after every fix has landed. Fix-review reads only the round's fix diff and what depends on it; test-vacuity, then linear, read the fixed tree |
| the 8-finding cap buys new findings | 2026-09-01: 4 of 11 were cross-lens duplicates | lane remits in every wave-1 brief; duplicates merged at adjudication and counted. Cross-lens convergence comes back as corroboration in the Sources column |
| no fan-out cliff | all ten finders lost in `scripts/`, five of eleven on 2026-09-02 | at most 12 agents at once, launches spaced out, findings written to file as found, resume by SendMessage |
| one angle per commit | a readable `git log`, a revertible fix | still one commit per lens |

The orchestrator's re-run, which serial order made affordable for every finding, now covers every
E1 and every `number` and `verdict` finding. `record` findings are reproduced by a verifier agent
that did not find them, and spot-checked.

## One end-of-review campaign (owner, 2026-12-09)

**The pre-R review runs one mutation campaign, at its end, not one per round.** It comes after the
delta round, once the code has stopped moving, and it mutates the **deciding functions of the 33
verdict slots** (`docs/commitment_registry.yaml`), the scope pinning needs. Its survivors are
adjudicated once. Pinning keeps its three conditions: an independent oracle, a mutation kill and a
degenerate-input battery. Only the timing of the kill moves.

Why (the owner's question was whether the runs could be made cheaper, and how essential they are):

- **A per-round campaign measures code that later fixes change.** Every earlier campaign's survivors
  had to be replayed at a newer commit before they could be adjudicated
  (`scripts/hpc/mutation/campaigns/README.md`). A campaign on code that has stopped moving is
  adjudicated once.
- **The cost was never the compute.** The prices quoted per campaign (r11 2,432, r1 2,016, r8 1,696
  core-hours) are strict ceilings, with every mutant at the 7,200 s budget. The last comparable
  campaign, `ctlrest`, used 211.6 core-hours for 2,025 mutants, about 5 % of its ceiling. What a
  campaign costs is the queue wait (Atlas's parallel pool was full on 2026-12-09) and the
  adjudication of its survivors.
- **What a campaign finds is E4:** lines that could be wrong without a test noticing. It does not
  find a wrong number directly. Those gaps matter at the end, when the tests must hold the final
  deciding code, more than at each round's S0.

What this replaces: step 2's "start the mutation campaign at S0" and step 3's re-run on the
functions the fixes touched, for the pre-R rounds. The three campaigns submitted for rounds 11, 1
and 8 (Atlas `1056138`–`1056140`) were deleted while queued, before any started. Their records stay
in the campaigns README. The rule that the delta round reads every fixer diff is unchanged.

## The delta round's shape (owner, 2026-12-10)

**Size.** Measured at `ed3f0865` before the round was planned. The lines changed since each round's S0 come to about 9,500 in the fourteen rounds' own files, plus about 3,300 in files no round read.

| Kind of line | Lines |
|---|---|
| Code, in the rounds' files | ~4,600 |
| Comment, docstring or blank, in the rounds' files | ~4,900 |
| Library code no round read: `polynomial_feature.py`, `timing_archive.py`, `enrichment.py` | ~430 code + ~530 prose |
| Measurement-only scripts | ~1,230 |
| Tooling | ~700 |
| Job files | ~650 |

**Scope.** About 5,000 lines of code: the rounds' files plus the unread library code. Five rules set it:

- **Code only for the behaviour lens.** The protocol lens also reads new docstrings and comments, because a stale statement of a rule is a protocol finding.
- **Mechanically verified prose is skipped.** The four citation re-point commits (`b2061b3a`, `2ee192f7`, `2ef63d34`, `fd649f47`, about 570 lines) were checked by re-applying the drafts and by a token comparison.
- **Measurement-only scripts and tooling are left out.** This is §5's existing rule for measurement-only scripts. The end campaign and the full suite exercise the tooling.
- **The protocol lens works from the list of amendment entries applied since the rounds' S0s.** It traces each entry to the code that carries it, rather than reading for one.
- **A byte-identical change is checked by its proof.** The reviewer confirms that its byte-equality test runs through each real call site (mutate the call site), and does not read it line by line.

**Shape: one round, two agents a lens.** There is one S0, one adjudication, one fixer and one full suite. Each lens's two agents read about 2,500 lines each: one takes the battery and the polynomial feature, the other everything else. That puts four agents running at once, the whole cap.

The single reading agent stays within §1's 3,000–3,500-line budget. The 5,000 code lines sit inside about 10,000 lines of file content, so one agent a lens would read the later files thinly, with nothing to show which.

**Timing.** The round opens once every owed build has landed: the compute cut's builders A and B, Phase 1's 2026-12-08 first to sixth entries, the twenty-ninth entry's period geometry, [B-2]'s stratified composition and the twenty-eighth entry's depth facets.

**The alternative not taken** was two halves of about 2,500 lines, the settled half opening at once. Its head start (about a day) roughly equalled a second round's overhead (about half a day). The owner chose one round as simpler, with one batch of findings to decide on.

## Fewer full runs (owner, 2026-12-09)

The owner adopted this rule on 2026-12-09 without a prior measurement ("for this once ... it's
reasonable enough"). It is a judgment, not a measured result, and it is recorded as one.

**An agent does not run the full suite on its own branch.** It runs the tests its change can
reach, computed by `scripts/hpc/gate/affected_tests.py`:

- the tests that import, directly or through other modules, anything it changed, including
  through a `conftest.py` on the test's path;
- the tests that name a script, document or module it changed;
- every audit in `tests/audit/`, which is what single-file runs missed in November (memory of the
  2026-11-20 push; §2.5 of `docs/testing_instructions.md`).

```
sel=$(python <integration worktree>/scripts/hpc/gate/affected_tests.py --repo "$PWD" --base s1-integrate-split --args)
# exit 3 and FULL: the change touches shared test setup, so the full suite runs instead
scripts/hpc/gate/vanda_gate.sh --wait --worktree -- -m "not network" $sel
```

**The full suite runs only at these points:**
- on the integration branch once per batch of merges, and always before a review round freezes
  its starting commit (S0) on it;
- before `main` moves or is pushed;
- before a commit is pinned for a cluster measurement;
- after the amendment apply pass, or any change to shared test setup (`conftest.py`, `uv.lock`,
  `pyproject.toml`, `tests/__init__.py`, `tests/_system_path.py`, the audits). The selector
  exits 3 for these.

**If a batch run fails,** a few quick targeted runs find which merge caused it.

**What the rule rests on** (`~/.cache/gcpsig-gate`, the 224 gate runs of 2026-12-06 → 09):
- 24 were full-suite runs, about 6 a day, each a median 27 minutes (at most 48), reserving 28
  cores and keeping a median 7.6 of them busy (284 core-h reserved, 73 used).
- 3 of the 24 failed, each on a real defect in the change under test.
- **A smoke check, not the measurement the owner waived:** on round 5's change (`ea92db6d` →
  its first gate tree `b6c278b8`), the selector picked all three files holding that run's four
  failures, out of 240 of the 408 test files. That change was broad (the event planner); a
  narrow change selects far fewer.

**What it can miss:** an import the static graph cannot see (a module name built from computed
strings) in a test that also never names the changed file. The full suite at the next
integration run is the net under it.

## 1. The chunk

A round reviews an **explicit list of files at a named commit**, on `main`. Nothing is built,
copied or checked out. The brief carries the list; the agents read the tree the code runs from.

**Budget: ~3,000–3,500 lines of src + tests.** That is what a reading agent demonstrably covers
carefully — the 2026-09-07 line-by-line scan read 3,152 lines and returned eight verified
findings. Split anything larger and say in the brief which chunk this is. Note the old
8,000-line figure counted import closure, which no longer exists as a cost.

**Name every ledger that has already adjudicated something on the surface.** The `mmd/` brief
omitted `optimization_ledger.md`, where two of that round's fourteen findings had already been
measured, priced and **declined** on 2026-08-24 — 2 findings of a 14-finding budget, spent on
work already done. `amendments.md`, `pre_registration.md`, `commitment_registry.yaml` and the
surface's own `*_diagnostics.md` are read directly; there is no longer any reason to exclude
them.

**Carry the running closed-findings list.** Each agent's brief lists every finding already
closed *in this round*, plus the surface's prior write-ups. This is the mechanism the serial
order exists to enable, and without it the 8-finding cap buys eight attempts instead of eight
findings.

*Since 2026-12-07* wave 1's lenses run together, so none of them sees the others' findings. Their
briefs carry the prior write-ups and the other lenses' remits instead. Wave 2's briefs carry the
round's full closed list.

### Which surface next, and what `network/` settled

`docs/review_coverage.pdf` holds the map; the ordering rule is **leverage, not size**, and one
standing exception sits on top of it.

**`network/` is DONE (2026-09-08, 1,416 lines src+tests at round start).** It was 9th by size
and was scheduled first for a reason that was not about `network/` at all: it was the cheapest
surface that could settle `review-conformance`'s probation (§6). **The scheduling paid.**
Conformance fired for the first time in the project's history and returned five findings; the
round produced **55 findings across eight lenses and a mutation campaign, and 3 E1s**, and
reconciled §6.7 — the primary object of a primary phase, which had **zero** registry entries of
any status when the round began. Write-up: `docs/network_review_2026-09-08.md`.

**`acquisition/` chunk 1 — DONE 2026-09-09** (`clean.py` + `validate.py`, 3,284 lines at
round start). All eight lenses plus the mutation harness; **52 findings**, six registry
entries where the surface had **zero**. Write-up: `docs/acquisition_review_2026-09-09.md`.
Conformance fired on its first clause and returned a clean verdict — `recipe.html` had never
been in `test_provenance_audit.md` §12.1, and the chain is now audited and null-calibrated.

> *The line here previously read "`validate.py` implements the GCP's own published analysis
> recipes **and cites none of them**". That was **false** and was retracted in §6 on
> 2026-09-08 — `validate.py` cites `https://global-mind.org/recipe.html` in its module
> docstring, as does every module in `acquisition/`; zero of ~70 functions carry a
> function-level `References` block, which is a placement convention the heuristic misread as
> an absence. **The retraction did not cascade here until the round closed**, so §1 asserted
> for a day what §6 had already withdrawn — the two-cascade defect this project gates
> amendments for, in its own process document.*

**`acquisition/` chunk 2 — DONE 2026-09-09** (`download.py` + `parse.py` +
`_gcp_format.py`). Eight lenses plus the mutation harness; **55 lens findings** and 5 more
from 421 mutants (77.1 % detected); zero → six registered commitments, four of them open
protocol questions. Write-up: `docs/acquisition_chunk2_review_2026-09-09.md`.

> **The self-inflicted rate is not falling: 23 of 55 (42 %), against chunk 1's 20 of 52
> (38 %).** The dominant shape changed, though, and is worth carrying: **a fix that closes
> one side of a symmetric question.** Round 3 guarded the write side of `min_size_bytes`
> after finding the read side guarded; round 5 guarded the write side of the gzip question
> and left the read side; round 5's dedup closed the double-count direction of manifest
> cross-listing and left the direction that loses days; round 6 fixed doc-comment
> *adjacency* and not banner *scope*. In three of those the fix's own comment described the
> remaining half in the past tense. **When a fix is prompted by an asymmetry, check the
> mirror before committing.**

**`acquisition/` chunk 3 — DONE 2026-09-10** (`registry.py` + `__init__.py`, 997 lines at
open). Eight lenses; **60 findings**, of which 6 came from 199 mutants. `registry.py` grew
862 → 1,382 lines and its test file 56 → 89 tests; the commitment registry went 77 → 84, with
§5.2 — the densest commitment on the acquisition surface — opening with **zero** entries, the
third chunk in a row to do so. Write-up: `docs/acquisition_chunk3_review_2026-09-10.md`.

> **`review-conformance` did NOT fire, and the prediction that it would was wrong.** This
> section said it "fires on `pred_formal.html`, the last of the five GCP sources absent from
> §12.1". The precondition is a *property of the surface*, not of the source it names:
> `registry.py` cites no external work — its `References` block lists two internal documents —
> and its entire import set is `json`, `logging`, `re`, `collections.abc`, `dataclasses`,
> `datetime`, `pathlib`, `typing` and `bs4`. There is no numerical method code to audit. A
> published *document* the surface reads is not the same thing as a published *method* the
> surface implements, and chunks 1 and 2 fired the lens on `recipe.html` and
> `basket_CSV_v2.html` because those carried methods. **Do not predict this lens from the
> source list; compute the precondition.**

> **The defect shape this chunk found is a guard closed one quadrant at a time.** §5.2's
> override-admissibility rule has four cells (id parsed? id failed?) plus a duplicate-row
> case, and four separate rounds each closed one and left the rest looking closed. Round 1
> stopped an override rewriting a cleanly-parsed window 719×; round 3 found that "absent" had
> been treated as "failed", so a registry page with an empty `<tbody>` loaded as two accepted
> events that `reproduce_stouffer_z` then scored; round 8 — the last lens — found the fourth,
> two *failed* rows sharing an id, where one override repaired one row and both failures were
> struck from the record. **Enumerate the cells before writing the guard**; the table costs
> minutes and would have collapsed four rounds into one.

> **The self-inflicted rate was never given a counting rule, and the published trend is not
> checkable.** Chunk 1 reported 38 %, chunk 2 42 % (the box above), and chunk 3's per-round
> commit bodies would total 43 % — but the rounds did not all count the same way. Chunk 3
> fixed the rule to *"the finding's target was introduced or last edited by a commit in this
> chunk"* and reports **23 of 60 = 38 %**, with the looser "written during today's work"
> reading giving 43 %. Both are in its write-up §2. The defensible claim is that the rate is
> **high and stable at about two-fifths**, not that it is rising. Future rounds state the rule
> with the number.

**`study2/gdelt/streaming/` chunk 1 — DONE 2026-09-10** (`atomicio.py` + `l1.py` +
`manifest.py` + `reduce_staged.py`, 2,547 lines src+tests at open → 3,938 at close; the test
half more than doubled and `atomicio.py` opened with **zero** tests). **7 lenses, not 8** —
conformance's precondition was computed and failed. **≥49 findings**, 36 of them annotated by id
in the tree; one mutation campaign, 333 mutants, 31.9 % mirror → 56.0 % package → 61.7 % after
the round's tests, with 124 survivors in `reduce_staged.py` recorded as a measured gap. The
commitment registry's `streaming.` symbols went **0 → 6**. Write-up:
`docs/streaming_chunk1_review_2026-09-10.md`.

> **This chunk's stake profile is the inverse of `acquisition/`'s, and that changes triage.**
> `acquisition/`'s archive has 404'd since 2026-05-06, so every finding there was `latent` by
> construction. `streaming/` produced the Study-2 L1 that **exists and will not be
> regenerated** (20,220 partitions, byte-faithful, a 389,856-bin L2 built from it), so `actual`
> is live and three findings landed in it. When a surface's output is already committed,
> `record`-class findings stop being bookkeeping: the artifact's own manifest columns are the
> only remaining description of how it was made.

> **The number a mutation campaign reports depends on a harness choice nobody declared.**
> Run without `--covmap`, `run_slice.py` selects only the mutated file's *mirror* test module
> (`select_tests`' fallback), so "survived" means "survived its mirror". On a package whose
> load-bearing oracle for four modules is one cross-module test, that is 24 points of kill
> rate — 31.9 % vs 56.0 %. Re-adjudicate survivors against the whole package before quoting a
> rate, and say which basis the number is on — and with a map, whether the cap of 8 covering
> files was lifted (each record carries `covering` and `cap` since 2026-09-23). The same
> correction was needed on `acquisition/` chunk 3, so it is a property of how the harness is
> invoked, not a one-off. *(Corrected 2026-09-23, claims lens C8: this blamed `_cap`, which
> keeps the nearest eight covering files and does not narrow to the mirror.)*

> **Two identical keywords, opposite verdicts — provenance decides, not syntax.** Round 8 met
> two surviving `strict=True` mutants in the same file. One guards a `zip` whose operands come
> from *different* producers at six call sites, which is exactly the shape of the round's own
> unit defect, so it is pinned. The other guards a `zip` over two arrays allocated from a single
> `n` in their sole producer, so no caller can make them disagree, and it is declined as
> unreachable **with the construction written down**. A survivor list cannot be triaged by
> operator; each one needs its producer traced.

**The map of what review is left, 2026-11-10:** `docs/review_remaining_2026-11-10.md`. Study 1:
the verdict surface's 24 unpinned slots (9 in the `supervised/` round below, 3 small builds, 12
blocked on building or on the owner) and one delta round over code added since its surfaces
closed (~3,700 lines). Study 2: `sweep/` and `families/` never reviewed as code (~28,000 lines).

**OPEN: `supervised/` — opened 2026-11-10 at `99b9b92`, scoped by the verdict surface,
preconditions computed before spending.** Study 1's decision layer, last read as a surface in
August, before the outcome assembly, the §7.6 locus and the lag reading existed. The round's goal
is to pin the nine slots the verdict-surface audit found one criterion short here
(`docs/verdict_surface_audit_2026-11-09.md`): the four zones, combined-verdict, test-d-robustness,
named-outcome, level-locus and lag-reading, taking the ceiling from 24 to 15. Write-up:
`docs/supervised_review_2026-11-10.md`.

- **Chunks:** 1, Tests A, B and D with their tests (3,662 lines); 2, the zone and combination
  rules, the locus, the lag reading and the outcome assembly with their tests (3,391); 3, Test C
  and the package's remaining files (1,986), **deferred** until Test C's interval and
  label-permutation p are built.
- **Roster:** lenses 1–6 per chunk where their preconditions fire (conformance fires on chunk 1
  only, for Test B's max-statistic p), one mutation campaign over both chunks, then vacuity and
  linear per chunk: 15 lens passes and one campaign.
- **Opening fix `99b9b92`:** the audit's three probe faults in `combination.py` (X1–X3), so every
  lens reads the fixed rules.
- **Chunk 1, lens 1 (commitments), 2026-11-10:** seven findings, one E1 (K3: no rule for a
  perturbed window §4.5 would not admit), decided by the owner and built the same day
  (amendment 2026-11-10, second entry). Test B's zone p built (K1); Test D's
  reference band is the headline's own run (K2) and its perturbations keep §8's out-of-bound arm
  (K4); three registry entries filed. 16 revert checks, all failing the new tests.
- **Chunk 1, lens 2 (claims), 2026-11-10:** eight findings, three from this round's own repairs.
  One E1 (C1: §6.4's admission text did not cover a window reaching past the archive's sets),
  decided by the owner: reworded to what was built (amendment 2026-11-10, third entry). The centring test now goes through `run_test_d` (C2), and the
  identity sweep and the seed test can fail (C4, C5). 7 revert checks, all killed.
- **Chunk 1, lens 3 (invariants), 2026-11-10:** five findings, two E1s decided by the owner:
  I2, on the §8 arm the null bar reads the primary's cells (amendment 2026-11-10, fourth
  entry); I3, a window straddling a §4.3 boundary, measured unreachable on the pinned registry
  and recorded with no rule. Test D refuses a
  baseline whose duration or §8 arm differs from its window's, which every test factory had
  supplied (I1, measured 14 % Type-I at ×0.5). c ≤ 0 and a p outside [0, 1] are refused (I4,
  I5). 14 revert checks, all killed.
- **Chunk 1, lens 4 (seams), 2026-11-11:** five findings, three E1s decided by the owner: S1, a
  whole-second outage inside §4.5's coverage tolerance makes null data reject and read as
  CORRELATION, so §5.1's feature now leaves out a sub-path holding a second no egg reports,
  for the whole project (amendment 2026-11-11, fourth entry; 0.062 against 1.000 in 400
  replicates, `docs/phase3_diagnostics.md` 2026-11-11); S3, §4.5's pool confined to the event's
  §4.3 set, and S4, §4.5 reads the primary on the §8 arm (second and third entries).
  Test D now checks its unperturbed run against the headline it is given (S2) and refuses a
  baseline under another egg rule (S5). 21 revert checks, all killed. One question S1 leaves
  with the owner: §4.5's coverage does not bound the share of complete sub-paths, and the RBF
  report at τ_s = 15 reads that imbalance when the empty seconds are scattered.
- **Chunk 1, lens 5 (reuse), 2026-11-12:** two findings, no E1, 4,780 lines read in full. R1: the
  §9 fast path that §9.2, §7.6's lock check and the 2026-10-10 null rate read as Test B was
  compared with Test B only by a hand-run script. It agrees today, to 1.4e-11 against an 80-bit
  reference at production geometry, and is now pinned in CI (`optimization_ledger.md` row 18). R2:
  Test B's copy of the seed rule is gone. 4 revert checks, all killed.
- **Chunk 1, lens 6 (conformance), 2026-11-12:** five findings, two E1s, with the owner. F1:
  Test B's zone p is single-step maxT on the raw c-weighted level statistics, so c decides which
  level it follows. At c = 1, level 5 owns the null maximum, and raw maxT reads Test B clean in
  5 of 15 clean-Test-A replicates on generator (ii) (`phase3_diagnostics.md` 2026-11-12). F3:
  single-step against step-down per-level p's. Test B's tie rule and Test A's RBF σ are now
  pinned (F2, F5), and the exchangeability caveat is disclosed (F4). 3 revert checks, all
  killed. Chunk 1's lenses 1–6 are done.
- **Chunk 1, F1 measured and decided, 2026-11-13:** Test B's zone p is now single-step maxT on
  standardised level statistics (amendment 2026-11-13; `phase3_diagnostics.md` 2026-11-13). The
  worst corroboration of a clean Test A over the generators and the c grid is 0.81, against raw
  maxT's 0.35.
- **Chunk 2, lens 1 (commitments), 2026-11-13:** six findings. Two E1s, decided by the owner: K1,
  Outcome 5 is read last and Outcomes 8 and 13 together go to §7.5; K2's sub-question, a fragile
  replication does not reopen a null. The other fixes: §7.3's reopening is built into the assembly
  (K2); Appendix A's zone rows are reworded (K4); and the registry is corrected (K3, K5, K6). The
  verdict ceiling rose 24 → 25 for the omitted `replication-disposition` slot. 4 revert checks,
  all killed.

**CLOSED 2026-11-06: the rest of `controls/` — opened 2026-10-29 at `9757d6f`, three chunks,
preconditions computed before spending.** 153 numbered findings, 11 E1 and part of a twelfth, each
decided by the owner, and no recorded verdict moved. Write-up: `docs/controls_review_2026-10-29.md`
(§5 closes the round). *(Opened as "OPEN:"; the entries below are as each closed.)* The surface that gates Phases 3–5, carried until now as a dependency:
the injection generators and the pseudo-archive emitter, the calibration criteria, the GCP-scale
anchor, the §6.8.5 control's fields, archives and runs, and the genuineness control. The
`controls/runners/` round (closed 2026-10-06) read and mutated the hunks of `phase4_control_run.py`
and `phase4_scan_run.py` that the runners compose with; no round has read any of these ten modules as
a surface. The 2026-08 test-provenance audit read their tests, and its mutation campaign closed 355
of the package's 497 survivors (`docs/test_provenance_audit.md` §10).

**Surface: 10,372 lines (4,960 src, 5,412 tests), in three chunks by dependency, leaves first**, so
each later chunk's seams lens reads producers already settled. Chunk 1's modules import only
`gcpsig.config` and two `acquisition` names; `phase4_scan_run` imports `anchor` and `synthetic`; chunk
3's `phase4_control_run` imports all three of chunk 2's modules.

| chunk | files | lines |
|---|---|---|
| 1 | `synthetic.py` (1,123), `calibration_utils.py` (422), `anchor.py` (119); `test_synthetic.py` (1,136), `test_calibration_utils.py` (381), `test_anchor.py` (117), `test_anchor_quarantine.py` (217) | 3,515 |
| 2 | `phase4_fields.py` (548), `phase4_knn_archives.py` (475), `phase4_scan_run.py` (868); their tests (329, 384, 959) and `test_phase4_port_provenance.py` (152) | 3,715 |
| 3 | `phase4_control_run.py` (710), `genuineness.py` (205), `genuineness_control.py` (343), `__init__.py` (147); their tests (1,271, 170, 296) | 3,142 |

Chunk 2 is about 200 lines over the budget. Its linear lens takes two passes if one pass cannot
cover it.

**The roster, reduced by the owner's decision of 2026-10-29: 18 lens passes and one mutation
campaign, against 24 and three.** Chunk 1 keeps all eight lenses: the recorded §6.8 and §9 verdicts
were produced with it, and its conformance lens has citations no audit has checked.
1. **One mutation campaign for the surface, not one per chunk.** §2's roster already says "once per
   surface"; `controls/runners/` ran six because it closed chunk by chunk. The campaign runs after
   lenses 1–6 of all three chunks have landed their fixes; each chunk's vacuity and linear lenses
   follow it. Cost: chunk 1 stays open until then.
2. **Chunks 2 and 3's Phase-4 modules take commitments, claims, invariants, vacuity and linear;
   seams, reuse and conformance are off.** Those three were done from both sides. `controls/runners/`
   chunk 6 read these modules through all eight lenses where the runners compose with them, and
   `cr6` mutated those hunks. The `scripts/` round traced them from the scripts' side (chunk 1, lens
   4), removed the kNN duplication (chunk 2, lens 5, R1 and R2, pinned by
   `test_phase4_port_provenance.py`) and checked the kNN scorer and Box–Pierce against their
   sources (chunk 2, lens 6). Commitments stays: §6.8.5 was amended through October, and these
   modules produce its control, which passed and runs again at lock-in. Before chunk 2 opens, the
   functions neither round read are listed; if the list is large, the three lenses come back.
3. **`genuineness.py`, `genuineness_control.py` and `__init__.py` take commitments, claims,
   invariants and linear**, which is the `scripts/` tier B roster plus commitments. The pair is §6.8.6's gate and its control
   (registry `s1-genuineness-gate`, `implemented_unwired`). Neither has a caller outside the
   tests, so no recorded result depends on them; commitments stays because §6.8.6 is registered.
   `__init__.py` is the lazy re-exports, which `tests/audit/test_lazy_export_rosters.py` already
   checks. In chunk 3 these files ride in four of `phase4_control_run`'s five lenses, all but
   vacuity.

Kept everywhere: commitments, the lens that finds E1s, and the linear lens last. Five of the
eight findings in the last `scripts/` chunk's linear lens were defects in earlier lenses' fixes.

**Chunk 1 OPENED 2026-10-29 at `9757d6f`: the generators, the calibration criteria and the anchor,
3,515 lines.**

> **Stake profile.** `synthetic.py` holds the null generator, the injection generators (i)–(v) and
> the pseudo-archive emitter. The runners that recorded §6.8's and §9's verdicts import it
> (`power_sweep`, `uniformity`, `xor_ablation`, `era_uniformity`, `level_locus_verification`,
> `aggregator`), as do `phase4_scan_run` and `anomaly/scan.py`. `calibration_utils.py` holds the
> criteria those verdicts were read on: the K–S uniformity test, the monotone rule and its 0.05
> allowance, the replicate floors of the resolution rule, the median-SE rule and the power curve.
> Several of the verdicts are recorded PASSes, among them §6.8.5's composition (2026-10-16, re-run
> 2026-10-21). So a defect here can be `verdict · actual` or `number · actual`. No surface since
> `controls/runners/` could carry that stake. `anchor.py` gives ρ_w and the bracket grid, which size
> the injections, and is quarantined from inference (§7.8-D3, `test_anchor_quarantine.py`); a defect
> there moves the basis of a registered magnitude.

**Preconditions, computed at `9757d6f` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **FIRES**. Nine registry entries name the three modules. Four are implemented (`s1-injection-generators`, `s1-anchor-quarantine`, `s1-gcp-scale-anchor-bracket`, `s2-03-signature-object`), two unwired (`s1-trial-sum-support-bound`, `s1-null-control-ks-criterion`) and three absent (`s1-pseudorandom-archive-substrate`, `s1-synthetic-injection-monotone-each-generator`, `s1-phase5-joint-rbf-es-floor`). `pre_registration.md` §7.8-D3 names `controls.anchor`. Amendments name `controls.synthetic` (2026-06-24, 2026-08-21), `controls.calibration_utils` (2026-07-08, 2026-09-25 eighth entry) and `controls.anchor` (2026-10-22, second entry), and cite `monotone_within` (2026-09-25), `median_relative_se` (2026-09-30), `SharedCoinInterEggGenerator` (2026-09-28, fifth entry) and `replicates_for_cut` (2026-10-23). Positive control: the same scan finds `runners._verdict` in the registry |
| 2 | claims | always | fires |
| 3 | invariants | always | fires |
| 4 | seams | always | fires: `synthetic` is imported by 16 `src/` modules, 10 scripts and 23 test files; `calibration_utils` by 9, 1 and 4; `anchor` by 7, 7 and 6. The chunk itself imports `config.RNG_SEED`, `acquisition._gcp_format` and `acquisition.clean.PARQUET_SCHEMA` |
| 5 | reuse | a definition also made elsewhere | **FIRES**: `_TRIAL_THEORETICAL_STD` is also defined in `paths/transforms.py`, and a `power_curve` in `study2/gdelt/sweep/split_calibration.py`. Computed with an AST scan of every top-level name in the three modules over `src/` and `scripts/` |
| 6 | conformance | a cited paper absent from §12.1, or uncited method code | **FIRES on both clauses**: `anchor.py` cites Bancel & Nelson 2008 Eqs. 4.1–4.3 and Bancel 2015, and §12.1 holds Eq. 4.10 only; `synthetic.py`'s generators (Gaussian AR(1), log-normal shared volatility, sign-balanced and shared-coin inter-egg coupling) cite only `recipe.html`'s σ² = 50. `calibration_utils`' K–S, McGill–Tukey–Larsen and Hyndman–Fan rows are in §12.1 (2026-09-27, 2026-09-30) |
| — | mutation harness | tests that execute the surface | **FIRES**: four test files, with 280 asserts and raises among them; last campaign is the 2026-08 audit's, package-wide. Runs once for the whole surface, after lenses 1–6 of all three chunks (cut 1) |
| 7 | vacuity | checks on the surface | fires, after the surface's campaign |
| 8 | linear | always, last | fires |

**Ledgers that have adjudicated this surface:** `docs/phase6_diagnostics.md` (the generators' and
criteria's design notes and measurements), `docs/phase4_diagnostics.md` (the emitter and the
inter-egg generators at GCP scale), `docs/references/bancel_anchor_provenance.md`,
`docs/test_provenance_audit.md` §10 and §12.1, the amendments above, and
`docs/controls_runners_review_2026-09-24.md`, whose lenses built the resolution rule and the
median-SE rule here. `optimization_ledger.md` has no row. Seen while computing, outside the
surface: `calibration_utils.autocorrelation_block_length`, which this document's §2 uses as its
worked boundary example, was retired at `c71ffff`; §2 carries a dated note since the round closed.

**Progress.** Write-up: `docs/controls_review_2026-10-29.md`.
- **Lens 1 (commitments) COMMITTED 2026-10-30:** 8 findings, 1 E1 (K1), both owner decisions the
  recommended option (amendment 2026-10-30). K1: the anchor quarantine walks the two main-set
  modules inside `controls/` and every script, and only 34 listed calibration scripts may reach the
  anchor. K2: §6.8.6 carries amendment 2026-07-29's correction. K3–K8: two rules registered (census
  69 → 71 implemented), the generators' and criteria's docstrings, two registry sentences, and the
  emitter's refusal of a trial sum outside 0–200. No recorded verdict or number moved.
- **Lens 2 (claims) COMMITTED 2026-10-30:** 8 findings and 6 past the cap, no E1, all fixed; one
  owner decision (a dated note on amendment 2026-10-30's count). C1 was lens 1's K1 one step out: an
  unlisted script reached the anchor by importing a listed one, so the walk now follows
  script-to-script imports (30 listed). C2: the exact-binomial check's power control failed only by
  a floor's mean shift; it is now a broken draw at the null's mean. The rest are text.
- **Lens 3 (invariants) COMMITTED 2026-10-30:** 7 findings and 5 past the cap, no E1; one owner
  decision (a job file's inline Python counts toward the quarantine). I1 was K1 a step further out:
  four calibration PBS jobs reached the anchor unread, so the walk reads `.pbs` and `.sh` files and
  every import form (34 listed). I2–I7: the emitter's mask and egg-id types and plant shape, α ≤ 0
  in the K–S test, ρ_w at non-finite inputs, K7's check on the cells written, the generators at ∞.
  One sub-part declined (`MeanShiftGenerator`'s bound is exact).
- **Lens 4 (seams) COMMITTED 2026-10-30:** 2 findings and 2 past the cap, no E1, no owner decision;
  none of lenses 1–3's refusals rejects a producer's input or a recorded verdict. S1 was K1 a fourth
  step out: the 20 notebooks were never walked, and a script import was followed only from a
  script. The roots are now found by walking the project, not named, so a directory added later is
  walked; D3 already covered them, and the 34 do not move. S2: `bracket_grid` could drop an anchor
  that both consumers look up at 1e-12 (unreachable; every call is at (30, 900)).
- **Lens 5 (reuse) COMMITTED 2026-10-30:** 4 findings and 1 past the cap, no E1, no owner decision.
  R1: §3.2's blinding walk passed any chain through `enrichment.py`, so a scan-stack module importing
  it was flagged by nothing, and its roots skipped subpackages; a guard now bars the scan stack from
  the unblinder, as Study 2's has since 2026-08-12. R2: ruff's TID252 enforces the absolute-import
  premise both walks rest on. R3: the dead-harness rule reads counts through `lattice_counts`. R4:
  the §7.6 parity script's Z₀ is the anchor's (narrowed: its own helpers kept).
- **Lens 6 (conformance) COMMITTED 2026-10-30:** 3 findings, no E1, all three decided by the owner
  (amendment 2026-10-30, second entry); every check of the code against its method conformant. F1:
  §6.8.7 read Bancel's field model as uniform in time, and his Test 3 measures minutes-long bursts
  at about 11,600 ξ₀²; disclosed, and power against bursts is measured before lock-in, gating
  nothing (`s1-burst-shape-power-disclosure`). F2: "exact" named the wrong relation; a test now
  pins ρ_w's expected event Z to Z₀. F3: the anchor values pair three event sets; named, values
  kept. Twelve §12.1 rows added. **Chunk 1's lenses 1–6 are done**; its vacuity and linear lenses
  follow the surface's one mutation campaign.
- **Lens 7 (vacuity) COMMITTED 2026-11-05, at `6c8dfaf`:** 8 findings, all `E4`, no E1, no owner
  decision, all fixed. 19 flagged, 11 retracted on their own perturbation. Each finding was re-run
  before adopting it, and each fix fails under its perturbation (11 checks). Four are the test
  names lens 2 left unnamed. V1: the emitter's shape check could be deleted with all 233 tests
  green; beside an overlay, that deletion writes a ρ = 1 injection into a null archive. The rest
  are a second same-type guard, one column read for "byte identical", a bound retyped in the test,
  a test in (v)'s class calling (ii), a dict's keys for a dispatch, and two tolerances of 28 % and
  32 SE. Chunk 1's linear lens is next.
- **Lens 8 (linear) pass A, the source, COMMITTED 2026-11-05, at `3afb3e8`:** 1,931 lines, 3
  findings, all stake `none`, no E1. The burst measurement's generators (`1ab1093`, read line by
  line for the first time) are correct at the registered geometry. L1: the fluctuation arm's clip
  moves its mean by 4–13 % of ρ_w at 57–65 eggs, nothing at 30; its docstring now says so, and the
  amendment's sentence holds at the measurement's 30 eggs (flagged to the owner, no edit). L2:
  three stale descriptions. L3: `lattice_counts` refuses a non-finite power with one type. No
  adjudication reason was found false. Pass B, the tests, is next.
- **Lens 8 pass B, the tests, COMMITTED 2026-11-05, at `6283b3b`:** 2,872 lines, 8 findings, no
  E1 of the lens's own, one owner decision (L3b, amendment 2026-11-05: §7.8-D3's "no module
  outside the calibration code imports them" had no carve-out for `tests/`, which 10 test modules
  import; the sentence now names the tests). L1 and L2 are the quarantine walk one step past I1 and S1: a job's `import *` or
  unspaced `import(` dropped the module, and a root importing a test helper that imports the anchor
  passed. Both are closed, with the real tree unchanged. The rest are test text and one pooled
  assertion. **Chunk 1's eight lenses are done.**

**Chunk 2 OPENED 2026-10-30 at `d664ca4`: the Phase-4 library, 3,715 lines** (`phase4_fields.py`
548, `phase4_knn_archives.py` 475, `phase4_scan_run.py` 868; their tests 329, 384 and 959;
`test_phase4_port_provenance.py` 152). None of the three modules has changed since 2026-10-23, so
the earlier rounds read the code as it stands.

**The functions neither earlier round read** (the roster's condition, item 2 above). A definition
counted as read if a module on the `controls/runners/` chunk-6 surface or the `scripts/` chunk-1 or
chunk-2 surface calls it or reaches it through a call, if either round's write-up names it, or if
`cr6` mutated its lines (rebuilt from `git diff 60d1e06 159eaa4`). Of 81 definitions, 6 meet none
of these, 100 lines of 1,366:
- `phase4_knn_archives`: `designed_structure`, `ResponseStatistics`, `response_statistics` and
  `fit_structure_response` (84 lines). The fitted structure response's one production consumer is
  chunk 3's `phase4_control_run`, which neither surface held. It is a fitted numerical method that
  no conformance lens has checked.
- `phase4_scan_run`: `scan_chunks_parallel`, a fork pool over a module-global context (14 lines),
  and `_resolved` (2).

A further 33 were read only by reach, through a function a reviewed surface calls. Most are the kNN
archive simulator's internals, whose scorer the `scripts/` round's chunk 2 lens 6 checked against
its source, and the scan run's chunk plumbing. **The list is small, so the three lenses stay off.**
Their questions go to the six in this chunk's briefs instead: conformance for the structure-response
fit, seams for `scan_chunks_parallel` and for the fit's consumer, reuse for `designed_structure`
against `phase4_fields.realise_structure`.

> **Stake profile.** These modules produce §6.8.5's control (`s1-phase4-enrichment-control`): its
> fields, its kNN archives and its real-scan replicates. Its recorded verdict PASSED (2026-10-07,
> re-run 2026-10-16), and it runs again at lock-in, so `verdict · actual` is possible for a defect
> the recorded run passed through. `phase4_scan_run` also holds the scan's part commits
> (`s1-phase4-scan-part-commits`) and the owed real-data driver's construction
> (`s1-phase4-run-driver`, `s1-phase4-scan-construction`).

**Preconditions, computed at `d664ca4`:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **fires**: five registry entries name the modules (`s1-phase4-enrichment-control` all three; `s1-control-fresh-streams`, `s1-phase4-run-driver`, `s1-phase4-scan-construction`, `s1-phase4-scan-part-commits`); amendments cite them nine times; §6.8.5 was amended through October |
| 2 | claims | always | fires: §6.8.5 cited 7 times, §6.8 and §6.6 6 each, §5.1 5, §6.8.7 2 |
| 3 | invariants | always | fires: registered constants (`A_W`, the burst rate and mean, `WINDOWS_PER_DAY`, the fidelity and recall replicate ids) and the chunk and part-commit records |
| 4–6 | seams, reuse, conformance | off (the owner, item 2 above) | their questions put to the six unread definitions, in lenses 1–3's briefs |
| — | mutation | the surface's one campaign | after lenses 1–3 of chunks 2 and 3 |
| 7 | vacuity | test lines | fires: 1,824 |
| 8 | linear | last | fires; two passes (source 1,891, tests 1,824), the chunk being over the budget |

**Chunk 2 progress.**
- **Lens 1 (commitments) COMMITTED 2026-10-30:** 6 findings, 1 E1, three owner decisions (amendment
  2026-10-30, fourth entry). K1: (a-ii)'s single structures' shapes were in no binding text; they
  are registered as built and pinned to the adoption measurement's source. K2: §11's stream echo
  and audit covered the Type-I arms only; every part's streams are now stated, checked at
  composition and audited, and the recorded 2026-10-21 verdict must be re-composed before the gate
  admits it; the owner folded that into the lock-in re-run. K3: two registry entries. K4: the unit names its statistic. K5, K6: text, and an
  unused function removed.
- **Lens 2 (claims) COMMITTED 2026-10-30:** 7 findings, no E1, one owner decision (amendment
  2026-10-30, fifth entry). C1: §6.8 item 5 gave (a-i)'s field the scan's own overlap correlation;
  it carries the shared seconds' 2/3 and 1/3, and the real scan reads 0.593 and 0.265; §6.6's SD
  is the modelled one. C3: K6's deletion had taken the only test that reached a fork pool, so the
  production scan's pool was untested; the test now runs it. C2, C6: two more of lens 1's fixes one
  step out. C4, C5, C7: text.
- **Lens 3 (invariants) COMMITTED 2026-10-30:** 8 findings, 1 E1 (I3, owner: keep, dated note;
  amendment 2026-10-30, sixth entry). I3: (a) draws a fresh holdout per replicate and the real test
  is read at the scan's one draw; 2,000 paired replicates cannot tell them apart. I1: a chunk record
  could outlive its scores, and a rescan's scores then composed as the old commit's. I2: a relative
  recorded archive resolved at the composer, so two archives could compose as one; recorded scans
  name none, so the refusal touches no record. I4–I8: unreachable guards, the structure-response
  fit's the one that matters, since the composer's re-fit cannot see a wrong record. **Chunk 2's
  lenses 1–3 are done**; its vacuity and linear lenses follow the surface's one mutation campaign.
- **Lens 7 (vacuity) COMMITTED 2026-11-05, at `268d7f1`:** 5 findings, all `E4`, no E1, no owner
  decision, all fixed. 14 flagged, 8 retracted. V3: nothing pinned a replicate's archive to its
  registered stream: the emission check compares `replicate_seed` with itself, so the archives could
  move to stream 71, or the kNN archives off their table, with every test green and the verdict
  still echoing the registered stream. Two tests now read the stream as a literal on the draw. V1
  and V2: `replicate_field`'s plan check and the recall record's totals check could each be removed
  unseen. V4 and V5: numpy's own `ValueError` stood in for two guards.
- **Lens 8 (linear) pass A, the source, COMMITTED 2026-11-05, at `2c56291`:** 1,998 lines, 6
  findings, no E1, and no recorded number or verdict moves; five fixed, one declined. L1 is I1's
  failure one step out: a finished block's claim cannot be removed, so a rescan interrupted between
  its scores and its record composed as the old commit's; such a rescan is now refused. L2: two of
  the campaign's `prefix` reasons were false, and my adjudication was wrong, so the campaign reads
  87.8 %. L3 (a dead pool worker blocks until walltime, about $7.56) is declined with the other
  fork pools. Read on Atlas: `link` works on `/hpctmp`, and the recorded scans do carry `fit.json`,
  naming no archive. Pass B, the tests, is next.
- **Lens 8 pass B, the tests, COMMITTED 2026-11-05, at `eb758b0`:** 2,708 lines, 8 findings, no
  E1, and no recorded number or verdict moves. L1: no test took the archive simulator past its
  first chunk, and production runs 392, so every chunk reading day 0 passed all the tests; two tests
  now do. L2: a flaw in pass A's own fix, whose fixture was not the recorded scans' shape. L3: no
  test composed the tree today's driver writes. L4–L8: a check the emission record reached first,
  §6.8 item 5's "once where two overlap" on the simulator, a test I2 had emptied, and text.
  **Chunk 2's lenses are done.**

**Chunk 3 OPENED 2026-10-30 at `4e614db`: the composer and the genuineness gate, 3,390 lines**
(`phase4_control_run.py` 768, `genuineness.py` 208, `genuineness_control.py` 349, `__init__.py` 147;
their tests 1,452, 170 and 296), 248 over the plan's 3,142 because lens 1's K2 and lens 3's tests
landed in the composer and its test file.

**The functions neither earlier round read** (the roster's condition, item 2 above, which covers
this module as well as chunk 2's, and which the chunk 2 opening counted for those three only). A
definition counted as read if the runners, the aggregator, a Phase-4 script or job, or the
`controls/runners/`, `scripts/` or `controls/` write-ups name it. That is a coarser test than chunk
2's, which followed calls. Of 24 definitions, 7 are named nowhere, 94 lines of 580. Three are K2's
own (`record_stream`, `_record_commit`, `_check_streams`), which chunk 2's lenses 1 and 3 read this
week. That leaves `_jobs` (9), `_records` (25), `_matches_fit` (10) and `_contiguous` (13), 57 lines.
**The list is small, so the three lenses stay off**, and their questions go to the four in this
chunk's briefs.

> **Stake profile.** `compose` writes §6.8.5's verdict, and `phase4_control_run` holds the task
> table every stage-1 job runs from, so `verdict · actual` is possible for a defect the recorded
> run passed through. `genuineness.py` and `genuineness_control.py` are §6.8.6's gate and its
> control (`s1-genuineness-gate`, `s1-genuineness-gate-validation`, both `implemented_unwired`).
> Neither has a caller outside the tests, so no recorded result depends on them.

**Preconditions, computed at `4e614db`:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **fires**: twelve registry entries name the modules, nine of them `phase4_control_run`, the rest `genuineness` and `genuineness_control`; §6.8.6 appears in 26 amendment lines |
| 2 | claims | always | fires: §6.8.6 cited 17 times, §6.8.5 5, §5.1 and §9.2 4 and 5 |
| 3 | invariants | always | fires: `compose`'s record checks, the task table, the gate's 10% subset and its admissible share |
| 4–6 | seams, reuse, conformance | off (the owner, items 2 and 3 above) | their questions put to the four unread definitions, and the reuse hand-off (`genuineness_control`'s inline z-score) to lens 3 |
| — | mutation | the surface's one campaign | after lenses 1–3 of this chunk |
| 7 | vacuity | test lines, `phase4_control_run` only (item 3) | fires: 1,452 |
| 8 | linear | last | fires: one pass, 3,390 lines |

**Chunk 3 progress.**
- **Lens 1 (commitments) COMMITTED 2026-10-30:** 8 findings, E1s in K1, K2, K5 and K6, five owner
  decisions (amendment 2026-10-30, seventh entry). §6.8.6 had been marked reconciled and was not.
  K1: the instrumental sliver is chosen on integrity, not leverage, which fired on a uniform effect
  (measured, 200 replicates, `docs/phase6_diagnostics.md` 2026-10-30). K2: a trigger needs ES_full
  at or above the floor, and below it the gate reports `not_applicable`. K3, K5: per-axis reports
  and a roster the caller cannot thin out. K4: the control's verdict reads §6.8.6's sentence. K6: a
  §10 row and a gate read, built and not yet run: it needs §9's floor, so a lock-in today demotes
  Outcomes 1, 4, 6 and 12, and Outcome 7 once it is implementable. K7: a record must be a task on the table. K8: two Appendix A rows. The gate's
  near-floor noise is disclosed, not resolved.
- **Lens 2 (claims) COMMITTED 2026-10-30:** 8 findings, no E1, two owner decisions (amendment
  2026-10-30, eighth entry). The gate's third verdict routed as a survival, so Outcome 6 could read
  "gate survived" for a gate with no verdict; a rejection the gate has no verdict on now reaches no
  named outcome, and Outcome 1 gains the gate conjunct the other three carried. Five sentences
  reworded. Every count in the 2026-10-30 tables reproduced from the stored rows.
- **Lens 3 (invariants) COMMITTED 2026-10-30:** 8 findings, E1s in I3, I4 and I6, four owner
  decisions (amendment 2026-10-30, ninth entry). A non-enum input read as Outcome 1; a trigger gave
  Outcome 7 whatever the verdict, on 1,632 of 2,400 cells; §10's row now covers every outcome
  reading the gate; a tied window is not atypical. Every lens before the campaign is now done, on
  all three chunks.
- **Lens 7 (vacuity) COMMITTED 2026-11-05, at `302db20`:** `phase4_control_run`'s tests and the
  outcome-map hand-offs. 8 findings, all `E4`, no E1, no owner decision, no recorded verdict moved;
  all fixed, each of 33 perturbations re-run against the old tests and the new. Three are verdict
  stake: the gate's verdict values could be swapped unseen (a set compared, not a map), three
  outcome-routing rules were pinned only by cell counts, and `run_task`'s response reached no
  worker in a way any test could see, on a fixture where the response moved no p-value. The arms',
  placements' and recall plant's streams are now pinned on the draw, as chunk 2's were.
- **Lens 8 (linear) pass A, the source, COMMITTED 2026-11-05, at `2a2fd8b`:** 2,107 lines, 8
  findings, one E1 the owner decided (L4, amendment 2026-11-05, second entry: 192 unlocalised,
  gate-not-applicable rejections are refused as their surviving-gate twins are, not labelled "mixed
  patterns"; §6.8.6, §7.7 and the proposal follow), no recorded verdict moved. L1: the
  §6.8.6 lock-in row checked τ against the runner's own literal; both now read τ_s*'s definition.
  L2 and L3: five more of my adjudication reasons were false or untrue as stated, so the campaign
  reads 87.9 %. L6's unreachable guards are kept and marked; L7's parallel aggregates are pinned to
  the bridge, not re-plumbed. Pass B, the tests, is next.
- **Lens 8 pass B, the tests, COMMITTED 2026-11-05, at `8392c09`:** 3,320 lines, the last lens on
  the surface. 8 findings, all closed, no recorded verdict moved. L1 went to the owner, who decided
  it 2026-11-06 (amendment 2026-11-06): Outcomes 13, 11 and 2 had been assigned on the §7.2 verdict
  alone, though §7.4 writes zone conjuncts and §7.2 names the splits. A true null now reads Outcome
  11 about 45 % of the time rather than 24 %. L2: four more routing rules were pinned only by counts. L3: the registered
  validation's year and sliver leave-outs had no oracle. L5: its driver was the only verdict driver
  no test ran. L4, L6–L8: tests named for what they did not read, and false texts, two of them mine.
- **The round closed 2026-11-06, with L1 decided.** 21 lens passes over 10,620 lines, 153 numbered
  findings, 11 E1 and part of a twelfth. X1, whether the binding-quote gate should read §-attributed
  quotations, is declined on the measurement (55 more fragments, no stale quotation among them).
  The chunk-size test's red under threaded BLAS is diagnosed and fixed in the test. Write-up §5.
- **Next:** no surface on the coverage map is left unread but `scripts/` tier C, notes only by plan.
  What remains is the owed measurements, the owner's question on Test C's gap cell, and the §9 run.
- **The surface's one mutation campaign SUBMITTED 2026-10-30:** `ctlrest`, Atlas `1031066`, 2,025
  mutants at `0316745`, cap lifted. Scope, setup and the pre-check that found nine tests failing
  outside a git checkout are in `scripts/hpc/mutation/campaigns/README.md`. Each chunk's vacuity
  and linear lenses follow its scoring.
- **Campaign SCORED 2026-11-03:** 78.0 % first pass, 1,525 of 1,956 decided, 431 survivors to
  adjudicate; 64 errors and 3 timeouts, all loud. Breakdown in the campaigns README.
- **Campaign ADJUDICATED 2026-11-05:** 87.9 % after the new tests, 1,720 of 1,957 decided. 195
  closed by tests, 238 equivalent or declined with a reason each (`ctlrest/adjudication.tsv`), and
  no `src/` defect. *(This read 87.7 %, 191 and 242 until chunk 2's linear lens found two of the
  reasons false, and 87.8 % until chunk 3's found two more.)* The replay ran against the 11 changed test files under a 3 GB cap, with one
  6.4 GB test deselected that cannot change a verdict. Each chunk's vacuity and linear lenses are
  next.
- **Built while it runs:** the burst measurement's driver and packed job, not yet run. They are
  outside this surface (`scripts/`), so they go to the scripts gate, not the campaign. The run
  follows the round's close, as the owner chose.

**CLOSED 2026-10-29: `scripts/`, the drivers added since 2026-08-25 — chunk 1 at `9314535`, five
chunks, preconditions computed before spending (2026-10-20).** 203 findings, 6 E1, each decided by
the owner. Write-up: `docs/scripts_review_2026-10-20.md` (§7 closes the round). *(Opened as "OPEN:";
the chunk entries below are as each closed.)* The 2026-08-25 round read the 18 top-level scripts that
then existed. Since then 68 more have been added (19,216 lines). With the rest of `hpc/`,
`diagnostics/` and `prepare_review_branch.py`, about 23,500 lines of `scripts/` have never had a
round. None of the 68 has a test, and none is in CI's `mypy src tests`.

**The plan, revised 2026-10-21 by tier.** Every file was sorted by what would be wrong today if
it were wrong (`docs/scripts_triage_2026-10-21.md`, the owner's step 1 of 2026-10-20). 10,939 of
27,628 lines leave lens review: thin runners whose logic is in `src/`, and historical, dormant or
record files. The scripts gate (`tests/audit/test_scripts_gate.py`, step 2) covers every script
but the mutation harness's, which have their own tests, and the two dormant benchmark drivers in
`scripts/hpc/bench/` (one runs its benchmark at import): it imports, it guards its work under
`__main__`, and its mypy count may only fall. *(This said "every script"; lens 8, L6.)*
1. **Study 1's §6.8.5 control and the adopted §6.6 design**, 11 files, 3,446 lines: this chunk.
   Its later lenses also read what it imports from the Phase-4 library (item 2).
2. **The Phase-4 library**, read in full: `targeted_power`, `seasonal_fixes`, `knn_aggregate` and
   `fullrule_rescue`, with `aggregate_conformance` (2,970 lines). The adopted design's measurements
   import them, so they are live through chunk 1. Full roster.
3. **The rest of tier A, and the drivers of production, lock-in and pending runs**:
   - the scripts: `xor_edge`, `xor_verdict`, `generator_battery`, the three §7.6 / §7.8
     verifications, and the L1 census (1,046 lines), with the full roster;
   - the 14 drivers (1,810 lines), with seams, invariants and linear.
4. **Tier B**, the evidence behind decisions in force (28 files, 7,417 lines, in two chunks):
   claims, invariants and linear. *(Chunk 3's lens 1, K3, moved the three §7.6 / §7.8-C2
   verifications to B and their drivers to C, 2026-10-22. Chunk 3 reads them at full roster, so tier
   B's chunks keep the 28 files above.)*

**Chunk 1 surface: 3,446 lines.** All in `scripts/`, each `study1_phase4_*.py`:

| file | lines | what it produced |
|---|---|---|
| `control_sizing` | 261 | the §6.8.5 control's production layout and the registered calendar (the kNN band of 22 is the runner's `binomial_fail_at`, not this script's; lens 1, K5) |
| `fidelity_sizing` | 220 | §6.8.5(a)'s scan-fidelity bands, 18.42 and 38.94 (amendments 2026-09-26) |
| `control_run` | 224 | the §6.8.5 control's production arrays |
| `scan_run` | 270 | §6.8.5's real-scan replicates |
| `recall_magnitude` | 267 | how far a generator-(ii) plant moves the real scan's scores (§6.8.5 recall) |
| `week_lattice` | 122 | the whole-week lattice's effect on §6.8.5's 0.01 tail and its K–S |
| `combined_design` | 875 | the §6.6 combined `full` + `central` design, measured before adoption |
| `combined_power` | 339 | that design's power at GCP scale |
| `maxt` | 533 | max-T against min-p under week shifts, before the design was adopted |
| `build_conformance` | 97 | the production §6.6 aggregate against the measurement it was adopted on |
| `gapped_grid` | 238 | whether the production aggregate stays calibrated with windows left unscored |

> **Stake profile.** Study 1 is confirmatory, and two of these scripts set registered values: the
> §6.8.5 bands that decide whether Phase 4's calibration passes. The production runs produced the
> §6.8.5 composition, which PASSED on 2026-10-16, the gate in front of the real archive. A defect
> here can therefore be `number · actual` or `verdict · actual`, which no Study 2 surface could be.
> The design measurements steered amendment 2026-10-10; a defect there is a record of a decision.

**Preconditions, computed at `9314535` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **FIRES**: the registry's `s1-phase4-enrichment-control` names `control_run.py` (three times) and `scan_run`'s driver, and `s1-phase4-aggregate-enrichment`'s note names `gapped_grid`; `fidelity_sizing`'s bands are registered in `pre_registration.md` §6.8.5, by amendments of 2026-09-26 and 2026-10-02 that cite it. *(Corrected 2026-10-21, lens 1's K5: this read "`control_run` (3 entries), `scan_run` (1) and `gapped_grid` (1)", raw mention counts, not entries.)* |
| 2 | claims | always | fires |
| 3 | invariants | always | fires |
| 4 | seams | always | fires: reads `anomaly.enrichment`, `anomaly.scan`, `controls.phase4_fields`, `controls.phase4_control_run`, `controls.phase4_scan_run` and `controls.runners.phase4_enrichment_control`; launched by 10 PBS drivers in `hpc/calibration/` (891 lines, read here as the contract and reviewed in full with chunk 7) |
| 5 | reuse | a definition also made elsewhere | **FIRES**: `fidelity_sizing` defines its own `box_pierce` and `daily_means`, and `maxt` its own `median_second_window`, all three also in `anomaly/enrichment.py`; `control_sizing`'s `load_calendar` is also in `controls/phase4_control_run.py` |
| 6 | conformance | uncited method code | **FIRES**: K–S, Westfall–Young max-T and binomial tests; 2 of the 11 files carry References |
| — | mutation harness | tests that execute the surface | **does not fire**: no test touches these scripts, and the harness's map reads `src/gcpsig` only |
| 7 | vacuity | checks on the surface | **FIRES on the in-script checks**: 39 asserts and exits across the 11 files are the only tests these harnesses have |
| 8 | linear | always, last | fires |

**Ledgers that have adjudicated this surface:** `docs/phase4_diagnostics.md` (every script's dated
measurement); `docs/preregistration_design_notes.md` (the §6.6 design); and amendments of 2026-09-26
and 2026-10-10 (the bands and the adopted design). No code-review round has read these files.

**Progress.** Write-up: `docs/scripts_review_2026-10-20.md`.
- **Lens 1 (commitments) COMMITTED 2026-10-21:** 5 findings, 1 E1, decided by the owner.
  - **K1 (E1):** the §6.8.5 arms had re-read the §6.6 design's selection data. The owner chose a
    re-run on fresh streams and a §11 rule (amendment 2026-10-21). Both are built, and the re-run on Atlas passed on the fresh streams
    (`phase4_diagnostics` 2026-10-21, second entry).
  - **K2:** the scan parts' commits are now read from the scan's records.
  - **K3:** §6.6's power sentence now names its calendar and grid.
  - **K4:** each of seven design scripts now names the commit it runs at (the seventh from lens 2).
  - **K5:** this block's own errors.
- **Lens 2 (claims) COMMITTED 2026-10-21:** 7 findings, no E1, all fixed. Most were in lens 1's own
  new text (C1, C2). C3 closed the rest of K2: `compose` now reads the scan commits itself.
- **Lens 3 (invariants) COMMITTED 2026-10-21:** 6 findings, no E1, all fixed. They are the recall
  plant's calendar (I1), the scan commit per chunk (I2), the stream echo from the arms (I3), and
  three evaluators' and readers' cells. The 2026-10-16 scans were read on Atlas first and pass
  every new rule.
- **Lens 4 (seams) COMMITTED 2026-10-21:** 4 findings, no E1, all fixed. The scan's resume
  contract against the per-chunk rule (S3, now per-chunk records written whole), the archive tie
  (S1), the gate's per-arm stream audit (S2), and `build_conformance`'s calendar check (S4).
- **Lens 5 (reuse) COMMITTED 2026-10-21:** 5 findings of 23 candidates, no E1, all fixed. One commit
  resolver with the drivers' start check (R1); `fidelity_sizing` on production's statistic,
  bit-identical (R2); the plant record from the overlays (R3); archives compared resolved (R4); task
  records written whole (R5).
- **Lens 6 (conformance) COMMITTED 2026-10-21:** 4 findings, no E1, all text, all fixed; 14 methods
  conformant, both lens-1 hand-offs among them. F1 corrects my 2026-10-21 sentence: the era arm's 98
  is above the lattice bracket, reported, no cut moves.
- **Lens 7 (vacuity) COMMITTED 2026-10-21:** 8 findings of 20 flagged, no E1, all fixed. They are
  the round's own tests and the scripts gate (V7: module-level work beside the guard is now caught).
  Each perturbation is re-applied after its fix and fails its test.
- **Lens 8 (linear) COMMITTED 2026-10-21:** 8 findings, no E1, all fixed. Six are in this round's
  own code or text, four one step past one of its fixes. Two in code: `write_exclusive` now refuses
  a concurrent writer (L3: it checked, then renamed over the winner), and `combined_design
  summarise` refuses a repeated or overlapping file (L4). Six in text, among them L1: a digest-less
  recall record is checked on totals that cannot see #96's re-dating, so its calendar rests on its
  emit commit's pin.
- **Chunk 1 CLOSED 2026-10-21:** 48 findings, 1 E1 (K1, decided by the owner), all fixed, none
  declined. No finding is `number · actual` or `verdict · actual`. With the owner, no cut moved: the
  era arm above the lattice bracket (F1), (a-iv)'s low Q values, and whether a partial (a) is
  refused or demoted (lens 4).
- **Next: chunk 2, the Phase-4 library** (item 2 above), with the full roster. It takes chunk 1's
  hand-offs: `box_pierce`'s NaN-day scaling, the `targeted_power` and `power_gcp_scale` seed-key
  collisions, the Shao scorer's conformance, and `_part_commit`'s log fallback.

**Chunk 2 OPENED 2026-10-21 at `a178d19`: the Phase-4 library, 2,978 lines.** All in `scripts/`,
each `study1_phase4_*.py`:

| file | lines | tier | what it produced |
|---|---|---|---|
| `targeted_power` | 1,193 | A-lib | the root every later Phase-4 measurement imports: targeted statistics at GCP scale (`phase4_diagnostics` 2026-09-19, second entry); it holds the week-wrap choice of `s1-outcome-13`'s E1 (5,474 days) *(called "open" here; lens 1's K3 closed it the same day, amendment 2026-10-21, second entry; lens 8, L7)* |
| `seasonal_fixes` | 511 | A-lib | the seasonal-gap fixes (2026-09-19, second entry; 2026-09-20) |
| `knn_aggregate` | 533 | A-lib | the reweighted kNN aggregate, basis of the adopted aggregate route (2026-09-20; 2026-09-23) |
| `fullrule_rescue` | 610 | A-lib | the `full` rule's repairs (2026-09-23); read again by the combined design (2026-10-07, third entry) |
| `aggregate_conformance` | 131 | A | the closing check of the **replaced** §6.6 aggregate (`full` alone, whole-day shifts) against the construction it was measured as (2026-09-25, second entry; registry `s1-phase4-aggregate-enrichment`); it raises from `9efc527` on, and the adopted test's check is chunk 1's `build_conformance` *(this row called it the production aggregate's closing check; lens 1, K4)* |

> **Stake profile.** None of the five sets a registered value. Four are the measurements the
> adopted §6.6 aggregate route was chosen on, and two chunk-1 measurements import them
> (`combined_power` and `gapped_grid`; `maxt` through `combined_power`), so a defect here is mostly
> a defect in the record of a decision (`record`). `aggregate_conformance` checks the replaced
> test and raises at HEAD, so it is a dated record too. *(This said it was "the one check that the
> production aggregate is the construction those measurements read", so a defect there could be
> `verdict · latent`; that check is `build_conformance`, chunk 1's. Lens 1, K4.)* `targeted_power`'s 5,474-day trim is the one measurement
> of an open E1's wrap choice, owed a decision before lock-in. *(K3 decided it the same day,
> amendment 2026-10-21, second entry; lens 8, L7.)*

**Preconditions, computed at `a178d19` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **FIRES**: `s1-phase4-aggregate-enrichment` names `aggregate_conformance` as its closing check; `s1-outcome-13`'s open E1 names `targeted_power`'s trim; amendment 2026-09-26 (second entry) cites `targeted_power`'s event filter. Also takes `_part_commit`'s log fallback (chunk 1, lens 5's hand-off, `controls/phase4_control_run.py`) |
| 2 | claims | always | fires |
| 3 | invariants | always | fires; takes `box_pierce`'s NaN-day scaling (`anomaly/enrichment.py`, chunk 1 lens 3's hand-off) |
| 4 | seams | always | fires: imports `anomaly.scan`, `anomaly.score`, `anomaly.variance_norm`, `anomaly.enrichment`, `controls.synthetic`, `paths.features`, `paths.transforms` and `acquisition.registry`; imported by chunk 1's `combined_power` and `gapped_grid` (and `maxt` through `combined_power`, `build_conformance` through `maxt`), and by `era_resolution`, `fullrule_diagnose` and `lowlevel_knn`; run by nine PBS drivers that pin a chunk file; read by `tests/audit/test_scripts_gate.py` *(this row named six modules and six importers; lens 4, S7)* |
| 5 | reuse | a definition also made elsewhere | **FIRES**: `knn_aggregate` defines `monomial_block_sums`, `window_z`, `whitener` and `knn_scores`, all also in `controls/phase4_knn_archives.py`; `targeted_power` defines `load_calendar` (also `controls/phase4_control_run.py`) and `_day_info` (also `controls/phase4_fields.py`); ten function names recur across the five. Takes the `targeted_power` / `power_gcp_scale` seed-key collision (chunk 1 lens 5's hand-off; `power_gcp_scale` is tier C, read as the collision's other half only) |
| 6 | conformance | uncited method code | **FIRES**: none of the five carries a References section; kNN scoring, harmonic de-seasonalisation, binomial and permutation tests. Takes the Shao 2023 scorer (`anomaly/score.py`, no §12.1 row) and Box–Pierce with missing days (chunk 1 lens 6's hand-offs) |
| — | mutation harness | tests that execute the surface | **does not fire**: no test executes these scripts |
| 7 | vacuity | checks on the surface | **FIRES on the in-script checks**: 28 asserts and exits across the five are the only tests they have |
| 8 | linear | always, last | fires |

**Ledgers that have adjudicated this surface:** `docs/phase4_diagnostics.md` (2026-09-19 second
entry, 2026-09-20, 2026-09-23, 2026-09-25 second entry, 2026-09-26 second entry, 2026-10-07 third
entry); amendments 2026-09-25 (fifth and seventh entries: the aggregate and its unscored windows),
2026-09-26 (second entry: its event set) and 2026-10-10 (the adopted design). No code-review round has read these files.

- **Chunk 2 CLOSED 2026-10-22:** 57 findings, 5 E1 (K1, C2, I1, F1, L1), each decided by the owner
  with the recommended option; 51 fixed, 6 declined. None moved a value, a stream or a verdict, and no
  cut moved. Two measurements were added (`bp_missing_days`, both modes; `knn_distance_form`). The
  last E1 (lens 8, L1): C2's fix had left the composite's bursts in no binding text. They are
  registered as built, and the (a-ii) unit is fixed at 0.334 rather than following §6.8.7's Z₀
  (amendment 2026-10-22, second entry). Write-up §3.
- **Next: chunk 3** (item 3 above), the rest of tier A and the 14 drivers. It takes the carried
  hand-offs: the kNN streams' disjointness pin; K7's day-of-year construction, owed before lock-in;
  the PBS bash guards and the `_start_state` copies, as chunk 1 carried them.

**Chunk 3 OPENED 2026-10-22 at `8187bb0`: the rest of tier A and its drivers, 2,871 lines.** Seven
tier-A scripts (1,046 lines, full roster) and the 14 tier-A drivers (1,825 lines, seams, invariants
and linear only, per the triage):

| file | lines | tier | what it produces |
|---|---|---|---|
| `study1_generator_battery.py` | 122 | A | generators (iii)/(iv)'s set-level verdicts (`s1-generator-iii-iv-set-level-battery`) |
| `study1_xor_edge.py` | 191 | A | the bracket in which a pooled probe selected §6.8.4's registered magnitudes (`s1-xor-ablation-magnitudes`; lens 2, C3) |
| `study1_xor_verdict.py` | 97 | A | §6.8.4's production verdict (`s1-xor-ablation-control`) |
| `study1_level_locus_verification.py` | 147 | A | the §7.6 directional-rule verification |
| `study1_level_locus_persistence_verification.py` | 147 | A | the §7.6 persistence verification |
| `study1_lag_structure_verification.py` | 147 | A | the §7.8-C2 lag-reading verification |
| `study2_l1_invariant_census.py` | 195 | A | the re-fetch census whose count the I8 refusal rests on |
| `hpc/calibration/study1_calibration.pbs`, `run_calibration.sh` | 399 | A-drv | the §9 calibration's driver and its submission line |
| `hpc/calibration/study1_level_locus_verification.pbs`, `…_persistence_verification.pbs`, `study1_lag_structure_verification.pbs` | 502 | A-drv | the three verifications |
| `hpc/calibration/study1_phase4_control_run.pbs`, `…_control_sizing.pbs`, `…_recall_run.pbs`, `…_scan_run.pbs` | 372 | A-drv | the §6.8.5 control's production runs (chunk 1's scripts) |
| `hpc/calibration/study1_xor_verdict.pbs` | 61 | A-drv | §6.8.4's production verdict |
| `hpc/calibration/location_calibration_structure.pbs`, `location_calibration_v4_rho65_transfer.pbs` | 208 | A-drv | Study 2's pending location-calibration arrays (thin runners, tier R) |
| `hpc/l2/run_l2.pbs`, `hpc/l2/README.md` | 283 | A-drv | Study 2's L2 assembly (`gcpsig.study2.gdelt.l2`), owed a re-run after the re-fetch |

> **Stake profile.** One of the seven wrote a value in force, §6.8.4's production verdict (Atlas
> `1014059`), and one located the bracket in which a pooled probe it does not hold selected
> §6.8.4's registered magnitudes (K5; lens 2, C3). A defect in the first can be `verdict · actual`,
> and in the second `number · actual` only through the bracket. The
> (iii)/(iv) battery has never run, so a defect there is `verdict · latent`. The census's counts are
> `number · actual` for themselves; I8's refusal of an undated event is unconditional code, and the
> count only shows it will not fire on the rebuild. The three verifications ran on Atlas (arrays
> `1008732[]`, `1008810[]` and `1009207[]`, `phase6_diagnostics` 2026-09-18, its second entry, and
> 2026-09-19), passed, and are the adoption basis, tier B by the triage's own rule; they stay on
> this chunk's full roster since it opened with them. Their runners are in `src/` under tests.
> Every pinned driver (10 of the 14; not `study1_calibration.pbs` or `run_l2.pbs`) refuses at HEAD,
> since each pins `src/` to the commit its run was fixed at: the §6.8.5 drivers launched the runs of
> 2026-10-16 and 2026-10-21, and a lock-in re-run re-pins its driver. *(Corrected 2026-10-22 by
> lens 1, K3: this counted the never-run (iii)/(iv) verdicts as in force, called the census's count
> what I8 rests on, and said the drivers will launch the lock-in runs as they stand.)*

**Preconditions, computed at `8187bb0` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc or registry names the surface | **FIRES**: the registry names `study1_generator_battery` twice, `xor_edge` and `xor_verdict` twice each, and the three verification runners (`s1-level-locus-*`, `s1-lag-*`); amendments cite `study1_generator_battery` once. The census has no entry *(this said 11 and 6, which counted `src/`'s `*_generator_battery*` names and a test file; lens 1, K3)* |
| 2 | claims | always | fires |
| 3 | invariants | always | fires, on the scripts and the 14 drivers |
| 4 | seams | always | fires: imports `controls.runners._verdict`, `event_set_calibration`, `xor_ablation`, `uniformity._control_id_int` (a private name), `phase4_control_run.run_provenance`, the three verification runners and `config.RNG_SEED`; the census reads L1 with pyarrow. The drivers launch chunk 1's Phase-4 scripts, two tier-R Study-2 runners, two older scripts (`event_set_calibration`, `level_share_directional`) and `gcpsig.study2.gdelt.l2` |
| 5 | reuse | a definition also made elsewhere | **FIRES**: `_start_state` in `generator_battery` and `xor_verdict` (and `event_set_calibration`, chunk 1's tier-3 hand-off); `_read_records`, `_unique_by_replicate`, `_one`, `cmd_run` and `cmd_evaluate` in all three verifications |
| 6 | conformance | uncited method code | **fires, thinly**: none of the seven carries a References section; the method code is `xor_edge`'s smallest-reaching selection and seed derivation and the census's per-day counts. The methods themselves are in `src/` |
| — | mutation harness | tests that execute the surface | **does not fire**: `test_xor_ablation` and `test_generator_battery` import three of the scripts, but the harness maps `src/gcpsig` only |
| 7 | vacuity | checks on the surface | **FIRES**: 14 asserts and exits across the seven, and the two test files that import `xor_edge`, `xor_verdict` and `generator_battery` |
| 8 | linear | always, last | fires, on the scripts and the 14 drivers |

**Done during the chunk:** a gate for Study 1's registry and docstring quotations of
`pre_registration.md`, carried from lens 2's C2 (2026-10-22): `test_binding_quotes.py` now reads
both binding texts. Generalising it fixed two parser defects it shared with Study 2's gate, a
short quotation pairing its closing mark with the next one's opening, and a quotation's code
literals blanked so it could never match; and a paper's title before a References entry is no
longer read as that entry's quotation. It found two docstrings quoting §6.6 and §3.2 as they read
before amendments (`anomaly/rank.py`, `study2/gdelt/anomaly/blind.py`), now corrected. Four
mutants, one per rule and one stale quote restored, each fail it.

**Carried in:** the PBS bash guards' untracked-file rule (chunk 1, lens 4), which this chunk's four
§6.8.5 drivers carry (done by lens 3, I4, in the seven drivers that run again); the `_start_state` copies (reuse); the kNN streams' disjointness pin (an E4 in
`tests/`, outside the surface; done 2026-10-22 as `TestStreams` in `test_phase4_knn_archives.py`,
which two mutants fail: the kNN base moved onto the control's streams, the scan's onto a response
stream). K7's day-of-year construction stays a
lock-in item.

**Ledgers that have adjudicated this surface:** `docs/phase6_diagnostics.md` (the verifications, the
XOR edge and verdict, the generator battery), `docs/phase4_diagnostics.md` (the XOR edge),
`docs/study2_acquisition_diagnostics.md` (the census); the `controls/runners/` round read the runners
these scripts call, not the scripts. No code-review round has read these files.

- **Chunk 3 CLOSED 2026-10-23:** 49 findings, 0 E1; 46 fixed, 3 declined. Four binding-text changes,
  each decided by the owner with the recommended option: S2 (amendment 2026-10-22, third entry:
  §6.8 item 4's bit-exactness bounded to the §9.1 grid) and F1, F3, F4 (amendment 2026-10-23: the
  selection probability names its event, the selection's 900 floor is listed, the max-read bars
  disclose their level). No value, stream, verdict or cut moved; no finding is `verdict · actual`
  or `number · actual`. Built during the chunk: Study 1's quotation gate, which now reads
  direction, sign, index and exponent; the census's first tests; the §6.8.5 records' start commit
  at every write. Five of lens 8's eight were this chunk's own fixes one step out. Write-up §4.
- **Next: tier B** (item 4 above), in two chunks (4a, 4b), claims, invariants and linear each.
  Lens 8's two hand-offs go with it: L1's resume-by-name and hidden-temporary shapes, and `git -C`.

**Chunk 4a OPENED 2026-10-23 at `f1f33bb`: Study 1's tier-B scripts and Study 2's chance-claim
measurement, 9 files, 3,649 lines.** Tier B's 28 files (7,445 lines at `f1f33bb`; the triage's 7,417
was taken before chunk 1's edits to the two weekday scripts and the scripts gate's own `__main__`
guard in `epoch_confound`) split in two:
4a takes Study 1's seven and the Study-2 measurement (two scripts) that pairs with `protocol_null_rate`, since the
two complete-null rates were asked together and each has an owner question open; 4b takes Study 2's
other nineteen (3,796 lines). Roster, per the triage: claims, invariants and linear, one at a time.

| file | lines | what it is the basis of |
|---|---|---|
| `study1_level_locus_parity.py` | 1,013 | §7.6's rebuild on the sign-flip parity (`phase6_diagnostics` 2026-09-17, its second entry, 2026-09-18 third entry; amendment 2026-10-01, third entry) |
| `study1_phase4_era_resolution.py` | 299 | the aggregate's `era_1` cell, ERA-NOMINAL (`phase4_diagnostics` 2026-09-25) |
| `study1_phase4_weekday_profiles.py` | 327 | the §6.6 weekday remedy (`phase4_diagnostics` 2026-10-07, second entry) |
| `study1_phase4_weekday_visibility.py` | 133 | the same remedy's visibility check |
| `study1_protocol_null_rate.py` | 628 | the confirmatory tree's complete-null rate, 0.016 (`phase6_diagnostics` 2026-10-10); the Phase-5 zone mapping is an open owner question |
| `study1_splice_visibility.py` | 119 | generator (ii)'s use against §9's tests (`phase6_diagnostics` 2026-09-28) |
| `study1_test_d_band_reading.py` | 91 | Test D's band reading (`phase3_diagnostics` 2026-10-07) |
| `study2_sweep_chance_claims.py` | 921 | Study 2's chance-claim rate, 0.042 over 19 headline curves (`study2_sweep_diagnostics` 2026-10-10); §8's reading rule and the cross-curve multiplicity are open owner questions |
| `study2_sweep_envelope_small_b.py` | 118 | that entry's small-B envelope reading |

> **Stake profile.** Nothing here computes a value in force, so no defect can be `verdict · actual`.
> Each script is the measured basis of a decision in force or of an open owner question, so a wrong
> recorded figure is `record · actual`, and `number · actual` where the figure itself steered the
> decision (the 0.016 and 0.042 rates, §7.6's parity values, the weekday inflation). A defect of that
> kind reopens the decision it supports; the fix would be a re-measurement and the owner's call, not
> an edit. A script that would mislead a re-run gets a "Before any re-run" block, as chunk 3's records
> did.

**Preconditions, computed at `f1f33bb` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 2 | claims | always | fires: nine docstrings and five dated records, each with figures to re-derive |
| 3 | invariants | always | fires: three scripts resume by file name (`protocol_null_rate` line 330, `chance_claims` 605, `era_resolution` 221), the shape chunk 3's lens 8 handed on (L1); both null-rate scripts write `rep_*.json` through `.tmp` and `os.replace`, which their `rep_*.json` glob does not read |
| 8 | linear | always, last | fires |
| — | off the roster (tier B) | commitments, seams, reuse, conformance, vacuity | not run, by the triage. Seen while computing these: four scripts import private names (`_child_seeds`, `_standardise_pooled`, `_level_offsets`, `_simulate_group`, `_windows_from_trial_sums`, `_generate_window_trial_sums`), none carries a References section, and 23 asserts, raises and exits are their only checks. The linear lens reads them as it meets them |
| — | mutation harness | tests that execute the surface | **does not fire**: no test imports these scripts; the scripts gate imports each and counts its mypy errors |

`git -C` (chunk 3's L2): no occurrence in the nine. **Ledgers that have adjudicated this surface:**
the five dated records above, `docs/preregistration_design_notes.md` (2026-09-17, 2026-09-18 and
its second entry, 2026-09-23) and amendments 2026-10-01 (third entry) and 2026-10-21. No code-review
round has read these files; chunk 1's lenses 1 and 2 edited the two weekday scripts (K1's streams,
C1's "Runs at").

- **Chunk 4a CLOSED 2026-10-23:** 23 findings, 0 E1; 22 fixed, 1 declined (I7, a seed aliasing
  with no shared quantity). One binding-text change, decided by the owner with the recommended
  option: C2 (amendment 2026-10-10, second entry, lists the null-rate entry as unmeasured). No
  value, verdict, stream, cut or decision basis moved, and no recorded run was exposed to a guard
  gap; two recorded figures are corrected in their records (C5's ratios, C3's Outcome 2/11 split)
  and one qualified (C1's rung survival, at c ≥ 1 only, which bears on the open multiplicity
  question). Built during the chunk: the first tests of four tier-B scripts, and input stamps on
  both complete-null measurements' records, whose read-outs now refuse any set but their plan.
  Four of lens 8's eight were this chunk's own fixes one step out. Write-up §5.
- **Next: chunk 4b**, Study 2's other nineteen tier-B scripts (3,796 lines), claims, invariants
  and linear. Lens 8's three shapes go with it: read-outs written in place or naming no input,
  stamps keyed on per-invocation files, and closed forms labelled brute force.

**Chunk 4b OPENED 2026-10-27 at `6256987`: Study 2's other tier-B scripts, 19 files, 3,796
lines.** The last chunk of the `scripts/` round. Roster, per the triage: claims, invariants and
linear, one at a time. Three groups, by the decision each is the basis of:

| file | lines | what it is the basis of |
|---|---|---|
| `study2_breadth_declustering_effect.py` | 314 | K3, event breadth per GlobalEventID (amendment 2026-10-18; `study2_clustering_diagnostics` 2026-10-18; registry `s2-08d-globaleventid-clustering`) |
| `study2_breadth_winner_audit.py` | 173 | the same entry's audit of which clusters win |
| `study2_gkg_anniversary_filter_effect.py` | 216 | K1, families 2 and 5 under the anniversary filter (amendment 2026-10-17; `study2_families_diagnostics` 2026-10-17) |
| `study2_kill_year_toll_exclusion_effect.py` | 267 | K8, KILL claims numbered 1900–2030 dropped (amendment 2026-10-18, second entry; `study2_families_diagnostics` 2026-10-18) |
| `study2_kill_year_toll_exclusion_check.py` | 86 | K8's closing check of the build |
| `study2_kill_year_toll_residual_tail.py` | 100 | K8's residual tail |
| `study2_kill_p95_population_effect.py` | 456 | I1 and F1, the 95th-percentile arm over distinct numbers and its quantile type (amendment 2026-10-20; `study2_families_diagnostics` 2026-10-20) |
| `study2_kill_p95_numbers_check.py` | 100 | I1's closing check of the build |
| `study2_translation_a_dcor_accuracy.py` | 73 | the dCor sibling's accuracy (`study2_translation_a_diagnostics` 2026-10-08; registry `s2-r9d-complement-dcor-sibling`) |
| `study2_translation_a_epoch_confound.py` | 104 | the epoch stratification (2026-10-08) |
| `study2_translation_a_residual_variance.py` | 258 | the event-scale decision's first step (2026-10-08, second entry) |
| `study2_translation_a_salience_scales.py` | 72 | the event-scale decision (2026-10-09, second entry; amendment 2026-10-09, third entry) |
| `study2_translation_a_exact_power.py` | 105 | the complement's power table (the same entries) |
| `study2_translation_a_shift_null.py` | 377 | the complement's week-shift null (2026-10-09) |
| `study2_translation_a_shift_power.py` | 223 | the complement's power table (2026-10-09) |
| `study2_translation_a_serial_fixture.py` | 119 | the complement's re-run serial-dependence fixture (2026-10-15) |
| `study2_ranking_noise_diagnostic.py` | 309 | the detection-only location amendment (2026-09-21), through `study2_sweep_diagnostics` 2026-09-15 |
| `study2_sweep_block_power.py` | 160 | the sweep's block power (`study2_sweep_diagnostics` 2026-10-09) |
| `study2_sweep_serial_dependence.py` | 284 | the sweep's serial-dependence reading (2026-10-09) |

> **Stake profile.** Study 2's binding text is `proposal_study2.tex`, and these scripts measured the
> bases of six of its amendments: the clustering round's K1, K3, K8, and I1 with F1; the
> complement's event scale; and the location rule's retirement to detection only. Nothing here
> computes a value in force, so no defect can be `verdict · actual`. A wrong recorded figure is
> `record · actual`, and `number · actual` where it steered an amendment; a defect of that kind
> reopens the amendment, so it goes to the owner as a re-measurement, not an edit. `l2.parquet`'s
> family 2 and 5 columns are owed a rebuild under K1 and K8, so the script that checks that build
> (`kill_p95_numbers_check`) will run again. *(Corrected 2026-10-27, lens 2, C3: this also named
> `kill_year_toll_exclusion_check`, which is valid only in its build window and cannot pass at HEAD.)*

**Preconditions, computed at `6256987` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 2 | claims | always | fires: 19 docstrings, twelve dated records and six amendments that cite them |
| 3 | invariants | always | fires: `kill_p95_population_effect` resumes by day file name (`days_dir / f"{d}.pkl"`, line 309), the shape chunk 3's lens 8 handed on (L1), and reads its own pickles back; five scripts glob an L1 day's `*.parquet`; fourteen write their output with no existence check, the shape chunk 4a's lens 8 found (L2) |
| 8 | linear | always, last | fires |
| — | off the roster (tier B) | commitments, seams, reuse, conformance, vacuity | not run, by the triage. Seen while computing these: five scripts import private names (`_contemporaneous_articles`, `_slice_date_dirs`, `_slow_baseline`, `_standardised_ranks`), none carries a References section, and 22 asserts, raises and exits are their only checks |
| — | mutation harness | tests that execute the surface | **does not fire**: no test imports these scripts (`test_enrichment.py` names two in docstrings) |

`git -C` (chunk 3's L2): no occurrence. "Brute force" or "leave-one-out" labels (chunk 4a's L4):
none. **The full-span runs are not repeated here:** five of these scripts' recorded runs read the
L1 on `/mnt/d` across the whole span (one at every tenth day) and two read windows of it, and
full-span L1 scans hang the laptop (2026-10-18, twice), so a lens re-derives from the dated
records, from a bounded window of days, or from the code. **Ledgers that
have adjudicated this surface:** the twelve dated records above (with `study2_translation_a_diagnostics` 2026-10-10, the
seams lens's re-run, which reads three of them), the amendments that cite them, and the clustering
and `study2/anomaly/` rounds' write-ups (`docs/study2_clustering_review_2026-10-17.md`,
`docs/study2_anomaly_review_2026-10-08.md`), whose lenses wrote most of these scripts as
measurements; no lens read them as a surface.

- **Chunk 4b CLOSED 2026-10-29:** 26 findings, 0 E1, all fixed: claims 8, invariants 8 and two the
  orchestrator found while fixing (X1, X2), and linear 8. Five of the linear lens's eight were
  earlier lenses' fixes one step out. Four owner decisions, each the recommended option:
  - C1: build producers for three records' uncommitted figures and re-derive them. Two Atlas jobs
    and a local re-run reproduced every amendment basis but one 0.1 pp figure;
  - amendment 2026-10-18's 44.1 % became 44.0 %, with a dated note;
  - C2: amendment 2026-10-20's median and shares reworded to what was measured;
  - L6: a clarifying note in amendment 2026-10-09 (second entry): its 0.100 is the whole-window
    conjunction.

  No value, verdict, stream, cut or decision moved, and no recorded run was exposed to a guard
  gap. Built during the chunk: the producers and their full-span driver; refusals for every
  degenerate input the lenses found in the rebuild's check, the read-out and five read-outs; the
  read-out's named inputs; the first tests of nine of these scripts. X2 had kept CI red since
  2026-10-21 unread. Write-up §6.
- **The round closed with chunk 4b.** Lens review covered tiers A to B of the triage: 62 files,
  16,187 lines. Tier R is under the scripts gate, and tier C has notes only. Write-up §7, with what
  the round got wrong.
- **Next surface: the rest of `controls/`**, as the coverage map named on 2026-10-20, computed
  with its preconditions before spending.

**CLOSED 2026-10-20: `study2/gdelt/clustering/` — opened at `72b545e`, one chunk, preconditions
computed before spending (2026-10-17).** 63 findings, 6 E1, each decided by the owner. Write-up:
`docs/study2_clustering_review_2026-10-17.md`. The GlobalEventID deduplication: the frozen dedup key (Stage A); cluster assignment
with its per-cluster aggregates (Stage B: the deduplicated event count, unwired, and an exploratory
per-cluster KILL dedup-max), beside the claim-level KILL kernels family 5 reads; and the exploratory
event-arc operators with their injection validation. The last unreviewed Study-2 surface. *(Until
2026-10-18 this said "the per-cluster aggregates the families read". No family reads them: K4, K5,
and the round's lens 2.)*

**Surface: 3,050 lines, one chunk** — `__init__.py` (109), `dedup_key.py` (172), `cluster.py` (362),
`arcs.py` (470), `arcs_validation.py` (492) = 1,605 src, with `tests/study2/gdelt/clustering/`
`test_dedup_key.py` (203), `test_cluster.py` (359), `test_arcs.py` (406), `test_arcs_validation.py`
(477) = 1,445 tests. Mirror coverage 4 of 4 modules.

> **Stake profile.** Unlike the anomaly surface, part of this one has produced a real artifact. The
> KILL dedup-max path (`cluster.py` → `families/human_impact.py` → `l2/chunked.py`, `l2/series.py`)
> built `human_impact_max` and its siblings in the full-span `l2.parquet` of 2026-08-02. So a defect
> there can be `number · actual`. That `l2.parquet` is owed a regeneration after the re-fetch, which
> bounds how long such a number stands. The deduplicated event count is built and unwired (registry
> `s2-02a`), and the event-arc operators are exploratory-supplementary with no consumer, so defects
> there are `latent`.

**Preconditions, computed at `72b545e` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc names the surface | **FIRES** — `proposal_study2.tex` §`sec:families-deferred` names "the `GlobalEventID` clustering that defines real-world events (used by family 1's event-centric facets and family 5's deduplication)"; §`sec:boundary-commit` item 2 commits to deduplicated event counts; §`app:fam-impact` reads the primary over a bin's distinct `KILL` tolls. Two registry entries name the surface's symbols: `s2-08d` (implemented) and `s2-02a` (`implemented_unwired`). **Handed in:** the re-fetch round left the clustering bridge owed (`s2-l2-08`): the full-corpus L2 must read both feeds' mentions through it, and the surface has no notion of a feed. |
| 2 | claims | always | fires |
| 3 | invariants | always | fires |
| 4 | seams | always | fires — consumes `binning.assign`, `binning.grid`, `projection.fields.hash_doc_url`, `families.attention`, `families.base`, `families.novelty_validation` and `sweep.universe`; consumed by `families/human_impact.py` and through it the L2 build |
| 5 | reuse | a definition also made elsewhere | **FIRES** — `arcs._peak_episode_bounds` and `families.attention._elevated_episode_duration` write the same gap-bridging rule (`np.diff(…) > gap + 1`); `arcs._ols_slope` sits beside the attention family's velocity. By name only `_EXPORTS` collides, the project-wide lazy-export pattern. |
| 6 | conformance | a cited paper absent from §12.1, or uncited method code | **FIRES on uncited method code** — the surface cites no published method. Jaccard (`_top_decile_jaccard`, `population_divergence_report`), Spearman (`population_divergence_report`), an OLS slope (`_ols_slope`) and a two-generator permutation check (`arc_two_generator_report`) carry no `References`; `kill_dedup_percentile` cites the design notes and App A.5, not its interpolation rule. |
| — | mutation harness | once, after the fixes | runs; a clustering chunk was adjudicated in the tier-2 campaign (`3927f83`, `docs/test_provenance_audit.md`) |
| 7 | vacuity | always, after the harness | fires |
| 8 | linear | always, last | fires |

**Ledgers that have adjudicated this surface:** `docs/study2_clustering_diagnostics.md` (Stage A's
frozen key and its hand-audit, 2026-06-12; Stage B, 2026-06-12; KILL over the URL bridge,
2026-07-17; the arcs build and their injection validation, 2026-07-28);
`docs/study2_l2_diagnostics.md` (the KILL dedup columns in the L2 build, which read GKG only, and the
import closure that reaches the frozen key); `docs/test_provenance_audit.md` (the
tier-2 mutation adjudication). No code-review round has read it.

**Progress, lens 1 (commitments), 2026-10-17/18:** 7 findings, plus an eighth exposed by the
orchestrator's measurement of K1. They are 4 E1 (K2, K3, K5, K8), 2 E2 (K1, K4) and 2 E5 (K6, K7).
- Every finding was re-run before adoption.
- There were four owner decisions (amendment 2026-10-17):
  - K1: families 2 and 5 now apply the GKG anniversary filter their appendices name;
  - K2: the sweep's detection level is stated as α = 0.05, and "unresolved between arms" is tied
    to it;
  - K5: family 5 has no clustering role;
  - K3: measure before deciding.
- K1 is measured over the whole English span (`docs/study2_families_diagnostics.md` 2026-10-17):
  - the filter drops 2.42 % of articles, and the harness's unfiltered side reproduces `l2.parquet`
    exactly;
  - the family-5 figures in `app:fam-impact` are restated under it;
  - the golden reference moved in 12 of 49 digests, and a revert check restores the old file
    exactly (`docs/optimization_ledger.md`).
- **K8, found by that measurement, `E1 · number · actual`:**
  - in 52.7 % of bins the 95th-percentile arm's toll is a year-valued number, so the arm's
    trailing MAD collapses and about 28 % of bins read beyond |z| = 20;
  - the committed `l2.parquet` column has it, and the filter neither causes nor repairs it.
- **K3, decided 2026-10-18 (amendment 2026-10-18):** Event breadth's reach stays per
  GlobalEventID.
  - Measured on 44 English windows (`docs/study2_clustering_diagnostics.md` 2026-10-18), per
    cluster 3,608 of 8,098 bins change. Most of that is the key's over-merge: in a hand-audit by
    article URL, 11 of 18 bins moved by pooling distinct stories.
  - The declustering rule now names what it binds: counts of events, and event-centric measures.
- **K8, decided 2026-10-18 (amendment 2026-10-18, second entry):** both human-impact arms drop
  every KILL claim numbered 1900–2030.
  - Measured over the whole English span (`docs/study2_families_diagnostics.md` 2026-10-18): the
    arm's bins beyond |z| = 20 fall from 26.53 % to 2.02 %, nearly all in April 2020 – October
    2021, and the max moves in 3.15 % of bins.
  - The golden corpus gains year-valued tolls, since the exclusion was a no-op on it.
- **I1 (lens 3) and F1 (lens 6), decided 2026-10-20 (amendment 2026-10-20):** the
  95th-percentile arm ranks a bin's distinct KILL numbers, and the text names Hyndman & Fan
  type 7 on the `log(1+·)` scale.
  - Measured over the whole English span (`docs/study2_families_diagnostics.md` 2026-10-20):
    - a toll's variants rise with its articles (Spearman 0.788), so the claims reading let
      coverage back in;
    - ranking numbers moves 99.2 % of bins, and the |z| > 20 tail falls from 2.02 % to 1.49 %;
    - type 7's small-sample regime is 0.75 % of bins.
  - The golden corpus repeats tolls under other variants, since the rule was a no-op on it.
- Registry:
  - `s2-02f`, `s2-01c`, `s2-01d` and `s2-05e` filed;
  - `s2-08d` re-statused `implemented_unwired`;
  - `s2-02a`, `s2-02b`, `s2-02e`, `s2-l2-08` and `s2-r7c` corrected.
- `proposal_study2.tex` cascades into five sections and is rebuilt. Amendment 2026-10-11's
  measurements field gains the two 2026-06-12 clustering entries (K6).
- **Handed to later lenses, not reported by this one:**
  - claims: the five "§4.4 (`sec:families-deferred`)" citations, where the section is §4.6;
    `human_impact.py`'s "sibling wired … data-gated on the terminal stream landing"; `cluster.py`'s
    citation of design notes §5; and `dedup_key.py`'s two different change records for the frozen
    config;
  - conformance: the p95 arm's linear interpolation, which the binding text does not specify;
  - seams: both bridge functions silently skip a mention with no matching event, with no counter;
  - vacuity: the frozen key's values are pinned only behaviourally, by cell-index assertions at 1°.

**Progress, lens 2 (claims), 2026-10-18, at `3580e2b`:** 8 findings, 0 E1: 7 `E5` and 1 `E4`.
Every finding was re-run before adoption. In every one the document was the wrong side, and no
computed number moves.
- C1: six docstring sites still named family 5 a consumer of the frozen key, against K5.
  Amendment 2026-08-09's row 4 gave the claim key the event key's config, and is annotated.
- C2: `kill_dedup_percentile` quoted 2026-08-08's figures (about 4,000x, 97.31 %) and claimed
  robustness to commemorative tolls. It now quotes 2026-10-18 and says the year-toll exclusion
  is family 5's, not the kernel's. `human_impact.py`'s header is dated the same way.
- C3: design notes §5 defines no "attention-mass count sibling"; the count now cites the
  declustering rule.
- C4: six citations gave `sec:families-deferred` as §4.4; it is §4.6. They now cite the label
  alone.
- C5–C7: a "data-gated" e2e that is unrun; "~23 %" where the diagnostics say 26.1 %; and two
  change records for the frozen config, now a dated amendment.
- C8 (`E4`): the test named for null mentions passed none, and a mutant without the null guard
  survived it. It now passes a null, and the mutant fails.
- Also fixed, from the cut list:
  - the arcs validation's anchor and support claims;
  - `test_dedup_key`'s "only inequality" claim;
  - the spoke count (the market family is the eighth);
  - "the real L2 … gated";
  - the `s2-08d` note's caller list;
  - this block's opening sentence.
- Amendment 2026-10-17's measurements field gains the 2026-06-12 clustering entries. K5 removed
  the consumer Stage A judged the key fit for.
- **Handed on:**
  - conformance: the p95 linear interpolation;
  - seams: both bridges skip unmatched mentions silently;
  - vacuity: the order-independence half of `test_determinism_and_order_independence`;
  - claims not checked at full span: the bridge fields "byte-identical when they share an
    article", and `_SEP` never occurring inside a field.

**Progress, lens 3 (invariants), 2026-10-18, at `9861b81`:** 8 findings: 1 `E1`, 1 `E5`, 6 `E3`.
Every finding was re-run before adoption, I1 on three other days.
- **I1, `E1 · number · actual`, decided 2026-10-20 (amendment 2026-10-20):** the 95th-percentile
  arm ranked a bin's distinct claims, and `app:fam-impact` also calls its population "a bin's
  distinct KILL tolls".
  - One toll survives the claim dedup as several claims that differ only in object type or
    country, and the number of such variants tracks the number of articles carrying the toll.
  - Over distinct numbers, the arm differs in every sampled bin.
  - The owner asked for the full-span measurement first. It ran on Atlas, since full-span scans
    hung the workstation twice, and the arm now ranks the distinct numbers (`d906dfe`).
- **I3, reclassed `E5`:** the binding text never defines the frozen key. The geo cell's tie rule
  is Python's half-to-even rounding. It is now stated and tested. Ties are common at GDELT's
  centroids.
- **I2:** a negative KILL toll is now refused by both kernels. Before, the max ignored it while the
  percentile went NaN for 90 days. The English L1 has none: neither arm has a non-finite raw
  value at full span.
- **I4:** an arc that never reaches `min_count` has lifetime 0 and adds no persistence. It used
  to read as a one-bin episode.
- **I5:** the onset slope can be negative. This is disclosed; the edge's definition stays open.
- **I6:** every arc entry point refuses parameters outside their domain.
- **I7:** an instant outside the ns range is dropped. It used to wrap into the span.
- **I8:**
  - a non-finite coordinate is refused, which no real row reaches, since the parser maps it to
    null;
  - the key's undated bucket is now documented as what it is, a merge across time;
  - refusing undated events waited on a full-span count of null `DATEADDED`, because the parser
    can emit one. The census found none in 581,307,475 events, and the key has refused them
    since 2026-10-19 (`study2_clustering_diagnostics.md` 2026-10-19).
- Each fix is defended: reverting it, and removing any one of the three parameter-check call
  sites, fails a new test.
- Also fixed, from the cut list:
  - `kill_dedup_percentile` says its population is claims;
  - the `_SEP` comment no longer claims a code cannot contain it;
  - `s2-02a` records that the count, once wired, owes the Event-stream anniversary filter.
- **Handed on:**
  - reuse: `arcs._reduce` and `_top_decile_jaccard` round the top-decile cutoff, where
    `families/base.py` takes the ceiling;
  - seams: duplicate GlobalEventIDs resolve last-wins in three `dict(zip(...))` maps.

**Progress, lens 4 (seams), 2026-10-18, at `ead3fd5`:** 7 findings, 0 E1: 6 `E3` and 1 `E5`, all
`latent`. Each was re-run on synthetic tables. The lens read 9 real files, since full-span reads
hang the workstation.
- **S1:** `parse_counts` stripped `object_type` and `country_code` but not the count type. A
  padded `" KILL"` therefore dropped out of family 5. It is now stripped. No padded type was
  found in four real slices, so this is prophylaxis for the queued re-projection.
- **S2:** the deduplicated count reports `n_unbridged` per bin, where it used to drop a mention
  whose event lies outside `events` without a count. The wiring needs are recorded in `s2-02a`.
- **S3:** the arcs' zero anchor assumes a cluster's whole history. A windowed table truncates
  early clusters. This is disclosed.
- **S4:** a null GlobalEventID now bridges to nothing, the L2's own rule. It used to join null
  to null.
- **S5:** the surface has no feed notion, and events rows carry none. The question for the owner,
  whether one cluster may span feeds, is recorded in `s2-02a` as owed before wiring.
- **S6:** a GlobalEventID repeated under two keys is refused at all three bridges. They used to
  keep the last row.
- **S7:** the package roster names `kill_dedup_percentile`.
- Each behavioural fix is defended: reverting it fails a new test.
- **Measured 2026-10-19 on the English L1** (`study2_clustering_diagnostics.md` 2026-10-19):
  none of the four occurs at full span, and 54 of 113,078,142 KILL claims carry a null toll.
  The re-fetch still owes the same counts.
- **Owed full-span measurements:** duplicate and null GlobalEventIDs, padded count types and
  negative KILL tolls on the re-fetch.
- **Handed on:**
  - claims: `sec:families-layers` quotes K3's 45 % without saying "English feed";
  - acquisition: the per-line Latin-1 fallback can change a GKG URL's hash against the same URL
    in Mentions;
  - reuse: the top-decile rounding.

**Progress, lens 5 (reuse), 2026-10-18, at `a7f0b9f`:** 16 candidates, 2 findings, 0 E1: 1 `E2`
and 1 `E4`, both `latent`. Every comparison ran on synthetic input.
- **R1, `E2 · number · latent`:** the arcs' top-decile sum rounded its count, where App A.2's
  within-bin rule takes the ceiling, `k = max(1, ⌈0.1m⌉)` (amendment 2026-08-09, row 7). At
  m = 11 the arcs took 1 value and the frozen arms take 2.
  - The rule now lives once, as `families.base.top_decile_count`, called by the emotion
    family's top-decile mean, breadth's top-decile surge sum and the arcs.
  - The frozen outputs are byte-identical: the golden gate passes unchanged.
  - A direct test pins the rule. Before, only the golden gate held it.
  - The across-bin selections (`_top_decile_jaccard`, `top_volume_decile`) match the sweep's
    `a_counts` for every n from 2 to 100,000, so they keep rounding, and their recorded figures
    stand.
- **R2, `E4 · number · latent`:** the arcs' onset slope claims the frozen velocity's OLS, and
  every slope fixture was linear, so a rise-over-run estimator passed them all. A cross-check
  on three non-linear edges now pins it to `attention._rolling_ols_slope`.
- Each fix is defended: reverting the shared rule, or swapping the estimator, fails the new
  tests.
- Also fixed, from the cut list:
  - the K1 and K8 harnesses, and the 2026-10-18 entry's recipe, now name commit `5ae70cd`;
    since `3580e2b` the production scorers drop year-valued claims themselves;
  - `human_impact` records that the per-cluster kernel applies neither the exclusion nor the
    anniversary filter;
  - the kernel cites the frozen year bounds by name;
  - pandas' `NaT` is a missing date in the key, as it is in the arcs.
- **Handed on:**
  - claims, outside the surface: `study2_translation_b_measure_diagnostics.md` records a
    top-volume-decile leakAUC of 0.489, and HEAD gives 0.4496 on the same null. The rounding is
    not the cause;
  - vacuity: neither across-bin selection is pinned to its rule.

**Progress, lens 6 (conformance), 2026-10-18, at `a61c915`:** 6 uncited method sites and 1
borderline, 5 findings: 1 `E1`, 3 `E4` and 1 `E5`. Every computation conforms to its published
definition; the findings are about the binding text, the record, and what a check was read to
establish. Each was re-run before any change (`study2_clustering_diagnostics.md` 2026-10-18,
second entry).
- **F1, `E1 · record · latent`, decided 2026-10-20 (amendment 2026-10-20):** `app:fam-impact`
  called the arm "the 95th percentile" and named no estimator; it now names type 7 and discloses
  the small-sample weight (`d906dfe`). The code is Hyndman & Fan type 7 in the `log1p` domain,
  exact to 0.0. Under type 7 the top claim keeps weight 1.05 − 0.05n up to n = 20, so "robust to
  a … mistyped top toll" holds only from 21 distinct claims.
  - The owner gets it with I1, since both define the same arm.
  - The relaunched I1 run measures how common small n is and what type 1 would move (Atlas
    `1023813`).
  - No protocol text has changed. The kernel's docstring now names type 7 and the small-n
    weight.
- **F2, `E4 · record · actual`:** the divergence report's p was scipy's iid approximation. A
  whole-day-shift null is 1.30× and 2.17× wider. The p is dropped.
- **F3, `E4 · record · actual`:** "ρ ≈ 1 with J ≈ 1 would mean a relabelling" was a bar velocity
  could not fail. Its exact relabelling scores only 0.254 / 0.158, against the observed
  0.213 / 0.128. The report now carries the relabelling's ρ and J. The 2026-07-28 verdict is
  corrected for velocity and stands for persistence.
- **F4, `E4 · record · actual`:** the two-generator arm passes a constant salience (sup-Z 46.33)
  and fails only the stratum code. Its claim is restated as "the ordering is not the clock".
- **F5, `E5 · record · latent`:** References were added for Spearman, Jaccard, OLS, RFC 7693,
  Phipson & Smyth, and Hyndman & Fan.
- Defended: making the report's relabelling the reading itself fails the new persistence test.
  Two oracle tests pin the relabelling.
- **Handed on:**
  - vacuity: the two-generator test passes for a constant salience, and
    `_top_decile_jaccard`'s stable tie rule is unpinned;
  - claims, outside the surface: `novelty_validation`'s readability wording, and
    `sweep/universe.py`'s quotation of "Ties at the threshold" with a clause the text no longer
    has.

**Progress, mutation campaign, 2026-10-19, at `f537417`:** 404 mutants, the whole surface plus
the lines the round's fixes added elsewhere, on a line-level coverage map from `tests/study2` and
`tests/audit`, with the cap lifted. Run on the workstation; commands and adjudication are in
`scripts/hpc/mutation/campaigns/s2clustering/`.
- **First pass:** 80.4 % (325 of 404), 79 survivors, nothing undecided.
- **After the round's tests: 90.8 % (367 of 404).**
  - 18 kills came from six untested cells:
    - the deduplicated count's out-of-span skip and the span's first bin;
    - a zero toll;
    - a three-field count block;
    - the recovery's worst slope error;
    - the divergence support counts;
    - the divergence guard's degenerate cells.
  - 24 came from pinning the recorded corpus. The generator's defaults, decay shape, background
    and start bin all feed the corpus the arcs diagnostics figures were measured on, and nothing
    pinned it. Its start bin moves velocity's recorded ρ from 0.213 to 0.211 with the corpus the
    same size.
- **One adjudication was wrong before it was checked.** Those 24 were first classed `default` and
  `arbitrary`. An exhaustive comparison of the decay mutants over every (slope, rise, decay) the
  generator can draw found that 7 of 8 change the counts. The argument "every test passes its own
  values" was false for the one call that matters, the recorded corpus, which takes the defaults.
- **The 37 survivors are each adjudicated equivalent:** `frozen` 5, `strict-zip` 7, `message` 2,
  `minlength` 3, `floor` 1, `default` 6, `arbitrary` 4 and `invariance` 9. Since lens 8 dropped a
  message `match=`, one more is `message`: **366 of 404, 90.6 %**.

**Progress, lens 7 (vacuity), 2026-10-20, at `53560bd`:** 292 assertions examined and 20
candidates perturbed: 7 findings, all `E4 · none · latent` except V2, which is `unreachable`.
9 candidates were retracted when their tests failed correctly. The orchestrator re-ran every
perturbation on an archive copy before any repair, and re-ran each one against the repairs
afterwards. Every perturbation passed the old tests and fails the new ones, and an unmutated
control passes.
- **V1:** the frozen key's bytes were pinned nowhere; every test compared the key with itself. A
  per-process salt, another separator, another field order and truncated BLAKE2b-512 all passed.
  A known-answer test now writes out the Paris fixture's serialization and id, with the id
  recomputed from the literal by `hashlib`. The "order-independent" half, `sorted(map(f, xs))`
  against a permutation, is true of every function and is dropped.
- **V2:** the kill-per-cluster order test's seeded shuffle left the GKG rows in place, and no
  fixture repeated an article. A bridge that kept only an article's last capture passed. Every
  row order now runs, and a test sends two captures of one article.
- **V3:** every order test kept geid 1 before geid 2 inside their shared cluster. An id elected
  from a cluster's first row passed all three. They now run every events order.
- **V4:** at B = 200, seed 23, the two-generator test passed with the clock as the ordering
  (p = 0.040). It now runs at B = 2000 and carries the stratum code as a control that must not
  reject.
- **V5:** the detection-level test read the default's name, so a module-local `DETECTION_ALPHA`
  passed. Each reading module's source must now import the engine's and bind none of its own.
- **V6:** the naive-time tests ran in CI's UTC, where a time read as local is the same as one
  read as UTC. A fixture now pins the zone at UTC+8.
- **V7:** a range of exactly one did not separate the guard's `> 0` from `>= 1`. A range of
  one half is added.
- **Also fixed, from the cut list:**
  - two `match=` on prose dropped; removing either guard still fails its test;
  - the overlap test re-seeded so planted bursts actually share bins, with an assertion that
    they do;
  - the year-toll test now runs without an object type, as its docstring said.
- **Handed on:**
  - outside the surface: `novelty_validation.top_volume_decile` passes with ceil for round,
    since every n its tests use rounds the same either way;
  - linear:
    - `test_no_in_span_mentions_raises` tells its guard from numpy's own `ValueError` only by
      message text;
    - `event_arc_salience`'s sum aggregations add in cluster-id order;
    - CI's UTC differs from the workstation's and Atlas's UTC+8.

**Progress, lens 8 (linear), pass A, the source, 2026-10-20, at `d906dfe`:** all 1,839 package
lines and about 420 lines of the round's hunks elsewhere. 6 findings, no E1, none that moves a
number; 5 were fixed and 1 was rejected. Four were records the round's own fixes left behind.
Every finding was re-run before its fix. The owner's decisions (K3, K5, K8, I1, F1) and the I8
refusal were each checked against the code and agree.
- **L1:** `human_impact`'s header still quoted the arm's pre-I1 tail (2.0 %, April 2020 – October
  2021) after `d906dfe` restated the same sentence in the binding text. It now reads 1.49 %, all
  in 2020–21, and dates the 26.5 % and "at the 95th percentile" to the claims reading. The
  kernel's docstring is changed with it.
- **L2:** `population_divergence_report` kept the retired "ρ ≈ 1 with J ≈ 1" bar. Its persistence
  sentence, written by lens 2, stated equal support as a property of the construction. A cluster
  that lapses and returns is defined on the bin-series side alone (`n_bin_series_only=1`), so the
  sentence is now scoped to the recorded corpus.
- **L3:** the URL bridge's docstring and schema comment still named family 5 as its reader,
  against K5. They now name the exploratory per-cluster kernel.
- **L5:** five public entry points refuse an undated event and a non-finite coordinate, and none
  said so. Each now has a `Raises` section.
- **L6:** a `pragma: no cover` sat on a branch the battery's own short corpus reaches. It is
  removed.
- **Rejected, L4:** seven calibration modules write 0.05 themselves (11 sites; pass A first counted six modules). Amendment 2026-10-17 decided
  that: "The calibration modules keep their own literal 0.05, since they measure at a nominal
  level as a record."
- **Lens 7's three hand-offs, answered:**
  - the no-in-span guard is reachable, but raises the same type as numpy's own error;
  - the arcs' sums add in the canonical cluster-id order;
  - no producer's input depends on the process's time zone.
- **For pass B:**
  - `test_no_in_span_mentions_raises` kills its guard only through `match=`;
  - `test_detection_level.py` says the level is "named once in code", which L4's decided
    exception contradicts.

**Progress, lens 8 (linear), pass B, the tests, 2026-10-20, at `58967b2`:** all 1,987 package
test lines and the round's test hunks elsewhere. 7 findings, all `latent`, none moving a number.
Each was re-run by perturbation before its fix and after it.
- **B1, `E4`:** `arc_two_generator_report` dropped its measure, B or seed unseen; its only test
  passes the defaults. A fast test now records what reaches the harness.
- **B2, `E4`:** no fixture mentioned one article under two events of a cluster, so counting the
  URL twice in `n_bridged_articles` passed. A test now does.
- **B3, `E4`:** `test_no_in_span_mentions_raises` killed its guard only through `match=`.
  Without the guard numpy raises the same type on the same input, so the match is dropped and the
  mutant adjudicated `message`. This settles lens 7's hand-off the other way: the guard is not
  given a type of its own, since no caller parses it. The campaign reads 90.6 % on today's tests.
- **B4, `E4`:** the fast pin of the recorded corpus checked its size, which a start-bin shift
  leaves alone; only slow tests saw the shift. A digest of the mentions' draws now pins it.
- **B5–B7, `E5`:** stale docstrings and a comment. The detection-level test now names the
  calibration modules' decided exception, seven modules (pass A had counted six); the key's test
  module no longer promises the order test lens 7 dropped; a "0.3° apart" comment is corrected.
- **The adjudication table was re-checked at HEAD:** every row's argument holds. The I1 kernel's
  new body had 7 mutants hand-run, of which 6 are killed, and the survivor is equivalent.

**Close, 2026-10-20, at `da3495e`:** the orchestrator's pass and the round's gate.
- **O1:** `kill_dedup_max_per_cluster` now says it applies neither family 5's anniversary filter
  nor its year-toll exclusion.
- **The gate, `tests/audit/test_binding_quotes.py`:** every quotation of `proposal_study2.tex`
  in the registry's `source` fields and in the docstrings must still be in the text. This was the
  round's recurring class: a copy of the binding text left behind when the text moved. On its
  first run it found four, all corrected: `universe.py`'s tie rule with the clause K7's amendment
  removed (G1), `s2-01c`'s pre-I1 sentence (G2), and two paraphrases written as quotations (G3,
  G4). Restoring either stale quotation, or breaking any of its attribution, blanking, elision,
  Greek or window rules, fails it.
- `sec:families-layers` now says K3's 45 % was measured on 44 English-feed windows (lens 4's
  hand-off).

**CLOSED 2026-10-15: `study2/gdelt/anomaly/` — opened at `dac7553`, one chunk, preconditions computed
before spending (2026-10-08).** 64 findings, 6 E1, each decided by the owner. Write-up:
`docs/study2_anomaly_review_2026-10-08.md`. Translation A: the unsupervised RNG anomaly scan, salience-blind by construction, and
its continuous-salience enrichment. Opened after the pre-registration reached an E1 surface of zero
and `study2/gdelt/acquisition/` was recorded closed.

**Surface: 2,682 lines, one chunk** — `__init__.py` (124), `blind.py` (85), `corpus.py` (214),
`enrichment.py` (416), `scan.py` (247), `synthetic.py` (97) = 1,183 src, with `tests/study2/gdelt/
anomaly/` `conftest.py` (68), `test_arm.py` (109), `test_blind.py` (54), `test_blinding_boundary.py`
(359), `test_corpus.py` (120), `test_enrichment.py` (478), `test_scan.py` (216), `test_synthetic.py`
(95) = 1,499 tests. Mirror coverage 5 of 5 modules, plus the AST blinding test.

> **Stake profile.** Study 2 is exploratory and has no pre-registration; its binding document is
> `proposal_study2.tex`. The scan reads the GCP archive's 2015–2026 RNG side, which has been
> unreachable since 2026-05-06, so no Translation-A result on real data exists: a finding is
> `latent` by default. The one result on record is synthetic, the 2026-09-19 power measurement.
> Two edits landed on this surface earlier today, outside any round: the enrichment α pin now
> reads Study 1's `AGGREGATE_P_THRESHOLD`, and a docstring was corrected (amendment 2026-10-08,
> fifth entry).

**Preconditions, computed at `dac7553` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc names the surface | **FIRES** — `proposal_study2.tex` §`sec:pipeline-unsupervised`, "The unsupervised anomaly-scan complement", commits to the scan statistic, a within-stratum permutation null at B ≥ 10,000 and a three-zone verdict, and lists all three again in its frozen-item list (line 311). **Zero registry entries name any `study2.gdelt.anomaly` symbol**, the fifth surface to open at zero. |
| 2 | claims | always | fires |
| 3 | invariants | always | fires |
| 4 | seams | always | fires — the corpus imports Study 1's scorer verbatim (`KNNAnomalyScorer`, `fit_variance_norm`, `K_NEIGHBORS`), and the enrichment's α is pinned to Study 1's Phase-4 constant |
| 5 | reuse | a definition also made elsewhere | **FIRES** — module-level AST walk: `HOLDOUT_FRACTION` (also `anomaly/scan.py`, Study 1) and `_within_stratum_permutation` (also `study2/gdelt/sweep/engine.py`) |
| 6 | conformance | a cited paper absent from §12.1, or uncited method code | **FIRES on both** — `enrichment.py` cites Székely, Rizzo & Bakirov (2007), which `test_provenance_audit.md` §12.1 does not cover; and 15 method-shaped functions carry no function-level `References` (residualisation, the within-stratum permutation, the Spearman null, distance correlation and its null, the stratified holdout) |
| — | mutation harness | once, after the fixes | runs |
| 7 | vacuity | always, after the harness | fires |
| 8 | linear | always, last | fires |

**Ledgers that have adjudicated this surface:** `docs/study2_translation_a_diagnostics.md` (Stage A
and B, 2026-06-26; the holdout-scope divergence, 2026-08-21; power at GCP scale, 2026-09-19);
`docs/proposal_study2_review_2026-08-07.md` and the 2026-08-07 amendment entries, which wired the
scan's citation; `optimization_ledger.md` has no row on it.

**Progress (2026-10-08):** lens 1 (commitments) is done, with 8 findings: 4 E1 (K3, K5, K6, K8) and 4 E2 (K1, K2, K4,
K7).
- Every finding was re-run before adoption.
- There were six owner decisions (amendment 2026-10-08, tenth entry).
- The surface's registry went from 0 to 9 entries (`s2-r9a`–`s2-r9i`).
- `proposal_study2.tex` cascades, and eleven reverts of the fixes are each caught.
- **Handed to later lenses, not reported by this one:**
  - claims: `test_arm.py` and `test_corpus.py` call stratum flatness the null's "precondition", against `corpus.py` and the design record; and the proposal's "a no-op" for residualisation is not exact when the stratum means come from the holdout;
  - vacuity: six `match=` assertions on message text (`test_scan.py`, `test_blind.py`, `test_synthetic.py`).

**Progress, lens 2 (claims), 2026-10-08:** 8 findings: 1 E1 (C1), 1 E4 (C5) and 6 E5 (C2–C4, C6–C8). A ninth, Stage B's disposition, corrects lens 1's own record.
- **C1 changes the construction.** Stratum residualization was called "a no-op" and "inert" under the white null. It is not: the means are estimated, and the production scan scored the rarer strata high (ρ(score, rarity) +0.311). The owner chose variance-matched residuals, on condition that they measure flat and still remove the confound at production d. Both held at d = 64 and d = 1364 (`docs/study2_translation_a_diagnostics.md` 2026-10-08, second entry; amendment eleventh entry). What remains is a zero-mean clustering within each stratum. It is disclosed, not changed.
- **Five of the findings are lens 1's own errors.** These are C2, C3, C4, C7 and Stage B's disposition. Each is corrected in place with a dated note.
- **Lens 1's commit `5badfa3` broke two audit gates.** These were `test_numpy_dataclass_equality` and `test_permutation_floor_wiring`. Its gate run covered the anomaly tests and the registry, not all of `tests/audit/`. They were repaired separately in `d2057ac`. From this lens on, the gate run before each commit is the full suite, one file at a time.
- **Ten reverts of C1 are each caught.** One of them, the scored `n_s` replaced by the whole holdout, is caught only by the new white-null test.
- **Handed to later lenses:**
  - invariants: the enrichment statistic's between-stratum component is fixed under the within-stratum null, which may make the test effectively one-sided; and `write_translation_a_verdict` can write a hand-built sub-floor verdict.

**Progress, lens 3 (invariants), 2026-10-09:** 7 findings, all reproduced before any fix. The breakdown is 1 E1 (I1), 5 E3 (I2–I6) and 1 E3 declined as unreachable (I7). Both handoffs were real: H1 is I2, H2 is I4.
- **I1 changes the null (owner-decided).** The within-stratum permutation assumed a stratum's bins exchangeable, and real salience is not: `attn_volume` holds a rank autocorrelation of +0.80 at one day and +0.68 at thirty. Salience-independent RNG anomalies arriving in episodes read `associated` at α = 0.01 at these rates:
  - 34/100 on synthetic news-like salience;
  - 9/60 on real `attn_volume`;
  - 6/60 on real `geo_neff`.

  The owner chose whole-week shifts within each roster epoch, measured before adoption (amendment 2026-10-09).
- **I2 changes the statistic and the report (owner-decided).** The pooled ρ's between-stratum term put the null's centre at −3.2 null SDs. The folded test then detected a +0.10 within-stratum effect 0/100 and a −0.10 one 99/100. The verdict now tests within stratum and reports the effect with its sign.
- **I1's power cost led to a second decision the same day (owner-decided, amendment 2026-10-09, third entry).**
  - Under the shifts, the whole-scale statistic kept little power on `attn_volume`: 1/40 against the permutation's 12/40 at GCP scale. 73 % of its within-stratum variance is slower than about three months, where no valid null can credit an association.
  - Two ideas were measured before deciding: an event-scale test, and an effect model on salience's fast part. The decision now reads the event-scale association (each series less a centred 28-day median within stratum), under the same shifts. `attn_volume` recovers 14/40 and 19/40 for event-scale effects, against 2/40.
  - The binding text states that slow-level tracking is outside what the complement can test, and reports power per family under both effect models.
- **I3–I6 are fixed in code:**
  - the scan's and the universe's strata must agree;
  - the writer re-checks B, α and the p-value's range;
  - B ≥ 1 and α ∈ (0, 1) are enforced;
  - degeneracy is read from within-stratum variation;
  - a NaN p, a mismatched α and an empty roster are refused in the cross-axis reading.
- **I7 is declined as unreachable.** `distance_correlation` returns 0.0 at |x| ≈ 1e±200; ranks never get there.
- **Handed outside this surface, and resolved the same day:** the sweep's within-stratum label permutation (`study2/gdelt/sweep/engine.py`, `sec:pipeline-rest`) rests on the same exchangeability premise as I1. At the owner's request it was measured at once rather than left to a later round (`docs/study2_sweep_diagnostics.md` 2026-10-09):
  - a slow RNG drift against real `attn_volume` read 0.317 at α = 0.05;
  - the owner adopted a calendar-block conjunct for the claim (amendment 2026-10-09, second entry), at a measured cost of 0–10 points.

**Progress, lens 4 (seams), 2026-10-10:** 6 findings, all reproduced before any fix: 2 E2 (S2, S3), 2 E3 (S4, S5) and 2 E4 (S1, S6). There is no E1. The surface had grown to 4,018 lines by this lens. The agent's run was cut off by a session limit and resumed with its context.
- **S1 corrects a record.**
  - The committed K5 harness composed 12 cells over 3.6 weeks. The adopted null decodes that as one epoch of four weeks, so both arms read `not_associated` in every replicate.
  - Rebuilt on 48 cells and 52 weeks, it was re-run (`docs/study2_translation_a_diagnostics.md` 2026-10-10). The uncrossed arm reads 0/60 at α = 0.01 at K5's model and at a harsher one, against the retired null's 0.55. The crossed arm reads 0/60 and 1/60. These are the figures after the reuse lens (R1) corrected the harness's weekend.
  - The 0.55 inflation that argued for the epoch crossing belonged to the retired permutation null. The crossing stays: it is the sweep's stratification, which the binding text gives the complement.
  - The registry note and both 2026-10-09 cascades are corrected in place.
- **S2.** The B floor accepts an empty `exploratory_reason` as a reason. The α guard and the writer refused it, and the cross-axis reading did not name the axis. Every guard now reads a reason as the floor does, and the reading names an axis from its own B and α too.
- **S3.** The verdict records the decoded epochs, their week rows, the shift group's size, and the draws the p used. Each axis writes under its own `control_id`, since the envelope's reader refuses a duplicate.
- **S4 and S5.** The enrichment refuses two kinds of universe:
  - bins that are not strictly ascending;
  - labels whose decoded epochs are not intervals of time. A dense cell × block relabelling silently paired 12 % of the bins.

  The check against the frozen roster artifact is owed at wiring (registry `s2-07b`).
- **S6.** The floor-wiring gate's roster described the retired null.
- **Cut-list items adopted in the same commit:**
  - the writer's p floor is the two-sided p's, 2/(B+1);
  - a verdict with no numeric α is a typed refusal;
  - the record carries the draws the p used;
  - four stale docstrings are corrected;
  - the writer's refusals are asserted by exact type, since `ProtocolViolationError` subclasses `ValueError` (the vacuity item).
- **Power checks:** 15 reverts of the fixes, all caught. Two were caught only after their tests were strengthened: the writer's α check, which the empty-reason test had computed but not written, and the finite-draw count, which every fixture's draws had matched.
- **Handed outside this surface:**
  - the sweep round: one calendar-block crossing has two encodings, dense in `split.py` and `+48·block` in the sweep scripts; `FamilyUniverse` validates neither order nor uniqueness, and `universe.py:37` calls an epoch-crossed label a "48-stratum label"; `ArchiveSubpathSignatureProvider` builds every `Window` before stacking; `study2_sweep_serial_dependence.py` re-types `WEEK = 672`;
  - the families round: `novelty_validation` re-types `NOVELTY_SERIES_ID`;
  - commitments: no rule defines an RNG-scorable bin (`s2-l2-07`, absent), and nothing builds the one scan's `BlindUniverse` over every RNG-scorable bin.

**Progress, lens 5 (reuse), 2026-10-10:** 4 findings from 30 candidates examined: 1 E5 (R1) and 3 E3 (R2–R4). There is no E1. Each was reproduced before any fix.
- **R1 caught a defect in lens 4's own fix.**
  - The rebuilt K5 harness re-typed L2's cell rule, counting days from bin 0, which is a Thursday. Its "weekend" was Tuesday and Wednesday, so 57 % of bins were labelled differently from L2.
  - The harness now calls `strata_of_bins`, and K5 was re-run. α = 0.01 still reads 0/60 uncrossed in both rows. At α = 0.05 the harsh row's uncrossed arm reads 6/60, not significant at 60 replicates (tail 0.079).
  - The diagnostics entry is corrected, with the first run disclosed. Two no-L2 fallbacks had the same weekday origin and are fixed too.
- **R2–R4: committed measurement scripts re-typed the production code they claim to measure.**
  - `salience_scales.py` copied `_slow_baseline`. It now imports it and reproduces its recorded output exactly.
  - `exact_power.py` copied the per-draw statistic. The statistic is now one method, `_EventScaleSeries.statistic`, which the verdict's draws and the script both call. *(Corrected 2026-10-15: the verdict still composed the statistic inline, so only the script called the method (linear lens L4). Both now go through `_EventScaleSeries.draw`.)*
  - `shift_null.py` rebuilt the analysis set without its guards, and checked itself against the verdict only outside the mode the recorded `ev28` column used. The set is now one helper, `_analysis_set`, and the check runs in every mode.
  - The two production refactors are proven bit-identical: 16 arrays across four fixtures, with dropped draws and exclusions among them.
- **Cut list:**
  - adopted: the holdout pin now reads Study 2's own binding text, and a moved constant fails it;
  - declined: re-keying the scripts' `ev28` record labels, which would orphan the recorded runs' records;
  - handed to the sweep round: `study2_sweep_chance_claims.py` (the other session's) re-types `CALENDAR_BLOCK_BINS`.

**Progress, lens 6 (conformance), 2026-10-10:** 8 rows. **No code departs from a method it cites or from the binding text.** There is no E1. The findings are records, citations and tests. The papers other than Shao 2023 are not on disk, so those rows were checked against the standard definitions, and say so.
- **Records corrected:**
  - The module called Huo & Székely's estimator "the same quantity". It is the U-centred statistic; ours is Székely, Rizzo & Bakirov's V-statistic, and only the algorithm is shared.
  - The corpus said a scored residual is "independent of the whole holdout". It is independent of the residualized holdout the scorer is fit on, not of the raw holdout rows.
  - The week-shift null's exactness needs one more condition than the record stated: the same statistic at every shift. With gaps in the DEFINED set, the identity pairs more bins than a typical draw. The effect is conservative (Type-I 0.0225 against 0.0375 at a density of 0.7) and vanishes at the real density of about 0.973 (`docs/study2_translation_a_diagnostics.md` 2026-10-10, second entry).
- **Citations:** the surface had one function-level `References` section, on `distance_correlation`. It now cites every published method it uses:
  - the cyclic-shift null (Harms et al. 2001; Hemerik & Goeman 2018);
  - the running median (Tukey 1977);
  - midrank Spearman (Spearman 1904);
  - the doubled two-sided p (Gibbons & Pratt 1975);
  - Holm (1979);
  - proportional stratified allocation (Cochran 1977).
- **Two test gaps closed:**
  - The slow baseline's "daily means" was unpinned: a median over bins, or over daily medians, passed every test. The by-hand oracle now also runs with three bins per stratum-day, and both mutants fail.
  - The Spearman test sat at ρ = 1, because its noise was the universe's own salience draw. It now has independent noise and ties, and the textbook form fails it.
- **§12.1 gains six rows:**
  - the V-statistic dCor;
  - the doubled two-sided p;
  - Holm;
  - the running median;
  - midrank Spearman;
  - Shao's norm at the Study-2 seam.
- **Handed on:**
  - **To the owner, at Study 1's `anomaly/` round:** kNN-Mean averages Shao's *squared* distance over k = 50, where Angiulli & Pizzuti's weight sums *metric* distances. For k > 1 the two can rank queries differently, and no recorded decision covers it. Study 2 inherits the choice verbatim. Study 1's scorer has no §12.1 row. *(Decided 2026-10-22 by the owner: squared distances kept and registered in §6.6 step 2, measured immaterial at production geometry — Spearman 1.00000 with the metric form; `docs/amendments.md` 2026-10-22; §12.1 now has the row. The `scripts/` round, chunk 2, lens 6, F2.)*
  - **To lens 7 (vacuity):** tests whose noise is the first draw of the same seed as `make_week_universe`'s salience, making the score an exact multiple of the salience (seeds 5, 7, 11, 47 and 55 have the construction).
  - **A design note at stake none:** the V-statistic sibling turns conservative when draws pair fewer bins than the observed (Type-I 0.020 against about 0.04 at a DEFINED density of 0.7). At the real families' density of about 0.973 it is immaterial, and the sibling never decides.

**Progress, mutation campaign, 2026-10-13/14:** 572 mutants at `7605da2`.
- **Where and how.** Run on the workstation, because the Atlas queue was held. The basis is a line-level coverage map from the 22 test files that can execute the package: its own eight and `tests/audit/`. The cap was lifted, so the rate is on a line basis, not a mirror one. Commands and adjudication are in `scripts/hpc/mutation/campaigns/s2anomaly/`.
- **First pass:** 75.0 % (427 killed of 569 decided), with 142 survivors and 2 unreached lines.
- **After the round's tests:** **85.3 %** (487 of 571; one timeout, an infinite loop). The tests:
  - **Every fixture started at bin 0,** so five `− grid_start` lines were indistinguishable from `+`. A universe shifted by three weeks must now give a bit-identical verdict.
  - **The gapped-universe test** used the public null as its own oracle. Which shifts pair which bins, the drop count, the paired fraction, every null draw and the p are now rebuilt by hand.
  - **Unread record fields** (`paired_fraction`, `excluded_fraction`, `dcor_computed`, the empty-epoch fields) and **every inclusive boundary**:
    - a two-week epoch, α = 1 and B = 1;
    - p equal to α, and Holm's threshold;
    - ties in both Phipson–Smyth tails;
    - the writer's floor at B = 99, and overwriting.
  - **The scan's row-alignment guard,** which no test reached, and the dCor estimator at n = 2 and 3.
  - **The public whole-scale comparator's statistic and paired fraction.**
- **The 84 survivors are each adjudicated equivalent:**
  - `frozen` (10): no code assigns to the dataclass.
  - `default` (4): production always passes the field.
  - `floor` (5): integer arithmetic flooring to the same value; `29 // 2 == 14`.
  - `strict-zip` (2): one producer, one length.
  - `minlength` (13): `bincount`'s `minlength` is only a minimum.
  - `invariance` (20): scale or shift changes every reported quantity is invariant to. That covers the rank standardisation, dCor's affine invariance with `Σv = 0` after centring, and the degeneracy tolerance.
  - `unreachable` (28):
    - a one-row holdout residual is 0;
    - `n = 1` cannot reach the verdict, since strata need two bins;
    - guards repeated downstream, such as `_week_shifts` re-checking order and `_check_decided_at` re-checking p ≤ 1;
    - the synthetic provider's sign-blind anomaly direction.
  - `message` (2): error text, which policy leaves unasserted.

**Progress, lens 7 (vacuity), 2026-10-15:** 218 assertions examined and 52 perturbations run, all on a scratch copy. Of 19 tests flagged, 6 survive as findings (V1–V6) and 13 were retracted. All six are `E4 · none · latent`; there is no E1. Each was re-run before any fix, and each fix fails under its perturbation (13 checks).
- **V1. The scan's row guard was unpinned across the suite.** The mutation campaign's test fed all-zero rows. The variance norm's rank check refuses those with the same exception type, so the test passed with the guard deleted (§2.6). It now feeds non-degenerate rows, one short and one long. Without the guard the long provider raises nothing; its scores pair with the wrong bins.
- **V2. Two of the cross-axis reading's four refusal cells were refused by the check they did not name.**
  - The other-α cell (p = 0.005 decided at α = 0.001) also contradicts its zone at the reading's α.
  - The NaN cell's zone was `associated`, so the consistency check refuses it too.
  - Deleting the α check, or making the range check NaN-blind, passed the whole file. The cells are now consistent at both α, plus a NaN `not_associated` that only the range check refuses.
- **V3. Lens 6's seed collision, at a seed it had not listed.** The whole-scale comparator's ρ_w test drew its noise from the universe's own seed, so the score was 2·salience. Computing ρ_w from the score alone passed the whole file. The comparator feeds the `shift` columns of the measurements behind amendment 2026-10-09's third entry. The code is correct; the test is re-seeded.
- **V4.** The unseen-stratum fallback's test had one holdout stratum, whose mean and count are the global ones, so a fallback to a stratum's mean or count passed. It now has two unequal strata and a by-hand oracle.
- **V5.** `numerical_rank` was asserted in [1, 10] on a fixture whose rank is its dimension. It is now 24 × 32 with 4 strata, rank exactly 20, below both n and d.
- **V6.** The holdout pin's "not a signature literal" compared values, which a literal 0.10 satisfies. It now reads the default's AST node.
- **Handoffs.**
  - **Lens 6's seed collision is wider than reported:** 12 seeds, not 5. At the five listed, saturation hides nothing a test's name claims, and each was perturbed and caught. At seed 71 it is V3. `make_week_universe`'s docstring now states the collision. *(Corrected 2026-10-15: the tree the lens read had 15. The lens measured 12, and named the other three, 57, 59 and 65, in its cut list as tests that never read the score (linear lens B, L5).)*
  - **Lens 1's `match=` assertions:**
    - six pinned prose only, and are dropped;
    - `test_blind`'s two told the shape guard from the alignment guard by message alone. They are dropped too, so `blind.py:64` `or → and` becomes a `message` survivor, added to the campaign's adjudication (85.1 % on today's tests);
    - `test_scan_raises_when_holdout_below_k` saw its guard only through its message, since the reused scorer refuses below k with the same type. It is removed; the exact-k test isolates the guard.
  - Replaying the 18 mutants on the guard lines whose tests lost a match kills 17; the eighteenth is the `message` survivor.
- **Cut list.**
  - Adopted: the holdout-is-fit-only test asserts the corpus's holdout size, and fitting on every bin now fails it. The import detector's relative branch gets two cases, and deleting the branch fails both.
  - Declined: re-seeding the five remaining collisions (13, 17, 53, 61, 63). This was reasoned by the lens, not run.
    - Seed 13's saturation is the test's design.
    - Seed 17's null draw is a non-identity shift, rebuilt by hand.
    - Seeds 53 and 63 never read the association.
    - At seed 61 the saturated ρ's and p cannot see a grid offset. `null_centre` and `paired_fraction` can, and the campaign's grid-offset mutants die there.

**Progress, lens 8 part A (linear, the source), 2026-10-15:** the chunk is split in two, as the re-fetch round split it, since the round's fixes had grown it to 4,687 lines. Part A read all 2,225 source lines and returned 5 findings: 1 E2 (L1), 2 E4 (L2, L4), 1 E3 (L3) and 1 E5 (L5). There is no E1. Each was re-run before any fix, and each fix's test fails when the fix is reverted (8 checks). The refactor behind L4 is bit-identical on 18 objects: six fixtures' verdicts and both public nulls, with gapped and dense universes and dCor on.
- **L1. The code kept an epoch shorter than two whole weeks.** The binding text excludes "an epoch shorter than two whole weeks". The code compared the epoch's week rows, which round its DEFINED extent up, so an 8-day epoch was kept. Its one non-identity shift pairs a quarter of its bins. The code now reads whole weeks, rounded down; the text is unchanged.
  - The only boundary test used a sparse fixture spanning 1.75 weeks, which could not tell the two readings apart. It now runs on a dense grid: exactly two weeks is kept, and one bin short and eight days are excluded.
  - It is reachable only where a family's DEFINED extent inside a longer roster epoch is one to two weeks, since `augment_strata_with_epoch` refuses a roster epoch that short.
  - No recorded measurement moves: every harness's epochs are dense and at least 13 weeks long.
- **L2. Three of the campaign's `unreachable` adjudications were wrong.** Each mutant is reachable on a legal input and survived the tests (`scripts/hpc/mutation/campaigns/s2anomaly/README.md`):
  - the count floor, active when a stratum pairs exactly one bin in a draw;
  - the order check, the only one reached when bisecting a disordered universe finds no scored bin;
  - the writer's `p ≤ 1`, which a `descriptive_only` verdict escaped.

  Tests now kill the first two. The third is equivalent since L3. The campaign reads 85.5 % on today's tests.
- **L3. The checks for hand-built verdicts exempted the degenerate zone.** A `descriptive_only` verdict with a NaN p made the cross-axis reading depend on the verdicts' order. One with p < α sorted first and stopped Holm. A `descriptive_only` verdict must now carry p = 1, as the verdict gives it. The writer also re-checks α ∈ (0, 1) and B ≥ 1, which only computation enforced. Not reachable through the producer.
- **L4. R3's "one definition" was the script's alone.** The verdict composed the statistic inline, so an edit to `_EventScaleSeries.statistic` moved the exact-power record behind the binding text's power figures and left the verdict untouched. Both now go through `_EventScaleSeries.draw`, and a test pins the agreement exactly.
- **L5. Descriptions superseded within the round.**
  - The module docstring said power was measured on two families only; it now points to the per-family statement.
  - `blind.py` said the null "permutes within" the stratum.
  - The diagnostics entry of 2026-10-08 (second) still said "independent of the whole holdout", which lens 6 corrected in `corpus.py` only. It is corrected in place, dated.
- **Cut list.**
  - Adopted: `n_permutations` is documented as the B requested, beside `n_finite_draws`; `MIN_STRATUM_BINS` cites the section that binds it.
  - Not adopted, reachable by no producer: `_two_sided_p(nan)`, the NaN-score branch, and an unvalidated negative window in `event_scale_shift_null`.
  - Recorded, not defects: the shared seed stream, and the scan's three matrix copies.

**Progress, lens 8 part B (linear, the tests), 2026-10-15:** all 2,592 test lines read, with the source to judge each oracle. 7 findings: 4 E4 with a guard behind them (L1, L2, L4) or a record (L5), 1 E5 (L3), and 2 stale docstrings (L6, L7). There is no E1, and no recorded number moves. Each was re-run before any fix; the three unpinned guards were each deleted again after the fix, and each deletion now fails.
- **L1. The I5 test could not see the salience side of the degeneracy check.** Its score was the salience itself, flat within strata too, so deleting the salience conjunct left the whole directory green. Without it, a family with no within-stratum salience variation reads `not_associated` at p = 1, and the cross-axis reading turns `incomplete` into `no_association_detected`. The score now varies.
- **L2. S2's test named an axis "from its own B and alpha"; only B was pinned.** Deleting the α clause of `_is_exploratory` left the directory green. A case with every axis decided and read at α = 0.05, with no reason, now pins it.
- **L3. The serial-dependence test quoted figures no entry held.** The amendment called the fixture "re-measured", and the measurement-cascade gate passed, but the figures stayed in the docstring. Measured on a committed harness (`scripts/study2_translation_a_serial_fixture.py`; diagnostics 2026-10-15): the adopted verdict reads 1/40 and 1/200, as stated. A within-stratum permutation of the same statistic reads 9/40 and 48/200, not the quoted 13/40 and 64/200, which had no harness and are not reproduced. The amendment's two lines are corrected in place, and the first 2026-10-09 entry's paragraph is marked superseded. A gap in the gate is recorded: it checks that a named entry exists, not that it holds the figures the amendment quotes.
- **L4. The transitive blinding walk's relative-import branch ran on no test.** No module under `src/gcpsig` uses a relative import, and a fixture could not carry one, since the walk resolved against the repository's `src/` only. The walk now takes its source root, and a two-hop fixture with a relative first hop pins the branch.
- **L5. The seed-collision count.** The tree lens 7 read had 15 collisions, not 12; the other three were in its cut list. Corrected in place. The fixture's docstring no longer carries a count. Part B also said seed 69 was never examined; lens 7 had perturbed it (H69).
- **L6 and L7.** `test_blind.py`'s module docstring still described the message distinction lens 7 removed. The fraction-guard test described a consequence the `size − 1` cap prevents.
- **Cut list.**
  - Adopted:
    - the unused `universe` fixture is removed (no test requests it; `--fixtures-per-test` lists it in none);
    - a stale count of split fixtures;
    - "class docstring" where the module docstring is meant.
  - Recorded only:
    - the writer's `isinstance(alpha, bool)` is redundant since L3 (only the message differs);
    - the corpus test's "5 standard errors", which part B put at about 4.2 by arithmetic it did not run;
    - three wording items.

**All eight lenses have run.** Left for the round: the orchestrator's reading pass, an audit gate for the round's recurring class, the write-up, and `review_coverage.pdf`.

**Orchestrator reading pass, 2026-10-15:** all 2,262 source lines read after the last fix. The tests had been read in full twice this round, by lens 7 and by part B, so they were read only where this pass's fixes touched them. Two items:
- **Recorded, not changed (E3 · verdict · unreachable).** A verdict whose every null draw pairs fewer than two bins reads `not_associated` at p = 1, not `descriptive_only`, so it would count toward `no_association_detected`. At the real families' density, about 0.973, a draw pairs about 97 % of the bins, and the identity is among the draws.
- **Fixed.** `week_shift_null`'s parameters still said "weeks" where L1 made the rule whole weeks.

**The round's recurring class, as a gate (`tests/audit/test_cited_figures.py`), 2026-10-15.** The class is **a figure quoted with no record behind it**. This round met it three times:
- the serial-dependence figures (part B, L3), which the amendment booked as re-measured;
- R3's "one definition", which only the script used (part A, L4);
- K5's harness, whose recorded inflation belonged to the retired null (lens 4, S1).

The gate checks the mechanical core. In every paragraph of `src/`, `tests/`, `scripts/` and `amendments.md` that cites a dated diagnostics entry, every tally k/n with n ≥ 10 must appear in a cited entry. Citations are found by the measurement-cascade gate's own parser.
- **Measured before writing:**
  - 48 integer fractions sat beside such citations, 13 of them absent from the cited entry;
  - of the 371 decimals, 65 were absent, mostly levels and tolerances, so decimals are out of scope.
- **What it found on the live tree, each checked by hand:**
  - two wrong citations, fixed: this round's own serial-fixture docstring, and `supervised/level_locus.py`, whose 200/200 is in the 2026-09-18 entry it did not cite;
  - two pins, each stating what is owed: amendment 2026-09-18 (second entry)'s re-measured 197/200 reached no diagnostics entry, the incident's shape on Study 1; and a Phase-4 script cites 2026-09-23 for a count recorded on 2026-09-25;
  - three slash-separated numbers that are not tallies, each exempted with its reason;
  - two lists (job ids, a parameter list), now excluded by rule.
- **Power:**
  - the incident's own paragraph, as written at `1120027`, is caught against the real entry it cited, on 64/200 and 1/200. Its 13/40 passes, because that entry holds an unrelated 13/40; the module says so;
  - seven breaks of the gate in a copy are each caught, the live tree's `level_locus.py` defect among them.
- It joins the cascade step in CI, which runs the gates by name.
- **Not checked, by design:** decimals, uncited figures, and whether a recorded figure is still current.
- **A sibling it does not cover:** 12 paragraphs in code, and 4 in `amendments.md`, cite a date that is no dated `## ` entry of the cited file. Several of those dates appear in the file under another heading. A dangling citation is the same family, and is recorded here for a later round. *(Corrected 2026-10-15: this said "14 paragraphs in code cite a dated diagnostics entry that does not exist" when committed in `77f826e`.)*

**CLOSED 2026-10-06: `controls/runners/` — opened at `4f22779`, six chunks, preconditions computed before spending
(2026-09-24).** Opened at the owner's instruction, after the `scripts/hpc/` drivers closed. The
two `acquisition/` mutation campaigns are still queued on Atlas, and scoring them takes priority
when they land.

**Surface: 18,281 lines** — 9,781 src in 14 modules, and 8,500 in 14 test files. The triage's
8,588 counted src only, and before `level_locus_*`, `lag_structure_verification` and
`era_uniformity` were added. The chunks follow the import graph, so each holds files that call
one another, within the 3,000–3,500 budget:

| chunk | files (src + tests) | lines | why together |
|---|---|---|---|
| **1** | `power_sweep` (1,953 + 982) + `_verdict` (248 + 308) | 3,491 | the root: 9 of the other 12 modules import one or both |
| 2 | `aggregator` (1,128 + 1,263) + `__init__` (200) + `test_outcome8_control` (484) | 3,075 | the §7.2/§7.4 verdict assembly |
| 3 | `uniformity` (701 + 586) + `xor_ablation` (675 + 591) + `block_length` (212 + 173) | 2,938 | the Phase-6 synthetic controls `aggregator` reads |
| 4 | `event_set_calibration` (1,642 + 1,697) | 3,339 | §9 — the provisional pre-lock values are its output |
| 5 | `level_locus_verification` (437 + 331) + `level_locus_persistence_verification` (403 + 299) + `lag_structure_verification` (317 + 244) + `era_uniformity` (419 + 267) | 2,717 | the §7.6 / §7.8-C2 verifications and the era control |
| 6 | `phase4_anomaly_scan` (555 + 701) + `phase4_enrichment_control` (891 + 574) | 2,721 | the Phase-4 controls |

`controls/`'s top-level modules — `anchor`, `calibration_utils`, `synthetic` and
`genuineness*`, 2,135 lines — are read as context and cut-listed. They remain a surface of
their own ("carried" on the coverage map).

**Chunk 1 — the surface.** `src/gcpsig/controls/runners/power_sweep.py` (1,953),
`_verdict.py` (248), `tests/controls/runners/test_power_sweep.py` (982) and `test_verdict.py`
(308).

**Stake: `actual` is live.**
- `power_sweep` implements §9.1's c-selection and ρ\* measurement, and the pre-registration
  names it (`gcpsig.controls.runners.power_sweep`, §9.1). The §9 provisional pre-lock values it
  feeds are recorded numbers.
- `_verdict` is the envelope every primary control and battery test writes (§6.9, named in the
  pre-registration), and the aggregator reads only booleans across it. So a defect there can
  move a verdict without moving a number.

**Ledgers that have already adjudicated this surface:**
- `docs/phase6_diagnostics.md` (power_sweep 3 mentions, _verdict 5);
- `docs/amendments.md` (6 and 6);
- `docs/test_provenance_audit.md` (5 and 1; §12 includes the Alden φ-MMD reconciliation and
  `TestAldenPhiMmdEquivalence`);
- `docs/audit_review_2026-09-08.md` and `docs/mmd_review_2026-08-27.md`, which both touch it.

`optimization_ledger.md` has no entry for either module.

**Lens preconditions (chunk 1), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | the pre-registration names the chunk: §9.1 cites `gcpsig.controls.runners.power_sweep` as the c-selection rule's implementation, and §6.9's implementation paragraph names `controls/runners/_verdict.py`. Registry references: `power_sweep` 3, `_verdict` 1 (positive control, `event_set_calibration`: 3) |
| `review-claims` | yes | the module docstring states a seeding scheme, and cites §6.8.3, §9.1, §9.2, §10 and §7.1 |
| `review-invariants` | yes | an interpolated crossing, a two-pass selection, a tie rule within 2 standard errors, and a Type-I constraint: boundary surface |
| `review-seams` | yes | importers: `power_sweep` **21** files, `_verdict` **14** (src, tests, scripts; positive control, `aggregator`: 5) |
| `review-reuse` | **yes** | no module-level name is defined elsewhere (AST walk), but pre-registered constants are re-typed: α = 0.05 as `DEFAULT_ALPHA_TYPE_I` / `DEFAULT_ALPHA_REJECTION` here, `DEFAULT_ALPHA` in `xor_ablation` and `DEFAULT_KS_ALPHA` in `uniformity`; the 0.80 power target as `DEFAULT_TARGET_POWER` here and `DEFAULT_REJECTION_RATE_THRESHOLD` in `xor_ablation`. Whether they are one quantity is the lens's question |
| `review-conformance` | **yes** | uncited numerical method code: `_interp_threshold_crossing` (a linearly interpolated power crossing), binomial standard errors behind the "within 2 SE" tie rule (18 construct hits across the two files), and `_select_c_with_tie_break`. Alden et al. (2025) is cited but is absent from `test_provenance_audit.md` §12.1; it is reconciled in a later subsection |
| mutation harness | yes | on Atlas, after the code fixes land |
| `review-test-vacuity` | yes | 1,290 test lines |
| `review-linear` | yes | last |

**All 8 lenses + the campaign.** This is the first `controls/runners/` chunk, so the "already
closed" list starts empty.

**Chunk 1 — all eight lenses DONE 2026-09-25** (round 8, linear, closes it; record:
`docs/controls_runners_review_2026-09-24.md`, "Chunk 1 — status"). 57 findings annotated;
**nine E1s decided by the owner** in five dated amendments (§9.1 ×5, §6.8 ×2, §6.8(v)(b), and
§6.8(v)(c)'s evidence), plus one transcription (§6.7's stale floor); no recorded number moved.
12 of the 57 were defects in the chunk's own repairs, all in rounds 7–8. **Open:** the mutation
campaign, Atlas `1011899` at `a7076a3` (496 mutants, cap lifted), to be scored with the current
`report.py`, then its survivors adjudicated; the chunk closes when that lands. Carries to chunks
2 and 4 are listed in the record. **Next: chunk 2** (`aggregator` + `__init__` +
`test_outcome8_control`), whose carries include reading the set-level §6.8(v) verdict.

**Chunk 2 — OPENED 2026-09-25 at `ba7353d`.** `src/gcpsig/controls/runners/aggregator.py`
(1,128), `__init__.py` (203), `tests/controls/runners/test_aggregator.py` (1,263) and
`test_outcome8_control.py` (958): **3,552 lines**, over the 3,500 budget because
`test_outcome8_control.py` doubled during chunk 1. Those additions were already read by chunk 1's
vacuity and linear lenses.

**Stake: verdict · latent.** The aggregator produces the lock-in verdict: which outcomes a real
analysis may report, and which §6.8 failures demote them. No lock-in has run, so there is no
recorded aggregator output. A defect here moves what may be *claimed*, not a recorded number.

**Carried in from chunk 1** (the record lists each):
- K2 + C1 + S1 + F1: the aggregator reads the legacy per-small-set verdicts, not the event-set
  calibration's, and the set-level §6.8(v) control, which is (c)'s evidence since the 2026-09-25
  amendment, has no route in;
- S2 + I1 + L5: label Outcome-8 failures from the structured fields, not the prose;
- S3: the O8 audit omits `spectral_identity_rel_tol`, `alpha_rejection` and `monotonic_tolerance`;
- C4/I7: `git_dirty`;
- C5: T, depth, B and `n_simulations` are unpinned;
- C6: the magnitude grid is audited as "pre-registered";
- F1: the proxy cut-points are labelled "locked decision thresholds";
- K4: one verdict slot per generator for (iii)/(iv).

**Lens preconditions (chunk 2), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | the pre-registration names the module: §6.8's preamble cites `gcpsig.controls.runners.aggregator` as the lock-in aggregator (5 mentions; positive control, `power_sweep`: 1). Registry: 2 `aggregator` references, `__init__` 0 |
| `review-claims` | yes | the module cites 28 distinct sections, §6.6 to §10 |
| `review-invariants` | yes | a config audit with tolerances, verdict-age checks against `registered.yaml`, demotion sets, and the "unknown" commit sentinel |
| `review-seams` | yes | it imports 5 runner modules' verdict ids and defaults; 5 importers (`phase4_anomaly_scan`, `__init__`, `supervised/level_locus`, 2 tests); the chunk-1 carries are seams by construction |
| `review-reuse` | yes | `PREREGISTERED_DEFAULTS` re-types literals (α 0.05, B 10,000 for the timing archive, "for the cycle-breaking reason") |
| `review-conformance` | **no** | no numerical method code: 5 numeric constructs, all `math.isclose` config equality, against 41 in `power_sweep` |
| mutation harness | yes | on Atlas, after the code fixes land |
| `review-test-vacuity` | yes | 2,221 test lines |
| `review-linear` | yes | last |

**7 lenses + the campaign.** The "already closed" list starts with chunk 1's ids (K, C, I, S, R,
F, V, L).

**Progress (2026-09-25):** rounds 1 (commitments, `2e58115`), 2 (claims, `64a2d72`), 3
(invariants, `22417a3`), 4 (seams, `bbc4da5`), 5 (reuse, `e321896`), 6 (vacuity, `c94f2b8`) and
7 (linear, passes A `d79e034` and B, no E1) done: **all seven lenses**. Thirteen owner E1s so
far, in amendment 2026-09-25's fourth, sixth, eighth and ninth entries. Round 3 brought the
replicate-resolution rule; round 4 registered the grids ρ\* is read on and routed the §9 floors
into the gate, correcting a false sentence the eighth entry had written; round 5 made each gate
rule decide once, from one source; round 6 found 82 of the audit's 146 keys deletable with the suite
green, and an absolute tolerance that made two registered constants unauditable; pass A of round 7
moved §6.8(v)'s flags onto the recorded curve, and pass B the curves' ρ\* the §9 values are
measured at. The campaign (`1012389`, 83.2 % → 94.9 % at HEAD, 53 gaps closed) is scored and
adjudicated: **chunk 2 is closed**. Chunk 1 closed 2026-09-27: `cr1`'s 144 undecided mutants adjudicated at HEAD — 48 killed by existing tests, 29 closed by new ones, 67 equivalent or declined (`controls_runners_review_2026-09-24.md`, "Chunk 1 closed"). The chunk
has grown to 5,840 lines during review (from 3,552), so the linear lens will need two passes. Per-round records are in
`docs/controls_runners_review_2026-09-24.md`.

**Chunk 3 — OPENED 2026-09-26 at `e552d73`.** `src/gcpsig/controls/runners/uniformity.py` (706),
`xor_ablation.py` (693), `tests/controls/runners/test_uniformity.py` (586) and
`test_xor_ablation.py` (636): **2,621 lines**. `block_length` (385 lines in the plan) was retired
with §9.3 by another session on 2026-09-26 (`c71ffff`). These are the §6.8.1, §6.8.2 and §6.8.4
producers the lock-in gate reads.

**Stake: verdict · latent.** §6.8.1/§6.8.2's Test-A arms are Phase-3 calibrations that **block**
lock-in, and §6.8.4 demotes {1, 4, 6, 12}. No real-archive verdict exists yet.

**Lens preconditions (chunk 3), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | the pre-registration does not name either module (0 and 0; positive control `power_sweep` 1), but the registry references `uniformity` 10 times and `xor_ablation` once, and §6.8.1, §6.8.2 and §6.8.4 were amended on 2026-09-25 (fourth and eighth entries): "after any amendment" |
| `review-claims` | yes | 25 distinct § citations across the two modules |
| `review-invariants` | yes | K–S decision at a level, replicate floors, rejection-rate thresholds, event-date spans |
| `review-seams` | yes | importers: `uniformity` 8 files, `xor_ablation` 5 (positive control, `aggregator`: 5) |
| `review-reuse` | yes | carried: `_generate_substrate_paths` "mirrors" `power_sweep._generate_paths` and has diverged; T\*, depth and B typed at every producer (LB6) |
| `review-conformance` | **yes** | uncited numerical method code: the one-sample Kolmogorov–Smirnov test, and the XOR substrates (a marginal-bias draw and an AR(ρ) process). Phipson & Smyth (2010) is cited, and §12.1 has no row for it |
| mutation harness | yes | on Atlas, after the code fixes land |
| `review-test-vacuity` | yes | 1,222 test lines |
| `review-linear` | yes | last |

**All 8 lenses + the campaign.**

**Carried in** (each listed in the record):
- **the whole-window Test A:** `uniformity` reuses `_generate_paths`, so §6.8.1/§6.8.2 may
  calibrate the whole-window Test A, not §5.1's headline sub-path feature. This may be a real
  calibration gap;
- `uniformity` never sets `synthetic_stand_in`, so a real-archive §6.8.2 verdict would be refused;
- `n_eggs_per_window` is the legacy 5, and the pre-registration names none;
- xor's diverged copy of the path generator;
- **LB6:** one registered T\*, depth and B for every producer and the audit.

**Progress (2026-09-26):** round 1 (commitments) done — seven findings, three owner E1s (K3 §6.8.4's
magnitudes/geometry/threshold, K4 the Phase-5 arm, K5 the real-substrate replicate, left open to be
studied), amendment 2026-09-26 (fifth entry). The first carry is closed: §6.8.1/§6.8.2 now run §6.1's
Test A on the τ_s\* = 3 feature (K1), and per-simulation independence is pinned structurally too
(B11). `n_eggs_per_window` left the null-control rows (K6). **Owed before lock: the §6.8.4
detection-edge run on Atlas.** Round 2 (claims) done: eight findings, two owner decisions
(amendment 2026-09-26, sixth entry — level 1 is construction-invariant, and the level-1 null on (ii)
holds under the linear kernel, so its rate is reported). It also caught my own round-1 B11 claim,
which rested on one unrepresentative seed (C2). Round 3 (invariants) done: six findings, two owner decisions (amendment 2026-09-26, seventh entry — a binomial Type-I rate conjunct on §6.8.1/§6.8.2's Test-A arm, and §6.8.4's α registered at 0.05); a non-finite c no longer passes §6.8.4 or Test B. Owner follow-up: the Phase-5 arm carries the same conjunct (eighth entry). Round 4 (seams) done: five findings, no E1 — the replicate floor reads the recorded stream, and the gate's fixtures for §6.8.1/§6.8.2/§6.8.4 are now checked against the real producers. Round 5 (reuse) done: three findings, no E1 — both §5.1 feature builders now go through `stack_window_features` (byte-identical), the producer defaults name the registered constants, and the rate conjunct has its own α constant. Round 6 (vacuity) done: nine test-side findings — nothing had checked that the c, B and depth each arm receives are the ones the verdict echoes. Round 7 (conformance) done: six findings, four owner decisions (amendment 2026-09-27) — the XOR attribution dropped from §6.8.4, §6.9's pairwise route corrected to a bit-rate modulation with its premise opened, level 1 qualified to equal group sizes, the family false-block rate (~0.17) disclosed. Round 8 (linear), pass A (the two source files) done: eight findings, one owner decision (amendment 2026-09-27, second entry — §6.8 item 4's c- and construction-invariance are exact in ℝ, and in float64 bit-exact only for a power-of-two factor; an exact level-1 lattice tie can move a p-value by one count). XOR now refuses a bad `ar_rho` before any Test B; the count guards serve both arms from entry. Three findings had been carried to the claims lens after it had run: a carry list names only lenses still to run. Pass B (the two test files) done: five test-side findings, no E1. One was a regression from pass A's own fix: moving the count guard to entry disarmed the only one-day-window test. `TestShuffledEventEndToEnd` was shrunk from 26 s to hundredths of a second, with its mutant kills intact. **All eight lenses of chunk 3 are done.** Next: the chunk-3 mutation campaign on Atlas.


**Chunk 4 — OPENED 2026-09-27 at `0c917df`.** The surface is about 5,400 lines:
- `src/gcpsig/controls/runners/event_set_calibration.py` (2,208);
- `tests/controls/runners/test_event_set_calibration.py` (2,223) and `test_generator_battery.py` (381);
- `scripts/study1_event_set_calibration.py` (516) and `scripts/study1_generator_battery.py` (69);
- the K4 route added to `aggregator.py` in `0c917df`: `_generator_grid_failures`, `_generator_battery_flags`, `_generator_iii_failures`, `_warning_entries_for_generator_iv`, and the (iii)/(iv) rows, ids, c-checks and floors, about 250 lines.

The plan's 3,339 grew with the K4 build (amendment 2026-09-27, third entry), which the design notes' timing put at this chunk's start, so it is reviewed with the rest. It is over the round budget, so the linear lens reads it in two passes, as chunk 2's did.

**Stake: verdict · latent.** This module produces §9.1's selected c, §9.2's threshold, §6.8.3's blocking power gate and the §6.8(v) and (iii)/(iv) set-level controls. The recorded values are provisional (2026-08-24), and no real-archive verdict exists.

**Lens preconditions (chunk 4), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | 40 registry references (control `power_sweep`, 10); §6.8 item 3 was amended today (third entry) |
| `review-claims` | yes | 23 distinct § citations in the module |
| `review-invariants` | yes | replicate floors, grids, crossings, a separation bar, a tolerance |
| `review-seams` | yes | importers: src 11, scripts 8, tests 8; the lock-in gate reads four of its verdicts |
| `review-reuse` | yes | carried: `event_set_calibration.py:575–577`'s §5.1 composition, unpinned to `stack_window_features` (the chunk-3 R1 shape), and literal B defaults |
| `review-conformance` | **yes** | the Wilson score interval is uncited and has no §12.1 row; Gretton, the median heuristic and Phipson–Smyth have rows (positive control) |
| mutation harness | yes | on Atlas, after the fixes |
| `review-test-vacuity` | yes | 2,604 test lines |
| `review-linear` | yes | last, in two passes |

**Carried in** (each listed in the record):
- the unpinned §5.1 composition at `:575–577`, and literal B defaults;
- `interpolate_crossing`'s `>=`;
- the `power_se` floor;
- B ≥ 10,000 unenforced in `run_c_selection`;
- producers defaulting `sub_window_tau=None`, the retired echo, while the gate audits τ_s = 3;
- **the event-set verdict writer is absent**, so lock-in is refused until it exists;
- the K4 route in the aggregator, new and unreviewed.

**Dropped from this list when the chunk opened, restored by round 4's S7** (each carried here by an earlier chunk; status at `6f0a4e8`):
- `write_verdict` not atomic — **fixed in round 4** (live once `write-verdicts` existed);
- `--c-grid` unvalidated — open: the gate refuses a wrong grid, but only after the full run;
- resume on file existence — open: fails closed at the gate in every case the lens built;
- `require_prereg_c` has no caller — open;
- the odd-N bypass — open, with no caller;
- `_jsonable` against `_json_sanitise` keys — moot: `rebuild_result` re-floats the keys;
- M-D1 — resolved by K2's `assemble_event_set_result`, recorded here.

**Owed after this chunk's fixes:** the Atlas runs of `scripts/study1_generator_battery.py`, batched with any §9 re-runs the chunk requires.

**Progress (2026-09-28):** round 1 (commitments) is done, committed as `772de13` plus the writer commit. It had 8 findings and 4 owner decisions (amendment 2026-09-28):
- a dead harness now reads significance, and (iii)'s Test A must reach 0.80 (K3);
- D² runs on (iv), and Phase 5 detecting (iv) is reported (K1);
- §9.2(e)'s generator-(i) half is retired (K7);
- two wordings are corrected (K8).

The two missing verdict writers are built, with per-stage provenance, and the staged driver's verdict equals the orchestrator's (K2). K4, K5 and K6 are registered. The six producers default to τ_s\* = 3. Round 2 (claims) is done: 8 findings, 2 owner decisions (amendment 2026-09-28, second entry). (iv)'s dead-harness test is now Bonferroni over both curves, and §6.8(v)'s quoted figure is corrected. Stage provenance is now captured at process start, and a stage refuses if its source moved. Four of the eight findings were round 1's own. Round 3 (invariants) is done: 8 findings, 3 owner decisions, all E1 (amendment 2026-09-28, fourth entry). The §9.2 threshold and the Test-C floor gain count floors (200, 15) beside the median rule; an undefined Phase-5 floor is not refused; and (iii) shows Phase 5 live on a generator-(ii) point at ρ_w. The §6.8(v) deflation bound is strict, and checkpoint provenance is read from the imported code. Three of the eight were rounds 1–2's own. Round 4 (seams) is done: 7 findings, 1 owner decision (amendment 2026-09-28, sixth entry: D⁽²⁾ on (iv) reported on every (iv) verdict). The gate now audits each set-level verdict's generator, (iii)'s positive-control α, Test C's folds and `with_d2`; a failed §9.1 writes and blocks on its failure record; provenance covers the drivers; `write_verdict` is atomic; and `run_calibration.sh` refuses the 2026-08-22 record, the §9 lock-in job being owed at the Atlas-runs step. Round 5 (reuse) is done: 3 findings, 0 E1. The §9 engine reads the §5.1 feature through the shared `stack_window_features` bridge (byte-identical, ledger row 17); B, the depth and Test C's folds are named once and read at every producer, the driver and the gate. Round 6 (conformance) is done: 3 findings, 1 E1 — ρ\* is registered as read linearly in log₁₀ ρ (amendment 2026-09-30), with type-7 quartiles for the median rule and Wilson CIs for §9.2(d); no code non-conformance. Round 7 (vacuity) is done: 8 findings, 0 E1 — eight tests that could not fail now have oracles (the §9.2 threshold as the median of the c-scaled totals, explicit-seed echoes, the §6.7 floor's order statistics, τ reaching the feature, among them). Round 8 (linear) runs in three passes, the surface having grown with the repairs. Pass A (the module and `_verdict.py`) is done: 7 findings, 1 owner decision (amendment 2026-09-30, second entry — each §9 floor is drawn at a c the gate checks: the Test-C floor at the selected c, which round 1's K8 had stopped checking, and the Phase-5 floor at c = 1). A built copy of the package in the repository's ignored `.venv/` no longer reads as HEAD, clean. Five of the seven were rounds 1–4's own. Pass B (the drivers, the K4 route, `test_generator_battery.py`) is done: 8 findings, 2 owner decisions (amendment 2026-09-30, third entry — (iii)'s Phase-5 positive control is drawn at the selected c and checked there, and Appendix A's (iv) dead-harness level completes C2's cascade). `write-verdicts` can be re-run to add the §6.8(v) verdict, a Phase-5 floor off another curve is refused, and one `validate_c_grid` guards every entry. Six of the eight were this chunk's own. Pass C (`test_event_set_calibration.py`) is done: 8 test-side findings, 0 E1 — the no-ρ* failure record, two provenance checks and pass B's own refusals and re-run rule had no test that could fail, and C8's test held a pre-I2 rule; each now has a named oracle, and all nine finding-mutants survive the committed file and die to the repairs. **All eight lenses of chunk 4 are done.** Next: the chunk-4 mutation campaign on Atlas (`cr4`: `event_set_calibration.py` whole, and the lines of the aggregator, `_verdict`, `power_sweep`, `calibration_utils` and `xor_ablation` that no earlier campaign mutated — 1,067 mutants in a dry run).

The campaign (`1014025`) refused 15 of 16 shards on one test that fails outside a git checkout; the test is fixed (`818059d`) and the campaign re-runs as `cr4b` (`1014108`, 1,079 mutants), after the whole selection union was run in a copy without `.git` (`scripts/hpc/mutation/campaigns/README.md`). Chunk 4 closes when `cr4b` is scored and adjudicated at HEAD. **`cr4b` is scored (84.5 %, 907 of 1,073 decided) and adjudicated at HEAD (2026-10-02): 54 survivors closed by new tests, 113 equivalent or declined with a reason each, none left open (`scripts/hpc/mutation/campaigns/README.md`). Chunk 4 is CLOSED.**

**Chunk 5 — OPENED 2026-10-01 at `bb99764`,** while `cr4b` runs, as chunks 3 and 4 opened while their predecessors' campaigns ran. The surface is 2,717 lines, unchanged since the chunk was planned:
- `level_locus_verification.py` (437) + test (331): §7.6's directional rule, pre-committed 2026-09-17;
- `level_locus_persistence_verification.py` (403) + test (299): §7.6's persistence conjunct, pre-committed 2026-09-18;
- `lag_structure_verification.py` (317) + test (244): §7.8-C2's lag reading, pre-committed 2026-09-18;
- `era_uniformity.py` (419) + test (267): the §7.8-D2 era harness (mitigations (i) and (iii)), built ahead of the archive.

None of the eight files touches what `cr4b` mutates; a chunk-5 fix that did would be remapped at adjudication like any other.

**Stake: verdict · actual** for the three verifications: each produced the recorded verdict an adopted amendment rests on (§7.6's directional rule and persistence conjunct, §7.8-C2's lag reading), so a harness that could not fail would leave an adopted rule unverified. **Latent** for `era_uniformity`, which waits on the archive.

**Lens preconditions (chunk 5), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | `era_uniformity` has **0** registry references (control: `power_sweep`, 22), though §7.8-D2 names its mitigations; the three verifications have 2 each, notes rather than entries of their own |
| `review-claims` | yes | 4, 5, 2 and 5 distinct § citations; every module asserts what was fixed "in this commit, before the first replicate" |
| `review-invariants` | yes | pre-committed cells, sizes, replicate counts and pass criteria; K–S and binomial gates |
| `review-seams` | yes | importers (src / scripts / tests): 2/3/2, 1/2/2, 0/2/1, 0/2/3; they consume `supervised.level_locus`, `supervised.lag_structure` and the Test-B entry point |
| `review-reuse` | **yes** | carried: `era_uniformity.py` and `level_locus_verification.py` compose the §5.1 feature themselves (chunk 3's R1 residue, cut in chunk 4's round 5) |
| `review-conformance` | **yes** | `era_uniformity`'s block-restricted permutation (labels permuted only inside each matched block) has no §12.1 row; K–S and Phipson–Smyth have rows (positive control) |
| mutation harness | yes | on Atlas, after the fixes |
| `review-test-vacuity` | yes | 1,141 test lines |
| `review-linear` | yes | last; one pass (2,717 lines, inside the budget) |

**Carried in:** the §5.1 composition above.

**Progress (2026-10-01):** round 1 (commitments) is done: 8 findings, 5 owner decisions (amendment 2026-10-01, second entry). §7.8-D2's era check is pre-committed with a mechanical response; §7.6 is read at c = 0.5 and τ_s = 3 whatever c §9.1 locks; a ρ\* specificity count is disclosed and the conditional rate is owed as a measurement; §7.8-C2's lag reading is a reported label with a verdict slot. Round 2 (claims) is done: 8 findings, 3 owner decisions (amendment 2026-10-01, third entry). A balanced sign-mixed push is not zero-mean on the odd coordinates (reworded; the random-sign rate is owed); the lag reading's "removed" count was not a removed count (restated; the exact rate is owed); and §7.8-D2's check has its verdict runner, `run_era_check`, built inside the chunk so the remaining six lenses read it. **The surface grew to 3,282 lines** (`era_uniformity` 692 + test 538): still inside one linear pass's budget. The three owed measurements (K4, C1, C2) share one follow-up Atlas run, reported and gating nothing. Round 3 (invariants) is done: 8 findings, 3 owner decisions (amendment 2026-10-01, fourth entry). §7.6's tie-break reads the level-share cuts, so each label is exactly a verified rule (0 of 2,800 production replicates move). The era check stays unadjusted across epochs, disclosed. Epochs with fewer than 2 events merge. Four of the eight were defects in round 2's own runner. **The surface is now 3,693 lines** (`era_uniformity` 821 + test 737), past the ~3,500 budget, so the linear lens runs in two passes, as chunk 4's did. Round 4 (seams) is done: 5 findings, 0 E1, no owner decisions. The era runner now takes the merge plan and enforces τ_s = 3, the registered set size, ≤ 10 baselines per event and a grid c. The lag record carries the level-share region the owed run needs. The era check has a verdict-surface slot (ceiling 33). Four of the five were the chunk's own seams. Round 5 (reuse) is done: 3 findings, no owner decisions. Both §5.1 feature copies now read the shared bridge. The verification family has one geometry owner, tied to production geometry by a test. §6.8.1/§6.8.2's rule has one source, which the era check reads. 47 whole-record digests are unchanged. Round 6 (conformance) is done: 4 defects, 1 owner decision (amendment 2026-10-01, fifth entry). The era check's K–S fails a calibrated test at small permutation groups, so a pseudo-event set needs ≥ 45 labelings, and small-group epochs merge to a fixpoint. Plus a cited, separated block null and an unpooled-covariance test. Round 7 (test vacuity) is done: 7 findings, no owner decisions. Two of them were this chunk's own: round 6's floor had masked round 3's and 4's guard tests. 24 of 25 replayed mutants are now killed, the survivor equivalent. Round 8 pass A (linear, the three verifications) is done: 6 findings, 2 owner decisions (amendment 2026-10-01, sixth entry). The retired rule's cuts are frozen. §7.8-C2's γ̂₁ gate is stated one-sided, with anti-persistence reading unresolved and reported. §7.6's π values are stated as population values. Pass B (`era_uniformity`) is done: 7 findings, 2 owner decisions (amendment 2026-10-01, seventh entry). The 2-baseline merge cell is added. The check refuses an unregistered α, L, T or seed without a reason and reports `registered`. Replicates carry their window length. **All eight lenses have read chunk 5** (4,604 lines). The cr5 mutation campaign was submitted 2026-10-01 as `1014587`: 795 mutants at `240a324`, with the selection union passing without `.git` first (`scripts/hpc/mutation/campaigns/README.md`). Chunk 5 closes when cr5 is scored and adjudicated at HEAD. §7.6's reconciliation follows the chunk's close. **`cr5` is scored (80.5 %, 627 of 779 decided) and adjudicated at HEAD (2026-10-06): 74 survivors closed by new tests, 4 removed by a one-owner change, 82 equivalent or declined with a reason each (`scripts/hpc/mutation/campaigns/README.md`). Chunk 5 is CLOSED.**

**Chunk 6 — OPENED 2026-10-01 at `c49043d`,** the last chunk of `controls/runners/`. It opens while `cr4b` (`1014108`) and `cr5` (`1014587`) run, as chunks 3–5 opened while their predecessors' campaigns ran. The plan's 2,721 lines are now **3,042**, because the Phase-4 rebuild of 2026-09-25 to 2026-09-28 landed after the plan was drawn (amendments 2026-09-25 fifth entry, 2026-09-26, 2026-09-28 fifth entry):
- `phase4_anomaly_scan.py` (440, was 555) + test (792, was 701): the Phase-4 run's verdict runner — §6.6's aggregate, the headline and its sensitivity arms, Outcome 5's criterion;
- `phase4_enrichment_control.py` (999, was 891) + test (811, was 574): §6.8 item 5, the Phase-4 enrichment control — (a-i)/(a-ii)'s score-level Type-I blocks, (a-iii)'s kNN cross-check, (a-iv)'s scan-fidelity band, (b)'s placements and run-clustered scan recall, (c)'s diurnality report.

Neither file is in `cr4b`'s or `cr5`'s scope, and no campaign has mutated either.

**Another session runs §6.8 item 5's production arrays on Atlas from these modules** (`1012468[]` stage 1, `1012811[]` the scan, `1013278`), from pinned clones, so fixes on `main` cannot disturb the jobs. A fix that changes what a block function returns does disturb the records they write. Each such finding names the records it touches, and the owner decides whether they re-run.

**Stake: verdict.** §6.8 item 5 gates Outcomes 1, 4, 5 and 13 (§10's map), and `phase4_anomaly_scan` writes Phase 4's own verdict. **Reach: latent** for both verdicts, since neither has been composed. It can be **actual** for recorded data: the stage-1 records on Atlas were written by this module's block functions at `64b64ad`, which differs from HEAD by 74 lines (the clustered recall SE and the recall replicate).

**Lens preconditions (chunk 6), computed with positive controls:**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes** | §6.6 and §6.8 are unreconciled (`section_scope`'s test-specification group) and both name this surface. The registry has 12 and 5 references (control: `power_sweep`, 22). Positive control: the enrichment control's entry reads `implemented_unwired`, `wired_into: []`, though `phase4_control_run` and `phase4_scan_run` now call it |
| `review-claims` | yes | 5 and 4 distinct § citations (§6.6 on 16 lines, §6.8 and item 5 on 9). `phase4_anomaly_scan` describes an import cycle through an "eagerly" importing `runners/__init__`, which now imports lazily |
| `review-invariants` | yes | registered replicate counts (9,900, 1,000, 3), the 22-in-1,000 fail-at, the 38.94 band, the three-binomial-SE Type-I tolerance, the placements' buffers, the clustered SE's run count |
| `review-seams` | yes | importers (src / scripts / tests): 3/2/3 and 4/2/4. It consumes `anomaly.enrichment` (the aggregate, `box_pierce`, `daily_means`, `ks_uniformity_test`), `_verdict` and the replicate-count helpers; `phase4_control_run` and `phase4_scan_run` consume it |
| `review-reuse` | **yes** | `phase4_anomaly_scan` re-types five `gcpsig.anomaly` constants, pinned by a sync test, "to break the circular import". `phase4_enrichment_control` imports `anomaly.enrichment` at module level, so the cycle may be gone |
| `review-conformance` | **yes** | uncited numerical method code: `_clustered_mean`'s cluster-robust ratio standard error, and the Box–Pierce Q that (a-iv)'s band and Outcome 5 read. Neither has a §12.1 row; K–S, Phipson–Smyth and Wilson have rows (positive control) |
| mutation harness | yes | on Atlas, after the fixes |
| `review-test-vacuity` | yes | 1,603 test lines |
| `review-linear` | yes | last; one pass (3,042 lines, inside the budget) |

**Carried in:** from chunk 2's round 5, `phase4_anomaly_scan`'s severity map (its item 10). The rebuild retired `_BOOTSTRAP_P_THRESHOLD`, and the map now sends both zones to `None`. Chunk 2's other Phase-4 cut, the module docstring's `PREREGISTERED_DEFAULTS` claim, was fixed on 2026-09-25.

**Progress (2026-10-02):** round 1 (commitments) is done: 8 findings, 3 owner decisions and one E1 recorded open (amendment 2026-10-02). §6.8.5 (a)'s eight Type-I arms are read by a one-sided exact binomial at 0.005 / 8 (family-wise 0.005, as (a-iii)), K–S reported: "≤ 0.01" read literally fails a calibrated control 98.7% of the time, and the code's 3-SE rule was recorded nowhere. The lock-in gate refuses a real Phase-4 verdict, which would be a main-set run before lock-in; it had demanded one. Phase 4 reads the main set, in eight phrases of the pre-registration and two sections of the proposal, and the gate refuses a §6.8.5 grid off it. Outcome 13's week-shift diagnostic stays open until it is built. The registry records the Phase-4 run as composed into a runner nothing calls, and the §6.8.5 control as wired. No Atlas record moves. Round 2 (claims) is done: 8 findings, 2 owner decisions (amendment 2026-10-02, second entry). Sensitivity arm (i) is the accepted events, as built, and the text says so. The verdict's echo now describes what was read: composition refuses a Type-I arm, kNN check or fidelity check read off the registered rule, which had passed the gate while stating 0.01. Round 1's whole-(a) false-failure figure was the eight arms' (0.0028; (a) is about 0.017), annotated. The runner imports the Phase 4 library directly; the cycle its five copied constants guarded had not existed for two months. Three of the eight were round 1's own. Round 3 (invariants) is done: 8 findings, 2 owner decisions (amendment 2026-10-02, third entry). Phase 4's calendar is registered (the 2026-09-26 snapshot's 444 accepted events), and the gate refuses a §6.8.5 verdict read on any other: a passing control on 1 event had been admitted. Scan recall's three-SE rule stays, with its measured 0.53% false-inequality rate disclosed. The runner refuses a non-bool stand-in flag, refuses a bad span or empty headline before the ~560-core-hour scan, and no longer loses the headline to an unscored sensitivity arm; Outcome 5 is decided under enrichment; the §6.8.5 readers refuse impossible values. Round 4 (seams) is done: 6 findings, 2 owner decisions (amendment 2026-10-02, fourth entry). The §6.8.5 verdict names each part's computing commit, the 64 null-commit stage-1 records attested from their logs; (b) needs 800 a curve point; the gate reads (a) from the recorded counts and audits the rule constants the echo states, which verdicts under other values had passed. The Phase-4 run echoes its calendar's digest for the post-lock check. Round 5 (reuse) is done: 5 findings, no owner decisions. §4.3's splits have one owner (`gcpsig.config`) and Phase 4's calendar one (the control module, with `main_set_events`); the driver's loader refuses a file whose events are not the registered calendar, so a one-sided edit fails at task start rather than after ~6,900 core-hours. (a-iii)'s 22 is derived from (a)'s binomial rule, the rate conjunct uses the shared p-value check, and (a-iv) reads its named lags. Round 6 (conformance) is done: 8 rows, no code disagreeing with its method; three records corrected by the owner (amendment 2026-10-02, fifth entry): the recall rule's comparator (the literature's CR2 form sits at the nominal 0.24%, the t₂₇ the record cited over-corrects), the fidelity bands' basis (re-measured on the main set; they agree with χ²₂₁'s and χ²₇'s 99th percentiles within Monte Carlo error — "equal" until round 8's L5), and (b)'s Wald rule's exact size (0.0035, disclosed). Five §12.1 rows and the missing citations added. Round 7 (test vacuity) is done: 8 findings and 4 below the cap, all test-side, no owner decisions, no Atlas record moved. Four were this chunk's own: round 4's re-derivation was pinned only on the lax side; round 4's 800 floor refused every `_compose`-built gate test before the span or calendar audit it named; round 4's null-head closure was masked by the mixing check; and round 5's pin test used `is` on an interned literal. 21 of 21 replayed mutants are now killed. The surface is 3,887 lines, so round 8 (linear) runs in two passes. Pass A (the source modules and the chunk's own hunks elsewhere) is done: 7 findings, 2 owner decisions (amendment 2026-10-02, sixth entry). The fitted structure response is re-fitted at composition and its statistics name their commit; round 6's "equal" χ² wording is corrected in place. A real Phase-4 run is refused before the fit off the main set or the registered calendar: the documented recipe had dropped event #351. Five of the seven were this chunk's own. Pass B (the test files) is done: 8 findings, 2 owner decisions (amendment 2026-10-02, seventh entry). The re-fit is compared to 1e-12 of its largest coefficient rather than bit for bit, since the fit's last bit follows the BLAS kernel (one ULP in 169 of 200 fits). The run's three Include-rejected events are pinned and registered beside the calendar. The §6.8.5 blocks are now tested on a calendar where the headline is not every event. **All eight lenses have read chunk 6.** **`cr6` (`1015051`) is scored (74.1 %, 413 of 557 decided) and adjudicated at HEAD (2026-10-06): 67 closed by new tests, 80 equivalent or declined with a reason each, 19 detected as import errors (`scripts/hpc/mutation/campaigns/README.md`). Chunk 6 is CLOSED, and with it `controls/runners/`: six chunks, 52 lens passes, 363 numbered findings, six adjudicated campaigns (`docs/controls_runners_review_2026-09-24.md`). Next: §7.6's and §6.6's reconciliations.** **§7.6 is reconciled (2026-10-06):** clause by clause against the rule, Test B, the outcome assembly and §9.2(e); two E1s, both decided by the owner (amendment 2026-10-06). §9.2(e) now also reads c = 0.5, and the level-share cuts are fixed, with a lock check the gate re-derives (at least 80% of (e)'s generator-(ii) replicates at ρ\* in the region). The E1 surface is 32. **§6.6 is reconciled (2026-10-07):** clause by clause against the scan, the variance norm, the aggregate and the Phase-4 runner; no E1. The 44-dimension span §6.6 discloses had no test, and is now read off the fitted scan (six reverts killed); `scan.py`'s docstrings still described the whole-window feature retired 2026-07-11. The E1 surface is 31. **§6.8 is reconciled (2026-10-07):** clause by clause against the lock-in gate, the runners and the generators; one E1, decided by the owner (amendment 2026-10-07). (v)(a) said its per-summary breakdown shows all three coordinates detect (v), a per-window result: at set scale the off-diagonal mean reads 0.63 beside the spectral pair's 1.00 where the joint first reaches 1.00, and nothing read the breakdown. The gate now reports it on every set-level verdict, and the text states the set-scale reading. (iii)'s positive point is credited only at its curve's count (E2), and the five generators are registered (E4). The E1 surface is 30. **§6.8.7 is reconciled (2026-10-07):** clause by clause against the anchor module, the event-set engine and the gate; one E1, decided by the owner (amendment 2026-10-07, second entry). Its code-constant paragraph called the legacy sweep's 0.5 magnitude a pipeline-functionality gate, which the gate has not read since 2026-09-25 and which cannot detect at its defaults; the text now says it gates nothing, since §6.8.3's own gate fails a pipeline that does not detect. The ρ\* rule and the endpoint CIs are registered (E4). The E1 surface is 29. **§6.1 is reconciled (2026-10-07):** no E1; the statistic, the c^n weighting and the p-value check against an independent computation. Test A's module described the whole-window path entry as its pipeline (E5). The 24-cell reporting grid is the Phase-3 run, post-lock and absent. The E1 surface is 28. **§6.4 is reconciled (2026-10-07):** two E1s, decided by the owner (amendment 2026-10-07, third entry). Test D compares §7.1's p-value bands, not the full zones: at T = 900 the §9.2 threshold sits on the p = 0.005 cut, and only at the lengthened windows, where the threshold is uncalibrated, would the full zones differ (measured, `docs/phase3_diagnostics.md` 2026-10-07). Duration changes keep the window's centre; they kept its start and so also shifted it. Test D is registered. The E1 surface is 27. **§6.2 is reconciled (2026-10-07):** no E1; Test B's level sum equals Test A's statistic, its adjusted p-values are the max-statistic's, and its lag readout is reported at τ_s = 3 and refused at 15. Its module described the whole-window echo as its pipeline (E5). §10's Bonferroni fallback for a dominated max-statistic, and its §9 trigger, had no entry and are registered absent; the risk is real by construction, since the max runs over levels on unequal scales. The E1 surface is 26. **§6.5 is reconciled (2026-10-07):** Test E is removed and nothing computes an experimenter-conditioned statistic, now pinned by a test. Its stated reasons were the two decision D4 had retracted on 2026-08-16, a cascade that had stopped short of §6.5; the owner carried D4 into it (amendment 2026-10-07, fourth entry). The §6 test specifications are all reconciled. The E1 surface is 25. **§7.1 is reconciled (2026-10-07):** one E1, decided by the owner (amendment 2026-10-07, fifth entry). Its p ≥ 0.20 split read "the effect-size CI contains zero" for every test; Test C is zoned on AUC, whose null value is 0.5, so its clean null was unreachable. Each test is now read against its own null value. The effect inputs `zone_of` takes, the MMD² event bootstrap and each effect's comparison with its floor, are unbuilt and now registered absent; until the bootstrap exists no MMD² test can be zoned at p ≥ 0.20. The E1 surface is 24. **§7.5 is reconciled (2026-10-07):** no E1. The outcome assembly routes one pattern there, a correlation-localised rejection with no Phase-5 verdict, and gave its reason but not the label §7.5 requires; it now carries "mixed patterns" as a typed field (E2). §7.5 had no registry entry (E4). The E1 surface is 23. **§7.8 is reconciled (2026-10-07):** item by item; one E1, decided by the owner (amendment 2026-10-07, sixth entry). C1 flagged heteroscedasticity with no criterion and cited a §8 item that does not exist; the per-event figure is now read descriptively, with no flag. The lag reading matches its rule exactly, the era check's floors and merging minima match D2, and the anchor quarantine is CI-enforced. Four commitments had no entry and are registered: the quarantine, the goal-oriented reporting rule, the five supplementaries (none built) and the τ_s = 15 rung's per-level reading. Every §7 section is now reconciled. The E1 surface is 22. **§10 is reconciled (2026-10-08):** no E1. Its lock-in table matches the aggregator row for row, the §7.6 lock-check row among them, and the gate reads no era check, as "lock-in is not involved" requires. Three contingencies had no entry and are registered absent: the §7.7 joint false-positive fallback, the auxiliary-dataset contingency, and recording each lock-in demotion in `amendments.md`. The E1 surface is 21. **§11 is reconciled (2026-10-08):** two E1s, decided by the owner (amendment 2026-10-08). "All randomness flows through RNG_SEED" was literally false of the dated measurements' own fixed seeds; the rule is now scoped to everything the gate or an outcome reads, which the gate audits. The GPW raster was registered under a name no file carried; it is now registered under SEDAC's own name, under which it is frozen and hash-verified. The seed rule, the release and the auxiliary-data freeze are registered. The E1 surface is 20. **§12 and §12.1 are reconciled (2026-10-08):** every exploratory label in the document was enumerated against the two lists. One E1, decided by the owner (amendment 2026-10-08, second entry): the 2026-06-24 retirement of the signature-kernel matrix had not reached §5.1, §7.4, §7.8-A1, §7.8's lagged supplementary or §6.9.7. The lagged supplementary now lags M_b, a §7.8 item yesterday's reconciliation missed. §12's list now names 1/IPR. The ledger (11 entries) and the boundary are registered absent, and the no-gating property is registered as built. The E1 surface is 18. **§13 and the Lock-in clause are reconciled (2026-10-08):** one E1, decided by the owner (amendment 2026-10-08, third entry). §13 prescribed an amendment format the log did not use; four entries lacked the status of analysis, and the Lock-in clause's post-lock field was in neither the format nor a gate. §13 now describes the format in use, and both fields are CI-gated, the post-lock one switching on at the lock date the pre-registration's header records. Every process section is now reconciled. The E1 surface is 16. **§8 is reconciled (2026-10-08):** one E1, decided by the owner (amendment 2026-10-08, fourth entry). The active-egg strata overlapped at 15 and 40 and left fewer than 4 eggs in none; they are now [4, 15), [15, 40) and 40 or more, with events under 4 counted. All five robustness arms are registered, and none is wired, since the Phase-3 run is post-lock. The same pass found `s1-out-of-bound-sensitivity` citing the proposal's decision tree (§8) for its robustness set (§9). The E1 surface is 15. **§9.3 and §9.4 are reconciled (2026-10-08):** two E1s and a code decision, all decided by the owner (amendment 2026-10-08, fifth entry). §9.4's power gate is now re-checked at 0.010 when the Bonferroni fallback is adopted. Its joint false-positive rate is measured over at least 2,000 resamples, and the measured rate exceeding 0.10 is the trigger. The retired §9.3 rule's code, about 900 lines exported with no caller alongside the top-500 test it served, is removed, with a test pinning its absence. The E1 surface is 13. **§4.1, §4.2 and §4.4 are reconciled (2026-10-08):** six E1s, all decided by the owner (amendment 2026-10-08, sixth entry), seven of them filed as open by earlier rounds. Measured on the 2026-09-26 registry snapshot, four accepted main-set events had wrong or missing windows: two were silently absent and two parsed as 42- and 6-day spans. Three are now transcribed from their own row text through a new, guarded rewrite outcome of the override table, and one is excluded. Values outside 0–200 are nulled and counted, and leap seconds are dropped and counted, in either form. §4.1 names the bulk-download route and the HTML registry, pinned at lock, and the 30% rule counts delivering eggs. The E1 surface is 10. **§5.2 and §5.3 are reconciled (2026-10-08):** two E1s, decided by the owner (amendment 2026-10-08, seventh entry). A bare time in a multi-window row now takes the date of the most recent dated token, and rolls past midnight. That corrects #96, whose last three windows had sat five days early, and changes nothing else; the filed midnight-wrap question was measurable on the registry all along, and no row wraps. §5.3 centres an event with several windows on the window holding its median registered second, so all 15 such events are centred on a registered window, where the span midpoint missed 13. The E1 surface is 8. **§3.2, §3.3 and §3.4 are reconciled (2026-10-08):** one E1, decided by the owner (amendment 2026-10-08, eighth entry). §3.2 read as if no module under `anomaly/` reached the registry; it now names the enrichment step as the one exception, as the CI test always enforced. A new blinding guard pins that the score-field half of that module reads no event, which the import walk could not see. §3.3's main-set guard is built for Phase 4 only and registered as owed for Phases 3 and 5. The E1 surface is 5. **§1.3 and §2–§2.3, the last five, are reconciled (2026-10-08):** §2 with no finding, since every hypothesis's binding checks against the code and the reconciled §6 entries. §1.3 had one E1, decided by the owner (amendment 2026-10-08, ninth entry): it called Phases 1 and 2 unregistered mechanical reproductions, which §4 and §5 contradict. It now pre-registers their rules and exempts only Phase 1's reproduction of the published Z. **The E1 surface is 0.** Every commitment-bearing section of the pre-registration has been reconciled against the code. What remains is owed implementation (`absent` entries) and lock-time measurement, not unread protocol.

**CLOSED 2026-09-24: `scripts/mutation/` (+ `scripts/hpc/mutation/`) — opened at `271d543`, preconditions computed before
spending.** *(The header read "OPEN" until 2026-10-08; round 4 below records the close.)* 3,317 lines: `scripts/mutation/*.py` 2,733 (`adversarial_bugs` 808, `run_slice` 592, `generate`
455, `inventory` 334, `final_report` 228, `covmap` 196, `report` 120) + `scripts/hpc/mutation/` 584
(`README.md`, `mutation_slice.pbs`, `run_mutation.sh`, `prepare_phases.py`, `campaign_parallel.pbs`). Tests:
`tests/audit/test_mutation_mirror.py` (79) and `test_mutation_spans.py` (115) only. The two `acquisition/`
campaigns queued now run pinned clones, so fixes here cannot disturb them.

| lens | fires | why (computed at `271d543`) |
|---|---|---|
| `review-commitments` | **no** | the binding documents name mutation testing **0** times on word boundaries; a first count of 24/22/39 was "permutation" — the positive-control lesson again. 0 registry fields name `scripts/mutation` (control: 11 name `scripts/`) |
| `review-claims` | yes | module docstrings, the HPC README, and 43 kill-rate claims in `test_provenance_audit.md` read through this code |
| `review-invariants` | yes | span arithmetic, coverage-map merge, test selection and caps, resumable result files |
| `review-seams` | yes | importers: `tests/audit` (2 files) and `hpc/mutation/prepare_phases.py`; producers: `ast` offsets (bytes), `coverage` JSON, the PBS drivers |
| `review-reuse` | yes | the byte-offset rule lived at two producers (`3acfff1`); coverage-map vs mirror selection |
| `review-conformance` | **no** | no `References` block in any file; the numerical-construct grep hits only `adversarial_bugs` (25, the injected bugs' target code, not a method it implements) and `run_slice` (1) |
| mutation harness | **no** | it would be measuring itself: its coverage map is sourced from `src/gcpsig` only, so its own files fall to the mirror fallback — which, round 2 found, gave a `scripts/` path the whole `tests/` tree or nothing (I8; they now get nothing). Each finding's power check stands in |
| `review-test-vacuity` | yes | two audit tests cover a 3,317-line surface |
| `review-linear` | yes | last |

Round 1 (claims) closed 2026-09-23: 8 findings, one of them (C7) wrong in its verdict and larger
once corrected — `l2/` chunk 1's recorded 61.2 % is 60.4 % on the harness's declared basis, and a
collection error had scored `killed` or `error` by selection size. The round also committed the
chunk campaigns' deployed task scripts (`scripts/hpc/mutation/campaigns/`, 220 lines), which join
the surface. Record: `docs/mutation_harness_review_2026-09-23.md`.

Round 2 (invariants) closed 2026-09-24: 8 findings, and **the audited 75.3 % is not reproducible**. The `timeouts` and `uncapped` cluster phases' 717 kills ran no test (empty output, 0.07–0.38 s — the no-pytest interpreter `2fa2eda` said had affected no published number); on the records that ran a test the audited figure is **71.5 %**, bounded in [65.9 %, 74.2 %] until 1,942 mutants are re-run, and 973 of the 1,323 "unreached" sit on executed statements. The re-run is owed.

**Owner decision 2026-09-24: the surface closes after seams and linear; reuse and test-vacuity are skipped.** The harness stays in use — the two queued `acquisition/` campaigns and about seven more on the remaining `src/` surfaces — but a kill rate measures the suite, not a reported result, so the stake is bounded: seams because both headline errors were producer/consumer defects and round 2's repairs are new seams; linear because it reads what no thesis covers. Reuse findings on tooling rarely move a verdict, and the harness's tests were mostly written in rounds 1–2, each power-checked by perturbation.

Round 3 (seams) closed 2026-09-24: 8 findings, three in round 2's own repairs. A status `unrun` now separates the machine's failures from the mutant's; coverage follows pool workers and keeps executed pragma lines (38 worker-body survivors had been dropped — 71.1 %); a covmap merge refuses a tree it did not measure (the audited shards keyed 1,017 mutants at the tag and 405 at HEAD — "973" was an earlier count); every shard first runs one selection unmutated in its own environment. The owed re-run must re-measure coverage at the tag.

Round 4 (linear) closed 2026-09-24 and **the surface is closed**: 8 findings, two in round 3's code (thread tracing switched off by naming `multiprocessing`; nothing read the new `basis` field). The owed re-run's runbook would have run the tag's own 2026-08-12 harness — `HARNESS` is now separate from `REPO`. 32 findings in 4 rounds, 0 E1. Record: `docs/mutation_harness_review_2026-09-23.md`.

**TRIAGE: `scripts/` beyond the 2026-08-25 round (owner-approved 2026-09-23).** The coverage map had
drawn all of `scripts/` as reviewed; ≈18,700 of its 23,326 lines never were (`ef500ab`). Decided per
part, by what a defect there could reach:

| part | lines | decision | why |
|---|---|---|---|
| `scripts/mutation/` + `scripts/hpc/mutation/` | 2,733 + 405 | **one lens round, next** | it produces every kill rate; the two `acquisition/` campaigns now queued are read through it |
| `scripts/hpc/` top-level drivers + `transfer/` | 1,681 | **one lens round** | the GDELT re-fetch runs them; carries the reopened driver items (reduce-exit-2 bound, click usage errors exiting 2, the watchdog's relaunch loop) |
| `scripts/hpc/calibration/` (25 PBS + 2 helpers) | 3,338 | **an audit gate, not a round** — **done 2026-09-24** (`tests/audit/test_calibration_guards.py`; found two jobs guarding their driver and not the driver it imports, no run affected) | one repeated pattern (pinned SHA, `git diff` guard over `src` and the driver, import provenance, thread pinning); its errors are loud but a guard that checks the wrong thing is silent, and that is a test's job |
| `scripts/hpc/bench/` | 758 | **skipped** | throughput sizing only: a wrong number mis-sizes a job request and cannot reach a result |
| `scripts/hpc/l2/run_l2.pbs` | 133 | covered | mirror-tested in the `l2/` chunk-2 round |
| 25 top-level drivers added since 2026-08-25, `diagnostics/`, `prepare_review_branch.py` | 8,946 + 140 + 588 | later rounds | after the above |

**CLOSED 2026-09-24: `scripts/hpc/` drivers + `transfer/` — opened at `b45e6f6`, preconditions
computed before spending.** Opened while the two `acquisition/` campaigns wait in the Atlas queue;
their adjudication takes priority when they land.

**Surface: 2,042 lines, 13 files** — `README.md` (318), `run_acquisition.sh` (328),
`run_themefold.sh` (404), `reduce_chunk.pbs` (72), `status.sh` (100), `status_themefold.sh`
(164), `themefold_watchdog.sh` (105), `pack_parallel.sh` (42) + `pack_parallel.pbs` (34), and
`transfer/` — `README.md` (40), `pull_study2_ckpt.sh` (120), `pull_study2_par.sh` (153),
`verify_study2.sh` (162). The triage's 1,681 counted the shell code without the two READMEs.
**No test runs any of them.** `tests/audit/test_operator_script_duplication.py` (306) reads the
drivers as text, to gate their divergence (`243c593`); the Python contracts they depend on — exit
codes, resume points, `heal` — are pinned on the Python side, and those tests' docstrings name the
drivers, but no driver line executes under test. `pack_parallel.*` was touched in the
`scripts/mutation/` round and is included for completeness.

**Stake.** These scripts produced the committed Study-2 L1 and theme artifacts (the acquisition
pull and the theme fold, 2026-06/07), and the owner decided on 2026-09-23 that GDELT is re-fetched
once the whole review is done — through them. So a claim about how the existing L1 was made can be
`actual`, and a behavioural defect is `latent` for the re-fetch: this round is part of its
pre-flight. It carries three items reopened by the `streaming/` rounds: the reduce-exit-2 bound,
`click` usage errors exiting 2, and the watchdog's relaunch loop.

| lens | fires | why (computed at `b45e6f6`) |
|---|---|---|
| `review-commitments` | **yes** | the re-fetch's commitments reach the data through these drivers — the span, the streams (including the open E1 `s2-acq-04-translingual-stream`), and `s2-acq-05/06/07` — yet no structured registry field names any script: 0 of 115 entries in `symbols` / `exercised_by` / `wired_into` (the drivers appear only in prose, four mentions in three entries; corrected by round 1 — `implemented_by` / `composed_by` are not registry fields) |
| `review-claims` | yes | `README.md` sizes chunks, disk and runtime, and every script opens with a header of what it guarantees |
| `review-invariants` | yes | cursor and resume arithmetic, disk guards, exit-code handling, and the three reopened items |
| `review-seams` | yes | driver → `stage` / `reduce_staged` / `themes` CLI exit-code contracts, PBS environment, `rsync` → `verify` |
| `review-reuse` | yes | the two campaign drivers diverged five times before the sixth became a gate; `status.sh` / `status_themefold.sh` |
| `review-conformance` | **no** | no numerical method |
| `review-test-vacuity` | yes | one text-level gate over the drivers; whether it can fail |
| `review-linear` | yes | last |
| mutation harness | **no** | it mutates Python; the surface is shell. Each finding's perturbation check stands in |

**Closed after round 7 (linear), 2026-09-24:** the seven predicted lenses all fired and none else
did. **48 findings, 0 E1**, by round 4-8-8-6-6-8-8. The three reopened items were all closed: the
exit-2 bound, click usage errors, and the watchdog's relaunch loop. The rounds found their
predecessors' repairs, as on every serial surface:
- seams reopened round 3's staging-root binding (S1) and its exit record (S2);
- reuse found S5's code check wired at one producer (R5);
- linear found R5's refusal with no reader (L2).

The drivers now run under test: 69 cases, with a stubbed cluster whose Python shim refuses
anything it does not stub. Round 4's agent download from GDELT went through exactly that
pass-through. Write-up: `docs/hpc_drivers_review_2026-09-24.md`.

**CLOSED 2026-09-26: `study2/gdelt/acquisition/` chunk 2 — opened at `f6656e4`, preconditions computed before
spending** (at `97190a6`; chunk 1's round 8 touched no chunk-2 file and not the registry). Opened
while chunk 1's mutation campaign waits for Atlas — all eight of chunk 1's lenses are done (round 7
`97190a6`, round 8 `f6656e4`), and its 276-mutant campaign is built and pinned but unsubmitted,
the VPN being down. That close is recorded separately when the campaign lands.

**Surface: 2,729 lines** — `masterfilelist.py` (267) + `plan.py` (314) + `fetch.py` (162) +
`acquire.py` (480) + `__init__.py` (232) = 1,455 src, with `test_masterfilelist` (184) +
`test_plan` (467) + `test_fetch` (103) + `test_acquire` (520) = 1,274 tests. The opening estimate
was 2,623; chunk 1's rounds added the other 106 — `acquire.py` +7 and `masterfilelist.py` +14
(`_process_one`/`_run`, `iter_master_entries`/`_FILENAME_RE`) and their tests +59 and +26.
Those edits have had one lens each, plus chunk 1's round 8. Mirror coverage **4 of 5**;
`__init__` is covered by `tests/audit/test_lazy_export_rosters.py`.

**Stake — as chunk 1's, then revised.** This is the code that decided *which* slices the committed L1
holds and fetched them. At opening, the L1 was not to be regenerated, so `actual` was live. On
2026-09-23 the owner decided GDELT is re-fetched once the whole review is done
(`docs/study2_acquisition_diagnostics.md` 2026-09-23 §3). So every finding from here is also a
defect the re-fetch must not repeat, and the review is its pre-flight. That includes the one open
E1 this package already carries: the Translingual stream was never acquired, because
`MASTERFILELIST_URL` is the English list and `_FILENAME_RE` is anchored against the translation
infix (`s2-acq-04-translingual-stream`, absent; the acquisition decision is the owner's).

**Lens preconditions (chunk 2).**

| lens | fires | why (computed at `97190a6`, not predicted) |
|---|---|---|
| `review-commitments` | **yes, hard** | **No registry entry names a chunk-2 symbol** — 0 in `symbols`, `exercised_by` or `wired_into` for `masterfilelist`/`plan`/`fetch`/`acquire` (positive control, the same pattern over chunk 1's modules: **13**). Yet `masterfilelist` is the existence oracle behind the `missing`/`empty`/`fetched`/`error` distinction (`s2-p3`), `acquire` applies the web filter and the span, and `plan` sized the pull |
| `review-claims` | yes | every module has a `References` block and dated docstring claims; `plan.py` states dry-run sizes |
| `review-invariants` | yes | the master-list line parser, the retry/backoff loop and the plan arithmetic are degenerate-input surface |
| `review-seams` | yes | importers from outside the package, import statements only: `fetch` **3** (`streaming/run`, `stage`, `reduce_staged`), `masterfilelist` **2**, `plan` 0, `acquire` 0 (a CLI). Positive control: `schemas` **15**, the count the chunk-1 opening recorded |
| `review-reuse` | yes | `fetch.py` cites Study 1's `acquisition/download.py` as "the analogous retry policy"; and `acquire.py` and `streaming/run.py` both carry a `min_interval: float = 0.2` knob — only the second is bounds-checked (`run.py`'s L6 finiteness guard; `AcquisitionConfig(min_interval=nan)` is accepted, checked at open). Two producers, one guard: the recurring shape |
| `review-conformance` | **no** | computed: the `References` blocks cite the master-list *data file* URL, `proposal_study2.tex`, in-repo diagnostics and a Study-1 module — no published method or specification; the numerical-construct grep finds only `backoff_base * 2**attempt` and a GiB conversion (positive control: `families/base.py`, **48**). A document a surface *reads* is not a method it *implements*. Chunk 1 fired only because `schemas.py` transcribes two published codebooks; this chunk transcribes none, which puts it back in the composition-layer pattern of the five surfaces before chunk 1 |
| mutation harness | yes | on the cluster |
| `review-test-vacuity` | yes | four mirror test modules, 1,274 lines |
| `review-linear` | yes | last |

**7 lenses + the campaign.**

**Both `acquisition/` campaigns scored and adjudicated, 2026-09-25** (`docs/study2_acquisition_diagnostics.md`,
2026-09-25). Chunk 1 (`1011982`): 87.3 % recorded → **87.1 %** on evidenced records (three
kills were the environment's), **92.1 %** at HEAD after 12 gaps closed. Chunk 2 (`1011319`): 74.5 %
→ **82.5 %** at HEAD after 28 gaps closed, one of them a pacing test that could not fail. Both
chunks close when two re-runs land: the three environment kills (`1012154`) and chunk 2's 18
timeouts at a budget their selections fit (`1012173[]`).

**Both chunks CLOSED 2026-09-26** (`c168c7d`, `8c4804a`; `docs/study2_acquisition_diagnostics.md`,
2026-09-26). Chunk 2's eighteen timeouts all survived at 7,200 s and three more gaps were closed:
70.8 % at the campaign commit, **81.2 %** at HEAD. Chunk 1's three environment kills were killed at
HEAD: 87.2 % at the campaign commit, with two frozen-flag mutants undecided there, and **92.2 %** at
HEAD. *(Both headers read "OPEN" until 2026-10-08; nothing changed but the record.)*

**CLOSED 2026-09-26: `study2/gdelt/acquisition/` chunk 1 — opened at `c99d3fc`, preconditions computed before
spending.** Opened while `l2/` chunk 2's mutation campaign finished on Atlas (all eight of its
lenses were done); that chunk's close is recorded separately when the campaign lands.

**Surface: 4,589 lines**, not the 2,503 `review_coverage.tex` carries — 2,605 src + 1,984 tests,
so **two chunks**. The cut is taken from the package's own import graph, which is cleanly layered:
`schemas`, `timegrid`, `span` and `fetch` import nothing intra-package; `cache`, `masterfilelist`
and `parse` sit on `schemas`/`timegrid`; `plan` on `masterfilelist`; `acquire` and `__init__` on
everything.

- **Chunk 1 — what a slice is:** `schemas.py` (308) + `timegrid.py` (215) + `span.py` (60) +
  `parse.py` (273) + `cache.py` (315) = 1,171 src, with `test_schemas` (139) + `test_timegrid` (135)
  + `test_parse` (186) + `test_cache` (205) + the shared `synthetic.py` (129) = 794 tests.
  **≈ 1,965.** Under budget; coupling decides the cut, not balance.
- **Chunk 2 — which slices, and fetching them:** `masterfilelist` (253) + `plan` (314) + `fetch`
  (162) + `acquire` (473) + `__init__` (232) = 1,434 src, with 1,189 tests. **≈ 2,623.**
  `masterfilelist` goes with `plan` because together they are the "which slices" decision.

Mirror coverage is already good — **8 of 10 modules** — unlike `l2/` chunk 2's two of seven. None:
`__init__` (now covered by the parametrised export-roster gate) and `span.py`.

**Stake — `streaming/`'s profile, not `l2/`'s.** This code produced the L1 at
`/mnt/d/gcp-study2/study2_l1`, which **will not be regenerated** (the stream is a standing
do-not-re-run). So `actual` is live here: a defect in `schemas`' column manifest or `parse`'s row
handling is already in 20,220 partitions, and the question for each finding is whether it reached
them.

**Lens preconditions (chunk 1).**

| lens | fires | why (computed at `c99d3fc`, not predicted) |
|---|---|---|
| `review-commitments` | **yes, hard** | Only **two** registry entries touch the chunk — `s2-p2-l1-storage-format` (`cache.write_slice_table`, `slice_parquet_path`) and `s2-p9-web-filter-recorded-per-slice` (`cache.ManifestRow`, `schemas.MANIFEST_SCHEMA`). **No entry names `timegrid`, `span` or `parse`**, while `timegrid` implements `sec:data-binning`'s "900-second bin aligned to the UTC quarter-hour grid" and `span` the frozen analysed span |
| `review-claims` | yes | every module carries a `References` block and docstring claims; `schemas.py` transcribes two external codebooks |
| `review-invariants` | yes | the parser, the grid arithmetic and the manifest rows are all degenerate-input surface |
| `review-seams` | **yes, hard** | Importers from outside the package, **import statements only**: `schemas` **15**, `timegrid` **8**, `cache` **6**, `span` **5**, `parse` **2** — across `binning/`, `families/`, `l2/`, `streaming/` and `scripts/study2_l2_sample_validation.py`. `schemas` is the most widely consumed module in Study 2's pipeline |
| `review-reuse` | yes | `acquisition/timegrid.py` and `binning/grid.py` both do slice/bin arithmetic on one 900 s grid |
| `review-conformance` | **YES — first time in seven surfaces** | The numerical-construct grep is **0** on all five files (disjunct b fails). But `schemas.py` cites **GDELT-Event_Codebook-V2_0.pdf** and **GDELT-Global_Knowledge_Graph_Codebook-V2_1.pdf** — published external specifications whose column manifest it transcribes and `parse.py` applies — and **neither has a row in `test_provenance_audit.md` §12.1** (disjunct a holds). This is the shape of Study-1 `acquisition/` chunk 2, which fired on `basket_CSV_v2.html` (also absent from §12.1), and not of chunk 3, whose `registry.py` cited no external work. Both codebooks are in the repo at `docs/papers/`; raw GDELT CSV is not retained, and GDELT is not to be fetched, so byte-level format claims need synthetic bytes |
| mutation harness | yes | on the cluster, as for `l2/` |
| `review-test-vacuity` | yes | four mirror test modules and a shared synthetic generator — the fixture-saturation pattern's natural habitat |
| `review-linear` | yes | last |

**All eight fire.**

> **Two checks nearly came out vacuous while computing this table**, and both are recorded because
> they are the same error the `l2/` chunk-2 opening made. The first `References` grep used a
> pattern that did not fit this file layout and matched **nothing** — which would have read as "no
> citations; conformance does not fire". A looser grep found a `References` block in all five
> files. And the first importer count used a pattern that also matched docstring prose, and gave
> `parse` 5 importers; import statements alone give **2**. That is the mechanism behind the `l2/`
> chunk-2 opening's "nine `sweep/` and `clustering/` modules read the artifact's columns", which the
> seams lens measured as **two lines**. Compute the precondition with a positive control, or it is
> a prediction wearing a measurement's clothes.

**`study2/gdelt/l2/` chunk 2 — DONE 2026-09-13** (`load` + `__main__` + `geid_map` + `series` +
`novelty_column` + `__init__` + `report`, 1,745 lines at open → 3,563 at close; tests 403 → 1,833).
**7 lenses** — conformance's precondition failed at open and again when recomputed after round 4 —
**52 findings** annotated by id, **0 E1**; one mutation campaign on Atlas, 303 mutants, **170 of
302 valid killed (56.3 %) → 196 of 288 at HEAD (68.1 %)**, 21 gaps each replayed one mutant at a
time. Every module and the PBS driver now have a mirror test; when the round opened two of seven
did. Write-up: `docs/l2_chunk2_review_2026-09-13.md`.

> **In a serial round the late lenses find the early rounds' repairs.** 14 of 52 findings were in
> code this chunk wrote, distributed 0-4-0-1-1-·-3-5 by round: the last two lenses found 8. A
> fan-out would not have missed them — they did not yet exist — it would have *shipped* them,
> because in a fan-out no lens reads a fix. That is the strongest evidence yet for the 2026-09-07
> decision to run lenses one at a time.

> **The measuring instrument had the chunk's own defect.** The mutation harness took `ast`'s
> byte column offsets as string indices at both of its producers, so a file that did not parse
> was scored `killed` — both sides wrong in the same direction, so the check between them agreed.
> Measured across `src/gcpsig`: 25 of 10,440 mutants carried such a span. Fixed at both; earlier
> campaigns are bounded, not re-derived. **`scripts/mutation/` produces every kill rate this
> project quotes and has never had a review round.**

> **Replay every mutant a gap claims, not one per group.** Part 1 replayed 10 mutants for 14 gap
> verdicts; at the close one of the unreplayed four survived. And run an unmutated control before
> any replay: four false kills came from a scratch copy that could not run one test at all.

**Preconditions at open — `study2/gdelt/l2/` chunk 2, at `de3b97c`, computed before spending.**

**Surface: 1,745 lines** — `load.py` (264) + `__main__.py` (282) + `geid_map.py` (242) +
`series.py` (207) + `novelty_column.py` (154) + `__init__.py` (139) + `report.py` (54) = 1,342 src,
with `test_geid_map.py` (167) + `test_novelty_column.py` (236) = 403 tests. Half the budget, and
the shortfall *is* the finding to expect: **only two of the seven modules have a mirror test
module**, and `report.py` and `__init__.py` are named by **no test at all** (`grep -rl` over
`tests/`). `load.py`, `series.py` and `__main__.py` are reached only transitively — the first two
through chunk 1's fixtures, the third through two `CliRunner` cases that assert `exit_code == 0`.

**What these modules are.** Chunk 1 was the assembly core; this is everything around it: the loader
that reads the L1 tree, the roster the registry points at, the CLI the production job runs
(`scripts/hpc/l2/run_l2.pbs:108`), the column-add that carries Translation B, the array-backed geid
maps, the package's re-export table, and the reporter that prints the numbers a commitment
promises to report.

**Lens preconditions.**

| lens | fires | why (computed at `de3b97c`, not predicted) |
|---|---|---|
| `review-commitments` | **yes, hard** | Two registry entries land here with known holes. `s2-l2-04` names `report.py`'s three symbols and records that *no test file names any of them*. The Translation-B entry names `novelty_column.attach_novelty_column`, carries `wired_into: []`, and says the frozen S(b) measure is "built, tested and **UNCOMPOSED**" — retire it only when a production path computes S(b). `series.py` is the roster the registry audits against, and is where that axis "slipped" from |
| `review-claims` | yes | `series.py` carries 13 citation-bearing lines and cites the family freezes in `gcp3_exploratory_design_notes.md` §5–§13; `novelty_column.py` cites a 274-line frozen spec and a 461-line diagnostics; `geid_map.py` cites the ledger rows that priced the fold |
| `review-invariants` | yes | 10 `raise` sites across the seven files, plus the degenerate paths chunk 1 carried here: the loader returning an empty table where `_read_stream` raises, and out-of-window present bins |
| `review-seams` | **yes, hard** | Both directions are live. Upstream: `load.py` reads the L1 tree, `novelty_column.py` reads theme artifacts someone else computed. Downstream: 9 `sweep/` and `clustering/` modules read the artifact's `sal_` / `state_` columns, `scripts/study2_l2_sample_validation.py` imports `load_l1_tables`, `render_summary` and `series_state_counts`, and `run_l2.pbs` drives `__main__` |
| `review-reuse` | yes | `geid_map.py` and `families/intern.py` are the same move twice (the latter's docstring says so); `load.py`'s `STREAM_COLUMNS` against `chunked.py`'s `_CHUNK_COLUMNS`; `__init__.py`'s re-export table against the modules it re-exports |
| `review-conformance` | **no** | Computed: the three `References` sections cite **in-repo documents** (`study2_l2_diagnostics.md`, the family freezes, the Translation-B spec), not a published method; the only numerical constructs are `argsort` / `searchsorted` / `diff` plumbing in `geid_map.py`; and the only constants defined are ids, a stream map and `NULL_CODE = -1`. **Fifth surface in a row**, and the same reason each time — a composition layer implements no method |
| mutation harness | yes | and its `no_tests` verdicts are the point here, not its kill rate |
| `review-test-vacuity` | yes | with `s2-l2-04`'s own honest limit as its first input: every number that commitment promises to report is reached by two CLI tests and asserted by none |
| `review-linear` | yes | last |

**Carried into this chunk by chunk 1's eight rounds** — each already measured, none re-derivable for
free: S6 provenance forwarding and its readers; whole-load conservation; the loader's empty-table
asymmetry; out-of-window present bins labelled `undefined_present` on both producers;
`--exclude-series` ignoring unknown ids; `GeidMap.get(None)` raising where the dict path returned
`None`; `report.py` untested and dropping an out-of-vocabulary status from its totals; the novelty
checkpoint's code identity and its `.part` debris (~10.8 GB each); and three fixtures whose
`n_records` disagree with what they write (the golden corpus's 3,334 bins included — fixing that
one is a ledgered regeneration).

**Stake.** Same shape as chunk 1: `l2.parquet` is owed a regeneration, so findings here are
`latent` and that is the whole stake, not a discount. Two differences. The CLI is the *production
entry point* for that regeneration, and `report.py` is the only thing that describes the result to
the operator — so a `record`-class defect here reaches a human decision rather than a document.

**Surface: 4,858 lines** (2,904 src + 1,954 tests), ~39 % over the ceiling → two chunks, split
by coupling rather than by size:

* **Chunk 1 — the assembly core and the gate between its two implementations.**
  `chunked.py` (1,160) + `assemble.py` (288) + `schema.py` (144) = 1,592 src, with
  `test_chunked.py` (686) + `test_assemble.py` (436) + `test_schema.py` (75) +
  `test_golden_reference.py` (354) = 1,551 tests. **Total 3,143 — at budget.** The cut is
  where it is because `assemble_l2` and `assemble_l2_chunked` are *deliberately* two
  implementations of one output, guarded by 12 equivalence tests and a frozen digest gate;
  reviewing either alone would review half a contract.
* **Chunk 2 — the loaders, the series roster, the CLI.** `load.py` (260) + `__main__.py` (256)
  + `geid_map.py` (242) + `series.py` (207) + `novelty_column.py` (154) + `__init__.py` (139)
  + `report.py` (54) = 1,312 src, with only `test_novelty_column.py` (236) +
  `test_geid_map.py` (167) = 403 tests. **Total 1,715 — under budget**, and carrying the fact
  below.

**Four modules have no mirror test at all: `__main__.py`, `load.py`, `report.py`, `series.py`
— 777 lines.** `series.py` is the 20-series roster the commitment registry references
(`registry:371`), and the registry already records one series that *"slipped: it does not
appear in `l2/series.py`'s 20-series roster"* (`registry:975`).

**Stakes are higher than `streaming/`'s, and differently shaped.** `streaming/` produced L1,
an intermediate. `l2/` produced **`l2.parquet` — 389,856 rows × 49 columns, 54.8 MB, md5
`aecf5fcda7beba6451054f71147b2235`** — which *is* the analysis input for the whole Study-2
sweep. Every salience series the sweep reads is a column in it. So `actual` is not merely live
here: a defect in a column is a defect in an input to a reported number.

**Lens preconditions.**

| lens | fires | why |
|---|---|---|
| `review-commitments` | **yes, hard** | **One** registry entry names an `l2` symbol (`novelty_column.attach_novelty_column`). `chunked.py`, `assemble.py`, `schema.py`, `series.py`, `geid_map.py`, `load.py` have **zero** — the same state that made this lens return six E1s on `streaming/` chunk 2 |
| `review-claims` | yes | 16 dated entries in `study2_l2_diagnostics.md`; 5 rows in `optimization_ledger.md` each carrying a claim class and an evidence scale; a golden-reference docstring that makes unusually specific falsifiable claims |
| `review-invariants` | yes | four recorded OOMs, a checkpoint format, an accumulator |
| `review-seams` | yes | `l2` consumes `bin_status`, the L1 manifest, the geid maps and the theme artifacts, and produces the sweep's input |
| `review-reuse` | yes, **inverted** | the duplication is *deliberate and guarded*. The question is not whether to remove it but whether the guard is sufficient — and the golden-reference docstring already names two regressions it cannot see |
| `review-conformance` | **no** | computed, not predicted: all six post-transforms *delegate* to `families/` (`trailing_robust_z`, `strata_of_bins`, `velocity_from_substrate`, …); `geid_map.py`'s numpy hits are typing and array plumbing; and `l2` defines no statistical constant of its own — only `NULL_CODE` and `_CHECKPOINT_FORMAT`. **Fourth surface in a row.** The pattern is now clear enough to state: the *composition* layers (`acquisition/`, `streaming/`, `l2/`) implement no method, and the *method* layers (`families/`, `paths/`, `mmd/`, `sweep/`) do. Predict from that, then still compute it |
| mutation harness | yes | |
| `review-test-vacuity` | yes | and it starts with a gift: `test_golden_reference.py`'s docstring names what the gate cannot see |
| `review-linear` | yes | last |

**Ledgers that have already adjudicated something here — all five named in every brief.**
`docs/optimization_ledger.md` **rows 1, 2, 3, 6, 7** (chunked L2 assembly; `gkg_breadth`
aggregate rework; the accumulate/checkpoint/finalize split; the array-backed name interner;
`_finalize_reach` stays int32) — each a *measured* change to code computing pre-committed
quantities, with a claim class and the scale its evidence was gathered at. The `mmd/` round
spent 2 of 14 findings re-deriving work already priced and declined in that file; this surface
has five chances to repeat that. Also `docs/study2_l2_diagnostics.md` (16 dated entries,
including four OOMs), `docs/commitment_registry.yaml`, `docs/amendments.md`,
`docs/freeze_provenance.md`.

**`study2/gdelt/l2/` chunk 1 — DONE 2026-09-12** (`chunked.py` + `assemble.py` + `schema.py` with
their four test files, 3,143 lines at open → 5,079 at close; the test half nearly doubled).
**7 lenses, not 8** — conformance's precondition computed and failed for the fourth surface in a
row. **46 findings** annotated by id, **1 E1**; one mutation campaign, 280 mutants, 61.2 % → 77.7 %
with all 46 closed gaps verified one mutant at a time. Registry `l2` symbols **0 → 5**. Write-up:
`docs/l2_chunk1_review_2026-09-12.md`.

> **The stake profile inverts `streaming/`'s, and it changes what `latent` means.** That surface
> produced an L1 that exists and will not be rebuilt, so `actual` was live and four findings landed
> in it. `l2.parquet` is **already owed a regeneration** (it predates the 2026-08-04
> anniversary-filter fix), so **no finding moved a number in the artifact** and every one decides
> whether the rebuild can be wrong *silently*. When the next artifact is owed rather than frozen,
> `latent` is not a discount — it is the whole stake.

> **Both recurring patterns fired again, and the second one fired on a twin three rounds apart.**
> A rule wired at two producers and pinned at one: six times, including the CLI defect fixed at one
> of its two sites in August. A fixture that saturates a conjunct: five times — and the last was
> the *GKG half* of the same anniversary filter whose *mentions* half had been fixed, for exactly
> this reason, in August. **When a fix plants data to un-saturate a fixture, enumerate the other
> halves of the rule it serves** — the round-8 finding was one grep away from round 4's.

> **Two instruments, no overlap, both paid.** The mutation harness measured 46 source-side gaps
> that no reading lens had named; the vacuity lens found 8 tests that could not fail, which no
> source mutation can reveal. The harness also cannot see a saturated fixture, and three of this
> chunk's five saturation findings came from lenses.

**`study2/gdelt/streaming/` chunk 2 — DONE 2026-09-11** (`run.py` + `stage.py` + `themes.py` +
`__init__` + `__main__`, 4,637 lines src+tests at open → 6,056 at close, plus a 306-line CI
gate over the operator scripts). **7 lenses, not 8** — conformance's precondition computed and
failed again. **≥57 findings**, 45 annotated by id; one mutation campaign, 470 mutants,
53.2 % → 54.0 %. Registry `streaming.` symbols 6 → 10. Write-up:
`docs/streaming_chunk2_review_2026-09-11.md`. **`streaming/` is closed: both chunks, 14 lenses,
2 campaigns, ≥106 findings, 0 → 10 registered commitments.**

> **Two defect patterns recurred often enough to be worth checking for directly.** They are
> the transferable result of this surface, more than any individual finding.
>
> **"A rule wired at two producers, pinned at one" — five times in one chunk.** `web_only` set
> at two `run.py` sites and tested at neither; `n_malformed` dropped by both reducers; the
> `in-span and selected-stream` conjunct unpinned at both filter sites; `own = session is None`
> untested in both `stage_range` and `stream_range`; and `_RateGate` honoured by the threaded
> path and not the process pool. **In three of the five, fixing one producer and re-running the
> perturbation found the second still alive.** The count of call sites is not the count of
> covered call sites; perturb each separately.
>
> **"A fixture that saturates a conjunct" — four times.** One bad GCAM token per record, one
> broken field per record, one field per record, and fewer units than workers — in that last
> case the staging pool's refill line had *never executed*, because every fixture has ≤6 units
> against 8 default workers. The test was written for the branch and the fixture made the
> branch unreachable. **The mutation harness cannot see this family**: `generate.py`'s
> `visit_BoolOp` flips `and`↔`or` and never *drops* a conjunct. Measured — re-running all 219
> survivors after the vacuity fixes produced exactly **one** additional kill, so the two
> instruments cover genuinely different populations and both are worth running.

> **A gate over shell is worth more than another fix, and it needs its own power-check.** The
> two campaign drivers are ~118 near-identical lines that had diverged **five** times, each
> time because a measured fix landed in one and not the other, each time caught by a review
> round rather than a check — and **no test in the repository opened any operator script**. The
> gate that closed that took **three rounds of strengthening, every one found by perturbing the
> gate itself**: a presence test on a guard's *name* passed with the guard deleted (twice); a
> presence test on a placeholder string passed with the guard deleted *because the comment
> explaining the fix contains that placeholder*; and every pattern was matched against raw file
> text, so `# `-prefixing a line preserved the substring — the comment-stripper that fixes it
> had been written and never called. **Re-introduce every historical instance of the defect
> class and confirm the gate catches each**, or the gate is decoration.

> **Prose written to explain a fix defeated a test of that fix four times in one chunk.** A
> `<YOUR_PROJECT_CODE>` placeholder quoted in a comment; a `theme_bundles` label mentioned in a
> corrected summary line; and two earlier instances in chunk 1. When a test searches for a
> string, search for the *construct* — an expression, a marker with its delimiters — not a word
> that explanatory text is likely to contain.

**OPEN: `study2/gdelt/streaming/` chunk 1** — at `0b6e4a4`. The largest unreviewed surface
(3,982 src lines), and it produced the L1 every downstream Study-2 artifact rests on.

Chunk 1 is **the files that determine the L1 bytes**, not a file-order slice — a defect on the
output side corrupts the artifact, where one on the fetch/orchestration side costs a re-run:

| file | src | mirrored test | lines |
|---|---|---|---|
| `l1.py` — the frozen per-record schema and its builder | 361 | `test_l1.py` | 259 |
| `reduce_staged.py` — the reducer that produced the committed L1 | 1,005 | `test_reduce_staged.py` + `test_reduce_themed.py` | 800 |
| `manifest.py` — the sharded slice manifest | 233 | `test_manifest.py` | 178 |
| `atomicio.py` — crash-safe atomic parquet writes | 83 | (covered via the above) | — |
| | **1,682** | | **1,237** |

Chunk 2 is `run.py` (1,092), `stage.py` (655), `themes.py` (435), `__init__.py`, `__main__.py`
with their tests — 3,783 lines, so it may need splitting again.

> **The stake profile is inverted from `acquisition/`, and every brief must say so.** There the
> GCP archive has 404'd since 2026-05-06, so no Phase-1 result exists and essentially every
> finding was `latent`. Here the output **already exists and will not be regenerated**:
> `docs/study2_acquisition_diagnostics.md` records the terminal L1 as full-span
> (2015-02-19 → 2026-04-03), "verified byte-faithful against the cluster", closing the
> acquisition — and the operator instruction is **do not re-run the stream**. So a finding that
> changes L1 bytes is **`actual`**, not latent: the artifact on disk is already wrong and the
> 389,856-bin L2 was built from it. `actual` has been nearly empty on every surface so far; on
> this one it is the default for anything touching the emitted schema or values.

**Preconditions, computed at `0b6e4a4` before spending anything:**

| # | lens | precondition | result |
|---|---|---|---|
| 1 | commitments | binding doc names the surface | **FIRES** — but not via `proposal_study2.tex`, which never names this layer (7 grep hits, all incidental; `streaming`/`reduce-only`/`L1 cache`/`slice manifest` occur zero times). The binding document is **`docs/study2_gkg_projection_spec.md`**, marked *FROZEN, pre-RNG*, whose §1 declares L1 "**Defined by: this spec**", §5 fixes format (Parquet/zstd, partition by slice-date) and §6 is a *Frozen decisions ledger*. **Zero registry entries name any `streaming.` symbol** — the fourth surface in a row to open at zero. |
| 2 | claims | always | fires |
| 3 | invariants | always | fires |
| 4 | seams | always | fires — and `reduce_staged.py` imports from `streaming.run` and `streaming.stage`, both in **chunk 2**, so the cross-chunk seam is live from round 4 |
| 5 | reuse | a helper/constant also defined elsewhere | **FIRES** — AST *definition* walk (module level only): `_parse_utc` defined **5×** (`run`, `stage`, `reduce_staged`, `themes`, `acquisition/acquire`), `DEFAULT_SUMMARY_PATH` **3×**. `main` is 6× but is a per-module CLI entry point and is conventional, not a finding. |
| 6 | conformance | cites a paper absent from §12.1, **or** uncited numerical method code | **DOES NOT FIRE** — all three `References` blocks cite internal documents only (`study2_gkg_projection_spec.md`, `study2_acquisition_diagnostics.md`, `gcp3_exploratory_design_notes.md`, sibling modules), and the numerical-construct grep returns **0** on all four files. Same shape as `acquisition/` chunk 3; recorded, not stretched. |
| 7 | vacuity | always, after the harness | fires |
| 8 | linear | always, last | fires |

Then `l2/`, `clustering/`,
`study2/gdelt/anomaly/`, and `controls/runners/` (8,588 lines, five chunks — the biggest
remaining, and it gates Phases 3–5).

A surface's *name* is not its protocol weight — `alternatives/` was amber-adjacent and red for
months while holding §6.9.4, one of five **primary** battery tests, and that cost a wrong
adjudication on 2026-08-27 before the protocol was checked.

### Why review branches were retired, 2026-09-07

`scripts/prepare_review_branch.py` built a branch backwards from a base commit so that the diff
*was* the surface. It is kept — a genuine subset review, e.g. one leaving the machine, still
wants it — but it is out of the default pipeline, for two reasons.

**Its closure was resolved against the wrong tree since inception.** `gcpsig` is installed
editable and its `.pth` hard-codes the original source tree, so the script's import and
collection probes answered from the developer's main checkout and reported the closure complete
for modules the branch did not carry. Only the mypy probe was honest, because it takes paths
rather than imports — so the single symptom was "type-check closure did not converge", which
reads as a mypy quirk. Building `alternatives/` in a clean worktree exposed it: the script
announced a resolved closure and the branch then failed on `gcpsig.paths.features` the moment
`PYTHONPATH` pointed at its own `src`. Branches built before that date may not import on their
own, and nobody noticed because a reviewer in the main checkout had the same editable install.

**And the honest closure is most of the codebase.** With the probes corrected, `alternatives/`
pulls in the aggregator, `power_sweep`, `network/phase5` and `supervised/test_a`. Branches
looked tidy because the resolution was fake.

Almost every check the script performs — faithful-subset diff, stale-file reconciliation,
data-ref checks, config forwarding, closure resolution, secret scan — exists to make a *subset*
safe to review. **Reviewing `main` directly makes all of it unnecessary**, and eliminates the
hazard the script was written for: a finding true on the branch and false on `main` becomes
impossible. Nothing depended on the branches (`.github/workflows/gates.yml` only *excluded*
them).

Generalisation worth keeping, since this is the third instrument here found reporting success
while measuring nothing (after a stale `.pyc` and two mutation shards sharing a working copy —
`docs/testing_instructions.md` §6): **when an instrument's result looks clean, ask what it would
have said had it been measuring nothing at all.**

## 2. The roster, in order, and the precondition each must pass

Compute every precondition **before** spending anything. All are free. *Since 2026-12-07*
(§"Parallel rounds"), **wave 1** is rows 1–6, launched together on S0. **Wave 2** is row 6b and
row 7 together on S1, then row 8 alone on S2. The order column still says which fixes land first,
and why each lens reads what it reads. From 2026-09-07 until then the rows ran one at a time, in
this order (§"Why one at a time"). *Since 2026-12-08* (§"Reduced roster"), wave 1 is a
protocol lens (rows 1 and 2's binding-text half) and a behaviour lens (rows 3 and 4, with row 5's
leads), with row 6 only for a method not yet checked. Rows 6b, 7 and 8 are not run.

| # | agent | precondition | why it sits here |
|---|---|---|---|
| 1 | `review-commitments` | `pre_registration.md` headings name the surface's module | E1 first — protocol fixes ripple into code, so everything after reads the amended protocol |
| 2 | `review-claims` | always — the largest class | mostly record and docstring fixes that later agents should not re-find |
| 3 | `review-invariants` | always | the E3 lens, on code, before the code is read line by line |
| 4 | `review-seams` | always | cross-file contracts, once the surface's own invariants are settled |
| 5 | `review-reuse` | the chunk contains a helper, constant or derivation that also exists elsewhere | duplication and divergence |
| 6 | `review-conformance` | the surface cites a paper absent from `test_provenance_audit.md` §12.1, **or** has uncited numerical method code | when it fires |
| — | mutation harness | once per surface, **after** the code fixes have landed. *Since 2026-12-07:* started at S0 alongside wave 1, then re-run on the functions the fixes touched | the expensive instrument; its result is stable until the surface changes |
| 6b | `review-fix-diff` | wave 2, always, once wave 1's fixes have merged (added 2026-12-07) | reads only `git diff S0..S1` and what depends on it, through lenses 1–6's checklists: the class serial order existed to catch |
| 7 | `review-test-vacuity` | always, but **after** the mutation harness | its own brief scopes it to what the harness structurally cannot reach |
| 8 | `review-linear` | always | **last** — it reads every fix the round made |

### The E3 gap, and who owns it now

Until 2026-09-07 the roster had a hole. Mapping the lenses onto `docs/finding_taxonomy.md`:
`review-claims` → E5/E4, `review-commitments` → E1/E2, `review-conformance` → E2,
`review-test-vacuity` → E4 (test side), the mutation harness → E4 (source side). **Nothing owned
E3 Robustness** — "code implements the protocol correctly on the intended path, misbehaves
outside it". Every E3 in this project's record came from the generic pass, which is why this
document previously called that pass *supplement, not replace*:

> It owns a class no lens covers: boundary and invariant defects — a guard reading a quantity
> computed at a different pipeline stage than the invariant it protects (`egg_ids` computed
> before a reindex, `valid_mask` after). That was 3 of 15 findings, 20% of the yield.

`review-invariants` now owns that class, and `review-linear` and `review-seams` own the other
angles the generic pass supplied. The gap is closed **by assertion, not yet by measurement** —
see §6's calibration rule.

### The generic pass is retired from the round, not from the record

`/code-review max` no longer runs per round. It remains the highest-yield instrument in this
project's history and that should be held in mind rather than forgotten: across five rounds it
produced **49 findings and 11 that would have changed a reported number**, against 4 from every
other instrument combined.

> *Both figures are unsourced (marked 2026-09-09).* The retro-census
> (`docs/finding_consequence_census_2026-09-09.md`) tried to re-derive them and **could not**: no
> document in the repository enumerates a 49-finding generic-pass total, the per-finding records
> that would support "11" do not exist for the rounds in question, and **"4 from every other
> instrument combined" has no source at all** — it is contradicted by the lens rounds' own
> write-ups, which name more than four number-movers between them. Read the paragraph's *claim*
> — the generic pass was high-yield and its yield is a lower bound — as standing on the `mmd/`
> and `scripts/` evidence cited around it, and the two counts as unsupported. Same treatment as
> the `paths/` "2 of 15" figure below. On `mmd/` it ran *after* the mutation harness and both lenses had
closed everything and still returned "14 findings; 12 real". Both of its recorded runs were also
capacity-crippled — the `scripts/` round lost all ten finder agents to a session limit and its 15
findings are the orchestrator's own passes — so its yield is a **lower bound**.

That last fact is the reason §4's orchestrator pass is now explicit: a large share of the generic
pass's value was the orchestrating reader, not the fan-out.

### Two lenses were on probation; one is off it

`review-test-vacuity` had recorded **0 findings** in its one run, and `review-conformance` has
never fired. Neither was evidence of uselessness — vacuity ran after the harness had already taken
19 gaps, and conformance has a genuine precondition.

**Vacuity's probation ended on 2026-09-08.** On `audit/` it returned **7 findings, all verified by
perturbation**, and four of them were tests written *earlier in the same round*, including one
whose assertion was empty for every possible input. It found what nothing else could: the mutation
harness perturbs source and asks whether a test notices, and never asks whether an assertion is
capable of being false. Keep it, and keep it after the harness — its precondition is right.

**`review-conformance` stays on probation**, still never fired — but the clock was being measured
in the wrong unit and is now measured in the right one.

The rule here read *"retire it if it has not fired after three more surfaces"* until 2026-09-08.
A surface **count** is the wrong trigger for a lens whose precondition is a surface **property**:
it fires only where code implements a *published* method, and its stated primary target is
**uncited** method use, which `docs/test_provenance_audit.md` §12.3 declares outside its own reach.
Measured across all nine unreviewed surfaces — functions using a statistical or numerical
construct, split by whether their docstring carries a `References` block:

| surface | uncited method-shaped functions |
|---|---|
| `study2/gdelt/streaming/` | **0** |
| `study2/gdelt/acquisition/` | **0** |
| `study2/gdelt/l2/` | 4 |
| `study2/gdelt/clustering/` | 2 |
| `study2/gdelt/anomaly/` | 7 |
| `network/` | 5 |
| `acquisition/` | 8 |
| `controls/` | 9 |
| `controls/runners/` | 32 |

(A heuristic, so these are upper bounds — it flags functions that *use* a statistical construct,
not only those implementing a published method.) The next three surfaces in the queue were
`streaming/` (0), `l2/` and `clustering/`, so the old rule would have retired the lens
**immediately before** the surfaces where it most clearly earns its keep. Three checked by hand:

- `network/statistics.py::participation_ratio` — `(tr M)² / tr(M²)`, the inverse participation
  ratio from the localisation / random-matrix literature, with no `References`. Exactly the
  stated target.
- `acquisition/validate.py::_recipe_1_chi2` — implements the GCP's **own published** analysis
  recipes. Conformance-critical: the Phase-1 gate is reproducing GCP's published Z = 7.31, so a
  misread recipe fails that gate for a reason no internal test can name.

  > **Corrected 2026-09-08, before the `acquisition/` round spent a lens on it.** This line read
  > "…and cites none of them" from the `audit/` round close until the `acquisition/` preconditions
  > were computed. It is **false**: `validate.py`'s module docstring cites
  > `https://global-mind.org/recipe.html` for recipes #1, #1.5, #2 and #3, plus
  > `phase1_acquisition_spec.md` §9 and `phase1_diagnostics.md`. Measured across the whole
  > surface — **every** module in `acquisition/` cites `global-mind.org` at module level, and
  > **zero** of its 70 functions carry a function-level `References` block. The heuristic behind
  > the "8 uncited method-shaped functions" figure counted function-level blocks only, so it
  > read a *placement* convention as an *absence* of citation. `network/` was the genuine case:
  > there the module blocks cited only our own protocol documents and no external literature at
  > all.
  >
  > **The precondition still fires, on the other clause and more cleanly.**
  > `global-mind.org/recipe.html` is **absent from `docs/test_provenance_audit.md` §12.1**, whose
  > table covers only the signature/MMD methods (Gretton, Morrill, Künsch) and internal
  > pre-registration items. So the surface cites a source no conformance audit has ever checked
  > it against — which is what the first clause of the precondition is for, and a stronger
  > trigger than a missing citation would have been.
- `controls/calibration_utils.py::autocorrelation_block_length` — weaker, and a good example of
  the boundary. It cites §9.3, a *protocol* rule, so code-against-protocol is `review-claims`'
  job; it becomes conformance's only if §9.3's rule was itself drawn from the block-bootstrap
  literature without saying so. *(The function was retired at `c71ffff`, 2026-09-26. The boundary
  it shows stands; it no longer exists to be read.)*

**The trigger is now the property, not the count: retire `review-conformance` when a round has run
on a surface carrying uncited method-shaped code and it still finds nothing.** `network/` and
`acquisition/` are that test, and `network/` was scheduled next for exactly this reason (§1).

#### It fired, on 2026-09-08, and it stays

`network/` was scheduled ahead of five larger surfaces solely to settle this, and the result is
**not** null: five findings, of which one is an E1. The lens is off probation in the sense that
matters — it has now demonstrated yield — and the property-based trigger is vindicated, because
the old count-based rule would have retired it on `streaming/`, `l2/` and `clustering/`, which
carry 0, 4 and 2 uncited method-shaped functions between them.

What it found is the exact shape `docs/test_provenance_audit.md` §12.3 declares outside its own
reach: **a numerical construction, implemented without citation, whose validation was run only in
the regime where its defect is invisible.** §6.7 calls D⁽²⁾ a cross-egg *correlation*; under
missingness the implementation is available-case estimation with marginal denominators, so it
returns a correlation multiplied by the coverage — measured ratio `0.9498 / 0.8498 / 0.7000` at
`c = 0.95 / 0.85 / 0.70`. Two arms carrying identical true coupling and a coverage imbalance
inside §4.5's own ±0.10 separate at **5.6 sd**. It was reachable only by naming the alternative
convention — and the project had already frozen that convention itself, for the other study.

Also: **zero of twenty functions** on the surface carried a `References` block, and all eight
PDFs in `docs/papers/` return zero hits for every construct in it. That is the state a
conformance lens exists to detect, and no other lens looks for it.

**Keep it, and keep its precondition.** Its cost is that it fires rarely — six surfaces went by
before this one — but it fired on the first surface chosen *because* the precondition held, which
is what the precondition is for. Schedule it by the property, not the queue.

### The brief template

Every agent gets the same shape. Filling it is the orchestrator's job and it is where a round is
won or lost — two of the `mmd/` round's fourteen findings were wasted purely because the brief
omitted a ledger.

```
Repo, branch `main` @ <sha>.  Use `.venv/bin/python`.
<Any uncommitted work from another session, named, and declared out of scope.>

SURFACE — read all of these, every line:
  <explicit file list with line counts>          <-- ~3,000-3,500 lines src+tests

CUT LIST — do not report findings in: <dirs>. Read them to understand the surface.

ALREADY CLOSED — re-reporting any of these wastes your budget:
  <every finding closed earlier in THIS round, one line each>
  <plus: the surface's prior write-ups, by path>
  <plus: the mutation campaign's adjudicated-equivalent survivors, if it has run>

LEDGERS THAT HAVE ALREADY ADJUDICATED THIS SURFACE:
  <optimization_ledger.md, the relevant *_diagnostics.md, amendments entries>

RULES: verify by execution; an exception's TYPE is behaviour, its message text is not;
`Dependents checked:` with full output on any deletion; cap 8; cut list mandatory.
```

Two operational gotchas, both cheap to hit and expensive to miss:

- **A newly written agent is not available until the session reloads.** The roster is read once
  at session start, so an agent added mid-session cannot be launched by name. Workaround that
  costs nothing: launch a general-purpose agent whose first instruction is to read
  `.claude/agents/<name>.md` and treat the body as binding. The brief is the agent; the
  registration is only a convenience.
- **If an agent reviews any checkout that is not the primary one, it must set `PYTHONPATH`.**
  `gcpsig` is installed editable and the `.pth` hard-codes the primary tree, so a worktree at an
  older commit silently imports the *current* code — the agent then measures the wrong source
  and reports confidently about it. Put the provenance check in the brief and make it the
  agent's first action:

  ```
  cd <worktree> && PYTHONPATH=<worktree>/src ./.venv/bin/python \
      -c "import gcpsig; print(gcpsig.__file__)"    # must contain <worktree>
  ```

  This is the same defect that made review branches worth retiring (§1), reappearing wherever a
  second checkout exists. It applies to `pytest` too.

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
  works here — its round 2 had predictions wrong 8 of 12, which was the informative result
  (recounted 2026-09-23; it read 7 of 12).
- **Before accepting any "remove this" proposal, check what defends the current behaviour.**

### A correct finding can imply a wrong fix — measure the remedy, not just the defect

`Dependents checked:` catches a proposal that would break something. It does not catch a
proposal that is simply the wrong repair for a real defect, and the `audit/` round produced two
of those. Both were found by running the remedy before adopting it, and in both cases the
obvious remedy was the one a reviewer would have reached for first.

- **Duplication does not always want unification.** `AmendmentEntry.sections_field` and
  `measurements_field` were byte-identical twelve-line copies differing only in a terminator,
  and they had drifted twice in one day — round 2 gave one a second terminator, round 3 gave
  the other a *broader* one, and the docstring asserting parity was false in one direction and
  then the other. The obvious fix is one shared rule. **Measured first, and it is wrong both
  ways:** the broad terminator on the sections side makes the live `2026-08-24 (second entry)`
  fail the document gate, because its disclosure genuinely lives in a
  ``**Cascade — `proposal_v2.tex` §5.1:**`` continuation marker; the narrow one on the
  measurements side reopens the defect round 3 had just closed, because `_NO_MEASUREMENTS`
  matches a bare `none` and any adjacent field can then discharge it. So the *mechanism* is
  shared (`gcpsig.audit._text.field_text`) and the terminator stayed a **parameter**, with both
  constraints pinned by a test so a later reader cannot unify them by tidiness. The general
  rule: when a reuse finding proposes collapsing two things, run each side's policy against the
  other's inputs before collapsing. A shared *rule* and a shared *mechanism* are different
  claims, and only one of them was true here.

### A remedy measured only where the defect lived has been tested on one input model

The `audit/` round's rule above — *measure the remedy, not just the defect* — is necessary and
was **not sufficient**. The `network/` round measured every remedy it shipped, and still shipped
two that were wrong, one level apart, in the same way:

- Round 3 diagnosed a coverage contamination under **shared whole-second gaps**, and measured its
  fix there. Round 4 found the fix collapses under **per-egg gaps**: retention is `cᴺ`, so at
  N = 65 it kept 6 of 900 seconds and returned a *larger* artefact than the defect it replaced.
- Round 4 corrected it and measured the correction on **null data**. Round 6 found the estimator
  distorts under the **alternative**: two arms with identical true coupling separate at 5.6 sd.

Each correction repeated the structure of the error it was correcting. In both cases the
disconfirming evidence was already in the repository — `clean.py`'s rotten-mask periods are
per-egg, and round 3's own per-cell-missingness control was recorded in the same diagnostics
section. It was read as *"per-egg gaps are harmless"* rather than as *"per-egg gaps are the shape
the remedy will meet"*.

**The rule: when a remedy targets a mechanism, enumerate the input models the *producer* can
emit, and measure there before adopting — ask the producer, not the defect.** The defect shows
you one input model, and it is the one you are already thinking about. `review-seams` is the lens
that asks producer questions, which is why it found the first of these and not the lens that
wrote the fix.

### Measure the fork — simulation is free, and the algebra is not enough

*Standing instruction, 2026-09-08.* When a round surfaces a **forking path** — two defensible
implementations, two estimator conventions, two remedies for one defect — **run the simulation.
As much of it as the decision needs.** Escalate to Atlas HPC when local compute is too slow
(`scripts/hpc/`; over-request walltime, size memory to measured + ~50%; submit and record the
job id rather than arming a poller). **If the VPN is down, stop and ask** — do not route around
it. A decision here rests on **both** solid mathematics **and** measurement; neither alone.

This is not a counsel of thoroughness for its own sake. On `network/` the measurement repeatedly
**overturned the reading a competent reviewer would have reached from the algebra**:

- §6.7's clause reads as an exact-*set* preference, so the obvious guard is on the set. Measured
  first: disjoint egg ids at equal `N` return a **bit-identical** p-value. The guard belongs on
  the count, and a set guard would have refused contrasts provably unaffected.
- "Compute D⁽²⁾ over valid seconds only" removes D⁽²⁾'s contamination entirely (191 sd → 0.07)
  and moves the spectral summaries by **nothing** (11.76 → 11.79) — one is an imputation
  artefact, the other a `T_eff` bias. The algebra alone does not separate them.
- A noise-floor control (`d` = 0.08–0.30 between two *identical* cells) turned apparent signal at
  small imbalances into noise, and moved the recorded onset threshold by ~5×.

**Always run the null cell beside the signal cell.** A separation you cannot compare against "no
effect at all" is not a measurement, and this round nearly quoted three that were noise.

**The boundary, which does not move.** This licenses deciding **implementation** forks by
measurement. It does **not** license moving a pre-registered cut: measuring a cut and re-cutting
it are two acts, and the second is separately dated and argued in `docs/amendments.md`
(`CLAUDE.md`'s do-not list). This round stopped and escalated twice on exactly that line — the
spectral coverage tolerance and the D⁽²⁾ estimator convention are both filed `absent` and
deferred to §9 rather than chosen from synthetic data. Any run that **steers** a decision goes
in a dated `docs/*_diagnostics.md` section with its honest caveat.

- **An exemption frees something; find out what, and pin it separately.** Three modules were
  adjudicated EXEMPT from the B ≥ 10,000 floor gate on 2026-09-08, correctly — they are control
  and calibration machinery feeding an aggregate, not code that reports a verdict. But two of
  them (`uniformity`, `power_sweep`) were *already* running at `B = 10_000` with nothing
  enforcing it, and §9.1's recorded calibration is logged at that value. Declaring the guard
  inapplicable would have left the default free to fall silently, which is not what exempt is
  supposed to mean: **exemption says this guard does not belong on this module, never that the
  quantity may drift.** The fix was a different instrument for the same value — not a guard on
  a verdict, a **ratchet on a constant**
  (`test_exempt_calibration_runners_still_default_to_the_floor`), naming the two genuinely
  sub-floor exemptions as deliberately absent from it. Ask of every exemption: *what was this
  gate incidentally holding that nothing else holds?*

### The orchestrator reads too

After the last agent reports, **read the chunk yourself** before writing up. This was implicit
and is now a step, on evidence: the `scripts/` round's generic pass lost all ten of its finder
agents to a session limit and its **15 findings are the orchestrator's own passes**. A large
share of past yield came from the reader who adjudicates, not from the fan-out.

It is also where wrong agent claims die. Three were retracted in the last two rounds by
re-running them — an odd-`n` band-edge case whose figures did not reproduce, a claim that the
same behaviour was "a misnomer rather than a defect" (contradicted by measurement), and a bias
reported at ~100× that measured ~10×. Two agents agreeing would have waved all three through;
serial ordering removes even that check, so this pass is what replaces it.

### Verification tiers

| tier | meaning |
|---|---|
| `[M]` | mechanical — ships with a command and its output; re-runnable in seconds |
| `[V]` | orchestrator reproduced it independently. **Mandatory** for anything proposing a code change |
| `[A]` | agent's evidence alone; carried, re-checked at fix time |
| `[R]` | reproduced by a verifier agent that did not make the finding, with its command and output kept. *Added 2026-12-07* for `record`-stake findings; the orchestrator spot-checks about one in five, and a wrong `[R]` sends that verifier's batch back to `[V]` |

**Which tier a finding needs is set by its stake** (owner, 2026-12-07). Every E1, and every
`number` or `verdict` finding, needs `[V]`. A `record` finding needs `[R]` or better. A `none`
finding is logged and counted, not verified (§"Parallel rounds").

`[V]`/`[A]` are inherited from `docs/proposal_v2_review_2026-08-16.md`; `[M]` is new, and most
lens findings should reach it.

### Caps

**8 findings per agent, ranked, with an explicit cut list.** State the ranking criterion — *a
claim whose falsity would change a reported number outranks one that would not*. Caps cost
real work: commit `8abe18b` is literally "the four items the review's 15-item cap cut". A cut
list is cheap for the agent and lets the round reopen selectively instead of re-running.

**That ranking criterion *is* the consequence axis** (`docs/finding_taxonomy.md`), and until
2026-09-09 every round computed it, sorted on it, and then **threw the bit away** — which is why
the retro-census had to reconstruct it from commit bodies and could not reconstruct it at all for
`paths/`. Rank on it as before; now also **record it** (§5a). Note that the criterion as worded
is coarser than the axis: it collapses *moves a number* and *moves a verdict*, and the census
found both Tier-A rounds over-counting on exactly that seam.

## 4. Output layout

- Per axis → `.review-wip/review_<axis>.md` (gitignored). Header naming authorities and the
  `main` sha, a method note, severity counts, then findings. *Since 2026-12-07* the path is
  `.review-wip/<round>/review_<lens>.md`, since three rounds can be open at once. Each finding is
  appended the moment it is verified, so a lens cut off mid-run loses nothing.
- Triage → `docs/<surface>_review_<date>.md`: §0 one-paragraph summary; §1 Tier 0 blocking
  (full prose, `[V]`); §2 Tier 1 substantive (table: `# | Defect | Sources | Authority | Class`);
  §3 Tier 2 completeness.

The **Class** column carries both axes (`E3 · verdict · latent`), per §5a. It is a column and not
a commit-body line **because `audit/` and `network/` put their per-finding records in commit
bodies and the write-up kept only per-lens counts** — 100 findings whose stake the census had to
re-extract rather than read. A round is not closed until every finding in its write-up carries
one.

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

## 5a. Classify every finding on both axes, and report E1 as the headline

Each finding in a write-up carries **two** classifications from `docs/finding_taxonomy.md`, and
they are independent — a number-changing finding has been classed E2, and two E1s in one round
changed no number:

1. **E-class** — E1 protocol, E2 conformance, E3 robustness, E4 verification, E5 record. Answers
   *will review ever end?*
2. **Stake, with its reachability qualifier** — `none` / `record` / `number` / `verdict`, each
   `actual` / `latent` / `unreachable`. Answers *what does a reader lose if this is not fixed?*

Write them together: **`E3 · verdict · latent`**.

The round's headline convergence number is its **E1 count**, not its total.

Three rules the retro-census earned, each from a mistake it found:

- **A verification gap is `none`, not `number`.** A test that cannot catch an off-by-one does not
  itself move anything; the off-by-one would. Classify the gap, not the defect it would have
  caught. (`mmd/` #14.)
- **Check whether the test is gating before calling it `number`.** §6.9.5–§6.9.8 are exploratory
  and gate no §7.4 outcome (`pre_registration.md:396`); §6.9.1–§6.9.4 and §6.9.9 are primary.
  Three `alternatives/` findings were counted as number-movers on non-gating tests.
- **One finding may carry two stakes, and they discharge by different acts.** A binding document
  claiming a live cut came from a seeded harness that it did not is `record · actual` *and*
  `verdict · latent`: the first is fixed by an amendment, the second only by re-measuring. Record
  both. (`scripts/` 3b.1 — the worked example, in
  `docs/finding_consequence_census_2026-09-09.md`.)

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

`e1_surface.carries_commitments` is empty: no commitment-bearing section is unreconciled (5 until §1.3 and §2–§2.3 were reconciled on 2026-10-08; 8 until §3.2, §3.3 and §3.4 were, the same day; 10 until §5.2 and §5.3 were, the same day; 13 until §4.1, §4.2 and §4.4 were, the same day; 15 until §9.3 and §9.4 were, the same day; 16 until §8 was, the same day; 18 until §13 and the Lock-in clause were, the same day; 20 until §12 and §12.1 were, the same day; 21 until §11 was, the same day; 22 until §10 was, the same day; 23 until §7.8 was, 2026-10-07; 24 until §7.5 was, the same day; 25 until §7.1 was, the same day; 26 until §6.5 was, the same day; 27 until §6.2 was, the same day; 28 until §6.4 was, the same day; 29 until §6.1 was, the same day; 30 until §6.8.7 was, the same day; 31 until §6.8 was, the same day; 32 until §6.6 was, the same day; 33 until §7.6 was reconciled on 2026-10-06) —
the whole remaining E1/E2 surface. `E1_SURFACE_CEILING` in `gcpsig.audit.commitments` pins the
count so it can only decrease, and `check_section_scope` asserts the partition is exact so a
section cannot leave by being unclassified rather than by being worked.

Reconciling a section either finds an E1/E2 or proves none is there. Both shrink the bound.
That is the difference between review that ends and review that does not, and it is why the
containers and narrative prose are separated out: **8 of the 42** unreconciled sections carry
no rule, so counting them was making the job look larger than it is.

*(This read "21 of the 51" until 2026-09-08, and the 21 is worse than merely stale.
`commitments.py` records that figure as the **retracted** classification — it was computed by
reading group labels, and auditing all 21 by hand found **13 misclassified**. So this document
was still quoting the number its own ratchet constant documents as 43% too low, in the section
that tells a reviewer how to size a round's E1 exposure before starting.)*

## 5b. Regenerate the coverage map when the round *completes*

`docs/review_coverage.tex` → `review_coverage.pdf` is the one-page picture of which surfaces
have been reviewed, which were only carried as a dependency, and which have never been read at
all.

**The trigger is a status change, not a fix.** Regenerate when a red or amber entry turns
green — i.e. a surface has been fully reviewed and its findings closed — *and the next round has
not yet started*. Deliberately not after each finding is fixed: a round is not finished because
its findings are closed, and a coverage map updated mid-round claims a surface is done while its
own write-up is still open. The gap between rounds is also the only moment the answer is stable.

Under the serial roster the temptation is sharper, because each agent ends in a commit and the
surface looks finished eight times over. It is finished when the **last** agent has run, the
orchestrator pass is done and the write-up exists.

So the sequence at the end of a round is: suite green → commit → push → **regenerate the
coverage map** → name the next chunk.

Rebuild with `latexmk -pdf` in `docs/`, commit the `.pdf` in the same commit as the `.tex`,
and refresh `/mnt/c/Users/ASUS/Downloads/files`, verifying the md5 — the same rule CLAUDE.md
sets for the proposals. Until 2026-08-27 this file lived **only** in that reading directory,
untracked, with a `.tex` already newer than its own `.pdf`: the exact staleness the LaTeX rule
exists to prevent, sitting one directory outside the repo where the rule could not reach it.

Two things it must keep doing, both learned the hard way:

- **Derive status from what was actually read, never from a name.** The 2026-08-24 revision
  called `sweep/` unreviewed because `review/study2-sweep-inference` did not say so in its
  title. Branches are gone; the same failure now looks like trusting a round's title instead of
  its write-up's file list.
- **Amber is not coverage.** "Carried" means a reviewer *could* have read the file, not that
  anyone did. `controls/` gates Phases 3–5 and has only ever been amber.

## 6. Record what the round got wrong

Every write-up carries a *what this round got wrong* section, matching
`docs/test_provenance_audit.md` §6. **Baseline to beat: 2 of 14 ≈ 14%** wrong findings, from the
`mmd/` generic pass (`docs/mmd_review_2026-08-27.md`). Without tracking it there is no way to
tell whether the roster beats what it replaced, and "we added more reviewers" is not evidence.

**Measured on `audit/`, 2026-09-08: 1 of 45 ≈ 2%** (`docs/audit_review_2026-09-08.md` §5) — but
read the caveat there before using it. Every finding that round was re-run by the orchestrator
before adoption and the `Demonstration:` field is mandatory in all six briefs, so a finding that
could not be executed never became one. The verification step is doing the work, not the agents,
and a rate measured under mandatory re-verification is not comparable to one measured without it.

*(This cited "2 of 15 = 13%" from the `paths/` round until 2026-09-07. That number is not
reproducible from anything in `docs/` — `paths/` is one of the seven green surfaces that left no
write-up, per `docs/finding_census_2026-08.md`. A baseline nobody can re-derive is not a
baseline; the `mmd/` figure is used instead because its round is Tier A.)*

**Read the corrections list back off the files before writing it.** A write-up's "what this
round fixed" is a *claim about the repository*, not a record of intent, and it is checked by
nobody: on 2026-09-02 the §6.9 write-up listed a stale docstring among its corrections when the
edit had never run — its script aborted on an unrelated assertion earlier in the same file. The
string then sat unchanged through two commits, in the definition-of-record for a primary test's
first coordinate, and was found five days later by the angle that had been rate-limited out of
the round.

That is worse than the defect it claimed to close. A stale docstring is found by the next
reader; **a stale docstring recorded as fixed is not looked at again** — the write-up
actively redirects attention away from it.

**A correction can over-claim in its turn, and the test written for it can pin the over-claim.**
`l2/` chunk 2 corrected the sample-validation script's present-subset verdict three times, and the
first two corrections were each false. The test written for the second pinned its *wording*, so
deleting the invariant left it green while correcting the sentence failed it; and a progress line
nine prints above stayed byte-identical through all three versions, including the two commits
whose messages said the claim had been corrected. **Fix the claim, not the sentence you were
shown:** grep the output for every line that makes it, and assert negatively over the whole output
— a positive assertion over the edited line cannot see its sibling. The same chunk's round-5
commit message states "22 power-check sites"; the harness has 18. Count from the artifact. This is the same failure `docs/amendments.md`'s
cascade gate exists to prevent for section citations (a 2026-07-08 entry recorded a cascade as
discharged against the wrong section, and the claim stopped anyone looking for five weeks), now
observed in review write-ups, which have no gate. Until they do, `grep` each claim before
committing the write-up.

### Calibrate the roster against what it replaced

The roster claims to cover the generic pass's angles. That claim is **asserted, not measured**,
and it is the one load-bearing assumption in the 2026-09-07 restructure.

So: after two surfaces under the new roster, run `/code-review max` **once** on one of them and
count what it finds that the roster missed — specifically in its own class, boundary and
invariant defects.

- Finds nothing there → the roster has earned the replacement. Retire the calibration and record
  that it was retired on evidence.
- Finds something → those findings are the next revision of `review-invariants`' brief, not an
  argument for reinstating a per-round generic pass.

Record the result either way. Two cautions when judging: both historical generic-pass runs were
capacity-crippled (ten finder agents lost in one, five of eleven in the other), so its recorded
yield is a **floor**; and it will be running on a surface the roster has already cleaned, which
is the harder test and the right one — that is exactly the condition under which it returned
"14 findings; 12 real" on `mmd/`.

This is the same reasoning as `CLAUDE.md`'s cross-library check: a secondary guard that exists to
catch a *shared* blind spot, kept only as long as it is earning its cost.

**A roster agent is power-tested before it is trusted**, the way a new CI gate is. Run it against
a commit where a defect of its class is known to be present, with `PYTHONPATH` pinned to that
checkout, and no closed-findings list. `docs/roster_power_test_2026-09-07.md` is the first:
`review-invariants` at `f004937` constructed 22 candidates, 11 survived execution, and it
rediscovered four known defects blind — *and* found three live on `main` that two review rounds
and four mutation campaigns had missed. Note the limit recorded there: the brief cites several of
those defects as worked examples, so re-finding them tests execution discipline more than
discovery.

**And a finding filed as "out of scope" is a finding dropped unless something tracks it.** One of
the three live defects (a bootstrap resampling with replacement into an unbiased U-statistic, its
null coverage already measured at 22/18/10/8% against a nominal 2.5%) was found on 2026-09-02,
verified the same day, listed under "what is not in scope here", and never fixed — because that
round's follow-through was organised around its four protocol questions and this was not one of
them. Either fix it in the round or open it as a tracked item; a prose list is neither.

**Run the line-by-line angle last, not first.** Of the eight findings it returned on
2026-09-07, five were in code written during the round it belonged to, and the two that changed
a reported number were regressions introduced by that round's own fixes. New code has had the
least reading, and a scan that runs before the fixes exist cannot see them.

**A power-check that reports a kill from a non-zero exit code is not a power-check.** On
2026-09-10 (`streaming/` chunk 1, round 8) fifteen kills were recorded by scripts that ran
`pytest ... --timeout=N`. `pytest-timeout` is not installed in this environment, so pytest
exited **4** — an argument error — and the harness read "non-zero, therefore killed" for every
one of them. Re-running all fifteen without the flag changed three verdicts outright: the
finding-L3 fix survived reversion at **all three** of its sites, so a number-changing fix was
sitting unpinned behind three false green checks. Three more "kills" were `exit 2`, a collection
error, because deleting a call left an empty `with` body — the mutation harness substitutes
`pass`, and a hand-written perturbation must do the same or it tests the parser, not the suite.

Two rules follow, and both are cheap:

1. **Assert the exit code you mean.** A kill is `exit 1` (tests ran, one failed). Treat `2`
   (collection/usage error), `4` (bad arguments) and `5` (no tests collected) as *the check did
   not run*, never as a kill. Print the `N passed, M failed` line beside every verdict — a
   verdict with no such line is the tell.
2. **Perturb the way the operator does.** `stmt:drop-call` becomes `pass`; a keyword flip
   changes the keyword. A perturbation that cannot parse proves the file is Python.

This is the third vacuous verification of the same family in one session — the others were a
`pdftotext` that was not installed with `|| echo 0` turning its failure into four reassuring
zeros, and a mypy probe placed outside the project's own scope. All three shared one shape: **a
tool that never ran, reporting success.** Check that the instrument fired before reading the
dial.

### A power check aimed at the wrong test reads as a gap, and a rename reads as a kill

Reverting a fix and seeing its test still pass means *either* the fix is unpinned *or* the
perturbation was aimed at a test that never owned the property. `l2/` chunk 2 hit the second five
times in two rounds: zeroing a series' salience against a test that compares only the *other*
columns; deleting an invariant against a test that asserts the invariant's *reason*; dropping a
CLI argument against a test that calls the function directly. Before recording "unpinned", name
the test that owns the property and aim there — and if no test owns it, *that* is the finding
(it was, once: a wiring point needs a test at the wiring point).

The opposite error is quieter. A perturbation written as a **rename** broke collection and pytest
returned **exit 4**. Read as "non-zero", it is a kill; it is a check that did not run. Perturb
the semantics (`return 2.0 * f(x)`), never the names, and report the exit code itself — this is
§6's `pytest --timeout` lesson in a different form, caught only because the harness printed `4`.

## Known blind spots

- ~~**`scripts/`**~~ — **closed 2026-08-27**: reviewed, 23 findings
  (`docs/scripts_review_2026-08-25.md`, `review_coverage.tex`). It remains outside
  `scripts/mutation/generate.py`'s `src/gcpsig` root and outside CI's `mypy src tests`, so it
  has no standing instrument — but it is no longer unread. *This entry claimed it was unreviewed
  until 2026-09-07, eleven days after the round that reviewed it: a blind-spot list is itself a
  record, and a stale one points attention at the wrong place.*
- **`audit/`** (1,411 src + 2,073 tests) — it holds the commitment-registry gate, both halves of
  the amendment cascade and the B-floor wiring gate, and **has never been reviewed**. It grew
  851 → 1,411 lines while unreviewed. A defect there is invisible by construction: every other
  gate reports green through it. This is the highest-leverage remaining surface.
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
  `coverage.section_scope.unreconciled` lists **8** of 66 pre-registration sections, none of
  which carries a commitment (13 and 5 until §1.3 and §2–§2.3 were reconciled, 2026-10-08; 16 and 8 until §3.2, §3.3 and §3.4 were, the same day; 18 and 10 until §5.2 and §5.3 were, the same day; 21 and 13 until §4.1, §4.2 and §4.4 were, the same day; 23 and 15 until §9.3 and §9.4 were, the same day; 24 and 16 until §8 was, the same day; 26 and 18 until §13 and the Lock-in clause were, the same day; 28 and 20 until §12 and §12.1 were, the same day; 29 and 21 until §11 was, the same day; 30 and 22 until §10 was, the same day; 31 and 23 until §7.8 was, 2026-10-07; 32 and 24 until §7.5 was, the same day; 33 and 25 until §7.1 was, the same day; 34 and 26 until §6.5 was, the same day; 35 and 27 until §6.2 was, the same day; 36 and 28 until §6.4 was, the same day; 37 and 29 until §6.1 was, the same day; 38 and 30 until §6.8.7 was, the same day; 39 and 31 until §6.8 was, the same day; 40 and 32 until §6.6 was, the same day; 41 and 33 until §7.6 was, 2026-10-06). The gate catches the *second* occurrence of a
  missing commitment there, never the first. *(Read "51 of 64" until 2026-09-08: the
  pre-2026-09-01 state, before §6.9's ten sections were reconciled. The move from 64 to 66 that
  same day is not protocol growth — the classification universe was **numbered** headings, so
  `## Appendix A — Locked Hyperparameter Table` and `## Lock-in clause` sat outside the
  denominator entirely, neither classifiable nor countable, while a future `## 14.` would have
  failed loudly. Both carry rules; both are now in the burn-down.)*
