# `scripts/mutation/` review — 2026-09-23

The serial review of the mutation harness: `scripts/mutation/` (7 files, 2,733 lines) and
`scripts/hpc/mutation/` (5 files, 584 lines), opened at `d09f35f` with the lens preconditions in
`docs/review_process.md`. Commitments, conformance and a self-campaign do not fire: the binding
documents never mention mutation testing, the harness implements no published numerical method,
and its coverage map covers only `src/gcpsig`. Each finding's perturbation check stands in for
the campaign.

Why this surface matters more than its line count: every kill rate this project has recorded —
the audited 75.3 %, and one rate per reviewed chunk since — is a number this harness produced.
A defect here is in the instrument, not in one reading of it.

Findings carry `E-class · stake · reach` (`docs/review_process.md` §5a).

---

## Round 1 — claims lens (at `d09f35f`)

Eight findings. Each was re-run before any edit; one (C7) was **wrong in its verdict and right
in its mechanism**, and the corrected form is larger than the one reported.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | "Every survivor was re-run against the entire suite": the clean `fullsuite` run skipped the 393 later quarantined, so **359 of the 1,781 audited survivors** have covering-test verdicts only. "~1,480" / "the 345 that die" / "the same population" / 1,451 were pre-correction figures | `E5 · number · actual` | corrected in `docs/test_provenance_audit.md` §1, §8, §9, §10, README, `run_slice.py`, `final_report.py`; **re-run owed** (below) |
| C2 | The documented reproduction recipes do not reproduce the headline: `final_report.py out` crashes, and README's merge-back layout printed **71.0 % with 576 undecided**, silently | `E4 · number · latent` | layout documented; `final_report.main` now refuses when any pass loads no record |
| C3 | "Source lines no test executes: 1,285" counts mutants; they sit on 686 distinct lines | `E5 · record · actual` | relabelled in §1 and in `final_report`'s output, which now prints both |
| C4 | Adversarial round 2: **8** of 12 predictions wrong, **7** in the suite's favour — not 7 and 6; `TestDifferenceCiLevel` caught B02, which was predicted caught | `E5 · record · actual` | three doc sites + `.claude/agents/review-claims.md` |
| C5 | Capped survivors were "reported distinctly" — no record said what a selection was cut from; "394" is 173; the chunk campaigns' task scripts were not committed, and `l2/` chunk 2 ran at the default cap without saying so | `E4 · record · actual` | records carry `covering` and `cap`; scripts committed (`scripts/hpc/mutation/campaigns/`); `l2/` chunk 2's six capped survivors **replayed against the dropped files: all survive**, 56.3 % stands; `streaming/` chunk 2's basis marked unconfirmed |
| C6 | `final_report`'s `error` legend said "span drift": 20 of the audited 34 are import failures, 6 drift. The self-check's "real break" scored `error`, never `killed` | `E4 · record · actual` | legend rewritten; self-check now breaks behaviour and requires `killed` |
| C7 | **Corrected.** The lens reported that pytest exits 2 at collection, so `l2/` chunk 2's non-parsing mutant must have scored `error`. The Atlas record says `killed`. Both are true: pytest exits **2** for a collection error with one file selected and **1** with two or more under `-x`. So the same mutant scored `error` or `killed` by selection size | `E4 · number · actual` | `run_tests` scores a collection error `error` at either exit code; **`l2/` chunk 1's recorded 61.2 % is 60.4 % on the declared basis** (5 collection-error kills) |
| C8 | "`_cap` selects only the mirror" (five documents): `_cap` keeps the nearest eight covering files; mirror-only selection is `select_tests`' fallback without a coverage map | `E4 · record · actual` | attribution corrected in all five, with the campaigns' commands marked unrecorded |

### C7, measured

The lens reproduced the one-file case and predicted the record would say `error`. It said
`killed`, with `tests: [test_load.py, test_main.py]`. Re-measured on pytest 9.0.3:

```
[test_top.py]                   exit 2   1 error
[test_top.py test_ok.py]        exit 2   1 error        (no -x)
[test_top.py -x]                exit 2   1 error
[test_top.py test_ok.py -x]     exit 1   1 error        "stopping after 1 failures"
```

