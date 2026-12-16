# Freeze provenance — what was fixed before the outcome data could be seen

**Status: evidence record, assembled 2026-07-28; last reconciled 2026-08-03; status refreshed
2026-11-08, on a change in archive reachability (§2, row 2026-11-07). Not a claim of result.**

Pre-registration answers the question *"could these choices have been tuned to the
answer?"* with a promise. This project can answer it with a **fact**: the GCP outcome data
was unavailable for the entire life of the repository. This file marshals the evidence for
that, and — more importantly — states precisely where it stops.

> **Narrowed 2026-11-08.** The sentence above is not supported as written. On 2026-11-07 GCP's
> daily files were found served again. The last check that found them closed was 2026-05-06, and
> GCP's director wrote on 2026-05-22 that the data was not yet available. What the evidence now
> supports is set out in §1's note.

It exists now rather than later because the evidence is **perishable**. Contemporaneous
404s, dated diagnostics and a public outage notice are cheap to assemble today and
progressively harder to reconstruct once the situation changes.

### How this file is maintained

It holds two kinds of claim, and they take **opposite** maintenance rules.

**Historical facts** — the repository postdating the outage, the dated 404s, the family
freeze dates — are true forever once true. **They are append-only.** Editing one destroys
the very evidence the file exists to preserve. A correction to a historical row is made
*beside* it with a date, never over it (§3 is the worked example: the fixture contradiction
stays visible, and its resolution is stamped rather than substituted).

**Present-tense status** — how many commits are unpushed, whether `pre_registration.md` is
still DRAFT, whether the archive is reachable — **decays**. Left alone it does not stay
neutral; it silently becomes false, and by this file's own §3 argument, one stale claim
invites a reader to discount the historical rows that actually matter. So status claims are
written **anchored to the date they were true**, with the current position beside them.

**Status is refreshed on a trigger, not at convenience.** The triggers are the events this
file is about: a push, an OSF or other external timestamp, a change in archive
reachability, or a change in `pre_registration.md`'s lock state. This matters because the
decay is not symmetric — some stale claims (like an unpushed-commit count) understate the
record and would be pleasant to update, while others do the reverse. Refreshing only the
flattering ones is a bias with a respectable-looking cover story, so the rule fires on
events rather than on whoever notices.

Note what this file does **not** do: it is an *index* to evidence, not the evidence. The
witnesses are server-side git timestamps, the third-party outage notice, and any external
registration — none of which this document can manufacture. Maintaining it buys
credibility, not provenance. Provenance comes from §5.

---

## 1. The claim, stated narrowly

> Every analytical decision in this repository — the six Study-2 salience families, the
> correlation-structure arm, the content-novelty spoke, the sweep apparatus, and Study 1's
> protocol — was fixed while the GCP RNG archive was **inaccessible**, not merely unread.

The proposal's own wording for the weaker version is "frozen … before any RNG contact"
(`proposal_study2.tex`, `sec:preregistration`). The evidence below supports the stronger
version: RNG contact was not declined, it was **impossible**.

This is a claim about the **outcome** side only. See §4 — it is emphatically *not* a claim
that the project was blind to everything.

