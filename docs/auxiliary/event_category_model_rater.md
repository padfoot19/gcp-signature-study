# §6.9.3's second rater: the language model, its procedure and its prompt

`docs/amendments.md` 2026-12-05 (third entry). This file fixes how the model rater codes **before it codes any event**, and records the hash of each set of codes it seals. The pre-registration's §6.9.3 states the rule. This file holds its operation.

## The raters

- **Rater A:** the protocol owner. They code on their own page, where their codes stay in a private store that nobody else can read until they submit a stage.
- **Rater B:** Claude, model `claude-opus-5-5`. It runs as a fresh agent started from a Claude Code session, so no project conversation is in its context: it has only the prompt below and the two files that prompt names.

## The procedure

1. **Stages.**
   - The 42 tuning events are coded first, and κ is read on them (§9.4).
   - The 468 main-set events are coded after that, by the same rubric.
   - If κ < 0.6, the rubric is sharpened and both raters recode once (§9.4, §10). B's recode is round 2, under the same prompt with the sharpened rubric.
2. **What B reads.**
   - The rubric, `configs/event_category_rubric.md`, at the commit that runs it.
   - The coding sheet `data/auxiliary/event_category_coding_2026-11-20/rater_b.csv`, of which it uses only `event_id`, `description`, `windows_utc`, `recipe` and `statistic`.
   - Nothing else of the repository or of `data/`.
3. **What B may look up.** Public facts about the world event, from its own general knowledge and from general reference sources found by web search: what happened, when, and whether there was a scheduled moment with a mass live audience. It opens no page of the Global Consciousness Project and no page reporting its results.
4. **Sealing.**
   - B writes its codes to one file outside the repository, `~/.claude/jobs/event_coding/rater_b_<stage>_round<k>.json`.
   - It reports only the file's path, its SHA-256 and its count. No code it chose appears in its reply.
   - The session records the SHA-256 below in a commit, **before rater A submits the same stage**.
   - The file is not opened until A has submitted that stage.