Every record that survives, read for a collection error (a test *module* named in the summary):

| campaign | collection-error runs | scored |
|---|---|---|
| audited 2026-08 (merged) | 20 | all `error`, all one-file selections |
| `l2/` chunk 1 (`1004770`) | 5 | all `killed`, seven files each — 4 import-time `TypeError`s, 1 non-parsing span |
| `l2/` chunk 2 (`1005442`) | 1 | `killed` — the known non-parsing span, already corrected by hand |
| `alternatives/` (six runs, laptop) | 0 | — |

The remaining laptop campaigns' records were not retained and cannot be read. **Policy, now
explicit:** a collection error is `error` — no test ran, so the suite noticed nothing that an
`import` would not — which is what the harness's own legend always said and what the audited
headline used. The detector reads pytest's `ERROR collecting <path>` section header, not the
summary line: a failing test that *prints* the summary line's shape would otherwise score a real
kill `error` (measured, and pinned).

### Fixed in passing (the lens's cut list)

- Generation takes 27–29 s over 12,833 mutants, not "about a second" (§9).
- README and `run_mutation.sh` shard counts (24 / 12 / 96, not 12 / 8 / 24) and the stale
  node-hour sizing; the "truncated array returns the most useful subset" claim (shards are dealt
  round-robin, so priority order survives only within a shard) in README and `prepare_phases.py`.
- `final_report`'s drift count: 49 across three phases (43 in `fullsuite`), three files.
- `test_mutation_spans.py` pinned message text with `match=`; it now asserts the type, which is
  sufficient because the span matches and only the compile guard can raise.
- §13.3 now points at B06's dead-code anchor (`l2/` chunk 2).
- `final_report`'s `fullsuite_keep.jsonl` pattern is removed: the file is quarantined, and the
  pattern would have re-merged 310 environment faults as kills had it ever been restored.

Left for their lenses: A04's dead anchor (claims / reuse), `no_tests` on pytest exit 5 is
documented but not separated (invariants), `WORKERS` unread (linear), forkserver bodies vs
"exact" coverage (invariants), the `VENV` fallback in `run_mutation.sh` (seams), `PASSES`
hard-coded to one campaign (reuse), `mirror_candidates` on a `scripts/` path (invariants),
"adding the mirror can only turn survived into killed" vs `timeout` (invariants), `exits.txt`
appended without truncation in `pack_parallel.sh` (seams). "The prior four campaigns scored
93 %, 91 %, 92 % and 92 %" has one figure no record supports — an owner-facing record gap.

### Verification

- Every finding re-run at `d09f35f` before any edit (the lens's scripts, plus the Atlas records
  for C5 and C7).
- New `tests/audit/test_mutation_scoring.py`, 11 tests, through real pytest runs and
  `run_slice.py`'s entry point. **Power:** seven perturbations of the fixes on a scratch copy
  with an import-provenance guard, unmutated control green first — each fails exactly the test
  it should:

  | perturbation | caught by |
  |---|---|
  | drop the collection rule at exit 1 | `test_with_two_files_selected_where_pytest_exits_with_the_kill_code` |
  | detect by the summary line instead of the header | `test_a_failure_whose_output_looks_like_a_collection_error` |
  | self-check break that changes nothing (`+ 0.0`) | `TestTheSelfCheck::test_passes_on_the_real_tree` |
  | self-check accepts `error` again | `TestTheSelfCheck::test_fails_when_its_break_scores_error` — **added after the first power run, which this perturbation survived** |
  | `covering` measured after the cap | `test_each_record_says_what_its_selection_was_cut_from` |
  | no missing-pass refusal | `test_a_root_holding_only_the_laptop_pass` |
  | the quarantined pattern restored | `test_the_quarantined_fullsuite_file_is_not_read` |

- `final_report.py ~/gcpsig-review` still prints 75.3 % (5,432 / 7,213); a laptop-only root now
  exits 1 naming the four missing passes.
- `ruff`, `mypy src tests` (373 files — `final_report.py` entered mypy's scope through the new
  test and needed typed `Record` / `Counter[...]` annotations), `tests/audit` 344 passed.

### Owed

Superseded by round 2's — see the end of this record.