> **Narrowed 2026-11-08: "impossible" is shown only up to 2026-05-22.**
>
> - **The daily files** answered 404 on 2026-05-06 and were served again on 2026-11-07. No
>   check of that route came between.
> - **GCP's director wrote on 2026-05-22** that the data would be available again, that the
>   extract function would be different, and that this might take a couple of weeks. That was
>   his reply to the owner's own request (§2, rows 2026-04-07 and 2026-05-22). His word is the
>   latest evidence that the data could not be had.
> - **The new extract function** that reply promised is on the server dated 2026-08-02, and the
>   Internet Archive witnesses it by 2026-09-10 (§2, row 2026-08-02).
> - **The CGI** answered 404 on 2026-08-01, but that was the old form's script, a different route
>   from the daily files.
>
> So the daily files most likely came back between 2026-05-22 and 2026-09-10, probably around
> 2026-08-02, but nothing records one being served before 2026-11-07.
>
> **For decisions made after 2026-05-22, the stronger claim falls back to the weaker one.**
> That covers most of this repository, including all of Study 2's salience design from June. The
> evidence is that RNG contact was **not made**:
> - git history has only ever added one archive file, the §3 fixture;
> - on 2026-11-08 no other was found on the machines the project ran on (§2, that date's row).
>
> It is no longer evidence that contact **could not have been made**. That is absence on disks
> searched afterwards, which is weaker than a closed server.
>
> **From 2026-11-07 the data can be fetched,** and keeping the outcome unread before lock-in
> rests on conduct. The proposal's own wording, "frozen … before any RNG contact", is the claim
> that remains, with this record as its support.
>
> Recorded beside the claim and not over it, per this file's own rule.
>
> *Refreshed 2026-12-16:* **real daily files were first fetched on 2026-12-16 at 09:27 UTC**, after
> the registration commit R and the OSF registration (08:56 UTC). They are the tuning set's alone,
> 1998-08-01 to 1999-12-31, which the Lock-in clause allows after R
> (`docs/phase1_diagnostics.md` 2026-12-16). "RNG contact was not made" therefore holds for
> everything fixed up to R, and after it only for the main set, 2000 to 2015, which is not
> requested before K.

---

## 2. Timeline and evidence

| date | event | evidence, and who can check it |
|---|---|---|
| **2026-04-03** | GCP hosting suffers catastrophic hardware failure; active data collection and linked features end | `global-mind.org` front page: *"Catastrophic hardware failure at our hosting service destroyed supporting structure ending active data collection and linked features on 3 April 2026."* **Third-party, not ours.** (Reported 2026-07-28; see §5 — this page should be captured.) |
| **2026-04-07 / 04-08** | The owner asks GCP's director for a bulk download of the whole 1998–2015 archive, for an independent analysis | The owner's Gmail thread "Data", shown 2026-11-08; Google's server times. The reply (2026-04-08) says that the site was coming back online and did not yet seem fully recovered, and that its menu would link to the data facilities. His replies are reported in this file in paraphrase and are not quoted; the thread stays with the owner. No data was obtained. Recorded because it shows the project **sought** the outcome data before the repository existed. That is a fact a sceptic is entitled to, and it is also why the later replies are evidence. |
| **2026-05-04** | Repository begins | `git log --reverse`: first commit `aac943c` "Initial scaffold". The repo **postdates the outage by a month.** |
| **2026-05-06** | Bulk download implemented to GCP's published wget protocol; **both endpoint families return HTTP 404**, re-verified twice in-session | `docs/phase1_diagnostics.md` §"Bulk archive download", recording the response and the `Apache/2.4.52 (Ubuntu)` server banner. Contemporaneous, dated. |
| **2026-05-22** | GCP's director says the data is **not yet available** | Same thread. The owner asks whether "the GCP 1.0 data collected so far [is] still available to download". The reply the same day says that the data will be available, that the extract function will be different, that this may take a couple of weeks, and that he will change the data facilities menu when it is. **Third-party**, with Google's timestamp. It is the latest evidence that the data could not be had. |
| **2026-06-06 →** | *All* Study-2 salience design begins | `git log -- docs/gcp3_exploratory_design_notes.md`: first commit `74fb8c3` (2026-06-06). Families frozen through June; content-novelty frozen **2026-07-07** (§17). Every one postdates both the outage and the verified 404s. |
| **2026-08-01** | The archive front end is **live and materially unchanged since May**; the data CGI still **404s** — a stable condition ~3 months on | `https://global-mind.org/` returns 200 and still carries the outage notice quoted in row 1 *verbatim*. `/extract.html` is served, and its form still targets `cgi-bin/eggdatareq.pl`, which returns **HTTP 404** behind `Apache/2.4.52 (Ubuntu) Server at global-mind.org Port 443` — **the same server banner recorded on 2026-05-06** in `phase1_diagnostics.md`. So this is the *same* condition re-verified after ~3 months, not a new one. Re-checkable: `curl -sS -o /dev/null -w '%{http_code}' 'https://global-mind.org/cgi-bin/eggdatareq.pl?z=1&year=1998&month=8&day=21&stime=00%3A00%3A00&etime=23%3A59%3A59&gzip=Yes&idate=Yes'`. |
| **2026-08-02** (server time; Internet Archive by **2026-09-10**) | The extract function changes, as the 2026-05-22 reply said it would when the data returned | `data/extract.html` is now a "Daily Basket Data Request" form posting to a new script, `cgi-bin/eggdatareq.py`. The old "Custom Basket Data Request" form, posting to `eggdatareq.pl`, is kept as `extract_oldserver.html`. Both pages carry 2026-08-02 in the server's listing, a time the server sets. The Internet Archive's capture of 2026-09-10 shows the new form, and its capture of 2026-01-23 the old one: a **third-party** witness. This dates the change of form. It does **not** show any daily file being served, and the Archive holds no 2026 capture of one. |
| **2026-11-07** | GCP's **daily files are served again**; the wget manifests and the old form's CGI are not | `docs/phase1_diagnostics.md` 2026-11-07. `data/eggsummary/<year>/basketdata-<date>.csv.gz` answers 200 with `application/x-gzip` for 9,679 days from 1998-08-05 to 2025-10-31, with 429 days of 1998-08-01 to 2026-04-03 missing. `wget/wget<year>.html` answers 404 for every year but 2018. `cgi-bin/eggdatareq.pl`, the old form's script, answers 500, and the new form's `eggdatareq.py` was not tried, since a request returns trial data. Probed by 745 HEAD requests and 44 GETs of HTML pages; **no `.csv.gz` body was requested**. The front page still carries row 1's notice verbatim. Server file times (2026-04-27, 2026-08-02) do not date when the files began to be served. |
| **2026-11-08** | No archive file other than the §3 fixture in git history or on the project's machines | `git log --all --diff-filter=A --name-only` has only ever added `tests/fixtures/basketdata-1998-08-21.csv`. A search for `basketdata-*` found no other file on the workstation (home and `/mnt/d/gcp-study2`), on Atlas (`/hpctmp/e1353371`) or on Vanda (home). Each search also found the fixture's copies in the clones, as a control that it can find a file at all. **Two searches did not finish:** Atlas home and Vanda `/scratch/e1353371` each ran past a 23-minute limit and were stopped, so they are unsearched. This is **absence on those disks after the fact**, not a record of what was read. |
| ongoing | The code **cannot** silently consume RNG data | `ArchiveGatedSignatureProvider` and `ArchiveGatedCorrelationProvider` *raise* rather than return placeholder values; archive-dependent tests carry `xfail` markers naming the reason. A run that needed real signatures fails loudly. *2026-11-08:* the providers still raise. `download_archive` could fetch nothing while it depended on the manifests. A date walk that can fetch is drafted on branch `archive-download-route`, and its network test fetches no trial data before lock-in. *2026-11-19:* the date walk is on `main`. Its network test still asks for headers only, and the test that would fetch a day is skipped until lock-in. |

**Retraction, 2026-08-01 (same day, before any external use).** The 2026-08-01 row above
first read *"`noosphere.princeton.edu` no longer resolves in DNS at all"*, and inferred
decommissioning from it (commit `987ef42`). **That inference was wrong and is withdrawn.**
`noosphere.princeton.edu` is a **legacy** hostname; the project's live host is
`global-mind.org`, which this repository had already been using since at least 2026-05-05
(`phase1_diagnostics.md`, that date's entry, which names `global-mind.org` explicitly). The
legacy name's absence from DNS is a **migration artefact and carries no evidential weight
about the archive's fate.** The error was checking a stale URL — `CLAUDE.md` still pointed
at `noosphere.princeton.edu`, now corrected — and reading significance into its absence
without first checking the host the repo actually uses. Recorded rather than silently fixed
because a provenance file that quietly edits its own bad inferences is worth less than one
that shows them being caught; and because the failure mode (trusting an internal stale
reference over a live check) is the same one this file exists to guard against.

**The structural point:** the salience side (GDELT) was fully available and was pulled and
inspected; the outcome side (GCP RNG) was never obtainable at all. The design is therefore
*outcome-blind by circumstance*, which is the property that matters for the
analytical-flexibility critique — the design could not have been steered toward an answer
nobody could see.

*Qualified 2026-11-08:* "never obtainable" is shown only to 2026-05-22, by GCP's own word. For
the time after that, the outcome side was **not obtained**, which is §1's note.

---

## 3. One real-data exception, stated plainly

`tests/fixtures/basketdata-1998-08-21.csv` **is genuine GCP archive data** — 2.3 MB,
86,409 rows, real 1998-08-21 timestamps, four eggs reporting. It was committed in the
initial scaffold (`aac943c`, 2026-05-04) and is used by `tests/conftest.py` and the Phase-1
parser/pipeline tests to validate the CSV format against
`global-mind.org/basket_CSV_v2.html`.

Disclosed here rather than omitted, because a sceptical reader who found real data in a
repository claiming "we could not look" would be right to discount everything else in this
file. What it does and does not touch:

- **Study 2: untouched.** The analysed span is 2015-02-19 → 2026-04-03. A 1998 file lies
  **outside that span entirely** and contributes no bin, no signature and no RNG value to
  anything Study 2 computes.
- **Study 1: one day of roughly ten thousand**, used for parser validation. It cannot
  inform where an effect sits, and the Phase-1 gate it serves (reproducing the published
  Stouffer Z = 7.31) is a *format and pipeline* check that no single day can satisfy.
- **It contradicted two written rules, and that is now reconciled.** `CLAUDE.md` stated
  fixtures were "small synthetic arrays only; **never** raw GCP data" and its do-not list
  said "do not commit raw GCP data." The repository violated both, deliberately and from
  day one. **Resolved 2026-08-01** by the first of the two options recorded here: the file
  is *kept*, and `CLAUDE.md` now carries a named carve-out ("The one real-data fixture")
  giving the rationale — a synthetic equivalent would be generated from our own reading of
  the CSV spec, so it could only confirm that the parser agrees with its writer, never
  catch a format we had misread — together with the scope limit that no second exception
  is added without the same written treatment. Recorded because an unreconciled rule is
  worse than either option: it makes every *other* rule look decorative.

**A further reader of the same file (added 2026-11-11).** §6.8 item 1 requires that the
generator of its pseudorandom clone be "committed before any archive file but the disclosed format
fixture" is read. That generator, `gcpsig.controls.pseudorandom_clone`, was written and tested
against this one file (`tests/controls/test_pseudorandom_clone.py`). What it takes from the file is
its format and which samples the day holds. It reads the day's values only through the parser's
check that the file is well formed, and its tests show the clone is the same, byte for byte, when
every one of those values is changed. No other archive file had been read when it was committed.
`CLAUDE.md` named only the file's earlier readers, `tests/conftest.py` and the Phase-1 parser and
pipeline tests, until 2026-11-12, when this reader was added there.

**A second file from GCP, and why it is not a second exception (added 2026-11-05).**
`configs/rotten_eggs_source.txt` is a verbatim copy of `global-mind.org/rotteneggs/`, GCP's
published list of faulty egg-periods. It holds egg IDs and date ranges and no trial value, so it
is not archive data. It was fetched on 2026-11-05, when the fixture above was the only RNG data the
project held. Three
choices were made on the text of `errors.html`, `gcpdata.html` and `analysis_chi.html` the same
day (`docs/amendments.md` 2026-11-05, third entry): the list verbatim as the headline exclusion,
the page's further prose as a sensitivity arm, and the seven eggs it names as unsynchronised out
of Phases 3-5. What a sceptic should know: that prose does describe faults in numbers (egg 1022,
"all high trials, ranging from 110 to 124, mean 118.121"), so the project has read a summary of a
few hardware failures. None of it mentions an event, and the list's dates were not compared with
the event calendar when these choices were made.

**A third file from GCP: the egg-host table (added 2026-11-20).** On the owner's word of
2026-11-20, GCP's egg-host page and the data file it is built from (`markers.xml`) were fetched,
so that §6.9.1's device mapping and §6.9.2's coordinates can be written against the real format.
The file gives each egg-site's device, coordinates, host, start date and comments, and holds no
trial value; it stays out of tree, under `data/auxiliary/`, and its hashes and contents are
recorded in `docs/auxiliary/egghosts_provenance.md`. What a sceptic should know: its comments
record outages and transfers by date ("OFF 2007?", "No data"), as the error list does, and none
mentions an event.

---

## 4. What this does **not** establish

- **Not blindness to the literature.** The GCP's published claims — the cumulative
  Stouffer Z = 7.31, Bancel's XOR-cancellation critique, the Nelson/Bancel network-size
  statements — are public, were known, and are cited throughout the proposal. The design
  was made *knowing the published aggregate result*, and a design can be shaped by that
  even with no access to raw data. Outcome-blindness is not hypothesis-blindness, and this
  file does not claim it is.
- **Not blindness on the salience side.** GDELT was available and was pulled at full span.
  The salience functions were designed against data we could and did inspect. That is by
  design — the proposal freezes the spokes "on GDELT-internal or theoretical grounds" —
  but it means "blind" without qualification would be false.
- **Not an external timestamp.** Local commit dates are author-settable (`git commit
  --date`). Only *pushed* commits carry a server-side time the author cannot forge.
  *As of 2026-07-28, **3 commits were unpushed**; as of **2026-08-01** the repository is
  pushed through `1cdbd33`, so every commit named in this file now carries a server-side
  timestamp.* That closes §5 item 2 for the present state — it does **not** upgrade the
  claim, because a push witnesses when the server first saw a commit, not when its content
  was authored. Study 1's `pre_registration.md` remains **DRAFT — not yet submitted to
  OSF** (its own header, verified 2026-08-01), and `configs/registered.yaml` does not yet
  exist, so **no independent registry witnesses any of it.** §5 item 3 is still open and is
  still the highest-value item in this file.
  *Refreshed 2026-11-08:* `origin/main` is at `2e05cd0` with one commit on `main` unpushed
  (`996d0fe`). `pre_registration.md` is still DRAFT and `configs/registered.yaml` is still
  absent, so no external registry witnesses anything yet.
  *Refreshed 2026-12-15:* Study 1 was split into a repository of its own by removing Study 2's files
  from every commit. Author and commit dates are as they were, but every later hash changed and GitHub
  receives the whole history at once, so **the new repository's push times witness nothing before the
  split**. The server-side times this item relies on belong to the original commits, in the undivided
  private repository, which is kept. `docs/commit_map.tsv` ties each commit this file names to the one
  here.
  *Refreshed 2026-12-16:* `pre_registration.md` is **registered on OSF** (DOI 10.17605/OSF.IO/Z8UCJ,
  public, registered 2026-12-16 08:56 UTC), so an independent registry now witnesses it. The
  registration holds `pre_registration.md`, `amendments.md` and `proposal_v2.pdf`, each
  byte-identical to the registration commit R, `0ff8ad6ba30a9ffdba5a7b8c8bbab646f9c24409`, and states R's hash.
  OSF witnesses those three files and that hash as of that time. It does not witness when anything in
  them was written, nor the code R names, which is in a private repository until release.
  `configs/registered.yaml` is still absent, as it must be until the calibration commit K.
- **Not a guarantee about future conduct.** It says what was impossible until now, not what
  discipline will hold once data becomes available.
  *Refreshed 2026-11-08:* the data became available again at a date that can only be bracketed,
  most likely between 2026-05-22 and 2026-09-10 (§1's note), and the daily files are served as
  of 2026-11-07. From then on, keeping them
  unread until lock-in is a matter of discipline.

---

## 5. Perishability — what to do while it is still cheap

1. **Capture the GCP outage notice.** The `global-mind.org` statement is the only
   third-party element of this record, and it is a live web page that can change. Archive
   it (Internet Archive / a dated screenshot committed under `docs/`) so the claim does not
   rest on a quotation of a page that may later differ.
   *2026-11-08:* the page was fetched (sha256 `0db64904b145272c2fb53b0fd7eebc68aa6e2799cc097b38924ed15c8529b670`)
   and still carries the notice verbatim. It is kept outside the repository, as GCP's pages are,
   so this item stays open for an Internet Archive capture.
2. **Push.** For a project whose defence is "fixed before we could look," pushing is an
   *evidentiary* act, not a backup: it converts a forgeable local date into a server-side
   timestamp. Unpushed work is unwitnessed work. **Current as of 2026-08-01: pushed through
   `1cdbd33`, nothing outstanding.** This item is never permanently "done" — it re-opens
   with the next commit, which is why it is a trigger for refreshing §4 rather than a task
   to tick off.
3. **Get one external timestamp of the frozen artifacts.** An OSF registration (or any
   trusted timestamping of the spec hashes) turns "our git history says so" into something
   a sceptic need not take on trust. This is the single highest-value item in this file.
   **Open as of 2026-08-01.** Note that it is the only item here that raises the *ceiling*
   on what this file can claim; items 1 and 2 protect the evidence that already exists,
   whereas this one adds a witness the author cannot influence at all.
   **Done for Study 1 on 2026-12-16:** DOI 10.17605/OSF.IO/Z8UCJ (§4 says what it witnesses).

**Triggers for refreshing the dated status claims in §4** (per "How this file is
maintained", above): a push; an OSF or other external timestamp; a change in archive
reachability; a change in `pre_registration.md`'s lock state. Refresh on the event, not on
noticing — several of these claims are self-critical, and updating only the ones that have
turned flattering would bias the record while looking like diligence.

---

## 6. A material correction the outage notice forces

The codebase says the archive is **"under repair"** and that archive-gated tests "will
switch from xfail to xpass **once the archive is restored**"
(`src/gcpsig/acquisition/download.py`, the `xfail` reasons in `tests/alternatives/`,
`tests/anomaly/`, `tests/study2/`). That framing assumes restoration.

GCP's own statement does not support it: a *catastrophic hardware failure* that *destroyed
supporting structure*, **ending** active data collection. That is not a repair notice.

This does not necessarily mean the 1998–2026 data is gone — "linked features" reads as the
serving infrastructure, and the historical record may exist in mirrors, with collaborators,
or in the Internet Archive. But the project should **stop assuming restoration** and treat
data recovery as an open question with an owner and a plan (the routes already logged in
`gcp3_exploratory_design_notes.md` §16 — Wayback of the data directories, published
per-paper statements, asking the GCP team directly — were sketched for reconstructing egg
counts and apply here at larger scope).

If the archive does not return, every archive-gated item in this repository is blocked
**permanently**, not temporarily, and that changes what the deliverable is. Better to
confront that now than to discover it as a slow disappointment.

**Update 2026-08-01 — re-verified after ~3 months; the position stands, on weaker grounds
than first written.** An earlier version of this paragraph argued the evidence had "moved
further against restoration" because `noosphere.princeton.edu` had left DNS. **That was
withdrawn the same day** — see the retraction under §2; the legacy hostname's absence is a
migration artefact and means nothing here.

What the re-check actually shows is *stability*: `global-mind.org` is live, the outage
notice is unchanged, `/extract.html` and the data-tools documentation are all still served,
and `cgi-bin/eggdatareq.pl` still returns 404 behind the same Apache banner recorded on
2026-05-06. Nearly three months of an unchanged front end with a dead data endpoint is
consistent with the notice's own wording — *linked features* ended — and gives no sign of
restoration in progress.

That is corroboration, not proof. A maintained site is if anything mildly *encouraging* for
recovery prospects: someone is still keeping the pages up, which makes "ask the GCP team
directly" (§6, route iv) a live route rather than a formality. The operative conclusion is
unchanged and is the modest one — **do not plan around restoration** — while the recovery
routes above stay open and now look like the only ones.

**Update 2026-11-08: the daily files are back, with gaps** (`docs/phase1_diagnostics.md`
2026-11-07). The files run from 1998-08-05 to 2025-10-31: 9,679 files, 33.3 GB. Two parts of the
§6 position change:
- **"Do not plan around restoration" is superseded for the files that exist.** The download is
  about three days at GCP's requested rate.
- **The open question is now which days are missing.** These are 31 of Study 1's 6,362 days,
  where four accepted formal events fall, and 416 of Study 2's 4,062. Nothing after
  2025-10-31 is served, so Study 2's span, which runs to 2026-04-03, loses its last 154 days.

`retrieval.html` names raw data on GCP's own server, so asking the GCP team directly is still
the route for the gaps. The front page's script URLs carry Wayback Machine rewrites, which
suggests the site was rebuilt from an Internet Archive copy.

---

## 7. The optimization arc — what we saw, and when

Between 2026-07-23 and 2026-08-03 the Study-2 pipeline was rewritten repeatedly for memory:
nine representation changes, four OOM-killed cluster runs, and a 66-hour assembly that
finally succeeded. A sceptic is entitled to ask the obvious question — **the code was changed
over and over while runs were producing output; how do we know the changes were not steered
by what the output showed?**

The answer has two independent parts, and the second is the stronger.

**There was nothing to steer toward.** The steering worry is that an intermediate *result*
influenced a choice. Study 2's result is an association between GDELT salience and GCP RNG
behaviour, and the RNG side has never been obtainable (§1, §2). Every number seen during this
arc was on the salience side or was pure engineering telemetry:

- salience distributions and ranges (e.g. `sal_gkg_breadth ∈ [0.011, 1.0]`), and per-series
  defined / empty / missing bin counts;
- the six-state absent-bin taxonomy's histogram;
- peak RSS, wall-clock, µs-per-triple, articles-per-day, queue states.

None of these is, or is a proxy for, the outcome. **No quantity linking salience to an RNG
outcome has ever been computed, because the input to compute it does not exist.** A decision
cannot be steered by a result nobody has seen.

**And the changes provably could not move the numbers anyway.** This is the part that does
not rely on describing our own conduct. Each change is recorded in
`docs/optimization_ledger.md` with the *class* of claim it makes and the evidence that
certifies it. A change that provably cannot alter output cannot have been steered toward an
answer — that is a statement about mathematics, not about intentions.

**With two disclosed exceptions**, both in that ledger and both material to this claim:

1. `total_surge_sum`'s summation order changed, a genuine ≤1 ULP difference. It is defensible
   in the direction that matters — the previous order was Python-hash-seed dependent and
   therefore *not reproducible across processes* — but it is a numerical change, not an
   equivalence, and the judgement that it needs no protocol amendment is flagged there for
   re-examination.
2. The name interner introduced a ~10⁻²¹ digest-collision risk that exact string comparison
   did not carry.

**And with one structural limit.** Most equivalences were verified at *fixture* scale and
then run at 389,856 bins. The unoptimized code can never be re-run at full span — it does not
fit, which is why it was optimized — so "the optimization did not change the full-span result"
is, at present, **unfalsifiable**. The ledger names this and proposes the remedy (a mid-scale
run where both implementations fit). Stated here because a reader assessing this file's
central claim should not have to find it in an engineering log.

The environment those results were computed in is recorded at
`docs/environments/cluster-atlas-gcpsig-env.md`, including the one version drift found
between it and the environment where the equivalences were verified — measured, and shown to
change nothing.

---

## 8. The committed Study-2 L1 is not self-describing, and this is the key

Added 2026-09-10, `streaming/` chunk 1 round 1 (finding K3).

`docs/study2_gkg_projection_spec.md` §3.3 commits the frozen GCAM column order to be
*"recorded as cache metadata"*. It was not. Probed at `28bd647`: `L1_SCHEMA.metadata` was
`None`, the `gcam` field carried no metadata, and a table written through the production writer
had an empty arrow `key_value_metadata`. The `gcam` column is a
`fixed_size_list<float32>[295]` in which **a dimension's meaning is its index**, so the vector
is uninterpretable without the resolving key.

`l1_schema()` now stamps the order, the dimension count and the config schema version onto every
table it builds — but **the committed artifact predates that and will not be re-emitted**: the
raw zips are deleted after reduce by route-A design, and re-emitting it would mean re-streaming
the whole span, which this project does not do. The full-span L1 (20,220 partitions, transferred
2026-07-22) and the 389,856-bin L2 built from it in 2026-08-02 therefore travel with no
self-description, on media divorced from any git checkout — `/mnt/d/gcp-study2/study2_l1`,
`/mnt/d/gcp-study2/l2.parquet`, and the Atlas copies.

**Correction, 2026-09-13.** The sentence above also said *"the GDELT CDN has been dead since
2026-04-03"*. **That was false, and is withdrawn.** 2026-04-03 is the GCP's hosting failure (§2),
not GDELT's. Every slice of the committed pull was fetched after 2026-06-06 — the fetch code's
first commit, and the date of a recorded live sample — and reduced by 2026-07-17; the CDN's state
today is unrecorded. The conclusion stands on the other leg alone, but that leg is a decision, not
an impossibility. The phrase had no source when first written (`8b88fe8`, 2026-08-06) and had been
copied into thirteen other places; measured and corrected in
`study2_acquisition_diagnostics.md` 2026-09-13 (`acquisition/` chunk 1, finding K3). Twelve of the
thirteen were corrected in round 1. The thirteenth, worded "a dead CDN" in `test_stage.py`, did not
match round 1's search and was corrected by the round-2 claims lens (C3). Recorded here
rather than silently edited, for the reason §2's retraction gives.

**So the key is pinned here instead.** The 295 slots of every `gcam` vector in those artifacts
are indexed by `column_order` in:

| | |
|---|---|
| file | `src/gcpsig/study2/gdelt/projection/gcam_dimensions.json` |
| md5 | `e344b7350eee2d30f65ff2fb2573daef` |
| sha256 | `cdb92f0fee0c0e794370c0757859e6fe29f2cb528508d9b6edd4497fefbeff35` |
| `schema_version` | 1 |
| dimensions / `column_order` length | 295 / 295 |
| frozen in | `1b433db`, 2026-06-07 — *"freeze GCAM dimension set (route A, Stage A)"* |

That commit is the only one that has ever touched the file, which is what makes the pin
trustworthy: there is no intermediate version the artifact could have been written under.

**What this does not establish.** The digest identifies the file *now in the repository*, and the
argument that it is the one that wrote the artifact rests on the single-commit history above plus
`_verify_frozen_config`'s internal-consistency check (2026-08-22, finding F8) — not on anything
recorded inside the artifact. That is strictly weaker than metadata would have been, and it is
the honest state. Any future L1 is self-describing; this one is vouched for.

## References

- `docs/optimization_ledger.md` — every performance change, its claim class, and its evidence.
- `docs/environments/cluster-atlas-gcpsig-env.md` — the environment that produced the results.
- `docs/proposal_study2.tex` — `sec:preregistration` (the fixed-in-advance list),
  `sec:data-gdelt` (the span bounded above by the archive's close on 3 April 2026).
- `docs/phase1_diagnostics.md` — the dated 404 verification (2026-05-06); the daily files
  found served again, and what the archive holds (2026-11-07).
- `docs/gcp3_exploratory_design_notes.md` — the dated family freezes; §16 for the
  data-recovery routes.
- `global-mind.org` — the outage notice (to be captured; see §5).