5. **After both.**
   - κ on the tuning events, from the two frozen sheets, as the battery runner reads it (`kappa_entry`; the owner's decision of 2026-12-05, `docs/preregistration_design_notes.md` 2026-12-05, fourth entry).
   - The locked file `data/auxiliary/event_category_locked.csv` is built from A's submission and B's sealed file, with a disagreement resolving to `unclassifiable` (§6.9.3).
     It is built by `scripts/study1_event_category_lock.py` (`gcpsig.alternatives.event_category_lock`), together with the two raters' returned sheets and a provenance file. The script first checks each frozen file against its hash in the tables below and checks the seal order. It writes each file once, read-only, and prints the three hashes for §11's manifest.
   - B's sheet is frozen beside A's, under §11's manifest.

## The limit, and what bounds it

**B's blindness to outcomes cannot be established.** The text it was trained on may include GCP's published per-event results. The prompt tells it to set any such recollection aside, but no instruction can show that it did. Two things bound what such knowledge could do:

1. **The disagreement rule.** A disagreement resolves to `unclassifiable`. So B can take an event out of §6.9.3, but it cannot place an event in a category that A did not also choose.
2. **The report.** It names B, its model and this limit beside κ (§6.9.3's Reporting).

## The prompt (verbatim; `{…}` filled per stage)

> You are rater B in a double-coding of event categories for a pre-registered statistical study. Code each event listed below into exactly one of four categories, using only the rubric.
>
> Read exactly two files:
> 1. The rubric, `{REPO}/configs/event_category_rubric.md`. Its sections 2–4 are the rules, and its open questions are settled.
> 2. The coding sheet, `{DATA}/event_category_coding_2026-11-20/rater_b.csv`. Use only its columns `event_id`, `description`, `windows_utc`, `recipe` and `statistic`, and only for the event ids listed below.
>
> Read no other file.
>
> You may establish public facts about each world event from your own general knowledge, and from general reference sources found by web search, such as encyclopedias and news archives. The facts you need are what happened, when, and whether there was a scheduled moment with a mass simultaneous live global audience.
>
> You must not open, search for or use anything about the Global Consciousness Project's results. That means no page on global-mind.org or noosphere.princeton.edu, no per-event Z-score or p-value, no "significant events" list, and nothing about how GCP's data behaved during an event. If a search result is about the Global Consciousness Project, do not open it. If you recall anything about GCP's result for an event, set it aside: the category depends only on the world event.
>
> Apply rules 1–4 in order; the first match wins. When you are unsure, or a case is genuinely balanced, code `unclassifiable`. A multi-window event takes one category only if every window meets the same rule.
>
> Events to code: {IDS}. That is {N} events, the {STAGE} set, round {K}.
>
> Write one JSON file to `{OUT}`, creating its directory if needed, of this form:
> `{"rater": "B", "model": "<your model id>", "stage": "{STAGE}", "round": {K}, "rubric_sha256": "<sha256 of the rubric file as you read it>", "codes": {"<event_id>": {"category": "<one of the four>", "rule": <1-4>, "justification": "<one line, the facts used, at most 280 characters>"}}}`
> Code every listed event exactly once.
>
> Do not print any category or justification in your messages or in any command's output. Your final reply must be only the file's path, its SHA-256 (from `sha256sum`) and the number of events coded. This keeps rater A blind to your codes.

## Sealed codes

| stage | round | file | SHA-256 | events | sealed (commit) |
|---|---|---|---|---|---|
| tuning | 1 | `/home/prayas/gcpsig-sealed/event_coding/rater_b_tuning_round1.json` | `22ca4a2a6ba1091b5dc9d8e9abcb2747c0b1f9b3ba61fbb70e444bb3297ad85c` | 42 | the commit that adds this row, 2026-12-05, before rater A submitted tuning |
| tuning | 2 | `/home/prayas/gcpsig-sealed/event_coding/rater_b_tuning_round2.json` | `7fc11dc54176ab1520c3a82cf19c7612625aeb94dc887c450db9564fa0bfedc8` | 42 | the commit that adds this hash, 2026-12-07, under rubric `da296b45…`, before rater A submitted round 2 |
| main | 1 | `/home/prayas/gcpsig-sealed/event_coding/rater_b_main_round1.json` | `c4858fa3657b4d548df6e77cb553ae6b4f1ae63779475aa9b7b22f6e3a8c573a` | 468 | the commit that adds this hash, 2026-12-10, under rubric `da296b45…`, before rater A submitted the main set |

**Where the tuning file is, and why not at step 4's path.** The agent could not write to `~/.claude/jobs/event_coding/`, because the Claude Code harness protects that folder. It wrote the file to the session's scratch directory instead and reported its path, hash and count. The session copied it unopened to the path above, outside the repository, and made it read-only. The copy's SHA-256 matches the hash the agent reported. Later stages are written to the same directory. Nothing else in the procedure changes, and the file stays unopened until rater A has submitted tuning.

**The main-set run (2026-12-10): two things to disclose.**
- **It was interrupted and resumed.** The fresh agent was stopped by a usage limit after reading the two files and before writing any code. After the limit reset, the same agent was resumed with one line: "Your run was interrupted by a usage limit. Continue the task from where you stopped, under the same instructions." Nothing else was added to its context. It wrote the file to the session's scratch directory, as at the tuning stage. The session copied it unopened to the path above and made it read-only, and the copy's SHA-256 matches the one the agent reported.
- **One search result showed a GCP statistic.** The agent's final reply carried a process note: one web search for an opaque title returned a gcpdot.com result that showed a statistic about how GCP's data behaved during that event. The agent says it did not open the page, set the statistic aside, coded the event on the world-event facts alone, and blocked that domain for every later search. Asked afterwards for the event and the query only, it gave event **471** and the query `"Portal Activation" November 23 2013 global meditation`. The session saw neither the result nor the statistic. This is one concrete instance of the limit stated above, and the same bound applies: by the disagreement rule, B can take event 471 out of §6.9.3, but it cannot place it in a category rater A did not also choose. Rater A, coding before B's file was opened, chose `scheduled_low_broadcast` for event 471, and so did B, so it enters that category by agreement. On 2026-12-12 the owner decided that the disclosure is the whole treatment: 471 keeps the category both raters chose and is not forced to `unclassifiable` (`docs/alternatives_diagnostics.md` 2026-12-12).

**Rater A's submissions, frozen.** The page lets a rater rewrite their own submission, so each submitted stage is copied, as the page's `submitted` document, to a read-only file beside B's, and its hash is committed here.

| stage | round | file | SHA-256 | events | submitted (UTC) |
|---|---|---|---|---|---|
| tuning | 1 | `/home/prayas/gcpsig-sealed/event_coding/rater_a_tuning_round1.json` | `220ca845d09528f3281bac91a0990826fbd8dfd924d543e75c6bbe0a8b426f44` | 42 | 2026-12-06 16:08:19 |
| tuning | 2 | `/home/prayas/gcpsig-sealed/event_coding/rater_a_tuning_round2.json` | `c739046825b3fd26d79a77f02457099afabb07b3b84b39b9b6cac76e08d52b23` | 42 | 2026-12-10 14:34:11 |
| main | 1 | `/home/prayas/gcpsig-sealed/event_coding/rater_a_main_round1.json` | `bf14607ccabfa39631c48e6c1469a9e4fb0a91c61a4ec3a5518b52fbbd5b42b3` | 468 | 2026-12-12 07:04:16 |

**How the main set was frozen (2026-12-12).** The `submitted` document was read once through the artifact database, and the frozen file was written from that read's own record in the session transcript, with no codes retyped by hand. Before writing, the script checked that the document is version 3 of `submitted/u_fqzJdHVcJKJnRskgZKNyWA`, that the main field carries round 1, rubric `da296b45…` and 468 codes, each in one of the four categories, and that the page's two tuning fields still equal the two frozen tuning files. B's main file was opened only after this row was committed.

**κ by round.** §9.4's κ reads the 41 tuning windows once each: #44 is read through #43 (amendment 2026-12-08, sixteenth entry). Tuning, round 1: **0.358**, 24 of 42 alike, as recorded before that rule. Read once, it is 0.366, 24 of 41 alike. Both are below 0.6, so the rubric is sharpened and both raters recode once (`docs/alternatives_diagnostics.md` 2026-12-07). Round 2 runs under the rubric at `da296b45…` (`docs/amendments.md` 2026-12-07): both raters recode the 42 tuning events once, rater A from blank codes and without B's round-1 codes, and B sealed before A submits. Tuning, round 2 (final): **0.516** (175/339), 29 of 41 alike. It was first recorded as 0.494 (38/77), on all 42 events, and corrected on 2026-12-12. It is still below 0.6, so §10 demotes §6.9.3 to exploratory, and no further recode is allowed (`docs/alternatives_diagnostics.md` 2026-12-10). The main set is still coded, under the rubric at `da296b45…`, and the sheets carry round 2's tuning codes.

## The locked files (frozen 2026-12-12)

The owner gave the word on 2026-12-12. `scripts/study1_event_category_lock.py` ran at `38176f05` on the pinned registry (`data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1…7820`). Before writing anything it checked each of the four frozen files against its hash in the tables above, and each of rater B's seal commits against the time rater A submitted the same stage. It then wrote the files below once, read-only, and read them back as the battery reads them. The locked coding passes `battery_run.coding_failure` against the two sheets. A read-only copy of each is at `/home/prayas/gcpsig-sealed/auxiliary/`.

| §11 key | file | SHA-256 | rows |
|---|---|---|---|
| `event_category` | `data/auxiliary/event_category_locked.csv` | `a1822d37dd44c40bd2953b50910ab2faf648ebf7113bd5816282dd1d19177ece` | 510 |
| `event_category_first` | `data/auxiliary/event_category_first.csv` (rater A, the owner) | `8dda30fd5075013dc4cc3dad66720070cb954fd89c6a7b1e154a643dd99e1a21` | 510 |
| `event_category_second` | `data/auxiliary/event_category_second.csv` (rater B, `claude-opus-5-5`) | `b88b7c2e59920f1db72dcf12232608bab9a064c7ddf0e6e824fd9b2019c1fb26` | 510 |
| (provenance, not a §11 key) | `data/auxiliary/event_category_provenance.json` | `4d8017ea29b59f733487607d4de564149803d72b362eebb7ab9b0f11ef18dace` | |

The three hashes are pinned in `configs/auxiliary_manifest.yaml`.

**What §11 records for the event categories** (its table's row: raters and dates, and for the model rater its model, its prompt and its sealed codes' SHA-256). Each item is in the provenance file, and here:
- **Raters.** Rater A is the owner, the first rater. A recorded no rule number, so `rule_matched` is blank on A's sheet. Rater B is `claude-opus-5-5`, the second rater, run as a fresh agent on the prompt above. Its limit is stated beside κ in the battery record (`battery_run.kappa_entry`, `second_rater`).
- **Codes read.** Tuning round 2, the final round on which κ is read, and the main set's round 1, for 510 events. Round 1's tuning files are not read.
- **Dates and hashes:**
  - rater A's tuning codes were submitted 2026-12-10 14:34:11 UTC and frozen in `fe5266fa`;
  - rater A's main-set codes were submitted 2026-12-12 07:04:16 UTC and frozen in `6cf6080c`;
  - rater B's tuning round 2 was sealed in `ae293acc`, authored 2026-12-06 16:29:56 UTC;
  - rater B's main set was sealed in `01229922`, authored 2026-12-10 15:40:35 UTC.
  The files' SHA-256s are those in the two tables above.
- **Prompt and rubric.** The prompt section's SHA-256 is `a68f11b40ae8a849b8023f35eef784aea7e21a68c788094bae053512a1a460ae`, the same at both of B's seal commits as at the build. The rubric is `configs/event_category_rubric.md`, sha256 `da296b45621f8b5a8c0925f6da09b32a730d0b40124445a9b7d445a0d44c1cf4`.
- **Counts.**

  | set | events | coded alike | diffuse_onset | scheduled_low_broadcast | broadcast_synchronous | unclassifiable |
  |---|---|---|---|---|---|---|
  | tuning | 42 | 29 | 19 | 9 | 1 | 13 |
  | main | 468 | 335 | 199 | 122 | 13 | 134 |
  | all | 510 | 364 | 218 | 131 | 14 | 147 |

  κ is in `docs/alternatives_diagnostics.md` 2026-12-10 (corrected) and 2026-12-12.