---

Scope, decided by the owner on 2026-09-24: rounds 3 (seams) and 4 (linear) close the
surface; reuse and test-vacuity are skipped (`docs/review_process.md`, this surface's entry).

## Round 2 — invariants lens (at `73d671b`)

Eight findings, all `E4` by the assignment rule (the harness is the checking apparatus), all
E3-shaped: right on the path each rule was written for, wrong just outside it. Every one was
re-measured before any edit; the first two were re-derived from the records by hand.

**The headline: the audited 75.3 % is not reproducible under the harness's own current rules,
and two independent defects inflate it.**

| # | finding | class | disposition |
|---|---|---|---|
| I1 | **717 kills that ran no test are in 75.3 %.** Every `killed` the `timeouts` (570) and `uncapped` (147) cluster phases wrote has empty output and took 0.07–0.38 s, on selections of up to 47 files — jobs 979296[] / 979297[], run under the no-pytest interpreter `2fa2eda` found in `fullsuite` that day, whose "no published number was ever affected" was false of these two. A kill is never revisited, so the stale records also hid clean evidence: the whole suite let **78** of the 147 survive | `E4 · number · actual` | `final_report.evidenced` scores a kill with no output `error` at the merge (and `report.py` reads the same rule): **71.5 % (4,750 / 6,643)**, 576 undecided. Every resolution of the unknowns lies in [65.9 %, 74.2 %] — 75.3 % in none. Tier 2's 90.0 % is 87.5 % on the same basis. Audit §1, §8, §9, README, `testing_instructions.md` corrected |
| I2 | **Coverage keys a statement by its first line; mutants sit on their node's line.** The audited zero-coverage pass called **973** mutants on executed statements "unreached" — 973 of 1,323, 840 of them recorded `survived` before that pass rewrote them. Sample of 30 at the audited tree: 20 survived, 3 killed, 7 timed out | `E4 · number · actual` | `covmap.py`'s merge keys every line of each executed statement (`statement_lines`: a simple statement's full span, a compound one's header, decorators included). The historical 1,323 are corrected in the record, not re-scored: they need running |
| I3 | "Adding the mirror can only turn survived into killed": an appended mirror *directory* is paid for only by a would-be survivor (`-x`), and pushes it past the budget into `timeout`, out of the denominator. 572 of 12,833 mutants had a whole package appended | `E4 · number · latent` | only a mirror *file* is appended to a covering selection; the docstring states the residual (`timeout` from a slow file) |
| I4 | A mutant write that fails part-way (`write_text` truncates first) was never restored — the caller learns the original only on return — and the next mutant, in another file, scored `killed` (injected `EDQUOT`) | `E4 · number · latent` | `_write_atomically` (temp file + `os.replace`) for the mutant, the restore and the self-check |
| I5 | The environment-fault list caught ENOSPC but not EDQUOT — a full disk on the quota-managed `/hpctmp` every campaign uses — nor EIO, ESTALE, EMFILE; each scored `killed` | `E4 · number · latent` | added; an ordinary `OSError` (ENOENT) is pinned as still a kill |
| I6 | Round 1's missing-pass refusal checked that each pass had *a* record: one `timeouts` shard of 24 plus `lost7` printed 73.4 % and exited 0 — C2 one level down | `E4 · number · latent` | `PASSES` now carries each pattern's exact file count; `main` refuses naming absent files |
| I7 | `report.py` counted every appended line: 624 records for 576 mutants on the `timeouts` pass | `E4 · record · actual` | one record per mutant, last written wins (as within a pass in `final_report`) |
| I8 | `mirror_candidates` on a `scripts/` path gave the whole `tests/` tree or nothing | `E4 · number · unreachable` | only `src/gcpsig/` paths mirror; the opening entry's "its own files fall to the mirror fallback" was wrong |

**A round-1 statement it corrected in passing:** the collection-error exit code depends on
*order*, not selection size — under `-x`, 1 when another selected file is collected after the
failing one, 2 when it is last or alone (measured four ways on pytest 9.0.3). Round 1's rule
(`error` at either code) is unaffected; its description is corrected in `run_slice.py`, the
`l2/` record and the tests.

### Verification

- New cases in `test_mutation_scoring.py` (11 more, 22 in all), `test_mutation_covmap.py` (real
  `coverage.py` run over a toy with multi-line, decorated and never-executed statements) and
  `test_mutation_mirror.py`. **Power: eleven perturbations, each caught by the case written for
  it**, unmutated control first:

  | perturbation | caught by |
  |---|---|
  | evidence rule off / over-firing on every kill | `test_a_kill_with_no_test_output_is_not_a_kill` / `…_with_test_output_is_a_kill` |
  | completeness back to presence-only | `test_one_missing_shard_is_refused` |
  | no statement expansion / a compound header spanning its body | the covmap test (both conjuncts) |
  | directory mirror appended | `test_a_mirror_directory_is_not_appended_to_a_covering_selection` |
  | non-atomic mutant write | `test_a_mutant_write_that_fails_leaves_the_next_mutant_a_clean_tree` |
  | EDQUOT dropped / any `OSError` treated as a fault | `…_under_another_name_is_not_a_kill[EDQUOT]` / `test_an_ordinary_os_error_is_still_a_kill` |
  | `report.py` counting every line | `test_report_counts_a_re_run_mutant_once` |
  | `scripts/` paths mirroring | `test_a_path_outside_the_package_does_not_mirror` |

- One self-inflicted defect caught before commit: the first `final_report` cases wrote the
  record under test into shard 0, where shard 1's survivor overwrote it, so the no-output case
  passed while testing nothing. They now write into the pass's last shard.
- `final_report.py ~/gcpsig-review` prints **71.5 % (4,750 / 6,643)**, undecided 604.

### Owed — one re-run decides the audited figure

*Superseded in scope by round 3 (below): the population is 570 + 393 + 1,055, and the coverage shards cannot be re-merged — the map must be re-measured at the tag. The predictions stand as committed.*

The audited number cannot be restated as a result until **1,942 mutants** run cleanly at
`audit-baseline-2026-08-12` with the current harness: the **576** re-opened timeouts (their
covering sets, uncapped, a long budget), the **393** quarantined `fullsuite` mutants (whole
suite; the 34 `uncapped` kills without a clean verdict are all among them), and the **973**
continuation-line mutants (their statements' covering sets, from the audited coverage shards
re-merged with the new `covmap.py` — the shards are kept). Roughly 500–1,000 core-hours by the
recorded per-mutant costs. **Predictions, committed now:** the audited rate lands inside
[65.9 %, 74.2 %] before the 973 are counted; the 973 then pull it down, not up (sample: 20 of 30
survived); at most 3 of the 359 quarantined survivors die.

The `acquisition/` chunk 1 and 2 campaigns (`1011275`, `1011319`) run the harness at their
pinned commits, before rounds 1–2. At adjudication: rescore every `killed` whose summary names a
test module, and every `killed` with no output, as `error`, before a rate is quoted.

---

## Round 3 — seams lens (at `4614ac4`)

Eight findings. Every one re-measured before any edit, four of them on the audited records or
the Atlas records directly. Round 2's repairs were new seams, and three of the eight are in them.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | **The owed re-run could not be built from the records.** Round 2 scored the no-output kills `error`, the word already used for span drift and import failures, so `prepare_phases` saw 0 timeouts; and it re-queued 1,893 survivors, 1,500 of which had already faced the whole suite | `E4 · number · latent` | **new status `unrun`** — the machine's failure, which a re-run can decide (environment fault, no output); `error` stays the mutant's or its record's. `prepare_phases` selects what is undecided: `timeouts` ← `timeout`/`unrun` (570), survivors without a whole-suite record (436 = 393 + 43 drift-blocked), and a new `reached` phase from a supplied map. On the audited root with a tag-merged map: 570 / 436 / 1,017 |
| S2 | **The covmap merge expands lines against whatever tree `--repo` names**, and shards recorded no tree: the audited shards key 1,017 of the 1,323 at the tag and **405** at HEAD, silently. "973" was an earlier classifier without the decorator clause; the committed rule and coverage's own parser both give **1,017** | `E4 · number · latent` + `record · actual` | each shard records a sha256 per measured source (`shard<N>.sources.json`); the merge refuses a changed or unrecorded source, naming it. The audited shards are therefore refused — the owed re-run must re-measure coverage at the tag. "973" corrected to 1,017 in five places |
| S3 | **Coverage did not follow pool workers, and dropped executed `# pragma: no cover` lines.** `reduce_staged`'s forkserver workers were keyed on their `def` lines only; 38 mutants there, all `survived` in the mirror pass, were rewritten "unreached" — §6 had adjusted the count, not the rate. Restoring them alone gives **71.1 %** | `E4 · number · actual` | `covmap.measure` runs coverage with `concurrency = multiprocessing`, parallel data, and an empty `exclude_lines`. On the real `test_reduce_themed.py`: the three workers go from 1 / 1 / 3 keyed lines to 4 / 14 / 57 |
| S4 | `report.py` applied round 2's retroactive rule but not round 1's: a collection-error `killed` from a pinned older harness still counted — which is what the two queued `acquisition/` campaigns will produce | `E4 · number · latent` | `final_report.evidenced` also rescores a kill whose recorded tail names a test module and counts no failure (`error`); `report.py` flags timeouts whose selection had a directory appended. **Run over the Atlas records it reproduces `l2/` chunk 1's corrected 60.4 % and chunk 2's 56.3 % exactly** |
| S5 | Round 2's completeness check tested that each file existed; `run_slice` creates its output before the first verdict, and an emptied shard printed **67.5 %**, exit 0 | `E4 · number · latent` | `final_report` refuses unless every mutant in `mutants.jsonl` has a record (824 named on the emptied root); `report.py` takes the mutant list as an optional third argument and does the same |
| S6 | The selection basis was never recorded: a missing `--covmap` file silently ran every mutant on its mirror (exit 0), and a line no test executes ran its whole file's tests with nothing in the record to say so | `E4 · record · latent` | records carry `basis` ∈ {`line`, `file`, `mirror`, `fullsuite`}; a named `--covmap` that is not a file is refused. The test-vacuity agent's covmap recipe (which produced no `covmap.json`) corrected |
| S7 | A TMPDIR over ~75 characters overflows the forkserver socket path: a **no-op** mutant scored `killed` | `E4 · number · latent` | the signature added; and, since a list can only name faults already met, **every shard now runs its first selection on the unmutated copy, in its own environment, and refuses (exit 3) unless it passes** |
| S8 | `adversarial_bugs` scored any non-zero exit "caught" (a usage error recorded "CAUGHT — no failure") and imported the editable install's tree, not its own | `E4 · verdict · latent` | `score_run`: caught only on exit 1 with a failing test; anything else runs to no verdict and is recorded `ran=False`; imports pinned to the script's tree with a provenance abort. The recorded rounds are clean (every catch has a failure line) |

Also closed, from round 1's cut list: `run_mutation.sh` no longer falls back to `$VENV` (the
`~/.bashrc` clobber), and `pack_parallel.sh` truncates `exits.txt` per run. The deployed packer
on Atlas was checked byte-identical to `9797fee` and recorded in `campaigns/README.md`.

