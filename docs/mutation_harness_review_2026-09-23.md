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
