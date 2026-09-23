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

- **The 393 quarantined `fullsuite` mutants have never been re-run cleanly.** Priced at about
  250 core-hours (393 × the measured 37.8 min median) on a clone of
  `audit-baseline-2026-08-12` with the current harness. Prediction, committed before any run:
  **at most 3 of the 359 surviving ones die**, moving 75.3 % by at most 0.05 points. Not
  submitted today because the parallel queue is holding the two `acquisition/` campaigns.
- **The `acquisition/` chunk 1 and 2 campaigns (`1011275`, `1011319`) run the harness at their
  pinned commits**, before the collection rule. At adjudication, every `killed` whose summary
  names a test module is rescored `error` before a rate is quoted.
