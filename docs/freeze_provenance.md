# Freeze provenance — what was fixed before the outcome data could be seen

**Status: evidence record, assembled 2026-07-28. Not a claim of result.**

Pre-registration answers the question *"could these choices have been tuned to the
answer?"* with a promise. This project can answer it with a **fact**: the GCP outcome data
was unavailable for the entire life of the repository. This file marshals the evidence for
that, and — more importantly — states precisely where it stops.

It exists now rather than later because the evidence is **perishable**. Contemporaneous
404s, dated diagnostics and a public outage notice are cheap to assemble today and
progressively harder to reconstruct once the situation changes.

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

---

## 2. Timeline and evidence

| date | event | evidence, and who can check it |
|---|---|---|
| **2026-04-03** | GCP hosting suffers catastrophic hardware failure; active data collection and linked features end | `global-mind.org` front page: *"Catastrophic hardware failure at our hosting service destroyed supporting structure ending active data collection and linked features on 3 April 2026."* **Third-party, not ours.** (Reported 2026-07-28; see §5 — this page should be captured.) |
| **2026-05-04** | Repository begins | `git log --reverse`: first commit `aac943c` "Initial scaffold". The repo **postdates the outage by a month.** |
| **2026-05-06** | Bulk download implemented to GCP's published wget protocol; **both endpoint families return HTTP 404**, re-verified twice in-session | `docs/phase1_diagnostics.md` §"Bulk archive download", recording the response and the `Apache/2.4.52 (Ubuntu)` server banner. Contemporaneous, dated. |
| **2026-06-06 →** | *All* Study-2 salience design begins | `git log -- docs/gcp3_exploratory_design_notes.md`: first commit `74fb8c3` (2026-06-06). Families frozen through June; content-novelty frozen **2026-07-07** (§17). Every one postdates both the outage and the verified 404s. |
| ongoing | The code **cannot** silently consume RNG data | `ArchiveGatedSignatureProvider` and `ArchiveGatedCorrelationProvider` *raise* rather than return placeholder values; archive-dependent tests carry `xfail` markers naming the reason. A run that needed real signatures fails loudly. |

**The structural point:** the salience side (GDELT) was fully available and was pulled and
inspected; the outcome side (GCP RNG) was never obtainable at all. The design is therefore
*outcome-blind by circumstance*, which is the property that matters for the
analytical-flexibility critique — the design could not have been steered toward an answer
nobody could see.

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
  --date`). Only *pushed* commits carry a server-side time the author cannot forge, and as
  of writing **3 commits are unpushed**. Study 1's `pre_registration.md` is still DRAFT and
  not OSF-locked, so no independent registry yet witnesses any of it.
- **Not a guarantee about future conduct.** It says what was impossible until now, not what
  discipline will hold once data becomes available.

---

## 5. Perishability — what to do while it is still cheap

1. **Capture the GCP outage notice.** The `global-mind.org` statement is the only
   third-party element of this record, and it is a live web page that can change. Archive
   it (Internet Archive / a dated screenshot committed under `docs/`) so the claim does not
   rest on a quotation of a page that may later differ.
2. **Push.** For a project whose defence is "fixed before we could look," pushing is an
   *evidentiary* act, not a backup: it converts a forgeable local date into a server-side
   timestamp. Unpushed work is unwitnessed work.
3. **Get one external timestamp of the frozen artifacts.** An OSF registration (or any
   trusted timestamping of the spec hashes) turns "our git history says so" into something
   a sceptic need not take on trust. This is the single highest-value item in this file.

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

---

## References

- `docs/proposal_study2.tex` — `sec:preregistration` (the fixed-in-advance list),
  `sec:data-gdelt` (the span bounded above by the archive's close on 3 April 2026).
- `docs/phase1_diagnostics.md` — the dated 404 verification (2026-05-06).
- `docs/gcp3_exploratory_design_notes.md` — the dated family freezes; §16 for the
  data-recovery routes.
- `global-mind.org` — the outage notice (to be captured; see §5).