**One self-inflicted defect caught before commit:** the first rewrite of `covmap.measure` passed
`--rcfile` after `run -m pytest …`, where it is pytest's argument — pytest exited 4, coverage
measured nothing, and the map came out empty. Round 2's covmap test failed on it, which is what
that test is for.

### Verification

- 16 new or extended cases (`test_mutation_scoring.py` 38, `test_mutation_covmap.py` 5), each
  through the real entry point, and every record the rescoring reads produced by a real pytest
  run with the project's reporting flags.
- **Power: sixteen perturbations on a scratch copy**, unmutated control first. Fourteen were
  caught by the case written for them on the first run. Two were not, and both changed the code
  or the tests:
  - dropping the "no failed test" conjunct of the collection rule survived — no case reached a
    summary counting both a failure and an error. Added: a failing test whose fixture also
    errors in teardown (`1 failed, 1 error in`), now caught;
  - accepting shards with no source record survived — because a file with no recorded digest
    already fails the digest comparison. The separate branch only changed the message, so it
    was removed rather than kept as prose.
- `report.py` over the Atlas records of `l2/` chunks 1 and 2: 60.4 % and 56.3 %, the corrected
  figures, from the raw files.
- `final_report.py ~/gcpsig-review`: 71.5 % (4,750 / 6,643), with 570 `unrun` and 34 `error`.

### Owed — the re-run, as it now has to be built

At `audit-baseline-2026-08-12` with the current harness: re-measure coverage (the recorded
shards cannot be verified against any tree), then `prepare_phases.py <root> <out> <new map>`,
which emits the **570** re-opened timeouts, the **436** survivors without a whole-suite record
(393 quarantined + 43 whose earlier run hit span drift, which will record drift again), and the
**reached** phase — 1,017 at the tag by the old shards' keys, plus the 38 worker-body mutants a
map that follows processes will key. Six timeouts in `human_impact.py` sit on source the tag does
not hold and stay undecided. The committed predictions stand; the owner decides when it runs.

For the `acquisition/` campaigns: score with the current `report.py` and pass the mutant list —
it rescores both kinds of evidence-free kill from the record and names directory timeouts.

---

## Round 4 — linear lens (at `14c180c`), and the surface closes

Eight findings, five of which would move a kill rate; two are in round 3's own code, as the
record of every serial round here predicts.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | **The runbook for the owed re-run ran the harness the re-run exists to replace.** `mutation_slice.pbs` ran `$REPO/scripts/mutation/run_slice.py`, and the README's setup checks out the audited tag — so the tag's 2026-08-12 harness would have run, rebuilding S1, C7 and I2/S3; and neither driver accepted round 3's `reached` phase | `E4 · number · latent` | `HARNESS` (default `REPO`) is the checkout whose harness runs; both drivers accept `reached`; the README carries "The owed re-run" — two checkouts, coverage re-measured at the tag with the current `covmap.py`, then `prepare_phases`, then a merge pass added once its files exist. Pinned by a stand-in-`qsub` test of the submission |
| L2 | **Round 3's coverage config switched thread tracing off**: naming `concurrency = multiprocessing` replaced the default `thread`. On the real `acquisition/` and `streaming/` tests, 48 mutants' covering sets lost five test files | `E4 · number · latent` | `concurrency = multiprocessing,thread`; a toy with a thread-pool job and a `Thread` target, run through the real `covmap.py`, keys both |
| L3 | **Two definitions of `no_tests`.** The legend says "no test executes this line"; with a map, such a mutant ran its file's tests and counted `survived` — in every chunk campaign — while the audited campaign's zero pass counted it unreached. S6's `basis` field was read by nothing | `E4 · number · actual` | a `file`-basis survivor is scored `no_tests` (the declared definition); a `file`-basis **kill is kept** — a failing test proves the line ran, so the map missed it, and dropping the kill would flatter |
| L4 | **A timed-out selection's pool workers outlived it** — `subprocess.run(timeout=)` kills the direct child only — and on a one-core subjob slowed later mutants 3.3×, pushing survivors into `timeout` | `E4 · number · latent` | pytest runs in its own session and the whole group is killed, on timeout and after every run |
| L5 | A covmap shard stored a timed-out test file as `{}`, exited 0, and a resume never re-measured it | `E4 · number · latent` | an unmeasured file (timeout, or pytest exiting 2/3/4) is not recorded; the shard exits 1 and a resume measures it |
| L6 | `adversarial_bugs --run` (round 1 by default) aborted at A04, whose anchor has been dead since `7330123`: A05–A14 never ran and no results file was written | `E4 · verdict · actual` | a stale anchor is recorded `ran=False` and the run goes on; results are saved after the loop too (a run of only stale bugs had saved nothing — caught writing the test) |
| L7 | S8's scorer counted an `ERROR <module>.py` collection line as a failure (a caught bug under `-n 0`), and recorded a run with no verdict as a wrong prediction | `E4 · verdict · latent` | only test-level errors count; `agreed` is `None` when nothing ran |
| L8 | `generate.py` and `apply_mutant` split lines with `str.splitlines`, which also breaks on form feeds and other characters `ast` does not count — every later mutant misplaced and dropped, silently. No `src/gcpsig` file has one today | `E4 · number · latent` | one `source_lines` (split on `\n` only) in `generate.py`, imported by `run_slice.py`; regenerating all 12,833 mutants is byte-identical |

Also: `report.py` and the README still said the no-output kills scored `error` (round 3 renamed
them `unrun`); `WORKERS` removed from `mutation_slice.pbs`; `final_report` printed a rate with
nothing decided by crashing (overall and per family) — now `-`.

### Verification

- New cases in `test_mutation_scoring.py` (44), `test_mutation_covmap.py` (7) and
  `test_mutation_spans.py` (5), each written first and seen to fail at `14c180c` before its fix.
  Two older fixtures needed realistic line keys once L3 made a file-basis survivor `no_tests`.
- **Power: fifteen perturbations, all caught**, unmutated control first (66 passed):

  | perturbation | caught by |
  |---|---|
  | thread tracing dropped again | `test_code_run_in_a_thread_is_keyed` |
  | an unmeasured file stored as `{}` / its shard exiting 0 | `test_a_test_file_that_times_out_is_not_recorded_as_covering_nothing` (both) |
  | only the direct child killed on timeout | `test_a_timed_out_selection_leaves_no_process_behind` |
  | unexecuted-line survivors left `survived` / the rule also dropping kills | `test_a_line_no_test_executes_is_unreached_unless_something_kills_it` (both) |
  | `splitlines` in the applier / in the shared splitter | `test_a_form_feed_in_a_string_does_not_shift_the_lines` (both) |
  | a stale anchor ending the run / not-run scored a wrong prediction / no save after the loop | `test_a_stale_anchor_is_recorded_not_run_and_the_run_goes_on` (all three) |
  | a module `ERROR` line counted as a failure | `test_a_collection_error_is_not_an_adversarial_catch` |
  | no rate guard | `test_nothing_decided_prints_no_rate_rather_than_crashing` |
  | the driver ignoring `HARNESS` / falling back to `$VENV` | `test_the_phase_driver_runs_the_harness_it_is_given_on_the_tree_it_is_given` (both) |
- `final_report.py ~/gcpsig-review`: 71.5 % (4,750 / 6,643), unchanged — the audited records
  carry no `basis`, and none of round 4's changes reads them differently.

### Closing the surface

Four rounds, **32 findings**, 0 E1 — none touches the pre-registered protocol; every one is
about the instrument. The instrument was wrong in the direction that flatters the suite more
often than not: the audited kill rate falls from 75.3 % to **71.5 % on the records that ran a
test (71.1 % with the worker-body survivors restored)**, bounded in [65.9 %, 74.2 %] before the
1,055 wrongly "unreached" mutants are counted, and `l2/` chunk 1 from 61.2 % to 60.4 %.

The re-run that turns those bounds into a result is written down, built and tested, and not
run: the owner decides when, and the two `acquisition/` campaigns come first.

## Found after close — the verdict depended on the caller's terminal (2026-09-24)

The harness parses pytest's text, and the child pytest inherited the caller's environment. A
session with `FORCE_COLOR=3` coloured that text, and two parses broke:
- **`run_slice`:** a coloured `ERROR collecting` header misses the `^_+` anchor, so a collection
  error scored `killed`. That is round 1's defect, reopened by a terminal setting. Measured on
  the toy: `killed` under `FORCE_COLOR=3`, `error` without it.
- **`adversarial_bugs`:** it counts failures from lines starting `FAILED`, so a caught bug scored
  as missed.

It surfaced as three failures in `test_mutation_scoring.py` when the calibration gate's suite ran in
such a session.

`E3 · number · latent`. Atlas sets no colour variable (read 2026-09-24: no `FORCE_COLOR`,
`PY_COLORS`, `NO_COLOR` or `CLICOLOR` in the login environment or its profiles), so **no campaign
record was affected**. Only a local run in a colour-forcing terminal could have misscored.

**Repair:** both environment builders set `PY_COLORS=0`, which pytest honours ahead of
`FORCE_COLOR`. The test fixture that models an Atlas record does the same. Three cases were added:
a collection error and a failing test under forced colour through `run_tests`, and an adversarial
catch counted under forced colour. Reverting either builder's line fails its own case.
`covmap.py` reads only exit codes and was left alone.
