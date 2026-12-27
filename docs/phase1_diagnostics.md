# Phase 1 Diagnostics

Running notes on under-specified points, decisions, and open questions
encountered while implementing `src/gcpsig/acquisition/`. Items here are
*implementation-time* clarifications; pre-registered protocol decisions live
in `docs/amendments.md` if and only if they alter §6 cleaning rules or §9 of
the Stouffer reproduction algorithm.

## 2026-05-04 — Parser implementation (`parse.py`, `_gcp_format.py`)

### Decisions made on under-specified points

1. **Where the `"removed"` `day_type` classification lives.** Phase 1 spec §5
   has `load_raw_day` return `day_type ∈ {"full", "short", "removed"}`, but
   §6.4 makes "removed" a cleaning policy ("the cleaning module skips removed
   days entirely"). The parser was implemented to *classify but not refuse*:
   it parses the file's content normally and tags `day_type = "removed"` if
   the date is in `_gcp_format.BAD_DAYS_REMOVED`. The cleaning module is then
   responsible for dropping such days. Rationale: keeps the parser purely
   format-level, lets `clean.py` apply the policy, and keeps a `bad_days_spec`
   override path open for testing. If a future caller wants to reject removed
   days at parse time, that is a one-line check on the returned `RawDayData`.

2. **Type-10 `Trial size` is now validated. ✅ Resolved 2026-05-05.**
   Originally the parser skipped all type-10 records, leaving a silent path
   for downstream normalisation to misbehave if a file ever declared a
   non-default `Trial size`. `parse._check_format_meta` now asserts that
   type-10 field 4 equals `_gcp_format.TRIAL_SIZE` (200), naming the file
   and the actual value on mismatch. Other type-10 fields remain
   accepted-and-ignored (their values are not load-bearing). Covered by
   `test_parse_unexpected_trial_size_raises`.

3. **Type-13 column 3 is now cross-checked when present. ✅ Resolved
   2026-05-05.** The parser still reads the Unix epoch from column 2 as the
   authoritative timestamp, but if column 3 is non-empty it is parsed as a
   UTC `YYYY-MM-DD HH:MM:SS` string and required to agree with the epoch
   within one second. Older files (e.g. the 1998-08-21 fixture) leave
   column 3 empty and skip the check unchanged. Newer-format coverage is
   provided by `test_parse_human_readable_timestamp_matches_epoch`,
   `test_parse_human_readable_timestamp_mismatch_raises`, and
   `test_parse_human_readable_timestamp_malformed_raises`.

4. **Type-11 column 5 (human-readable timestamp) is ignored.** For lines like
   `11,2,903657600,"Start time",1998-08-21 00:00:00`, only the epoch in
   column 3 is read. The human-readable timestamp is not cross-validated
   against the epoch. Documented as a deliberate non-check; spec did not
   require it.

5. **Trial-sum cells are parsed via `int(...)` before casting to `float`.**
   This rejects accidental decimals (e.g. `"99.5"`) instead of silently
   accepting them. The cast to `float32` happens after the integer round
   trip. Cost: one extra exception path; benefit: catches malformed files
   loudly. (Spec §13 anti-patterns flag silent acceptance as a hazard.)

6. **Trailing empty fields on a type-13 line are padded with NaN.** The
   parser pads to `n_eggs` with `NaN`, treating "field absent" as equivalent
   to "field empty". Consistent with the spec's empty-equals-null rule, but
   worth flagging because some CSV writers truncate empties whereas others
   emit `,,`.

   > *Correction (2026-08-12).* This item previously cited the 1998-08-21
   > fixture as its evidence — "some late-day rows … omit the final field
   > entirely when egg 1003 has gone offline (e.g. `13,903743999,,104,101,101,`)".
   > The fixture shows the opposite. **All 86,400 type-13 rows have exactly
   > seven fields; none is truncated.** The eight short rows in the file are
   > the type-10/11 metadata header at lines 0–7, not data. And the row quoted
   > above is real but was misread: its raw bytes are
   > `13,903743999,,104,101,101,` — the trailing comma means the seventh field
   > is *present and empty*, which is the `,,` case, not the absent case. So
   > this file is evidence that the GCP writer emits empties rather than
   > truncating them.
   >
   > The padding behaviour may still be correct — other days may truncate, and
   > the spec's empty-equals-null rule is not in doubt. What is not true is
   > that this fixture demonstrates it. `parse.py:333-334`, the padding branch,
   > is consequently reached by **no test in the suite** (coverage-map
   > confirmed). Either a synthetic truncated row should exercise it, or the
   > branch should be documented as defensive-only. Found by the test
   > provenance audit; see `docs/test_provenance_audit.md` §5.

7. **Unknown record-type codes raise `ValueError`.** The format spec lists
   only codes 10–13. Anything else is treated as a hard format violation.
   If GCP ever introduces a new code (e.g. for errata annotations), this
   will need to relax to a warn-and-skip policy.

### Items still owed by other modules (carried from spec §11)

These are unchanged from the Phase 1 spec and remain open:

- Definitive event-registry snapshot (registry.py, validate.py).
- Canonical rotten-egg list (clean.py).
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Analysis-recipe vocabulary enumeration (registry.py, validate.py).
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

None of the parser decisions above bear on these.

## 2026-05-05 — Cleaning module (`clean.py`)

### Decisions made on under-specified points

1. **Canonical rotten-egg list is still unresolved (spec §11 #2).** `clean.py`
   reads `configs/rotten_eggs.json` if a path is supplied, but
   `clean_archive(rotten_egg_spec=None)` is the supported default and produces
   no rotten masking — every row's `rotten` flag is `False`. The pipeline must
   work correctly with an empty list, and the integration test against the
   1998-08-21 fixture confirms `rotten_egg_seconds == 0` end-to-end. Locating
   the canonical list (Roger Nelson's records, eggshell tooling, or shared GCP
   code) remains a downstream task; it must be obtained and pinned before any
   real-archive Stouffer-Z reproduction is attempted.

2. **Out-of-bound + rotten conflict resolution.** A trial that is both
   out-of-bound (raw value ≤55 or ≥145) and inside a rotten window has
   `trial_sum = NaN` and `rotten = True`, but `out_of_bound = True` is still
   set from the *original raw value* before masking. Spec §6.1 requires the
   raw out-of-bound value be retained in `trial_sum` while §6.2 requires
   rotten trials be set to NaN; these conflict directly when both apply.
   Rationale for letting rotten win on `trial_sum`: rotten masking exists
   precisely to remove untrustworthy hardware periods, and downstream code
   already treats NaN as missing. Rationale for keeping `out_of_bound = True`:
   the flag is diagnostic — losing it under masking would silently understate
   out-of-bound counts in the sidecar.

3. **NaN trials are not flagged out-of-bound.** Per spec §6.1, the comparison
   uses non-strict inequalities (`≥145 or ≤55`). NumPy returns `False` for
   NaN comparisons, but to make this an enforced invariant rather than a NaN
   side-effect, `_build_day_table` explicitly restricts the OOB comparison to
   finite values via a mask. This is the intent expressed in spec §6.3 (nulls
   are missing, not zero, and not values to be tested).

4. **Bad-days override scope.** `bad_days_spec` accepts both `"removed"` and
   `"short"` keys but only `"removed"` is behavioural — short-day detection is
   data-driven from `seconds_of_data < 86400`. The `"short"` list is parsed
   for forward compatibility (so a future spec extension can be honoured
   without schema churn) but currently has no effect on cleaning output.

5. **Year with all days removed produces no parquet.** If every file for a
   given year is in the removed-days set (default or override), no
   `{YYYY}.parquet` and no `{YYYY}.metadata.json` are written. The
   `CleanReport`, however, still aggregates the `days_removed` count for that
   year — so the report is consistent with what was *seen* on disk, even when
   nothing was *written*.

6. **Egg-id ordering inside the parquet is numeric, not type-12 column
   order.** The raw type-12 line preserves recording order (e.g. egg 1003
   before egg 1 in the 1998-08-21 fixture). The cleaning module sorts eggs
   ascending so that the flattened `(timestamp, egg_id)` rows are naturally
   sorted within each day, which together with calendar-ordered day
   processing yields a parquet that is sorted on `(timestamp, egg_id)`
   without an explicit final-sort pass. This satisfies the spec §7
   "Indexed (sorted) on (timestamp, egg_id)" requirement at write time.

### Items still owed (no change after this commit)

The Phase 1 spec §11 list above is unchanged. Specifically, item #2
(rotten-egg specification) is now wired through the cleaning code, but the
*content* of that specification — the actual list of rotten egg-periods —
remains an open downstream task.

## 2026-05-05 — Registry module (`registry.py`, `download.py`)

### Decisions made on under-specified points

1. **CGI endpoint returned HTTP 404 at implementation time. ⚠️ Open.** The
   canonical text-dump endpoint advertised on
   `https://global-mind.org/pred_formal.html` is
   `https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl`. Direct GETs
   returned 404 (with and without `Referer`/`User-Agent` headers) on
   2026-05-05. The parser is implemented to the *documented* contract —
   pipe-delimited, eight columns — and the live response will need to be
   verified once the endpoint is restored. The network-dependent end-to-end
   download test is the single point where this assumption gets validated;
   it is gated by the `network` pytest marker and skipped by default.

2. **Asterisk-suffix location.** The user-facing spec says asterisks are
   suffixed on the `Num` column ("`2*`", "`10*`"). The HTML rendering
   instead places trailing asterisks on the `Description` column ("Omagh*",
   "11th Hour Iraq*"). Without the live CGI, we cannot tell which form the
   text dump uses. The parser strips trailing asterisks from *either*
   column and OR-s the resulting flag into `EventRecord.asterisk`, so it is
   robust to whichever convention the CGI emits. The semantic of the
   asterisk (commonly read as "post-hoc / informally specified" in GCP
   literature) is deliberately not interpreted at parse time.

3. **Within-cell sub-token separator.** Pipe is the field separator; the
   spec did not pin a within-cell separator for multi-window events.
   `parse_registry_text` defaults to `";"` and exposes
   `within_cell_separator` as a keyword argument so the right value can be
   plugged in without code changes once the live CGI is reachable. The
   committed fixture `tests/fixtures/registry_sample.txt` uses `;`.

4. **`+HH:MM:SS` sub-tokens are wall-clock times-of-day, not durations.**
   The HTML for event #48 (World Earth Healing Day) renders three windows
   as `2000-05-04 04:00:00 / +12:00:00 / +19:00:00` (begin) and
   `2000-05-04 04:19:59 / +12:19:59 / +19:19:59` (end). The recipe
   metadata explicitly says "3 20-min Epochs", so the three windows must be
   length-1199-second windows at 04:00, 12:00, and 19:00 UTC respectively.
   The only consistent reading is that `+HH:MM:SS` is a *wall-clock time*
   on the anchor's date, with `+` acting as a visual continuation marker
   ("the next sub-token is later than the anchor on the same date") rather
   than a duration. The parser implements that reading and rejects hours
   ≥ 24.

5. **Date-only sub-tokens inherit the anchor's time component.** Event #340
   (Pakistani Flooding) lists four discrete UTC dates with the time
   component supplied only on the first sub-token. Symmetrically the End
   cell carries `23:59:59` once and three subsequent date-only tokens.
   The parser resolves these by re-using the anchor's time fields, which
   yields four full-day windows.

6. **`Resolution` and `Recipe` stay verbatim. ⚠️ Both deferred.**
   - The `Resolution` field appears in nine distinct surface forms in the
     live HTML (`1-sec`, `15-min`, `1-min`, `10-min`, `1-hour`,
     `1-sec\n4-min knn smooth`, `1-sec (orig 1-min?)`,
     `1-sec\nEurope/US`, `1-sec, concatenate`). Mapping these to a single
     "resolution-in-seconds" integer requires a conventions document that
     does not yet exist; it belongs in the validation phase, where the
     resolution drives Stouffer-Z windowing. Until then, downstream code
     must treat the field as an opaque label.
   - The `Recipe` field has 27 distinct surface strings in the live HTML
     but collapses to roughly **12 recipe families** (counts from the
     2026-05-05 HTML scrape):
     1. **Stouffer Z Meanshift** — 388 events; the modal recipe.
     2. **Sum Variance** *(also "Sum block Z²")* — 34.
     3. **Stouffer Z** *(plain)* — 33.
     4. **Stouffer Z Sig Avg N M-min Epochs** — 19, with N ∈ {3, 6, 24, 37}
        and M ∈ {10, 15, 20}.
     5. **Variance Sig Avg M-min epochs** *(also "Like New Year, UTC
        centric")* — 16, all with M = 10.
     6. **Sig Avg Stouffer Z Meanshift** — 3.
     7. **Stouffer Z Meanshift concatenation** *(includes "Serial
        Concatenation Stouffer Z", "Concatenate 11 Hrs Stouffer Z",
        "Concatenate 3x3hrs Stouffer Z", "Concat 2-min Z(s) 31 days")*
        — 5.
     8. **Diff of Sum Variance / Diff of Sig Avg of Var / Stf Z Diff
        Meanshift** *(difference family)* — 3.
     9. **Cum Dev Var from Mean Var** — 2.
     10. **Composite of N Stouffer Z Chisquares** — 2 (N ∈ {3, 5}).
     11. **Devar-Netvar 13 Epochs Cumdev / Covar 13 Epoch 4-Min Smooth
         Dev*Prox** *(13-epoch family)* — 2.
     12. **Negative Stouffer Z** — 1.
     The remaining "Sum Var 1st 2hrs / Sum -1*Var 2nd 2hrs",
     `12:30-13:30, 22:30-23:30 on 7 Saturdays`, and `15:45-16:25 on 7 days`
     entries are bespoke per-event recipes and not part of any reusable
     family. Recipe-to-computation mapping is the validation phase's
     responsibility (Phase 1 spec §11 #4); each of the families above will
     need its own implementation, and the bespoke entries will need
     case-by-case handling.

7. **`Statistic` field is essentially a single value with rare variants.**
   Of the 512 events scraped from the HTML, 493 use `Chisquare 600 df
   weight`, 15 use `Permute 1 hr 10000 Dev x Prox (V*T) Chi 600 df`, 2 use
   `Max in 10000 permutations Chi 600 df`, 1 uses
   `+1,0,-5,6,7,8 Chisquare 600 df weight`, and 1 uses `Chisquare Two-tail
   prediction`. The dominant chi-square form is what the validation phase
   will implement first; the permutation variants are flagged for the
   permutation-test path.

8. **Include-cell parser tolerates several real surface forms.** The
   `_INCLUDE_RE` regex accepts `Yes`, `Yes?`, and `No` as the leading
   verdict and consumes any combination of whitespace, commas, semicolons,
   colons, or periods before the trailing note. This handles the
   non-comma forms observed in the live HTML such as `Yes Confirm 7-yr
   Pred` and `Yes? Post Facto Analysis`, both of which become
   `accepted_with_note` records. The `is_excluded` boolean is exactly
   `include_status == "rejected"`, deliberately *not* a separate predicate
   on the note text.

### Items still owed (carried forward)

These were already on the spec §11 list and are unchanged:

- Definitive event-registry snapshot (registry.py): once the CGI is
  reachable, pin to a specific snapshot date via a hash of the raw text.
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Analysis-recipe vocabulary enumeration with computation mapping
  (validate.py): the surface enumeration above is the parser-side input
  for that work.
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

## 2026-05-05 — Registry source switched to live HTML (primary), CGI demoted

### Confirmed: pipe-delimited CGI endpoint is genuinely down

`https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl` returns **HTTP
404** as of 2026-05-05 (re-verified twice during this session, with and
without standard `User-Agent` / `Referer` headers; the file system error
"Not Found" is served by Apache 2.4.52 on `global-mind.org` Port 443). The
HTML page that linked to it (`pred_formal.html`) is fully reachable and
serves 189 067 bytes containing the full registry table. The CGI link in
the HTML page still claims to produce a text dump but the endpoint itself
no longer exists; this looks like a server-side regression rather than a
deliberate retirement (the link copy was not updated). Treating it as
permanently down for our purposes.

### Decisions

1. **Primary source is now `pred_formal.html`. ✅** `parse_registry_html`
   is the new entry point; `download_event_registry` fetches HTML and
   archives it as `registry.html` alongside the parsed `registry.json`
   sidecar. The previously-resolved "within-cell separator unverified"
   item is now closed: in the HTML, the separator between multi-window
   sub-tokens is the literal `<br/>` tag, with surrounding indentation
   whitespace that the parser strips. The pipe-delimited fallback now
   consumes ``;`` only because that is what fixtures used; if the CGI ever
   returns, the actual within-cell separator should be re-verified
   against a live response.

2. **Library choice: `beautifulsoup4` (≥ 4.12).** Two options were on the
   table — `pandas.read_html` and `beautifulsoup4`. Selected bs4 because:
   - The Begin/End cells encode multi-window structure inside `<br/>`
     tags, and `pandas.read_html` collapses every cell to a single string
     (joining with newlines but losing cell-level structural fidelity in
     practice — and crucially, nesting bs4 anyway under the hood). Going
     direct cuts a layer.
   - Per-cell handling differs by cell role: Description / Recipe /
     Statistic / Resolution / Include get whitespace-collapsed flattening
     (so `Sum Variance<br/>(Sum block Z²)` becomes
     `Sum Variance (Sum block Z²)`); Begin / End preserve `<br/>` as a
     sub-token boundary. Expressing that cleanly in pandas would require
     post-hoc string surgery.
   - bs4 is a small, pure-Python dependency with no native build step and
     a stable API; it adds no GPU/HPC risk to the locked compute model.

3. **Live-HTML validation: 507 / 512 events parse cleanly.** The five
   rows that fall through to `EventRegistry.parse_errors` (lenient mode)
   all carry bespoke free-text Begin/End annotations the parser does not
   try to understand. Enumerated for traceability:

   *(The first column is the event **Num**, not `ParseError.row_index` — those are the
   `<tbody>` ordinal on the HTML path and the physical line number on the pipe-delimited
   one, and neither equals the Num. Column relabelled 2026-09-09, review finding S7.)*

   | Event Num | Begin sub-token that fails | Why |
   |-----------|-----------------------------|-----|
   | 19 | `to 23:00:59` | Free-text "to <time>" form, single occurrence. Event is rejected ("No, Redundant") so it never enters the analysis. |
   | 20 | `10-min begins` | Descriptive prose inline with sub-tokens. Event is rejected ("No, Redundant"). |
   | 25 | (begin/end count mismatch) | Trailing `(DST)` annotation in one column but not the other. Event is accepted; needs a separate handling rule before validation. |
   | 72 | `02, 04, 08, 13` | Comma-separated date-list shorthand. Event is rejected. *(Corrected 2026-10-08: the 2026-09-26 snapshot's Include cell for #72 reads `Yes`, and the event was silently absent from every event set while its row failed to parse. It is repaired by override, `docs/amendments.md` 2026-10-08 sixth entry.)* |
   | 351 | `through 2010-11-22` | Free-text "through <date>" form. Event is accepted; needs handling. |

   Of those, **two are accepted events** (#25, #351) and will need
   either bespoke handling or per-event window overrides at validation
   time. The other three are rejected events whose windows we never
   compute Stouffer Z over, so the parse failure is harmless to the
   reproduction target. None of the five top-tier multi-window events the
   spec called out (#48 World Earth Healing Day, #340 Pakistani Flooding,
   plus #51, #76, #82, #110, #113, #149, #150, #241, #263, #340, #365)
   trigger this path.

4. **Single-digit hour relaxation.** Event #398 (Turkey Quake 7.2) has
   `2011-10-24 9:59:59` (no leading zero) in its End column. The
   `_DATETIME_RE` regex now accepts `\d{1,2}` for the hour to handle this;
   the day, month, minute and second still require two digits because no
   single-digit variants are observed in the live data. This change
   recovered one event for a total of 507 successful parses.

5. **Bare `HH:MM:SS` time-of-day (no `+`).** `_TIME_OF_DAY_RE` now
   accepts an optional leading `+`, so a sub-token like `04:19:59`
   resolves the same way as `+04:19:59` — a wall-clock time on the
   anchor's date. This is needed for the (#76, #82, #113, #150, #241,
   #263) class of events whose Begin cells use plain `HH:MM:SS` tokens
   without the `+` continuation marker.

6. **`asterisk` lives on Description in real HTML.** The user-facing
   spec said the asterisk would appear on the `Num` column, but the live
   HTML places it on `Description` (e.g. "Omagh*", "11th Hour Iraq*",
   "New Year 1999 Times Sq*"). The parser strips trailing asterisks from
   either column and OR-s them into `EventRecord.asterisk`, so it is
   robust to both — the pipe-delimited fallback path still tolerates
   `2*` on Num for fixtures that synthesise the Num form.

7. **`EventRegistry.parse_errors` field.** A new field of type
   `tuple[ParseError, ...]` captures rows that fail in lenient mode.
   The JSON schema bumped to `schema_version: 2` and serialises errors
   alongside events. The download function uses lenient mode by default;
   the strict-mode parameter is available for tests that need exact-error
   semantics.

### Resolved diagnostics items

The following previously-flagged item is now closed:

- ✅ "Within-cell separator unverified" (2026-05-05 entry in this file).
  Resolved: in the HTML the separator is the literal `<br/>` tag.
- ✅ "CGI endpoint returned HTTP 404" (2026-05-05 entry). Resolved by
  switching to HTML as the primary source; the CGI is no longer on the
  critical path.

### Items still owed (unchanged)

The Phase 1 spec §11 list above is unchanged. Specifically, item #2
(rotten-egg specification) is still pending an authoritative list, and
item #4 (analysis-recipe vocabulary enumeration with computation
mapping) still belongs to the validation phase.

## 2026-05-06 — Per-event window overrides for accepted-but-unparseable events

### Resolved: #25 and #351

The two accepted events whose Begin/End cells used bespoke free-text
annotations the parser could not resolve from the registry alone are now
handled via a manual override file at
``configs/event_window_overrides.json``.
``load_event_registry`` consults that path by default; missing file is a
no-op, ``overrides_path=None`` opts out, and an explicit path lets tests
swap in synthetic overrides.

#### Override decisions

**Event #25 — "Pray for Peace"** (resolved with documented residual ambiguity).
- HTML cells: Begin = ``1999-04-03 20:00:00 || 1999-04-04 19:00:00 || (DST)``
  (three sub-tokens), End = ``1999-05-03 19:01:59`` (single sub-token),
  Recipe = ``Concat 2-min Z(s) 31 days``.
- **Override** = single 31-day continuous window
  ``[1999-04-03T20:00:00+00:00, 1999-05-03T19:01:59+00:00]``.
- **Rationale**: matches the recipe ("31 days") and the End column
  timestamp exactly. The Begin cell's three sub-tokens are structurally
  inconsistent with the End cell's one (any multi-window reading would
  require equal counts on both sides), so the most defensible
  interpretation is that the intermediate ``1999-04-04 19:00:00`` and
  the trailing ``(DST)`` are analytical annotations marking that the
  analysis spans the European DST transition (1999-04-04 was the EU
  spring-forward date) rather than window boundaries.
- **Residual ambiguity** (logged in the override file's ``ambiguity``
  field, surfaced here for visibility): plausible alternatives include
  a multi-window split at the DST transition with the missing hour
  skipped, or sub-daily windows of varying length spanning DST. Without
  Roger Nelson's original analysis script we cannot fully disambiguate;
  the single-window outermost-extent reading is the conservative choice
  and reproduces the registry's End timestamp unchanged.

**Event #351 — "New Reality, 11 days"** (resolved unambiguously).
- HTML cells: Begin = ``2010-11-12 04:00:00 || through 2010-11-22``,
  End = ``2010-11-12 04:59:59 || through 2010-11-22``,
  Description = ``New Reality, 11 days``,
  Recipe = ``Concatenate 11 Hrs Stouffer Z``.
- **Override** = eleven daily 1-hour windows at 04:00:00–04:59:59 UTC,
  one per day from 2010-11-12 through 2010-11-22 inclusive.
- **Rationale**: Description ("11 days") + Recipe ("Concatenate 11 Hrs
  Stouffer Z") + literal start/end times in the cell + ``through
  2010-11-22`` end-date marker all corroborate the same reading. No
  residual ambiguity.

#### Live-HTML count after overrides

The full ``pred_formal.html`` page now resolves to **509 cleanly parsed
accepted events** plus **3 documented rejected-event parse_errors**
(#19 "to <time>" form, #20 "10-min begins" prose, #72 comma-separated
date-list). All three remaining failures are rejected events whose
windows the validation pass would never compute Stouffer Z over, so
they are harmless to the §9 reproduction target.

*(Corrected 2026-10-08, `docs/amendments.md` 2026-10-08 sixth entry. On the 2026-09-26 snapshot
#72 is accepted, not rejected, and is now repaired by override. #392's row ("Begin 2011-09-22
00:00", "End 2011-09-21 05:59:59") now fails the parser's window-order check; it was not among the
failures listed here, so it parsed when this was written. It is a fourth unresolved failure, of an
accepted event, and §4.2 now excludes it. The
snapshot resolves to 509 events with #19, #20 and #392 unresolved.)*

#### Override mechanism

- Schema: ``configs/event_window_overrides.json`` is a JSON object with
  a ``schema_version`` and an ``overrides`` array, both **required** — a missing or
  mistyped ``overrides`` key used to read as "no repairs are needed" (finding I7). Each
  entry requires ``id`` and ``windows``; because every applied entry now injects, the six
  remaining ``EventRecord`` fields (``asterisk``, ``description``, ``resolution``,
  ``recipe``, ``statistic``, ``include_status``) are required too, and ``include_note`` is
  required when ``include_status`` is ``accepted_with_note``. Window timestamps must carry
  an explicit UTC offset and must run forwards.
- Apply rules **(rewritten 2026-09-09 — review findings K1, I1, I3, S6; the three bullets
  this replaces described a mechanism the code no longer has)**: an entry applies **iff**
  its id appears in ``EventRegistry.parse_errors`` **and** in no parsed row. It then injects
  a full ``EventRecord``, so every field is required — there is no parsed row to fall back
  on, and the "keep the parsed value" merge path was deleted with its last caller. An id
  that parsed cleanly is skipped with a logged warning (§5.2 permits repairs of parse
  failures only); an id present in neither ``events`` nor ``parse_errors`` is skipped the
  same way, because **absent is not failed** — before 2026-09-09 it was injected, and a
  registry page with an empty ``<tbody>`` therefore loaded as two accepted events. An id
  that BOTH parsed and failed (two rows sharing a Num) raises: an override names an id, not
  a row, so it cannot say which of the two it repairs. On a successful repair the matching
  ``ParseError`` is filtered out of ``EventRegistry.parse_errors``.
- Public API: ``load_window_overrides`` and ``apply_window_overrides``
  in ``gcpsig.acquisition.registry``, both re-exported from
  ``gcpsig.acquisition``.
- Default consumed by ``load_event_registry(..., overrides_path=
  DEFAULT_WINDOW_OVERRIDES_PATH)`` — repo-anchored since 2026-09-09 (finding K5), not
  relative to the process working directory as this line used to say. Pass ``None`` to opt
  out entirely.

### Items still owed (unchanged from previous entry)

- Definitive event-registry snapshot (registry.py).
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Recipe-to-computation mapping (validate.py).
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

## 2026-05-06 — Bulk archive download (`download_archive`)

### Source-of-truth: GCP's wget protocol

`https://global-mind.org/wget.html` documents the bulk-download protocol.
The library implements to its conventions verbatim:

- **Daily file URL** —
  `https://global-mind.org/data/eggsummary/{YYYY}/basketdata-{YYYY}-{MM}-{DD}.csv.gz`.
  Confirmed against the page's worked example
  `…/basketdata-2010-01-01.csv.gz`.
- **Year manifest URL** —
  `https://global-mind.org/data/eggsummary/wget/wget{YYYY}.html`. The
  example on the page (`wget2010.html`) is the iteration target the
  user spec named.
- **Polite rate** — 125 KB/s, the literal `--limit-rate=125k` value in
  GCP's published wget command. Implemented as a per-call
  `rate_limit_bps` parameter defaulting to `125 * 1024 = 128 000 B/s`.
- **Identifying client** — descriptive User-Agent
  (`gcpsig-reanalysis/0.1 (research; <repo URL>)`) sent on every
  request, per GCP's documented expectation that bulk users be
  identifiable.

### Archive currently under repair (status: 2026-05-06)

Both endpoint families return HTTP 404 today (re-verified twice during
this session against ``…/basketdata-2010-01-01.csv.gz`` and
``…/wget/wget2010.html``):

```
HTTP/1.1 404 Not Found
Server: Apache/2.4.52 (Ubuntu)
```

The library is implemented to the documented protocol; one
network-dependent integration test is committed under
``@pytest.mark.network`` and ``@pytest.mark.xfail`` and will switch
from xfail to xpass once the archive is restored. The ``xfail`` marker
is to be removed in a separate commit at that point.

### Decisions

1. **Storage policy: keep files gzipped.** Daily ``.csv.gz`` files are
   ~10–12 MB compressed and ~20–25 MB uncompressed; the project
   archive is ~64 GB compressed across 1998-08-01 → 2015-12-31.
   Decompressing on disk would roughly double the storage budget for
   no benefit — the parser reads the file once per cleaning run, and
   decompression is much cheaper than re-fetching. ``parse.py``'s new
   ``_open_basket_file`` helper accepts both ``.csv`` and ``.csv.gz``
   transparently via ``gzip.open(..., mode="rt", encoding="utf-8")``.
   ``clean.py``'s glob now matches both extensions and prefers the
   compressed form when both exist for the same day. The committed
   1998-08-21 fixture stays plain ``.csv`` (small, easier to review in
   diffs); a synthetic gzipped-input round-trip test covers the
   compressed path.

2. **Iteration: manifest-driven, not date-iteration.** For every year
   in the requested range we fetch the year manifest and union its
   daily-file links (resolved via ``urllib.parse.urljoin`` against the
   manifest URL), then filter to ``[start_date, end_date]``. A missing
   year manifest is logged as a warning and skipped — the run
   continues for other years rather than aborting. This mirrors
   wget's recursive crawl of the year manifest while staying robust
   to gaps in the archive.

3. **Resume: simpler than wget's `-N`.** GCP's published wget command
   uses `-N` (timestamp-based; re-fetch only when the server's
   ``Last-Modified`` is newer than the local mtime). We use
   "exists and size ≥ 1 KB" instead — a single ``HEAD`` request per
   day to check the timestamp would consume a third of every run's
   bandwidth, and our archive is append-only history (no real risk of
   server-side updates of historical files). The 1 KB floor excludes
   only truncated/aborted leftovers; the smallest legitimate
   ``basketdata-*.csv.gz`` files in the archive are several MB.

4. **Rate limiting: cumulative-budget pacing.** Per ``iter_content``
   chunk we compute the elapsed time the cumulative byte count *should
   have* taken at the target rate and ``time.sleep`` the difference.
   This corrects per-chunk jitter rather than letting it accumulate.
   Default chunk size 8 KB — at 125 KB/s that's 64 ms of expected
   wall time per chunk, small enough to keep memory bounded and large
   enough that per-chunk-sleep overhead doesn't dominate.

5. **Retry: exponential backoff on 5xx, fail-fast on 404.** Up to 3
   attempts (configurable) with a 1.0 s initial backoff doubling each
   try, on either a transient ``HTTP 5xx`` or a network-layer
   ``RequestException`` (timeout, connection error, etc.). HTTP 404 is
   treated as a permanent miss for that day: log a warning, count it
   in ``DownloadReport.n_failed`` with the date in
   ``failed_dates``, continue. Manifest 404s are also non-fatal — the
   year is logged-and-skipped.

6. **Pseudorandom dataset: stubbed with `NotImplementedError`.** The
   ``pseudorandom`` keyword raises with a message pointing at this
   diagnostics file. Probed eight plausible URL paths against
   ``global-mind.org`` (``pseudo.html``, ``pseudorandom.html``,
   ``control.html``, ``eggsim.html``, ``eggcrabsim.html``,
   ``data/eggsim/``, ``data/eggcrabsim/``, ``data/pseudo/``); all
   return HTTP 404. The published ``wget.html`` only describes the
   live archive. The user spec was explicit: do not fabricate a URL.
   Once the archive is restored we can ask GCP directly or follow up
   with Roger Nelson; until then the code path is honestly unwired.

### Test coverage

- 13 new unit tests in ``tests/acquisition/test_download.py`` — URL
  pattern construction, manifest parsing (including relative-link
  resolution and dedup), full mocked end-to-end download, resume,
  redownload-on-truncated-file, retry on 5xx (eventual success), retry
  exhaustion, 404 skip-and-warn for both daily files and year
  manifests, rate-limit timing floor, polite-User-Agent header, range
  filtering across a manifest with extra dates, ``DownloadReport``
  immutability, and the ``pseudorandom`` ``NotImplementedError``
  guard.
- 1 ``@pytest.mark.network`` ``@pytest.mark.xfail`` integration test
  fetching the live ``2010-01-01`` daily file and asserting it is a
  valid gzip stream beginning with the GCP record-type ``10,…`` /
  ``11,…`` headers. Currently xfails (archive is down); removes the
  xfail marker once restored.
- 1 new test in ``test_parse.py`` for the synthetic ``.csv.gz`` input
  path, exercising ``gzip.open``-via-``_open_basket_file``.

### Resolved diagnostics items

- ✅ "Iteration target for download_archive" — manifest-driven via
  ``wget{YYYY}.html``.
- ✅ "Rate limit value" — 125 KB/s, GCP-documented.
- ✅ "Storage decision (compressed vs decompressed)" — keep compressed
  on disk, decompress at parse time.
- ✅ "Pseudorandom URL" — not findable on the public site; stubbed
  with ``NotImplementedError`` per spec.

### Items still owed

- The pseudorandom-archive URL question. To be revisited once the
  live archive is restored, by either (a) inspecting any new wget
  documentation, or (b) emailing Roger Nelson directly.
- The ``-N`` timestamp-based resume semantics, if a use case for it
  emerges (currently we have no need: the archive is append-only).
- A live download report once the archive is restored — confirming
  end-to-end behaviour against multiple consecutive days at the
  documented rate.

## 2026-05-06 — Validation (`validate.py`) and recipe routing

### Resolved: theoretical variance σ² = 50 is the locked choice

`https://global-mind.org/recipe.html` step 3 is explicit: "Convert the N
reg data sets to z-scores using mean = 100 and var = 50." The empirical-
variance procedure I had earlier (per-egg σᵢ from quiet-period
calibration) was extrapolated from a different GCP page about a
different concern and does **not** apply to the standard analysis.
``validate.THEORETICAL_MEAN = 100.0`` and
``validate.THEORETICAL_STD = math.sqrt(50.0)`` are the locked constants.
The Phase 1 spec §11 #3 line about "per-egg empirical-variance
calibration" is now retired for the headline reproduction; it may yet
matter for a future supplementary "device-variance correction" run, but
that's a separate pipeline.

### Recipes implemented

`validate.py` covers Recipe #1, Recipe #1.5, and Recipe #2 verbatim per
the recipe page; Recipe #3 (Device Variance) is deferred.

| Recipe | Algorithm summary | Typical registry coverage |
|--------|-------------------|---------------------------|
| **#1 Standard** | per-second Stouffer Z = Σz/√N(t); chi² = ΣZ²(t); df = #seconds with ≥1 valid egg | ~90% of non-excluded events |
| **#1.5 Negative-going** | Recipe #1 with optional per-second sign flip (chi² invariant — see below) | 0.2% (one event today) |
| **#2 15-min blocks** | per-egg per-block W = Σz/√900; chi² = ΣW²; df = blocks × eggs | ~5.6% |
| **UNSUPPORTED** | Recipe #3 family + bespoke entries | ~4.2% |

### Recipe-routing table (live HTML 2026-05-05; 498 non-excluded events)

Empirical results from running `route_recipe` over every non-excluded
event in the live registry (after applying
`configs/event_window_overrides.json`):

| Recipe-kind | Count | % | Surface strings (representative) |
|-------------|------:|----:|----------------------------------|
| `RECIPE_1` | 448 | 90.0% | `Stouffer Z Meanshift`, `Stouffer Z`, `Stouffer Z Sig Avg N M-min Epochs`, `Sig Avg Stouffer Z Meanshift`, `Stouffer Z Meanshift concatenation`, `Serial Concatenation Stouffer Z`, `Concatenate N Hrs Stouffer Z`, `Concatenate NxMhrs Stouffer Z`, `Composite of N Stouffer Z Chisquares` |
| `RECIPE_2` | 28 | 5.6% | `Sum Variance (Sum block Z²)`, `Sum Variance` |
| `RECIPE_1_5` | 1 | 0.2% | `Negative Stouffer Z` |
| `UNSUPPORTED` | 21 | 4.2% | `Variance Sig Avg 10 min epochs` (15), plus `Concat 2-min Z(s) 31 days`, `Sum Var 1st 2hrs Sum -1*Var 2nd 2hrs`, `Devar-Netvar 13 Epochs Cumdev`, `Covar, 13 Epoch 4-Min Smooth Dev*Prox`, `12:30-13:30, 22:30-23:30 on 7 Saturdays`, `15:45-16:25 on 7 days` (1 each) |

Combined R1+R1.5+R2 coverage: **95.8%** of non-excluded events. Of the
~4.2% unsupported, roughly 17 are Recipe #3 family ("Variance Sig Avg",
"Devar-Netvar", "Covar 4-Min Smooth Dev*Prox") and ~4 are bespoke per-
event recipes that don't map to any reusable family.

The mapping uses an exact lookup table for the major families and a
small list of regex patterns for parameterised variants
(`Stouffer Z Sig Avg N M-min Epochs`, `Concatenate N Hrs Stouffer Z`,
`Composite of N Stouffer Z Chisquares`, etc.). Whitespace is
normalised; everything else is matched literally. Unknown strings
route to `UNSUPPORTED` rather than guessed at — the affected events
surface in `StoufferReport.unsupported_recipe_events` so the
reproduction is auditable.

### Recipe #1.5 — chi² is mathematically identical to Recipe #1

The recipe page distinguishes Recipe #1 from Recipe #1.5 by an added
"sign flip per negative-going period" step. But the next two steps
sum `Z²(t)` over seconds, and `Z² = (−Z)²` — uniform per-window sign
flips are invariant under squaring. So **Recipe #1.5 chi² ≡ Recipe #1
chi²** for any uniform per-window sign assignment.

The implementation honours the sign array (`_recipe_1_chi2` accepts a
`sign_per_second` parameter) so a future signed-Z statistic could
re-use the same code path, but the chi² return value is unchanged. Two
unit tests pin this invariant — one with a uniform negative flip and
one with mixed-sign per-window flips.

### Composite chi² → cumulative Z

Each supported event is normalised to a 600-df-equivalent chi² (recipe
step 6: "equivalent chi² on 600df, p-values are identical"). Across N
supported events the composite is plain chi² additivity:

```
total_chi2 = sum(per_event_chi2_600)
total_df   = 600 * N
p          = chi2.sf(total_chi2, total_df)
z          = norm.isf(p)
```

This matches the user-supplied protocol ("Each event produces a chi²
on 600 df. Across N events, combine using the standard chi²
composition.") and uses scipy's survival-function form so we can run
deep into the tail without overflow on direct chi² values. The 600-df
choice gives every event equal weight regardless of its raw window
length.

### Recipe-#2 nulls

The recipe page is silent on null-trial handling inside a 15-minute
block. We treat NaN (rotten or, by config, out-of-bound) as `z = 0`
inside the block sum, which is equivalent to assuming the egg sat at
the theoretical mean for the missing seconds. This is the most
conservative choice — it can only attenuate a positive signal, never
inflate it. Documented as a deliberate choice; revisit if it ever
becomes load-bearing for a published result.

### Out-of-bound handling at validation time

The Stouffer-Z reproduction defaults to `exclude_out_of_bound=True`
(matching ``configs/registered.yaml``: "GCP procedure: true"). Out-of-
bound trials are NaN'd before the chi² computation; the cleaning
parquet still retains the raw value plus the boolean flag, so a
sensitivity-analysis run with `exclude_out_of_bound=False` is one
parameter flip away.

### `StoufferReport` schema

```python
@dataclass(frozen=True)
class StoufferReport:
    z_value: float
    n_events_total: int                       # after through_date filter
    n_events_supported: int                   # contributed to composite
    n_events_excluded: int                    # = unsupported + excluded
    per_event_chi2: dict[int, float]          # 600-df-equivalent
    per_event_recipe: dict[int, str]          # kind name per event id
    unsupported_recipe_events: list[int]
    excluded_events: list[tuple[int, str]]    # (event_id, reason)
    tolerance_passed: bool
    target_z: float
    tolerance: float
    through_date: date | None
```

### Two intermediate-validation entry points

Spec §9 names two reproduction targets:

```python
reproduce_stouffer_z(target_z=7.31, tolerance=0.05)   # full archive
reproduce_stouffer_z(through_date=date(2004, 9, 8),
                     target_z=4.02, tolerance=0.10)   # 2004-09-08 cutoff
```

Both are committed as ``@pytest.mark.integration`` and
``@pytest.mark.xfail`` because the GCP archive is currently under
repair and the parquet directory is empty. They will switch from xfail
to xpass once the archive is restored and `clean_archive` has run; the
xfail markers are removed in a separate commit at that point.

### Resolved diagnostics items

- ✅ "Per-egg empirical-variance calibration period" — the recipe page
  is explicit on theoretical var=50; empirical-variance machinery is
  not on the critical path.
- ✅ "Recipe vocabulary enumeration with computation mapping" (spec §11
  #4) — the routing table above plus `validate.route_recipe` covers
  ~96% of non-excluded events. The remaining 4% (Recipe #3 family +
  bespoke entries) is documented and tracked.

### Items still owed

- Recipe #3 implementation (Device Variance), covering the ~17 events
  whose recipe routes to UNSUPPORTED today. Requires per-event
  permutation testing (recipe step 6: "10,000 random permutations").
  Heavier infrastructure; not on the critical path for the headline Z.
- The handful of bespoke per-event recipes (#25 "Pray for Peace" with
  `Concat 2-min Z(s) 31 days`, the "Sum Var 1st 2hrs / Sum -1*Var 2nd
  2hrs" event #38, and the `12:30-13:30, 22:30-23:30 on 7 Saturdays`
  / `15:45-16:25 on 7 days` entries). These either need bespoke
  implementations or per-event window-overrides extending the
  ``configs/event_window_overrides.json`` mechanism with a
  recipe-override field too.
- A live reproduction run once the archive is restored, comparing the
  produced Z to 7.31 ± 0.05 and 4.02 ± 0.10. Until then, the integration
  tests stay xfailed.

### End-to-end per-event validation: deferred until at least one event-day download

The recipe implementations are exercised by 48 unit tests against
synthetic numpy arrays and a small synthetic parquet, but no per-event
validation against real GCP data has happened yet — the archive is
under repair and the parquet directory is empty. Once the archive is
restored and `download_archive` is run for at least one
event-containing day, two specific targets are the natural first
checks:

1. **2001-09-11 — September 11, 2001 ("Terrorist Disaster, Sept 11").**
   Registry event #80, Recipe #1 (`Stouffer Z Meanshift`), single
   window 12:35:00–16:44:59 UTC (~4 h 10 min). The obvious choice for
   a per-event sanity check: extensively analysed in the literature
   (Nelson 2015 and earlier publications give the per-event Z to
   several digits and discuss it at length), and time-zone unambiguous
   since the event start is well-defined in UTC. If our per-event Z
   matches the published number for #80, we have very high confidence
   in the Recipe #1 implementation. Note that the same UTC day also
   carries event #81 ("Terror, Sept 11 Variance"), which uses the
   `Cum Dev Var from Mean Var` recipe — currently in the
   Recipe #3 / UNSUPPORTED bucket. So one downloaded day exercises
   both the supported R1 path and the unsupported-routing audit path
   on the same data.

2. **1998-09-03 — Swissair 111 Crash.**
   Registry event #4, Recipe #2 (`Sum Variance (Sum block Z²)`),
   single window 01:00:00–03:59:59 UTC (3 h = 12 fifteen-minute
   blocks). The cleanest available Recipe #2 candidate: a single-day
   single-window event with no DST or bespoke-annotation quirks.
   **Caveat**: I had originally hoped for a *post-2002* Recipe #2
   target so the R2 implementation could be checked against a different
   era's archive layout, but **all 28 Recipe #2 events in the registry
   are from 1998–1999** (see `route_recipe` over the live HTML —
   Recipe #2 was an early-era convention that fell out of use after
   the standard analysis settled on per-second resolution). So the
   post-2002 framing isn't achievable; the earliest-era choice is what
   the registry actually offers, and #4 is the most defensible single-
   day single-window pick.

These two days together exercise Recipe #1 (single window, well-
documented per-event Z), Recipe #2 (multi-block aggregation), and the
UNSUPPORTED routing path. They are not yet wired into the test suite —
the integration tests at the file's footer use the cumulative-Z
targets, not per-event values. Once the archive is back, a
per-event-validation test against published Z values for #80 (and a
spot-check on #4 against any published number we can find) is the
right first acceptance step before the cumulative Z 7.31 reproduction
is attempted in earnest.

---

## 2026-08-25 — three defects the `paths/` review found here without looking

Review findings F8, F12, F13, carried over from `review/study1-paths-signature`, where
`acquisition/` was import closure the brief told the reviewer **not** to review. They
surfaced anyway, which is the reason `acquisition/` is the next named review surface rather
than a later one. **No protocol quantity moves and no amendment is owed** — all three
enforce contracts the code already stated.

### F8 — an absent key meant "remove nothing", not "keep the default"

`_load_bad_days_removed` read `raw.get("removed", [])`, so a spec JSON *without* a
`"removed"` key returned the empty set — while the docstring said its `removed` list "**if
present**, replaces the default". A caller supplying a spec only to override the
informational `short` list therefore silently re-admitted the four known-bad 1998 days
(1998-08-05..08, "mostly null trials") into the cleaned parquet, where they flow into the
Phase-1 Stouffer-Z gate. That gate would then fail with no pointer to the cause. Absence and
an explicit empty list are now distinguished.

*Second half, resolved by documentation rather than code.* `load_raw_day` computes
`day_type="removed"` from the module-level `BAD_DAYS_REMOVED` regardless of any override, so
with a spec that omits a default-bad day, the day is kept and still labelled `"removed"`.
`day_type` is **read nowhere outside `parse.py`** (verified), so threading the override
through would add a parameter for no behavioural gain. The docstring now states the scope:
the label answers "is this day bad by archive-level default", `clean_archive`'s
`removed_days` answers "is it skipped in this run". Different questions, not a contradiction
— but it was undocumented.

### F12 — a failed year left a valid, readable, truncated parquet

`finally: writer.close()` **finalises the footer**. A year that raised mid-stream left
`{YYYY}.parquet` containing only the days written before the failure, readable by
`pq.read_table` with no indication of truncation. The only signal was the absence of
`{YYYY}.metadata.json` — written after the try/finally, so skipped — and nothing checks it.
`build_window` on one of the lost days then took the zero-active-egg branch and returned
quietly. A re-run overwrites the file, but an interrupted run that is never noticed deleted
days from the analysed archive with no trace.

Now written under `{YYYY}.parquet.partial` and renamed on success, so the year file either
does not exist or holds every day the run processed; `Path.replace` is atomic within a
filesystem. `except BaseException`, not `Exception`, because a `KeyboardInterrupt` mid-year
is exactly the interrupted run this guards. `controls/synthetic.py`'s
`PseudoArchiveEmitter` had the identical shape and gets the identical fix — a truncated
pseudo-archive is a *control* quietly covering fewer days than the calibration it gates
believes.

### F13 — the only check on `TRIAL_SIZE == 200` could be skipped three ways

`_check_format_meta` returned silently on a short row and swallowed
`except ValueError: return` on an unparseable field number, while its sibling
`_consume_day_meta` raises on both. Nothing required a type-10 record to exist at all. So
`10,,200,"Trial size"`, a one-column `10`, or a file with no type-10 field-4 line parsed as
success — and `load_raw_day`'s own docstring lists "if the type-10 Trial size field is not
200" among its `ValueError` conditions. On a file with a different fold width, `z_score`'s
hard-coded `(x − 100)/√50` would mis-scale every z, network average and signature for that
day with no diagnostic.

The leniency is kept exactly where it is correct: fields 1-3 are still accepted-and-ignored
whether or not they carry a value, which is what protects `row[2]` from an `IndexError`.
Truncation is fatal only for field 4 — the one carrying a value anything depends on. An
existing test asserted the opposite and its docstring shows how it went wrong: it argued
that because "other type-10 fields are accepted-and-ignored", a truncated **field-4** line
must be too. Those are different claims.

### §2.6 bit for the third time this round

The first version of the F13 tests left **all three mutants alive**. Every guard raises
`ValueError`, and the missing-record check masks the field-4 length check: bypass the
latter, and `saw_trial_size` stays false, so the former fires and `pytest.raises(ValueError)`
still passes. The fix is structural, not textual — the discriminating fixture carries a
**valid** `10,4,200` line alongside the truncated one, so the missing-record guard cannot
fire and only the field-4 guard can explain a rejection.

Mutation results after: F8 1 test, F12 17, F13 one test per guard (three guards, three
distinct kills).

---

## 2026-09-09 — Recipe #2 scores coverage, not deviation (`acquisition/` review round, chunk 1, E3 lens)

**Status:** no archive run — the GCP data CGI has 404'd since 2026-05-06
(`freeze_provenance.md` §2). All measurements are synthetic null draws plus the one
sanctioned real-data fixture, read for missingness structure. **This entry records a
measured defect and prices an owed §9 decision; no cut is moved.**

### The mechanism

`_recipe_2_chi2` computes `W = Σz/√900` per (15-minute block, egg), filling absent seconds
with `0.0`, and always divides by the **nominal** 900. For a cell with `k` measured seconds
that gives `E[W²] = k/900`. df counted `n_blocks × n_eggs` — the array **shape** — regardless.

Measured, 400 null replicates per cell, against Recipe #1 on the identical arrays:

| coverage | Recipe #2 χ²/df | Recipe #1 χ²/df |
|---|---|---|
| 1.00 | 1.02 | 1.00 |
| 0.90 | 0.92 | 1.00 |
| 0.50 | 0.49 | 1.00 |
| 0.10 | 0.11 | 1.01 |
| 0.00 | 0.00 | *(df = 0)* |

Recipe #1 is coverage-invariant because it normalises by the **observed** count
(`Z = Σz/√n_valid`) and counts df only over seconds with ≥1 valid egg. Recipe #2 does
neither. The two live in the same module.

**The cliff at the end of the slope**, before the fix below: a total outage
`(1800, 2)` all-NaN returned `(0.0, 4)` — **byte-identical** to perfect data sitting exactly
at the mean. The healthiest value the statistic can produce, from no data at all.

### Why the guard could not catch it

`evaluate_event`'s `if df == 0` exists precisely to stand a data-free event aside from the
composite — its test says so: *"an event with no data would pull the cumulative Z down
instead of standing aside from it."* For Recipe #1 it works. For Recipe #2 it read a
**shape**-derived quantity while the invariant it protects is a **NaN-content** property
produced three stages earlier (`parse.py`'s empty-field→NaN, `clean.py`'s rotten mask,
`_load_window_array`'s out-of-bound NaN'ing). One guard, two provenances.

### What it costs, so the §9 decision is priced

On the one real day, a 3-hour Recipe-#2 event of registry #1's exact shape (per-cell
coverage 0.8998) scored **580.78** against a coverage-corrected **596.91** — **+16.13**
χ²₆₀₀ units on one event. At the working point that gives Z = 7.31 (388 events, total
χ²₆₀₀ = 237,823 on 232,800 df):

| added χ²₆₀₀ | resulting Z | shift |
|---|---|---|
| +100 | 7.4545 | +0.1445 |
| +548 (34 Recipe-#2 events × 16.13) | 8.1012 | **+0.7912** |

§11's band is `|Z − 7.31| < 0.05`. **One real day's deflation on one event is already 3× the
band.**

### Two more from the same root

- **Blocks are rows, not seconds.** `z[:n_blocks*900].reshape(...)` treats array position as
  time, but the loader returns only seconds that *have* rows and `pivot_table` drops all-NaN
  rows. Demonstrated end-to-end: a window spanning the four §6.4 removed days scored as **one
  block covering 346,500 wall-clock seconds** — 385× its nominal length — unflagged. On a
  complete day the alignment holds (all 12 blocks of a 3-hour window spanned exactly 900 s).
- **Partial blocks vanish silently.** Every window between 900 and 1,799 seconds returns
  byte-identically, discarding up to 899 of 1,799 seconds; a sub-900-second window is dropped
  from the composite under a reason reading *"no valid seconds"* when 899 valid seconds were
  loaded.

### What was fixed, and what was not

**Fixed:** df now counts cells carrying at least one measured second, so a data-free window
routes to `excluded_reason` instead of scoring. This is the half that needs no protocol
choice — Recipe #1 already counts validity, and the fix only makes the sibling agree.

**Not fixed, and filed as `s1-recipe2-coverage-bias`:** correcting the partial-coverage bias
means dividing by `√k` rather than `√900`, which departs from `recipe.html`'s literal
`Sum[z]/Sqrt[900]`. §1.3 calls Phase 1 *a mechanical reproduction of published procedures*,
so that is a §9 decision, not an implementation choice. Pinned meanwhile by
`TestRecipe2CountsDataNotShape`, which characterises the bias as ≈ c so any change of
estimator fails visibly.

### Also closed this round, same lens

Two saturation defects that compound with the above. `chi2_to_equivalent_chi2_600` had a
log-space fallback on the **inflation** tail only; the deflation tail fell through to
`return 0.0`, so at df = 10800 the output dropped from **369.05** at −7.5 sd to **0.0** at
−8.0 sd and stayed there at −20 sd — a mildly deflated event, a catastrophic one and one with
no data were indistinguishable. And `composite_z`, which consumes that output, saturated to
`±inf` with no fallback at all: at N = 388 only **10** zero-scoring events (2.6%) drove the
Phase-1 gate to `-inf`. Both now carry precision in log space; measured `-15.21` and `-8.29`
where they returned `-inf`.

**Honest limit on the second fix:** the **upper** tail is *not* extended. `chi2.logsf`
underflows at exactly the same `χ² ≈ 260039` (df = 232800) that `sf` does, so the branch buys
no range and the ceiling stays at `Z ≈ 38.44`. It is kept because a bare `float("inf")` is
wrong in form, not because it currently helps. Not load-bearing: §11's target is 7.31.

### What this does **not** establish

- Nothing about the real archive's actual composite. The gate cannot run.
- The Recipe-#2 event count (34) is the 2026-05-05 census figure; the live registry is
  unavailable, so the +0.79 figure is an order-of-magnitude price, not a prediction.
- Nothing about Recipe #1, which is coverage-invariant and unaffected throughout.

## 2026-09-09 (second entry) — the composition chain audited against `recipe.html`, and calibrated

**Why this ran.** `review-conformance`'s precondition is *"the surface cites a paper absent
from `docs/test_provenance_audit.md` §12.1"*. It fires here: `recipe` appears **zero** times
in §12.1, so `https://global-mind.org/recipe.html` — the authority `validate.py`'s module
docstring names, and the source of every statistic in Phase 1 — had never been audited. (The
agent for this lens terminated on a session rate limit; the measurements below were run
directly.)

The claim under test is recipe step 6, quoted in `chi2_to_equivalent_chi2_600`:
*"equivalent chi² on 600df (**p-values are identical**)"*, together with `composite_z`'s
*"plain chi² additivity"*. Together they assert that the whole chain
`recipe → chi²(df) → chi²(600) → Σ → Z` is a valid null-calibrated composition. Nothing had
checked that end to end.

### 1. Null calibration of the full chain — PASSES, in five configurations

Null model is the GCP trial exactly: trial sums ~ Binomial(200, ½), so mean 100 and
variance 50. Composite Z must be N(0,1).

| configuration | mean (se from 0) | sd | KS *p* | rej @1.645 |
|---|---|---|---|---|
| R1, 20 events × 600 s × 40 eggs | −0.058 (1.16) | 1.023 | 0.537 | 0.050 |
| R1, heterogeneous 60–3600 s | −0.056 (1.11) | 1.049 | 0.474 | 0.045 |
| R1, heterogeneous lengths **and** eggs 4–60 | −0.030 (0.60) | 1.022 | 0.927 | 0.043 |
| R1, short windows 10–60 s (df ≪ 600) | +0.031 | 0.998 | 0.106 | **0.0503** |
| R2, full coverage, 3600 s (4 blocks) | +0.020 (0.41) | 0.997 | 0.879 | 0.055 |

400 replicates each except the short-window row, which is **4,000**. That row is why it is
worth reporting the second measurement: at 400 replicates its rejection rate read 0.022,
which is 2.6 se low and looks like a real conservatism in exactly the regime where the
600-df transform extrapolates hardest. At 4,000 it is 0.0503 against 0.0500 — **−0.07 se**,
and two-sided |Z| > 1.96 gives 0.0480. The first reading was noise. Chasing it cost one run
and settled a question that prose could not.

The heterogeneous rows are the load-bearing ones: the 600-df conversion exists *for*
disparate window lengths, and the third row also varies the egg roster across 4–60, which is
the real archive's range from 1998 to 2015.

### 2. The p-value preservation claim — HOLDS to 3.7 × 10⁻¹³

Direct test of step 6: `sf(T(chi², df), 600)` against `sf(chi², df)`, over df ∈ {10, 60,
600, 3600, 10800, 232800} × chi²/df ∈ {0.2, 0.5, 1.0, 1.5, 2.0, 3.0}. Worst relative error
over all 36 cells is **3.712 × 10⁻¹³**, and 0 exactly in the lower-tail cells. The lower-tail
branch added earlier today is correct in form as well as effect: `isf(1 − cdf, 600)` is
`ppf(cdf, 600)`, which is what it computes.

### 3. One asymmetry, in the record rather than the arithmetic

The upper tail saturates: every input past `p < 5e-324` maps to the same
`chi2.isf(5e-324, 600) = 3055.0483`.

| df | saturates at chi²/df ≥ | that is … |
|---|---|---|
| 600 | 4.977 | 68.9 sd above the null mean |
| 3600 | 2.171 | 49.7 sd |
| 10800 | 1.606 | 44.5 sd |

At df = 600, chi²/df of 5, 6, 8 and 12 all return 3055.0483. **This is the exact mirror of
the lower-tail defect fixed earlier today**, whose comment reads: *"a mildly deflated event,
a catastrophically deflated one and one with no data were indistinguishable."* The upper
tail does that too, and `scipy`'s `logsf` returns `-inf` at the same point, so the log-space
route that rescued the lower tail is not available here.

**No fix is proposed and the classification is `E5 · record · latent`, not a number defect.**
Onset is 44.5–68.9 sd above the null mean, which no genuine RNG archive reaches; and because
the composite is a *sum*, a saturated event still dominates it, so the §11 gate cannot be
made to under-report by this. What was wrong is only the record: the function's docstring
framed saturation as *"gives a finite (but very large) equivalent chi² rather than `+inf`"*
— true, and silent on the fact that it also collapses distinguishable inputs, which is the
half the sibling tail states explicitly. The docstring now says both.

### What this does not establish

Recipe #2's coverage bias is untouched by any of this and remains open
(`s1-recipe2-coverage-bias`): row 5 above is measured at **full** coverage deliberately, so
it tests conformance of the block statistic and not the open §9 question. Recipe #3 remains
unimplemented. And none of this reads the real archive — it is a null-calibration argument
about the composition, not a reproduction of Z = 7.31, which stays gated on the archive
returning.

## 2026-09-09 (third entry) — mutation campaign on `clean.py` + `validate.py`

296 mutants over the two chunk-1 files (117 `clean.py`, 179 `validate.py`), generated by
`scripts/mutation/generate.py` and run with `run_slice.py`. **Zero `no_tests`, zero errors,
zero timeouts** — every mutated line is covered by something.

| | killed | rate |
|---|---|---|
| before this round's tests | 236 / 296 | **79.7 %** |
| after | 244 / 296 | **82.4 %** |

(`network/`, for scale, ran 196 mutants at 57.7 %.) **No regressions**: nothing that was
killed before survives now.

### The selection caveat, discharged rather than asserted

`run_slice.py` warns that under mirror selection `survived` is an *upper bound* on weakness —
a mutant killed only by a test in another file is scored as a gap. Re-running 60 survivors
against the wider set costs 8 min 39 s each (≈ 8.6 h), so the question was answered once,
by coverage instead: the five test files outside `tests/acquisition/` that touch this chunk
(`paths/test_window.py`, `controls/test_synthetic.py`, `anomaly/test_enrichment.py`,
`anomaly/test_scan.py`, `audit/test_numpy_dataclass_equality.py`) were run under
`coverage.py`, and their executed-line set intersected with the survivors.

**5 of 60 survivors sit on a line any outside test executes**, and all five are
`@dataclass(frozen=True)` decorator lines, executed by mere import. Running those directly
against the outside files does not kill them either. So **no survivor is a selection
artefact** — mirror selection lost nothing here.

### What the survivors bought — and the one that was mine

Eight new tests, killing eight mutants. The three most substantive:

1. **My own S1 guard's boundary was untested.** `_check_payload_matches_named_day`, added in
   round 4, survived `day_end = day_start + SECONDS_PER_DAY - 1` → `+ 1`, → `- 0`, **and**
   `raw.start_unix < day_start` → `>`. The round-4 test used a payload lying *wholly* in the
   next day, so **both halves of the condition fired at once** and neither was individually
   pinned. This is the "ask the producer, not the defect" failure — testing a guard only on
   the input that motivated it — committed against my own fix, one round after the rule was
   written down. Three boundary cases now cover the inclusive upper edge, an end-only
   violation, and a start-only violation.

2. **The §8 arm's default was unpinned.** `exclude_out_of_bound: bool = True` → `False` in
   both `evaluate_event` and `reproduce_stouffer_z`. Round 4 (S6) established the two arms
   give different numbers; nothing pinned *which one runs when the caller says nothing* —
   because every existing test passes the flag explicitly. Flipping the default silently
   moves the §11 reproduction onto the retention arm, against `validate.py`'s own statement
   that "the reproduction must match GCP's published removal".

3. **The cutoff filter's `max` → `min`.** `max(end.date() for _, end in event.windows) <=
   through_date` admits an event straddling the cutoff when mutated, changing the event set
   of the 2004-09-08 waypoint and therefore its Z. Existing tests passed dates where `max`
   and `min` agree.

Also killed: the dropped `excluded.append(...)` and `n_events_excluded = len(unsupported) +
len(excluded)` — the list and count that spec §13's "Report all events; failures are
diagnostic" actually consists of.

### An adjudication that corrected me mid-round

`composite_z`'s two tail branches survived, and I first wrote them up as a real gap. They are
not. `-ndtri_exp(logsf(x))` is algebraically `norm.isf(sf(x))`, which is `norm.ppf(cdf(x))` —
**one formula under three names** — and `logsf` keeps full precision exactly where `sf`
saturates to 1.0 (measured: `logsf = -4.26e-17` at total 2400, df 3000). So the "upper"
branch computes the lower tail just as accurately as the dedicated one; the two routes agree
to 1e-6 at totals 2400, 2000 and 1000. **Both mutants there are provably equivalent, and the
`p >= 1.0` branch is redundant rather than load-bearing.** It is kept — it is correct and it
documents intent — and recorded as redundant so its survival is not later misread as a gap.

The same measurement sharpens the upper-tail disclosure from the second entry: `sf` and
`logsf` underflow **together** at total ≈ 7000 on df 3000, so when `p <= 0.0` fires, `logsf`
is already `-inf`. There is no headroom to rescue the upper tail in — which is *why* it is
not fixed, not merely *that* it is not.

### The 52 that remain, and why they are not chased

| n | class |
|---|---|
| 15 | loader plumbing — year loop, concat, pivot |
| 12 | remainder — `.csv`/`.csv.gz` preference, a widened year range reading a file that does not exist, and similar |
| 5 | `@dataclass(frozen=True)` -> `False`; nothing assigns to these instances at runtime |
| 5 | pandas/arrow kwargs with no observable effect here |
| 4 | cosmetic constants — sha256 digest length, JSON `indent=` |
| 4 | `composite_z` tail branches — **proven equivalent above** |
| 3 | recipe-2 empty guard; with `and` the reshape yields empty arrays and the same `(0.0, 0)` |
| 2 | `writer.close()` -> `pass`; CPython refcounting closes it anyway |
| 2 | `z * sign_per_second` -> `/`; the array is ±1, so `x/±1 == x*±1` — **exactly equivalent** |

**None changes a reported number**, which is the class-level claim this project makes about
its mutation survivors and which is recorded here as a claim, not as a per-mutant proof.

## 2026-09-09 (fourth entry) — mutation campaign on `download.py` + `parse.py` + `_gcp_format.py`

421 mutants over chunk 2 (198 `download.py`, 141 `parse.py`, 82 `_gcp_format.py`).

| | detected | rate |
|---|---|---|
| before this round's tests | 314 / 415 | **75.7 %** |
| after | 320 / 415 | **77.1 %** |

Six newly detected, **zero true regressions**. (Chunk 1 ran 296 mutants at 82.4 %; this
surface is lower because `download.py` is network code whose failure paths need a mock per
branch.)

### Two accounting notes, because both could have been reported wrongly

**The six `error` results are not test gaps.** Every one mutates a date literal into an
impossible date — `date(1998, 8, 0)`, `date(2015, 13, 31)`, `date(2015, 11, 31)`,
`date(2015, 12, 32)`, `date(1998, 9, 31)`, `date(1998, 8, 32)` — so the module cannot
import. The harness classifies that `error` rather than `survived`, correctly; there is no
test that could or should kill them.

**The one apparent regression was my own inconsistency.** `sleep_for = expected_elapsed -
actual_elapsed` → `+` moved from `killed` to `timeout` between runs. I had run the second
campaign at `--timeout 120` where the first used `300`, so a mutant that makes the rate
limiter sleep longer crossed the shorter budget before a test could fail it. Both outcomes
are detections. Scored on `killed + timeout`, the count is **0 regressions** — and the
lesson is that a before/after mutation comparison is only valid at a fixed timeout.

### The five that were real, four of them in code this chunk added

1. **Both §4.1 span endpoints were unpinned.** `ARCHIVE_START <= start_date` and
   `end_date <= ARCHIVE_END` each survived tightening to `<`. Round 1's test used 2011 —
   well inside the span — so neither edge was exercised, though §4.1 reads "1998-08-01
   **through** 2015-12-31" and includes both days.
2. **`unavailable.append(year)` has two branches and only one was tested.** Round 1's test
   uses a 404, taking the `_NotFoundError` handler; the `RequestException` handler — a
   connection error, a timeout, an exhausted 5xx retry — appends on its own line, and
   dropping that line survived.
3. **`_classify_response`'s `response.raise_for_status()` was droppable**, so every 4xx
   that is not 404 (403, 410, 429) would have succeeded with whatever body came back.
4. **`_looks_like_gzip`'s `except OSError: return False` was flippable to `True`** — the
   direction that commits an unverified download, which is the whole point of the check.

**And the test for (3) did not work on the first attempt, for an instructive reason.** I
gave it a 403 carrying `b"forbidden"` — nine non-gzip bytes — which the content guards from
rounds 3–5 reject on their own, so the mutant survived a test written specifically to kill
it. The status check is only isolated when the body is a *valid, above-floor gzip stream*,
or when the request is a manifest, where no content guard exists at all. Both cases are now
covered. A guard downstream of the one under test can mask it completely.

### Survivors not chased, and why

| n | class |
|---|---|
| 36 | module-level doc-comment and comment text |
| ~14 | exception **message** content — `CLAUDE.md`: an exception's type is behaviour, its text is not |
| 6 | log message wording and level |
| 5 | `os.fsync` / `os.close` calls in `_commit_atomically` — durability, which needs a crash harness rather than a unit test; accepted and recorded |
| 4 | `egg_ids.count(e) > 1` variants inside the duplicate-ID **message**; the raise itself is pinned |
| 1 | `parse.py:155` `self.timestamps.shape[0]` → `shape[-1]` — **provably equivalent**, `timestamps` is 1-D |
| 1 | `_parse_egg_header`'s `len(row) < 4` → `< 3` — the mutant reaches the same rejection through the "lists no egg IDs" branch, same exception type |
| ~28 | remainder — loop-counter offsets that only move line numbers in messages, and similar |

**None changes a reported number**, which is this project's class-level claim about mutation
survivors, recorded here as a claim rather than a per-mutant proof.

### 2026-09-09 — mutation campaign, `acquisition/` chunk 3 (`registry.py`)

Third campaign on this module. Generated with `scripts/mutation/generate.py` over
`src/gcpsig/acquisition/`, filtered to `registry.py`: **199 mutants** (91 `const`, 65 `cmp`,
25 `stmt`, 15 `bool`, 3 `arith`). Run at `--timeout 300`, the same value as chunk 1 — chunk 2
was run at 120 and a slow-sleeping mutant moved `killed`→`timeout`, which briefly read as a
regression that did not exist. Two mutants returned `error` (a `Div→Mult` splice inside an
f-string span), leaving **197 evaluable**.

**The selection caveat is the headline, and it is a defect in how the campaign was read, not
in the harness.** For all 199 mutants the harness selected exactly one file,
`tests/acquisition/test_registry.py` — the mirror, which `select_tests` falls back to when no
coverage map is passed. *(Corrected 2026-09-23, claims lens C8: this read "`run_slice.py`'s `_cap` selects only the mirror". `_cap` keeps the nearest eight covering files; mirror-only selection is what `select_tests` falls back to when a run passes no `--covmap` — or a map naming only the mirror; the campaign's command was not recorded.)* So the
first pass measured detection against the module's *mirror* test, not against the package.
Re-running every survivor against the whole `tests/acquisition` tree changed one verdict
immediately: inverting `check_include_status_consistency`'s predicate (`!=` → `==`) was
reported `survived` and in fact fails **14** tests — it is exercised by its consumers' tests,
in `test_validate.py`, which the mirror selection never ran. A `survived` verdict from this
harness means *"survived its mirror file"* until it is re-run wider.

| basis | detected | rate |
|---|---|---|
| mirror file only (as the campaign ran) | 157 / 197 | 79.7% |
| whole `tests/acquisition` package, before new tests | 158 / 197 | 80.2% |
| whole package, after this round's tests | **193 / 197** | **98.0%** |

**What the survivors found — six real gaps, one of them consequential.**

1. **The pipe-delimited parser's column mapping was entirely unpinned.** Six mutants moved
   the `cells[1] / cells[4] / cells[5] / cells[6]` indices — Description, Resolution, Recipe,
   Statistic — and every one survived the whole package. Nothing checked that this parser
   reads the columns the module docstring documents. It is the documented restore route for
   the real ~512-row registry (finding C7), and `validate.route_recipe(event.recipe)` selects
   which GCP analysis recipe an event receives, so a transposed Recipe column would silently
   re-route every event's analysis. Closed with one distinct sentinel per column.
2. **Neither parser's row-shape failure branch was tested.** `errors.append(...)` → `pass`
   survived in both. Round 2's C7 test covers the lenient path for a row whose *content*
   fails; the wrong-`<td>`-count and wrong-pipe-count branches had nothing. A dropped
   `ParseError` is the silent-loss direction: the row leaves both `events` and
   `parse_errors`, and §5.2's override repair is keyed on the latter.
3. **`test_pipe_delimited_comment_and_blank_lines_are_skipped` did not assert what its name
   claims.** It counted events and never looked at `parse_errors`, so inverting the skip
   condition (`or` → `and`) left it green — `testing_instructions.md` §2.1 exactly.
4. **The K6 duplicate-id guard had stopped being tested by its own test.** Its fixture carried
   a `ParseError` it does not need, so round 3's cross-stage union (`failed_ids & parsed_ids`)
   raised first and the row-counting branch never decided the outcome. Five mutants on
   `counts` and on `n > 1` survived. The `ParseError` is removed; the union case has its own
   test from round 3.
5. **`frozen=True` was droppable on all four dataclasses** — nothing in the suite mutates a
   record, and immutability is why a parsed `EventRecord` can be handed to `validate`,
   `anomaly.enrichment` and a JSON writer with no defensive copying.
6. **`br.replace_with(" ")` was droppable.** The live page uses `<br/>` inside Resolution —
   the nine surface forms recorded above include `1-sec\n4-min knn smooth` — and without the
   substitution those words run together. Closed with an unpadded synthetic cell.

   *Mechanism corrected 2026-09-10 (review finding V4).* This first read "every fixture put
   `<br>` only in Begin/End cells, which take a different path". That is false of the
   committed fixture, which carries 29 `<br/>` tags, 20 of them in Recipe/Statistic cells.
   The real reason no fixture could catch it is **source indentation**: in
   `Sum Variance\n            <br/>(Sum block Z²)` the tag already sits between a newline
   and `(`, and `_flatten_cell_text` ends in `" ".join(text.split())`, which collapses that
   indentation to the same single space the substitution would have inserted. Measured, with
   and without it: `'Sum Variance (Sum block Z²)'` both ways. The wrong mechanism mattered —
   it invites deleting the synthetic test as redundant with the fixture, which is exactly
   what would re-open the gap.

Also pinned, each after a survivor showed it unpinned: `ParseError.row_index` on both paths
(a line number on one, a `<tbody>` ordinal on the other, per finding S7); the "absent is not
failed" skip warning, so a silent skip cannot replace I1's silent injection; the id-ascending
order finding S8 turned into a documented promise; and `id: 0`, which `^\d+$` admits and both
Num readers must therefore agree on.

**Four survivors remain, and none is a gap.** Two are the window index in
`_check_window_order`'s message and one is the token index in `_resolve_token_chain`'s —
message text, which this project's convention holds is not behaviour. The fourth,
`zip(..., strict=True)` → `False` in `_resolve_windows`, is a **provably equivalent mutant**:
the length check three lines above already guarantees the two sequences are the same length,
so `strict` can never fire. It is unkillable by any test, correctly.

**No survivor changed a reported number**, consistent with this project's class-level claim
about mutation survivors — recorded here as a claim, not a per-mutant proof.

## 2026-11-05 — GCP's error list located, transcribed and pinned; `errors.html` checked at last

**What was run.** `gcpdata.html`, `analysis_chi.html`, `errors.html` and the list that last one links
were fetched on 2026-11-05 from the site's front end, and read against `acquisition/` and the
protocol at the project lead's request, before lock-in and before any RNG download. The data routes
were not tested. This discharges the
standing instruction in `phase1_acquisition_spec.md` §6.4 and §12 to check `errors.html`, and
resolves §11 #2. The decisions it led to are in `docs/amendments.md` 2026-11-05, third entry.

| fetched 2026-11-05 | sha256 |
|---|---|
| `global-mind.org/rotteneggs/` (kept, `configs/rotten_eggs_source.txt`) | `d02c214d90dfec5a11a9dd27f76d6a867d6e4b79eef28f6f849d41a462e1cfb4` |
| `global-mind.org/errors.html` (not kept: GCP's copyrighted page) | `0542093b3e7b0fc84c3475bb19551677ab5e524bed791e24b1156aa15183ade4` |
| `global-mind.org/gcpdata.html` (not kept) | `185a60d8cc9682e4ce9500e8de85ded3b921dd0828ef302984ef17f37ac78432` |
| `global-mind.org/analysis_chi.html` (not kept) | `3d5f1f24e97edc0386e1c7de922e5d875a2662b1547f8901d7e7561a9f24ac3b` |

**The list.** 76 data rows, identical line for line to the `<pre>` block in `errors.html`. By start
year: 1998 1, 1999 3, 2000 3, 2001 3, 2002 5, 2003 19, 2004 6, 2005 9, 2006 3, 2007 3, 2008 2,
2009 1, 2010 1, 2011 8, 2012 1, 2013 3, 2014 2, 2020 3. None starts in 2015 to 2019.

**Five rows do not parse as written,** and §4.2 now fixes one rule for each kind:

| egg | as written | read as (exclusive end) | rule |
|---|---|---|---|
| 2222 | end `2001-06-31 23:59:59` | 2001-07-01 00:00:00 | a day past its month's end is that month's last day; agrees with the page's "return to the reliable list as of July 1, 2001" |
| 1092 | end `2008-04-55 23:59:59` | 2008-05-01 00:00:00 | the same; it also covers the other plausible reading, a typo for the row's own start day |
| 224, 1251, 2006 | end `current--* 23:59:59` | 2026-04-04 00:00:00 | an open end runs to the archive's close |

**Why the list matters more here than it does for GCP.** §4.2 retains out-of-bound trials, and §5.1
normalises by the theoretical variance, so neither step removes these. Egg 1101 on 2001-12-25
("Mean is ~15 or 16") would run at z ≈ −12 every second for a day, flagged and retained. Egg 1022
on 2003-02-24 ("ranging from 110 to 124, mean 118.121") never crosses a bound. Egg 28 in August
2002 ("variance ~28") and eggs 223, 2236, 224, 1251 and 2006 have low variance, which moves level 2,
the headline channel. These descriptions are the page's. **None has been checked against data,
since the archive has not been downloaded.**

**Where the page's prose and its list disagree.** The list is the headline, as the page asks. The
prose is §8's arm, and the arm is a union, so where the prose is narrower the list stands.

| egg | prose | list | in the arm |
|---|---|---|---|
| 223 | "All data recorded from egg 223 must be discarded" | 2000-01-01 to 2005-12-31 | whole span |
| 1000 | "uncertain data after restart on February 27 2002, continuing to date" | to 2002-03-05 | from 2002-02-27 to the close |
| 2235 | "For rigorous analyses … all days beginning 2003-06-23" | named days | from 2003-06-23 to the close |
| 2236 | "Exclude 2236 from that date [2003-11-09] until further notice" | to 2003-11-30 | from 2003-11-09 to the close |
| 111, 115, 118, 106 | four out-of-range events | no row | each event's whole UTC day |
| 118 | "from March 28 to May 19 inclusive, 2001"; "Good data begins on May 20 at 18:15" | to 2001-06-30 | list stands: the prose is narrower |
| 227 | 2003-05-25 | to 2003-06-25 | list stands: the prose is narrower |
| 1005 | "analyst may drop this egg on Nov 3" | to 21:25:00 that day | not taken: it permits, and does not instruct |
| 2002 | defective 2000-11-30 to 12-02, in an HTML comment | no row | not taken: the author withdrew it from the page |

The open ends read to the close mechanically, so that no end is chosen egg by egg. That over-excludes
in the arm: egg 2236 has later list rows (2007-12-15, 2011-05-26), which suggests it came back. The
arm asks whether the headline leans on these eggs, and over-excluding answers that conservatively.

**A puzzle resolved.** `errors.html` says to "exclude all data with the value 145". The page's source
reads `the value <!-- 55 or --> 145`, so this is a stray edit of the ±45 rule `gcpdata.html` states,
which `OUT_OF_BOUND_HIGH/LOW` already hold. No change.

**Checked and needing no change.** `analysis_chi.html` gives the trial standard deviation as 7.071,
which agrees with §5.1 and with the 2026-05-06 decision, though `gcpdata.html` prefers an empirical
variance for "rigorous analysis". `BAD_DAYS_REMOVED` and `BAD_DAYS_SHORT` agree with `gcpdata.html`.
None of the three pages mentions leap seconds, so `s1-leap-second-representation`'s question stays
open until the files can be read.

**A possible source of Phase-1 mismatch, to diagnose and not tune.** `analysis_chi.html` notes that
"extra data will have been accumulated from dial and drop eggs" since an event's original analysis.
A fresh download can therefore hold trials GCP did not have when it computed an event's Z. If the
§11 gate misses, this is a candidate alongside the others in spec §13.

**What this does not establish.**
- That the list is complete. Its header warns of 2016-2020, it has no row in 2015, and GCP says "It
  is possible that other instances exist". §4.2 therefore leaves any unlisted fault in the data. Study
  2 needs a rule of its own, which `proposal_study2.tex` records as not yet specified.
- That the list is what GCP itself used to compute 7.31. The page says it "must be used for formal
  analyses", but this list may differ from the version in force at any given analysis.
- Anything about §8's arm on real data, or how much each exclusion removes: unmeasured until the
  archive is cleaned. The sidecars will then record it (`rotten_egg_seconds`,
  `unsynchronised_egg_seconds`).

## 2026-11-07 — The daily files are served again, the wget manifests are not, and what the archive holds

**What was run.** The owner asked how long the download would take, so `wget.html` was read again
and the routes it names were probed on 2026-11-07 and 2026-11-08, by headers and directory listings
only: 745 HEAD requests and 44 GETs of HTML pages (the year directory listings, the `wget/`
directory, the 2018 manifest, the front page, three data-help pages and the three manifests below).
Requests were paced at about one a second. **No `.csv.gz` body was requested.** The one run of
`download_archive` went through a session that refused any `.gz` URL, and it asked for none. The
evidence is kept on the local workstation and not committed, in the main checkout's git-ignored
`results/gcp_archive_probe_2026-11-07/`. `gcp_files.json` (sha256 `2d55dfc49dfcbe9e…`) is the listings' parse, and
`gap_scan.jsonl` (sha256 `5d1bdd3f232299ec…`) is a HEAD of every day the listings omit. GCP's pages
are not kept, for the reason the 2026-11-05 entry gives.

**The routes.**

| route | 2026-05-06 | 2026-08-01 | 2026-11-07 |
|---|---|---|---|
| daily file, `data/eggsummary/<year>/basketdata-<date>.csv.gz` | 404 | not tested | **200**, `application/x-gzip`; 2010-01-01 is 5,272,547 bytes |
| year manifest, `data/eggsummary/wget/wget<year>.html` | 404 | not tested | 404 for every year except 2018 |
| month manifest, `wget201001.html` (the page's example) | not tested | not tested | 404 |
| old extract form's CGI, `cgi-bin/eggdatareq.pl` | not recorded | 404 | 500 on HEAD, for a listed day and for a gap day |
| new extract form's CGI, `cgi-bin/eggdatareq.py` | – | – | not tested: a request returns trial data |
| year directory listing, `data/eggsummary/<year>/` | not tested | not tested | 200 for 1998 to 2025; 404 for 2026 |

The 2026-11-05 entry tested no route. `wget2018.html` lists 334 days, all as `../2018/…`. One of
them, 2018-05-14, answers 404, and the other 333 are exactly the served 2018 files.

**When the daily files came back is not known exactly, but it can be bracketed.** The route was last
recorded closed on 2026-05-06. GCP's director then said in writing that the data was not yet
available. The owner had asked him for a bulk download of 1998-2015 on 2026-04-07, and on 2026-05-22
asked whether the data could still be downloaded. His reply the same day said that the data would
be available, that the extract function would be different, that this might take a couple of
weeks, and that he would change the data facilities menu when it was. The reply is reported and
not quoted. This is the owner's Gmail thread "Data", shown on 2026-11-08 and not kept here. Its
times are Google's, so the author cannot set them.

The new extract function is visible in two places:
- **The current page.** `data/extract.html` is a "Daily Basket Data Request" form posting to a new
  script, `cgi-bin/eggdatareq.py`. The old "Custom Basket Data Request" form, posting to
  `eggdatareq.pl`, is kept as `extract_oldserver.html`.
- **The Internet Archive.** Its capture of the extract page from 2026-01-23 shows the old form, and
  its capture from 2026-09-10 shows the new one. Its 2026 index holds no capture of a daily file or
  either script.

So by GCP's own word the data was unavailable to at least 2026-05-22. A third party witnesses the
changed extract function by 2026-09-10. The server's times below put the change on 2026-08-02.
That fits the daily files returning between those dates, most likely around 2026-08-02, but no
record shows a daily file served before 2026-11-07. The server's own times give the rest of the
context:
- The listing shows `data/eggsummary/` at 2026-04-27 01:59, with `wget2018.html` at 03:25 and
  `retrieval.html` at 02:49 (listing times, in the server's unstated zone).
- `extract.html` is at 2026-08-02 18:00 and `extract_oldserver.html` at 17:27.
- A 46-byte `basketdata-2014-01-01.csv.gz` carries `Last-Modified: Sun, 02 Aug 2026 21:34:16 GMT`.

That fits the data area being copied in on 2026-04-27 and worked on during 2026-08-02, the day
after the last CGI check. But a file's time is not the time a server began to serve it: the
2010-01-01 file was not served on 2026-05-06, after its directory's time. The front page's source
carries script URLs rewritten by the Wayback Machine (`//web.archive.orghttps://…`), which suggests
it was rebuilt from an Internet Archive copy. Its outage notice is unchanged (page fetched
2026-11-08, sha256 `0db64904b145272c…`).

**The listings are not complete,** so they cannot be used to find the files. 2024's listing stops
at 2024-03-11, yet 290 later 2024 days answer 200, and a refetch of the listing returned the same
bytes. Every day of 1998-08-01 to 2026-04-03 that no listing names was therefore sent a HEAD: 719
days. Three of those requests failed to connect, were retried, and all three answered 404.

| span | days | files served | days missing | GB | at 125 KB/s |
|---|---|---|---|---|---|
| Study 1, 1998-08-01 to 2015-12-31 | 6,362 | 6,331 | 31 (0.5%) | 26.64 | 2.4 days |
| Study 2, 2015-02-19 to 2026-04-03 | 4,062 | 3,646 | 416 (10.2%) | 7.73 | 0.7 days |
| both | 10,108 | 9,679 | 429 (4.2%) | 33.33 | 3.0 days |

For the 290 unlisted files a size is the `Content-Length`. For the rest it is the listing's rounded
figure: one decimal in MiB, about ±1% a file, so the 2010-01-01 listing reads 5.0M against
5,272,547 bytes. 125 KB/s is `--limit-rate=125k`, 128,000 B/s, which is `DEFAULT_RATE_LIMIT_BPS`.
The first file is 1998-08-05 and the last is 2025-10-31.

**The page's sizes are uncompressed.** "About 20 to 25 Mb per day uncompressed", "~750 Mb" a month
and "~9 Gb" a year agree with each other only as uncompressed sizes. Taken as transfer sizes they
would give about three weeks. The files are sent gzipped, at roughly a quarter of that. This
file's 2026-05-06 estimate of "~10-12 MB compressed ... ~64 GB" was never measured, and it is
about 2.4 times the Study 1 span's 26.6 GB.

**Study 1's missing days.**
- 1998-08-01 to 04, 2005-09-28, 2008-07-19, 2008-12-29, 2010-05-01, 2011-08-20 to 23,
  2012-08-12, and 2015-12-14 to 31.
- None of them is in `BAD_DAYS_REMOVED`, and the four days that set does hold (1998-08-05 to 08)
  all have files.
- `basketdata-2014-01-01.csv.gz` is served at 46 bytes, too small to hold a day.
  `download_archive`'s size floor refuses it, so it will land in `failed_dates`.

Four accepted formal events touch these days. The registry snapshot is
`data/registry/pred_formal_2026-09-26.html`, read by `parse_registry_html`, and the same check found
events 80 and 81 on 2001-09-11, as a control.

| event | name | window's days | missing |
|---|---|---|---|
| 387 | Libya Rebel Day 1 | 2011-08-21 | the whole window |
| 388 | Earthquake East Coast | 2011-08-23 | the whole window |
| 473 | New Year Mean 2014 | 2013-12-31, 2014-01-01 | 2014-01-01 |
| 474 | New Year Variance 2014 | 2013-12-31, 2014-01-01 | 2014-01-01 |

The last event ends on 2015-12-12, so December 2015's gap costs none. §4.2's 30% rule on null trials
excludes 387 and 388, whose windows hold no trial. For 473 and 474 it depends on how much of each
window falls on 1 January. What four fewer events do to the §11 gate is unmeasured, and it is to be
diagnosed with spec §13's other candidates, not tuned.

**Study 2's missing days.** 70 of the first half's 2,031 days are missing (3.4%), against 346 of
the second half's (17.0%), splitting at the span's middle day, 2020-09-11. Six runs make up 399 of
the 416:

| run | days |
|---|---|
| 2025-11-01 to 2026-04-03 | 154 |
| 2023-09-01 to 2023-12-31 | 122 |
| 2021-11-01 to 2021-12-31 | 61 |
| 2018-12-03 to 2018-12-31 | 29 |
| 2015-12-14 to 2015-12-31 | 18 |
| 2020-08-17 to 2020-08-31 | 15 |

Thirteen shorter runs hold the other 17 days.

**The network, roughly.** A file's size tracks how many eggs it carries. Synthetic files were
written in the fixture's row shape: 86,400 rows of Binomial(200, 1/2) values at 4 to 70 eggs,
gzipped at level 9 (seed 1). Each egg adds about 0.076 MB. Anchored on the fixture's four eggs at
0.575 MB, eggs ≈ 4 + (MB − 0.575) / 0.0762, and the 2010-01-01 file reads as 66. The figure counts
delivered trials, not devices: an egg missing half a day counts as half. A file's size depends on
its values only through their entropy, which an effect of the size either study looks for does not
move measurably. A stuck or low-variance egg would shrink a file, but no file was examined for that.
`proposal_study2.tex` `sec:power-eggs` assesses N(t) from four other sources, and this coarse reading
is recorded, not used.

| year | days in span | files served | days missing | GB | median MB | eggs, rough |
|---|---|---|---|---|---|---|
| 1998 | 153 | 149 | 4 | 0.10 | 0.72 | 6 |
| 1999 | 365 | 365 | 0 | 0.60 | 1.68 | 18 |
| 2000 | 366 | 366 | 0 | 0.90 | 2.41 | 28 |
| 2001 | 365 | 365 | 0 | 1.12 | 3.04 | 36 |
| 2002 | 365 | 365 | 0 | 1.46 | 3.98 | 49 |
| 2003 | 365 | 365 | 0 | 1.56 | 4.30 | 53 |
| 2004 | 366 | 366 | 0 | 1.83 | 5.03 | 63 |
| 2005 | 365 | 364 | 1 | 1.85 | 5.14 | 64 |
| 2006 | 365 | 365 | 0 | 1.87 | 5.24 | 65 |
| 2007 | 365 | 365 | 0 | 1.78 | 4.82 | 60 |
| 2008 | 366 | 364 | 2 | 1.72 | 4.72 | 58 |
| 2009 | 365 | 365 | 0 | 1.97 | 5.45 | 68 |
| 2010 | 365 | 364 | 1 | 2.06 | 5.66 | 71 |
| 2011 | 365 | 361 | 4 | 1.98 | 5.56 | 69 |
| 2012 | 366 | 365 | 1 | 1.72 | 4.72 | 58 |
| 2013 | 365 | 365 | 0 | 1.51 | 4.09 | 50 |
| 2014 | 365 | 365 | 0 | 1.38 | 3.88 | 47 |
| 2015 | 365 | 347 | 18 | 1.22 | 3.57 | 43 |
| 2016 | 366 | 365 | 1 | 1.06 | 2.83 | 34 |
| 2017 | 365 | 364 | 1 | 0.91 | 2.52 | 29 |
| 2018 | 365 | 333 | 32 | 0.82 | 2.52 | 29 |
| 2019 | 365 | 362 | 3 | 0.78 | 2.20 | 25 |
| 2020 | 366 | 350 | 16 | 0.70 | 2.10 | 24 |
| 2021 | 365 | 304 | 61 | 0.59 | 1.99 | 23 |
| 2022 | 365 | 363 | 2 | 0.66 | 1.78 | 20 |
| 2023 | 365 | 243 | 122 | 0.43 | 1.78 | 20 |
| 2024 | 366 | 360 | 6 | 0.39 | 1.10 | 11 |
| 2025 | 365 | 304 | 61 | 0.35 | 1.15 | 12 |
| 2026 (to 04-03) | 93 | 0 | 93 | 0.00 | – | – |

**Defects exposed.**
1. **`download_archive` requests no file.** It finds days through the year manifests, and only
   2018's survives. It was driven for 2010-01-01 to 03 through the refusing session and made
   three GETs (wget2010, wget2009, wget2011), all 404. It reported `n_requested=0` and
   `is_complete=False`, so the failure was visible but total. GCP's own month and year wget
   commands fail the same way. A date walk is drafted on branch `archive-download-route`. §4.1 and
   `proposal_v2.tex` both say the files are "found through the per-year wget manifests", so the
   change waits on the owner and an amendment.
2. **A network test becomes a pre-lock fetch once the manifests stop mattering.**
   `test_live_archive_2010_01_01_returns_valid_gzipped_csv` (`-m network`, `xfail`, excluded from
   CI) fails at the 2010 manifest today. Under a date walk it would download a real 2010 day. The
   draft replaces it with a HEAD-only check of the route, and skips the full fetch until lock-in.
3. **Three binding statements are now false or cannot be checked.** `pre_registration.md` §4.5
   says "the archive has been inaccessible for the project's life". `proposal_v2.tex`'s "Data
   Description and Access" says "The archive is not currently retrievable".
   `proposal_study2.tex` `app:fam-market` says that spec was frozen "while the GCP archive was
   inaccessible", on 2026-09-04, a date no check covers. These go to the owner with §4.1, not
   edited here.
4. **Two estimates in this file were wrong.** One is the archive's size, above. The other is
   2026-05-06's "the smallest legitimate `basketdata-*.csv.gz` files in the archive are several
   MB", already corrected in `download.py` against the fixture. The served files go down to
   0.05 MB on 1998-09-06, a `BAD_DAYS_SHORT` day.

**What this does not establish.**
- **When the route reopened, or that no one used it in the meantime.** Git history has only ever
  added one archive file, the fixture. On 2026-11-08 no other `basketdata-*` file was found on the
  workstation (home and `/mnt/d/gcp-study2`), Atlas (`/hpctmp/e1353371`) or Vanda (home), and each
  search also found the fixture's copies, as a control. The searches of Atlas home and Vanda
  `/scratch/e1353371` ran past a 23-minute limit and were stopped, so those are unsearched. That
  is absence on the searched disks now, not a record of what anyone read.
- **That the served files are the bytes GCP analysed.** The 2026-11-05 entry's late
  "dial and drop" data and the restoration itself could each make them differ.
- **The rate the server sustains.** Measuring it needs a download. The 3.0 days assume 125 KB/s
  holds, with nothing allowed for retries.
- **Whether the missing days exist anywhere else.** `retrieval.html` names raw data under
  `/usr0/rawdata/` and the `basketran` program on GCP's own server. The new extract form is a
  second route GCP built, and it was not tried, because a request to it returns trial data. Only
  GCP can say, and the owner is asking.
- **Egg counts better than the rough proxy above.**

## 2026-11-10 — §11's band, modelled: leaving out the events the pipeline cannot compute puts a correct pipeline near 7.14, not 7.31

**Why.** §11 said the published Z = 7.31 must be reproduced "within rounding tolerance" and fixed no
number (registry `s1-phase1-reproduction-tolerance`, filed 2026-09-08). The code compares the
composite over the events it can compute with 7.31, at 0.05. The owner asked on 2026-11-10 what
tolerance counts as "reproduced". This is the model that answer rested on. The decision is
`docs/amendments.md` 2026-11-10, seventh entry.

**What GCP publishes.** Read on 2026-11-10 through the session's fetch tool, which returns extracted
text, so no digest was taken and the quotations below are as extracted.
- `results.html`, Table 1: "Rigorously Defined Events", 500 events, "Stouffer Z" 7.310, probability
  1.333×10⁻¹³, August 1998 to December 2015.
- `results.html`, Table 2, "Results for Individual Events": one row per event, numbered to about
  513, with a Z-score and a probability printed to three decimals. It gives no χ² and no degrees of
  freedom, and the page links no file of the table.
- `recipe.html`, Recipe #1: step 6, "Calc an equivalent chi^2 on 600df (p-values are identical)";
  step 7, "The resulting chi^2 and df=600 can be used to give a composite result for different
  predictions". Neither page says how the 500 events are combined into 7.310.
- `gcpdata.html` carries only the 2004 figure: 170 accepted events of 183, Z = 4.02.

The fetch returned two rows of Table 2 as examples of its format (events 1 and 117). The table was
not otherwise read, and nothing of it is stored.

**What the pipeline can compute.** On the 2026-05-05 registry snapshot 498 events are not excluded
and 21 of them route to `UNSUPPORTED` (the 2026-05-06 entry above). Events 387 and 388 fall in
permanent gaps of the served archive (the probe of 2026-11-07, recorded on branch
`archive-download-route`). So about 475 events can be computed, against the 500 the published total
covers. The registry's 498 is itself two short of GCP's 500, and that difference is not explained.

**The run.** `scripts/study1_phase1_reproduction_band.py`, added with this entry; locally, about 25
seconds; 4,000 replicates a row. Per-event Z-scores are independent unit-variance normals, shifted
so that their Stouffer composite is the published total, which is the one fact about the real
values the model uses. Seeds `default_rng(20261110)` for parts 1 to 3 and `default_rng([20261110,
1])` for part 0, fixed in the file before any replicate. Parts 1 to 3 first ran the same day as an
uncommitted scratch file with the same seed and draw order; the committed script prints the same
figures. Part 0 was added when it was committed.

**Part 0: rounding.** The composite of the three-decimal Z-scores against the three-decimal total,
the true total anywhere in the interval that prints as 7.310.

| composition | rounding the inputs moves the composite | furthest from the printed total | beyond 0.001 | beyond 0.002 |
|---|---|---|---|---|
| Stouffer, ΣZ/√n | SD 0.00029, at most 0.00096 | 0.00132 | 0.97% | none of 4,000 |
| the recipe's χ² on 600 df, summed | SD 0.00029, at most 0.00096 | 0.00142 | 1.03% | none of 4,000 |

**Part 1: the two compositions on the same 500 events.** The χ² composition less Stouffer's has mean
−0.0031 and SD 0.0273, range −0.103 to +0.090. They differ by more than 0.005 in 85.7% of draws and
by more than 0.05 in 6.7%.

**Part 2: k events left out at random.** The composite of the rest, by Stouffer, against 7.31.

| k left out | composite of the rest | within 0.05 of 7.31 | within 0.005 |
|---|---|---|---|
| 2 | 7.294, SD 0.064 | 55.8% | 5.4% |
| 6 | 7.263, SD 0.111 | 31.7% | 3.1% |
| 23 | 7.140, SD 0.212 | 13.6% | 1.3% |
| 25 | 7.124, SD 0.221 | 12.0% | 1.0% |

The χ² composition reads within a point of these in every cell. The mean falls as 7.31·√((500 −
k)/500), since the same mean Z is summed over fewer events.

**Part 3: a band of 0.05 on a like-for-like composite, 475 events, m of them given an unrelated Z.**

| m wrong | the composite leaves the band |
|---|---|
| 1 | 42.8% |
| 5 | 73.4% |
| 24 | 87.2% |
| 48 | 91.0% |
| all 475 | 97.2% |

**The reading.**
- **The target is the problem, not the number.** A pipeline that computes 477 of the 500 events
  perfectly lands near 7.14 and passes a band of 0.05 about one time in seven. No band on 7.31 means
  "reproduced" unless all 500 events are computed.
- **Rounding tolerance has a meaning in one place:** the published per-event values against the
  published total. There 0.002 is never exceeded and 0.001 is, in 1% of draws.
- **The composition matters at the third decimal and usually not at the second.** `composite_z`
  sums χ² values, and the table calls its total a Stouffer Z. Which GCP used is not known, and part
  0's check would say.
- **A band on a composite sees a broken pipeline, not a single broken event.** One wrong event in
  475 passes more often than not.

**What this does not establish.**
- The real per-event values are not normal draws, and the events the pipeline cannot compute are
  not a random subset: 15 of the 21 share one recipe.
- A wrong window or recipe need not give a Z independent of the right one. Part 3's rates are for
  the case that it does.
- Nothing here models data that reached the archive after GCP computed an event, the candidate the
  2026-11-05 entry names. Its size cannot be estimated before the archive is read.
- Whether GCP's 500 are the registry's accepted events, and whether 7.310 is a Stouffer or a χ²
  composite. Both are read off the published table by §11's first check, which has not been run.

## 2026-11-10 (second entry) — the pseudorandom dataset: GCP's page gives its construction, and the directory it links holds no data

**Why.** The 2026-05-06 entry left "the pseudorandom-archive URL question" owed: eight guessed paths
had answered 404, and the downloader's `pseudorandom` keyword raises `NotImplementedError`. §6.8.1
runs its first control on that dataset. The page that documents it was found on 2026-11-10. The
decision it led to is `docs/amendments.md` 2026-11-10, fifth entry.

**What was fetched,** 2026-11-10 12:34 UTC, with `curl`, one request each. Documentation pages only:
no data route was tested and no data file was requested.

| fetched | answer | sha256 |
|---|---|---|
| `global-mind.org/pseudoeggs.html` | 200, 19,919 bytes | `bd6210a17108caab6c9c9a0802876a91e1c02775cc962e323bb9d15b1a729519` |
| `global-mind.org/control.distribution.html` | 200, 13,556 bytes | `210ebd5575df399ac2162e5e5aae2c2761bb439ba22b21fc33de4dd66df37d91` |
| `global-mind.org/pseudoeggs.dir/` | 200, 961 bytes, a directory listing | `f20c658d3bc011132248f049b1f045a0134c4336b135c6eabe16e07a378bbd1f` |
| `global-mind.org/pseudoeggs.dir/a.readme` | 404 | — |

None is kept in the repository: they are GCP's pages.

**The construction, as `pseudoeggs.html` gives it** ("Pseudorandom Data and Clone Analyses"), quoting
a note from John Walker to Roger Nelson dated 2 May 2001:
- each day's file is rewritten in the same CSV format, its `11,1` header line "modified to indicate
  the file as containing pseudorandom data and each egg data sample replaced by a pseudorandom
  value generated using the same statistics";
- "The pseudorandom output file will contain precisely the same number of samples as the input
  file--missing egg samples in the input map to missing samples in the output";
- "each value from an egg is replaced with the result of 200 calls on the high quality pseudorandom
  generator used by the PSEUDO REG driver in the egg software";
- "The process used to generate the pseudorandom file is deterministic--processing the same input
  basketdata file should always generate the same pseudorandom clone file";
- the clone files "have the same names and are in the same gzipped .csv format as their real data
  counterparts".

`control.distribution.html` adds: "We automatically generate pseudorandom data two days after the
real data have been recorded".

**So the dataset was one realisation.** The page's author says so of his own reply to Walker: "The
only hitch is that any given experiment based on the pseudo data will be just one sample of the
distribution of chance outcomes." That is the difficulty the 2026-09-26 design note recorded for
§6.8.1: 200 replicates on one fixed clone re-read the same values.

**It is not available.**
- The page opens: "NOTE: The pseudoegg database has been moved to offline storage. If you need those
  data, please contact Roger Nelson." It still says the data "are accessible as compressed files for
  download".
- The directory the page links, `pseudoeggs.dir/`, lists one entry, `a.readme`, 161 bytes, dated
  2009-04-05. That file answers 404.
- GCP's reply of 2026-11-10 to the project's enquiry of 2026-11-08 is that the dataset is no longer
  available. The reply is held by the project lead and is not quoted here.

**It cannot be regenerated as it was.** The page publishes neither the program nor its seeding. It
names only "the high quality pseudorandom generator used by the PSEUDO REG driver in the egg
software". A clone built now by the same construction has the same law and different values.

**What this does not establish.**
- That no copy exists anywhere. The page and the reply speak for GCP's server and its offline
  storage.
- Which days the clone covered. Walker's note is of May 2001 and speaks of catching up on "the
  existing data set"; whether that was done is not stated.
- How the generator was seeded, or whether "200 calls" returned bits. The validation the page
  reports, a day's mean of exactly 100 and χ² of 86,498 on 86,400 df, fits a sum of 200 fair bits.

## 2026-11-13 — §11's check 1, first read of GCP's table: its 500 are the unstarred rows, four events separate them from the registry's 498, and their values compose to 7.3119

**Why.** Lock-in reminders 14 and 22. On 2026-11-13 the owner gave the go-ahead to fetch GCP's
per-event table and decided the count's reading: every event the registry accepts must carry a
published value, and the values must number 500. Check 1 runs before registration (`docs/amendments.md`
2026-11-10, seventh entry).

**What was read.**
- `https://global-mind.org/results.html`, fetched 2026-11-13 15:12 UTC with `curl`, one request:
  200, 164,422 bytes, sha256 `e13d7abe3365296fc58679c2b7cf8635618e35f25e4632b91883fee2bd1cb064`.
  Kept at `data/references/gcp_results_2026-11-13/results.html`, not committed (GCP's page).
- The registry snapshot `data/registry/pred_formal_2026-09-26.html`, sha256 `ee5479c1…`, through
  `load_event_registry` with `configs/event_window_overrides.json`, at `685fae7`.
- No RNG data.

**The reader as built fails on the page.** `parse_published_results_html` found the table and read
315 values. It returned 198 rows unreadable: event 104, whose Z cell is printed `-.064`, and every
row from 317 to 513, whose event cell is written `~317` to `~513`. The page has no legend for the
tilde. Check 1 as built then counts 302 values and fails, for the reader's reasons and not the
record's. Its docstring said the reader had never been run on the page; this is that run.

**Table 1 and Table 2.** Table 1: "Rigorously Defined Events", 500 events, Stouffer Z 7.310,
probability 1.333×10⁻¹³, August 1998 to December 2015. Table 2: 513 rows numbered 1 to 513 with no
gap, each with a three-decimal Z. Thirteen rows carry asterisks after their description: seven `*`
(2, 10, 18, 30, 33, 34, 38) and six `**` (19, 20, 44, 66, 81, 116). A paragraph inside an HTML
comment in the page source, not displayed, reads "13 of the originally specified events are
excluded from the formal set for rigorous calculations". The 500 unstarred rows are Table 1's 500.
The thirteen starred are the registry's eleven rejected events with 19 and 20, which the registry
holds as parse errors.

**The tilde marks numbers that are not the registry's.** A script flagged every row whose
same-numbered registry event starts more than a day from the row's Timeframe or reads unlike it.
The flags were read by hand against the two pages side by side:
- table `~344` Astrology III.1 (2010-09-20) is registry 345, Astrological Moment III.1;
- `~345` Internat Peace Day (2010-09-21) is registry 346, International Day of Peace;
- `~346` 10.10.10 Celebrations (2010-10-10) is matched to registry 347, World Day of
  Interconnection, on its date. The names do not show it is the same event.
- `~347` Chilean Miners Rescued (2010-10-13) has no registry row.

From `~348` the numbers agree again. Registry 344, Earthdance 2010 (2010-09-18), has no table row.
The table's other "EarthDance" rows are of 2002 and 2004. Every other flag was a renamed event on
the same date, or one of the date disagreements below.

**Four events separate the two lists.**

| event | registry snapshot | table |
|---|---|---|
| 344 Earthdance 2010, 2010-09-18 | accepted | no row |
| Chilean Miners Rescued, 2010-10-13 | no row | `~347`, Z −0.810 |
| 392 Troy Davis Execution, 2011-09-22 | Include "Yes"; refused as a parse error, its End 2011-09-21 05:59:59 before its Begin 2011-09-22 00:00:00 | `~392`, Z −0.507 |
| Internat Peace Day 2015, 2015-09-21 | no row (the page has no 508) | `~508`, Z 2.072 |

498 − 1 + 3 = 500. Every other unstarred row matches one accepted registry event, and every other
accepted registry event matches one unstarred row.

**The composite.** Over the 500 unstarred values ΣZ = 163.499, so ΣZ/√500 = **7.3119**. The χ²
composite is 7.3460. ΣZ/√n lies within the registered 0.002 of 7.310, by 0.0019; the χ² composite
does not. But 0.002 was registered as the rounding. A printed 7.310 puts ΣZ in [163.445, 163.468],
and rounding 500 values to three decimals moves ΣZ by a standard deviation of 0.0065, so 163.499
is 0.031 to 0.054 above that interval: five to eight standard deviations. The printed values do not
compose to the printed total by rounding alone. A value, or the set the total was computed on,
differs from the table's. It is not the starred rows: with them, ΣZ/√n = 7.3878. As registered,
check 1's composition passes, as ΣZ/√n, and this is reported beside it.

**Under the decided count, check 1 fails** whatever reads the tilde. Earthdance 2010 is accepted
with no published value, 392 has no parsed record, and two published events are not in the
registry. The seventh entry says what follows: "the difference is resolved by amendment before
registration".

**Dates.** Twelve matched events have a registry window starting more than a day from the table's
Timeframe:

| event | registry window starts | table Timeframe |
|---|---|---|
| 218 Zarkawi News Release | 2006-06-08 07:00 | 20060708 |
| 229 Global Orgasm | 2006-12-22 00:00 | 20061123 |
| 274 Peace Intention Experiment | 2008-09-14 15:45 | 20080904 |
| 280 US Election 2008 | 2008-11-04 20:00 | 20081029 |
| 348 World Forum, Kazakhstan | 2010-10-18 03:00 | 20101013 |
| 350 Election 2010 Results | **2006-11-04 12:00** | 20101103 |
| 365 Egypt Continuing Protests | 2011-02-05 10:00 | 20110207 |
| 367 Earthquake, Christchurch NZ | 2011-02-20 22:00 | 20110222 |
| 432 Palestine UN Vote | 2012-11-29 17:00 | 20121106 |
| 488 Ottowa Terror Shooting | 2014-09-22 14:00 | 20141022 |
| 505 Charleston Hate Crime | 2015-05-18 00:00 | 20150617 |
| 512 Arbaeen, Hussein | 2015-12-03 00:00 | 20151212 |

One of these is plainly the registry's error: 350's window lies four years before the election its
name gives, and the raw registry row reads 2006-11-04. The pipeline reads the registry's windows, and
the override file repairs only rows that fail to parse or that state other windows in their own text
(§5.2; `configs/event_window_overrides.json`). Check 2 compares event by event, so a window on the
wrong day would show as that event's difference. Which page is right for the other eleven is not
established here. A one-day difference, of which there are many (the New Year events, for one), is
the gap between a UTC window and a local date, and is not listed.

**What this does not establish.**
- Why ΣZ is 0.03 to 0.05 above the total.
- Whether GCP analysed Earthdance 2010 and left it out.
- Whether today's live registry has rows that the 2026-09-26 snapshot lacks. It was not fetched again.
- The four events' windows beyond what the registry row gives. Only 392 has one, and it is malformed.

**Where the two lists come from.** Both are GCP's own pages on `global-mind.org`. The registry is
`pred_formal.html`, "GCP Registry of Formal Specifications for Global Events", which says the
events "to be included in the comprehensive test ... are identified in the following table". The
per-event results are `results.html`, Table 2. Both pages are hand-edited HTML. Each has an "edit
below this line" marker and a template row for new entries ("new entries go above this line";
"place new rows directly above"), and neither is generated from the other. From 317 the results
table's numbers carry the tilde.

**GCP's event pages, fetched the same day** (the owner's go-ahead, 2026-11-13). 16 pages, one
request each, 15:24 UTC, all 200. Kept under `data/references/gcp_event_pages_2026-11-13/`, not
committed, with their sha256 listed beside them. They are the pages Table 2 links for the twelve
date disagreements, for the three table-only or unparsed events, and for 10.10.10. Earthdance 2010
has no linked page on either list.

- **The registry is wrong in four windows; each page states its event's window, and the table's
  date agrees with the page.**
  - 392: "set for 8 PM to 2 AM local time", Eastern, so 2011-09-22 00:00 to 06:00 UTC;
    χ² 21494.147 on 21,600 df, Z −0.507. The registry's End reads 09-21 for 09-22.
  - 488: "on Wednesday", "14:00 to 20:00 GMT". 2014-10-22 is a Wednesday; the registry's
    2014-09-22 is a Monday. The page gives no date in its text.
  - 505: "June 17, 2015", "8:00 pm local time ... to 04:00", so 2015-06-18 00:00 to 08:00 UTC;
    χ² on 28,800 df. The registry reads 2015-05-18 00:00 to 07:59:59: the same hours, one month
    early.
  - 350: "an 8 hour period beginning at 8:00 AM Wednesday morning"; χ² 28916.4 on 28,800 df,
    Z 0.487. 8:00 Eastern daylight time is 12:00 UTC, the registry's hour. Which Wednesday is
    not certain. The page dates the election "Tuesday Nov 3 2010", but 2010-11-02 was the
    Tuesday and 2010-11-03 the Wednesday. The table gives 2010-11-03. The registry's 11-04 is
    the Wednesday of the page's own miscount.
- **In the other eight, the table's date is wrong and the page and the registry agree:** 218
  (07:00 to 15:00 UTC, June 8), 229 ("the whole day of the 22nd", December), 274 (from
  September 14), 280 (20:00 UTC on November 4th), 348 (the meeting of October 18 to 20), 365
  (February 5 and 6, 10:00 to 12:00 UTC), 432 (November 29, 17:00 to 23:00 UTC) and 512 ("the 24
  hour UTC day of Dec 3 2015"). 367's page gives the registry's window, 22:00 February 20 to
  22:00 February 21 UTC; the table's 20110222 is the local date.
- **The two table-only events have pages that call them formal.**
  - Chilean Miners Rescued: "set to begin at midnight (03:00 UTC) ... and continue for two hours",
    2010-10-13; χ² 7109.9 on 7,200 df, Z −0.810. "As usual according to the GCP protocol, the
    formal result is for the whole network."
  - International Peace Day 2015: "we set September 21, International Peace Day, as a formal
    event", "the 24 hour day beginning at 04:00 on Sept 21 UTC". The same page says of the 2014
    Peace Day, missed at the time, "It is too late to include that event in the formal list".
- **10.10.10 Celebrations** is a 24-hour formal event on 2010-10-10 (χ² on 86,400 df). The
  registry's 347, World Day of Interconnection, has the same window. The match stands on the
  window; the page speaks of "interconnection" and does not use the registry's name.

So every difference between the two lists has a clerical reading: four registry windows typed
wrong, eight results-table dates typed wrong, one event (Earthdance 2010) on the registry alone and
two on the results alone. Nothing on either page says why the last three differ.

## 2026-12-07 — a deflated event's Z was read from the last bits of a p just below 1 (review round 11, C2)

**What was wrong.** `validate.composite_z` read every Z as `norm.isf(chi2.sf(…))`, and
`validate.chi2_to_equivalent_chi2_600` every conversion as `chi2.isf(chi2.sf(…), 600)`, unless
the p rounded to 1, where both took the log lower tail. For a deflated event the upper-tail p is
just below 1, and the small tail the Z depends on, `1 − p`, survives only in p's last bits. Both
functions lost it the same way. `reproduction.z_to_equivalent_chi2_600`'s docstring states the
identity "``composite_z`` on the one value returns ``z``", and it failed. The measurement covered
every thousandth from −8.3 to 8.3, 16,601 points:

| | worst \|error\| | where | points above 1e-9 |
|---|---|---|---|
| before | **0.0825** | z = −8.292 | 2,504, all of z ∈ [−8.292, −5.626] |
| after | 7.5e-14 | z = +6.399, a branch the fix does not touch | none |

The chain check 2 runs, a raw χ² on `df` converted to 600 df and composed, was off by the same
0.0825 at z = −8.292 for df = 48 (a Recipe #2 window of four blocks and twelve eggs), 600 and
10,800 (a three-hour Recipe #1 event). After the fix the worst is 8.2e-14, 1.2e-13 and 8.2e-14,
on the same grid of thousandths, with the raw χ² built from z's own small tail
(`chi2.ppf(norm.cdf(z), df)` below 0). Check 2 reads every per-event Z through this chain
(`recipe_z`, `corrected_z`, `pipeline_z`), against a Recipe #2 tie of 0.0005 an event. No event of
any published record has been read through it yet: check 2 has not run.

**The fix.** Both functions read the cdf when 0.5 < p < 1 (`norm.ppf(chi2.cdf(…))` and
`chi2.ppf(chi2.cdf(…), 600)`). For p ≤ 0.5, z ≥ 0, and for p rounded to 1 the code is the code
it was. It was checked byte for byte against the code at `4f6b437c`, comparing float to float:

- `composite_z` of one value: 400,001 points with z ∈ [0, 40] and 317,001 with z ∈ [−40, −8.3]
  gave 0 differences;
- `composite_z` of 2, 5, 30 and 500 values drawn uniform on [300, 900], 2,000 draws each (seed
  20261207, fixed in the script before the draws): the 4,418 sums whose p lies outside (0.5, 1)
  gave 0 differences;
- `chi2_to_equivalent_chi2_600` at df 48, 600, 3,600, 10,800 and 232,800, 100,001 points from
  the median to 20·df and 100,001 from 0 to df/2: the 918,800 points whose p lies outside
  (0.5, 1) gave 0 differences.

Inside (0.5, 1), z ∈ (−8.29, 0), the old error was below 1e-9 above z = −5.626 and is now at the
1e-13 level everywhere. This is a correctness fix and not an optimisation, so it has no row in
`docs/optimization_ledger.md`.

**Why the 2026-09-09 audit missed it.** Its second entry, §2, measured the *relative* error of
the upper-tail p, `sf(T(χ², df), 600)` against `sf(χ², df)`. Of its 36 cells, four have p in
(0.5, 1), and one is in the band: df 60, χ²/df 0.2, z = −6.902. There the relative error in p
reads 0.0, and the Z read back was off by 1.4e-6. A relative error in a p near 1 cannot see an
error in `1 − p`. The test that would have seen it is the identity the function's own docstring
states, read back through `composite_z`. Round 11 asserts it in
`tests/acquisition/test_reproduction.py` (every thousandth) and `tests/acquisition/test_validate.py`
(the chain, every hundredth, three df), to 1e-12, about ten times the worst measured above.

## 2026-12-07 (second entry) — §11's check 2 at round 11's leave-outs: 445 events expected on the pinned pages, 423 at a floor of 95%, and the 0.05 band sees at 445 what it saw at 475

**Why.** Round 11 of the code review (2026-12-07) found 28 events scored on another statistic than the one their registry row names. It also found #250 summed with an unrecorded sign, a third reason to leave an event out, and no floor. The owner approved leaving the 29 out and setting a floor (amendment 2026-12-08, third entry). This entry counts what check 2 can then compare, from records alone. It also re-runs the 2026-11-10 band model's like-for-like part at the new counts, to say whether the band still means what §11 says.

**What ran.** Locally, at `1ea094c2`, on one process.
- **`docs/drafts/study1_phase1_check2_records.py` part A, 8 s.**
  - It reads the registry snapshot `pred_formal_2026-09-26.html`, sha256 `ee5479c1…`, checked against `phase1_run.REGISTRY_SNAPSHOT_SHA256`.
  - It reads the results table of 2026-11-13, `e13d7abe…`, checked against the committed correspondence's pin.
  - Both pages hold event labels and GCP's published per-event Z. Neither holds a trial value, and no archive file was read.
  - It uses the code's own loader, router and check 1.
- **`docs/drafts/study1_phase1_band_r11.py`, 0.6 s.** Synthetic only. Seed `default_rng(2026120711)`, fixed in the file before any replicate; 4,000 replicates a row.
- **The two outputs.** The records output is md5 `05461a46…`. The band model's is md5 `e4fdc648…`, the same on two runs.
- **Re-run on 2026-12-08 at `c7dc8097` and at `ea92db6d`,** from a scratch directory outside the repository, with that commit's `src/` first on `PYTHONPATH`: both outputs had the same md5s each time. Round 11's fixes, merged since `1ea094c2`, moved no count either part prints.

**Part A, the count.** Check 1 passes on the pinned pages: 498 registry events and two table-only rows. Check 2's reasons, read from labels:

| reason | events |
|---|---|
| recipe the pipeline does not route | 21 |
| epoch-averaged, the Recipe cell containing "Sig Avg" | 22: the New Year means 17, 42, 64, 97, 125, 162, 190, 231, 256, 283, 317, 356, 404, 438, 473 and 494 ("Stouffer Z Sig Avg 37 10 min epochs", one 97,200 s window each); 48 ("… 3 20-min Epochs", 3 windows, 3,600 s); 72, 76 and 82 ("Sig Avg Stouffer Z Meanshift", 18,000, 3,600 and 181 s); 90 ("… 24 15 min epochs", 900 s); 138 ("… 6 15 min epochs", 900 s) |
| Resolution not the routed block | 6: 46, 51 and 53 (Recipe #1, 1-min); 79 (Recipe #1, 10-min); 37 (Recipe #2, 10-min); 39 (Recipe #2, 1-hour) |
| "Negative Stouffer Z" | 1: 250 |
| a day the cleaned archive does not hold | 3 more: 1 (1998-08-07, one of the four days GCP's procedure removes); 387 (2011-08-21) and 388 (2011-08-23), absent on 2026-11-07. #473 and #474 also touch 2014-01-01, served at 46 bytes, and are already out. |
| **expected compared count** | **445**: 420 Recipe #1 and 25 Recipe #2 |

- **The floor.** At 95% it is ⌈422.75⌉ = 423, leaving room for 22 events lost to the third reason. At 90% it would be 401, with room for 44. Against check 1's 500 at 90% it would be 450, above 445, so it fails by construction.
- **GCP's table's own Resolution column** agrees with the registry for every one of the 29 except two. #39 is "15-min" in the table, against "1-hour" in the registry. #79 is "1-min", against "10-min". It gives "1-sec, epoch" for #42 and #72.
- **The count differs from the batch's "about 447"** by #250 and #1. The batch's figure was 475 − 28.

**Part B, the band.** The model is 2026-11-10's. A wrong event's difference from its published value is N(0, 2), and the composite moves by the sum over √n. Each rate is printed with its closed form, erfc(0.05·√n / (2·√m)).

| n compared | a correct pipeline: rounding moves the composite by | one wrong event leaves the band | 5 wrong | 24 wrong | 48 wrong | all wrong | one event's Z moving by one unit moves the composite by |
|---|---|---|---|---|---|---|---|
| 475 (2026-11-10) | SD 0.00029, at most 0.00109 | 0.432 (exact 0.441) | 0.735 (0.730) | 0.870 (0.875) | 0.911 (0.911) | 0.972 (0.972) | 0.0459 |
| **445** | SD 0.00029, at most 0.00108 | 0.463 (exact 0.456) | 0.746 (0.739) | 0.887 (0.879) | 0.912 (0.914) | 0.972 (0.972) | 0.0474 |
| **423** (the floor) | SD 0.00029, at most 0.00103 | 0.455 (exact 0.467) | 0.742 (0.745) | 0.879 (0.882) | 0.911 (0.916) | 0.971 (0.972) | 0.0486 |

At 475 this reproduces the 2026-11-10 entry's part 3 (42.8%, 73.4%, 87.2%, 91.0%, 97.2%) within its own sampling, on a different seed.

**The reading.**
- **The band still holds, and it is not re-cut.**
  - A correct pipeline's composite differs from the published one by the published values' rounding alone. That is SD 0.0003 at every count, and at most 0.0011 in 4,000 draws, against a band of 0.05.
  - The band sees what it saw at 475, within two points at every m. One unrelated Z among 445 events takes the composite out 46% of the time, and five take it out 74%.
  - At the floor, 423, the rates move by under a point.
- **One event's unit move is still about the band:** 0.047 at 445 and 0.049 at 423, against 0.046 at 475. The band still sees a broken pipeline more reliably than a single wrong event, which is why §11 reports the per-event differences.
- **The floor is about coverage, not the band's arithmetic.** The band means the same at 423 as at 445. What the floor prevents is a check passed on a remnant.

**What this does not establish.**
- The per-event values are not normal draws, and a wrong event's Z need not be independent of the right one. The rates are for the case that it is.
- That GCP's printed Z for the 28 is the epoch or Resolution statistic rests on Bancel and Nelson 2008's Table 1 and the registry's wording. The count does not depend on it.
- How many events the third reason removes. Only the archive can say, after K.

## 2026-12-07 (third entry) — "the same event" for §11's check 1: a rule on title and date that, read number for number on the pinned pages, flags exactly the five rows the correspondence names, and through the correspondence flags nothing

**Why.** Round 11 of the code review found that check 1 cannot see a renumbering (Opus C1 and K2). A correspondence that left out the three renumberings passed, and so did the pinned one with rows 400 and 401 swapped. A rule on dates alone, the finder's first try, missed row 345. The owner asked for a definition of "the same event" that flags the renumberings the correspondence names and nothing else (amendment 2026-12-08, fifth entry). This entry measures the rule proposed, its neighbours, and the simpler rules it was chosen over.

**What ran.** `docs/drafts/study1_phase1_check2_records.py`, part B, on the pages and pins of the entry above (the same run, 8 s). Part B's 300 random swaps draw from `random.Random(2026120712)`, fixed in the file before any draw. Nothing else is random.

**The rule (R*).**
- **Title.** A table row and a registry event agree on title when a word of one is a word of the other, or a word of four letters or more begins a longer word of the other. Words are runs of letters, three or more, with case and apostrophes ignored.
- **Date.** They agree on date when the table's Timeframe and the event's windows, as UTC days, come within one day.
- **Reading through a correspondence:**
  - a pair fails on neither;
  - a pair also fails on one only, if another accepted event agrees with the row on both and is "unclaimed", that is, not read by a row it agrees with on both;
  - a table-only row fails if an unclaimed event agrees with it on both;
  - an event named as having no published value fails if any row agrees with it on both;
  - every accepted event must be read or named.

**Result.**

| reading | what R* flags |
|---|---|
| B1: the committed correspondence | nothing; of its 498 pairs, 479 agree on both and 19 on one only |
| B2: number for number, nothing named | rows 344, 346 and 347 (neither); 345 (one only, while unclaimed 346 agrees on both); 508 (no registry event). Exactly the five rows the correspondence names. |
| B3: naming only row 508 (round 11's (a)) | rows 344 to 347 |
| B4: the committed one with 400↔401 swapped (round 11's (b)) | rows 400 and 401 (neither) |
| B5: the committed one less each renumbering in turn | that row, and the event it should read, left unread |
| B6: every adjacent swap of rows the correspondence leaves alone, 494 | 470 caught. The 24 passed are 23 pairs that agree crosswise on both (same day and a shared word: New Year's mean and variance, Christmas Eve UTC and EST, Casitas Collapse and Flood, 114/115, 207/208, 210/211, 314/315 and so on) and 228↔229, whose table date for 229 is the clerical 2006-11-23. |
| B7: 300 random swaps | all caught |
| B8: every four-row rotation, 492 | all caught |

- **The 19 pairs that agree on one only.**
  - Seven are table dates found wrong on 2026-11-13: 218, 229, 274, 280, 348, 432 and 512. The eighth that entry found, #365, is a day off, inside the slack.
  - The rest are renamed events, such as #241 "Global Peace Day" for "World Meditation Aggregation" and #376 "Royal Wedding" for "William & Catherine". The committed pair 346→347, "10.10.10 Celebrations" for "World Day of Interconnection", agrees on date only.
- **B9, the rule's settings.**
  - A title prefix of 3 or 5 letters, or a date slack of 2 days, gives the same flags number for number, rows 344 to 347 and 508, and passes the committed correspondence.
  - A slack of 0 flags two correctly paired rows, 351 and 457. Each is a renamed event whose table date is a day from its UTC window.

**B10, the simpler rules a pair could be judged by:**

| a pair is the same event when they agree on | flags through the committed correspondence (should be none) | flags number for number (should be 344, 345, 346, 347; 508 has no event) |
|---|---|---|
| date alone | 218, 229, 274, 280, 348, 432, 512 | 218, 229, 274, 280, 344, 346, 347, 348, 432, 512; misses 345 |
| title alone | 21, 223, 241, 243, 293, 346, 351, 372, 376, 436, 457, 487 | twelve correct rows as well as 344 to 347 |
| title or date | none | 344, 346, 347; misses 345 |
| title and date | 19 rows, 346 among them | 22 rows |

Only R*'s rival clause separates row 345. That row, "Internat Peace Day" (2010-09-21), is a day from registry 345, "Astrological Moment III.1" (2010-09-20), while it agrees with registry 346, "International Day of Peace", on both.

**The reading.**
- **The rule does what §11 asks on the pinned pages.** It passes the committed correspondence, and it fails every way of getting it wrong that was tried, except one class: swaps between two events alike in both title and date.
- **No rule on titles and dates can see that class.** If both events are compared in check 2, ΣZ does not move, and only the per-event differences show it.

**What this does not establish.**
- **How the rule behaves on a later snapshot of either page.** A new clerical error could make a correct pair agree on one only with an unclaimed rival. The rule would then fail check 1, which is the loud direction.
- **That the committed correspondence is right.** The rule shows the correspondence is consistent with both pages' titles and dates. The correspondence was made by hand on 2026-11-13 from GCP's event pages.

## 2026-12-15 — before registration: §11's check 1 passes on GCP's results page as served today, which is the pinned snapshot byte for byte; GCP's error list is the locked one

**Why.** §11 has check 1 run before this protocol is registered, and the error list is compared with GCP's live page at lock-in. The owner gave the go-ahead on 2026-12-15 to contact GCP's site for both.

**What was fetched.** Three pages, one request each, with the generic client name `research-client/1.0`. No daily archive file and no RNG data was requested.
- `https://global-mind.org/results.html`, 2026-12-15 09:07 UTC: 200, 164,422 bytes, sha256 `e13d7abe3365296fc58679c2b7cf8635618e35f25e4632b91883fee2bd1cb064`. This is the snapshot of 2026-11-13 that `configs/published_results_correspondence.json` pins. Kept at `data/references/gcp_results_2026-12-15/results.html`, not committed (GCP's page).
- `https://global-mind.org/rotteneggs/` and `https://global-mind.org/errors.html`, by the two live tests of `tests/acquisition/test_rotten_list.py`.

**Check 1.** `scripts/study1_phase1_run.py check-published` at `f89ca145`, on today's results page and the pinned registry snapshot `data/registry/pred_formal_2026-09-26.html` (sha256 `ee5479c1…`).

| | required | found |
|---|---|---|
| published values | 500 | 500: 498 registry events and 2 with no registry row |
| ΣZ/√n | 7.310 within 0.002 | 7.3119 |
| recipe's χ² composite | either composition may return the total | 7.3460, does not |
| the same event, on title and date | no failure | none; 479 pairs agree on both, 19 on one |
| differences not named by the correspondence | none | none |

**Passed.** The composition is ΣZ/√n. The record says it ran before registration: `results/phase1_check_published_2026-12-15/phase1_check_published.json`, sha256 `82a6954303546a6b9d87c07d6f0e829819c215d291963419261e264542aafbb0`, not committed.

**The error list.** Both live tests passed. The list's page is `configs/rotten_eggs_source.txt` byte for byte (sha256 `d02c214d…`), and every passage the exclusions quote from `errors.html` is still on it.

**What this does not establish.**
- **Why the 500 values compose to 7.3119 and not 7.310.** The margin inside the band is 0.0001, as on 2026-11-13; that entry's caveat stands.
- **That the live registry page is still the pinned one.** `pred_formal.html` was not fetched.
- **Anything about the pipeline.** That is §11's check 2, which runs after K.

## 2026-12-16 — after registration: the tuning set is fetched and cleaned, 514 of its 518 days, with the four absent days §4.1's record lists

**Why.** The Lock-in clause lets the tuning set's files be read after the registration commit R. §6.8.1's pseudorandom control and §6.8.2's shuffled-event control read them; no analysis value is fitted to them. The owner gave the go-ahead on 2026-12-16, at GCP's documented 125 KB/s. This is the project's first fetch of real daily files.

**Where it ran.** NUS Vanda, in a clone at `fea3f11b`, which descends from R (`0ff8ad6b`), has R's `src/` and scripts, and records R's hash in the pre-registration's header. Before the fetch the driver's `status` step read the tuning set as allowed and the main set as not.

**The fetch.** `scripts/study1_phase1_run.py fetch --span tuning` on the login node, 09:27 to 11:07 UTC, one run. The User-Agent was the module's default, which names the repository's address.

| | days |
|---|---|
| in the span, 1998-08-01 to 1999-12-31 | 518 |
| fetched | 514 (702,801,990 bytes) |
| absent (404) | 4: 1998-08-01 to 04, each listed in `docs/archive_days_not_held.csv` |
| failed | 0 |

- This matches what was seen on 2026-11-07, 149 files for 1998 and 365 for 1999.
- The manifest's sha256 is `617dc726dc2fbc1920e08e3fe075820a22c0a0eed5ac9caf56047493959e76b3`. It holds each file's own sha256.
- 1998-08-21 as served, uncompressed, is `tests/fixtures/basketdata-1998-08-21.csv` byte for byte (sha256 `383b891a…`).

**The cleaning.** Vanda job `1768667`, one core, 6 min 47 s, 0.5 GB peak, under GCP's error list alone (`configs/rotten_eggs.json`, sha256 `45df8b2b…`). The job file's only edit, made in the cluster clone and not committed, sets `PRECOMMIT_SHA` to R. Its record, `phase1_clean_record.json` (sha256 `7c39aeff3bc8357066f96c5eb74f510698be1bebb95dc9991d253700c31b2ffc`), is complete and reads back through `read_clean_record`.

| | count | accounted for by |
|---|---|---|
| days removed | 4 | 1998-08-05 to 08, the days GCP's procedure removes |
| days kept | 510 | 514 less those 4 |
| short days | 3 | 1998-08-14 (30 s missing), 1998-09-06 (79,200 s) and 1998-10-20 (22,080 s) |
| seconds kept | 43,962,690 | 510 whole days less those 101,310 s |
| egg-seconds under the error list | 2,073,600 | 24 egg-days: egg 1005 on 8 days, 106 on 1, 1025 on 13, 1026 on 2 |
| out-of-bound trials | 18 served, 13 kept | §4.1's disclosure; the other 5 are the error list's |
| out-of-support trials, leap seconds | 0 | |

The error list names 66 egg-days in this span. Egg 1026 has a column in the served files on only 2 of its 44, so the count is 24.

**GCP's list of short days does not match the served files.** `gcpdata.html` names 1998-08-11, 08-25, 08-31 and 09-06. The first three are served with all 86,400 seconds, and 08-14 and 10-20 are short and not named. The cleaning counts a day's own seconds and does not read that list (`BAD_DAYS_SHORT`), so nothing it wrote depends on it. A comment in `src/gcpsig/acquisition/download.py` says those four files are smaller than 1998-08-21's 579,380 bytes. Three are; 1998-08-11's is 586,340. The comment is left as it is, since `src/` does not change between R and K, and the 1 KB size floor it explains is unaffected.

**A failed first submission.** Job `1768621` was refused after 14 s with every day "not requested": Vanda's compute nodes do not mount `/Project_Storage`, where the files had been fetched. It wrote nothing. The raw files were copied to the home directory, each matched to the manifest's sha256, and the job was submitted again from there. The master copy stays in project storage.

**What was looked at.** Counts, sizes, hashes, row counts, headers, and which eggs have a cell on a day. No trial value was printed, plotted or summarised beyond the cleaning record's own counts.

**What this does not establish.**
- **That either control passes.** Both wait for the event-set calibration's verdict.
- **Anything about the main set.** No file of 2000 or later has been requested.
- **That the two controls can run at another commit.** They accept this cleaning only at `fea3f11b`, so they run in a clone at that commit, or the set is cleaned again.


## 2026-12-25 — after K: the main set is fetched, 5,816 of its 5,844 days, and the 28 others are the ones §4.1's record lists

**Why.** The Lock-in clause lets the main set's files be read after the calibration commit K is filed on OSF. K (`c88065ad`) was filed as the registration's third update on 2026-12-23. The owner gave the go-ahead on 2026-12-24.

**Where it ran.** The fetch step of `scripts/study1_phase1_run.py` (`fetch --span main`), in clones at `24bdcdfd`, whose `src/` and `configs/` are the ones locked at K. Before the first request the driver's `status` step read the main set as allowed. Every run's manifest line names K and OSF Update 3.

**The runs.** One connection throughout, with the module's default User-Agent, which names the repository's address.

| started (UTC) | host | cap | days fetched | how it ended |
|---|---|---|---|---|
| 2026-12-23 16:46 | Atlas login node | 125 KB/s | 231 | killed (signal 9) at 18:01 |
| 2026-12-24 05:16 | Atlas login node | 125 KB/s | 0 | the first of the short passes, stopped by its time limit |
| 2026-12-24 05:17 | Atlas login node | 125 KB/s | 1 | killed on purpose, to test that a new pass resumes |
| 2026-12-24 05:17 | Atlas login node | 125 KB/s | 16 | killed at about 05:24 with every process of ours there; cause not found |
| 2026-12-24 06:29 | Vanda job `1826078` | 125 KB/s | 677 | stopped at 11:25, to change the cap |
| 2026-12-24 11:26 | Vanda job `1828038` | 250 KB/s | 4,891 | finished 2026-12-25 14:31, exit 0 |

- **The cap.** The owner raised it to 250 KB/s on 2026-12-24. GCP's documented example is 125 KB/s. The protocol fixes no rate. The server gave about 232 KB/s.
- **The interruptions changed no file.** A fetched day is recorded with its sha256 and is not asked for again. The day in flight when a run stopped was fetched whole by the next run. The manifest holds one line for each of the span's days.
- **Atlas's login node is not used for this again.** It kills old processes hourly. Vanda's compute nodes reach the internet, so a long fetch runs there as a batch job.

**The result.**

| | days |
|---|---|
| in the span, 2000-01-01 to 2015-12-31 | 5,844 |
| fetched | 5,816 (25,942,128,628 bytes) |
| absent (404) | 27, each listed in `docs/archive_days_not_held.csv` |
| refused for its body | 1: 2014-01-01, 46 bytes, listed there as unreadable with that size |
| failed otherwise | 0 |

- No day the record lists as not held was served. The driver reads the span as cleanable.
- With the tuning set (2026-12-16) the raw directory holds 6,330 daily files. The manifest's sha256 is `39d42175a9a58bc13db4cee3b3b75a07319c6c0ae7af004c8406cace12b2458c`.
- **Two copies, each hash checked.** The working copy is on Vanda's scratch space, which compute nodes can read. The master copy is in project storage. All 6,330 files in each match the manifest's sha256 and size.

**What was looked at.** Counts, sizes, hashes and dates. No daily file was opened beyond hashing its bytes, and no trial value was read.

**What this does not establish.**
- **Anything about the data's content.** The next read is the pseudorandom clone of the main set (§6.8 item 5 (a-iv)), which the Lock-in clause puts first.
- **That the served files are whole days.** The cleaning counts each day's seconds.

---

## 2026-12-26 — after K: the registered parser refuses two of the main set's 5,816 files, 2012-11-12 and 2012-11-13, whose header declares a trial size of 32; the other 5,814 are read whole

**Status of analysis at time of measurement:** after K (`c88065ad`). No scan, cleaning or test of the main set had been run, and no quantity computed from a trial value of it.

**What happened.** The build of the main set's pseudorandom clone (Vanda `1841887`, at `f1e88885`, started 2026-12-25 22:48) stopped at 09:17 on 2026-12-26: `basketdata-2012-11-12.csv.gz`, line 4, "type-10 trial size is 32, expected 200". It had written the daily files of 2000-01-01 to 2012-11-11, 4,690 of them. Phase 1's cleaning reads a file with the same parser, so it would have stopped there too.

**The check.** The owner allowed one pass over every main-set file, to find all that the parser refuses at once. A script that is not registered (kept with the job's log; sha256 `c29b72c3ba6f877027023bc5d0379dbad412ea42fb3eff9b95b28bc64f26757e`) called the registered parser, `load_raw_day`, on each file and kept whether it was refused. For a refused file it kept the line, the kind of fault with every number and quoted text masked, and the trial size declared. A file refused for that size alone was read again with that one check passed over, to find any fault behind it. Vanda `1845997`, 36 processes, 4 minutes.

| | files |
|---|---|
| read whole | 5,814, each declaring 200 |
| refused | 2: 2012-11-12 and 2012-11-13, each for a declared trial size of 32 |
| refused for another fault, at the first reading or the second | 0 |

- **The days.** No event's window touches either. The nearest are #431, which ends on 2012-11-07, and #432, on 2012-11-29. The two days could enter only as baselines, Phase 4's windows and the days its null shifts over.
- **A likely cause, not established.** GCP's published error list marks egg 224 as bad from 2012-11-12 with no end, and both of §4.2's and §8's lists remove it from then on. The two files are about the size of the days beside them (4.66 and 4.67 MB; 4.60 and 4.68 MB), where a file whose trials were all of 32 bits would hold fewer digits. One egg's setting may have reached the header. Whether every other egg's trials are of 200 bits cannot be told without reading their values.

**What was looked at.** The names, sizes and declared trial sizes above. The parser read every file's values in memory, as the clone's build does, and none was printed, kept or summed.

**What this does not establish.**
- **That the other files' values are sound.** It says that they are well formed.
- **That the cleaning takes every file.** It makes checks of its own, on each day's seconds and on values out of range.

---

## 2026-12-26 (second entry) — after K′: §11's check 2 fails on the main set, 6.932 against GCP's 7.126 over 445 events; GCP's pages show that its table holds two kinds of value and that its rules changed over the years; its original table is found in an archive; and the marks for the diagnosis are tried on made-up events

**Status of analysis at time of measurement:** after K′ (`73d612e5`) and F (`e5153e51`, which adds the era freeze). No scan of the real main set and no part of Phases 3–5 had run.

**What ran at K′ and F.**

| step | at | result |
|---|---|---|
| the main set's clone, built again (Vanda `1847022`) | K′ | 5,814 days in 29 minutes. The 4,690 daily files R″'s code had written before it stopped are the same, by their hashes |
| Phase 1's cleaning, with each of the two lists | K′ | 6,328 days each, 24 minutes each |
| the era check's placements | K′ | 10 epochs, committed as `configs/era_freeze.json` (F) |
| the clone's Phase-4 fit, scan and reading (`1847023` to `1847025`) | K′ | its Q is not above its band |
| §11's two checks (`1848886`) | F | check 1 passes; **check 2 fails** |

The clone's scan has to run again. The real scan takes a clone's verdict only from its own commit, and that commit will not be K′. A second run was started at F and cancelled when check 2 failed. When it is run again, its numbers are to be compared with the first run's and both reported.

**Check 2.** The verdict is `phase1_reproduction.json`, sha256 `e0c6bea1a334fc408adc5bc0862612c2da2384aa7775d8ce35a95777d2494101`. All 445 eligible events were compared (the floor is 423), and 55 were left out.

| | events | pipeline | GCP | difference |
|---|---|---|---|---|
| composite | 445 | 6.9324 | 7.1260 | −0.1936, against a band of 0.05 |
| of which Recipe #1 | 420 | | | −0.050 |
| of which Recipe #2, 1998 and 1999 | 25 | | | −0.143 |

- **Per event.** 83 equal GCP's three decimals, 143 are within 0.02 and 183 within 0.05. The median difference is 0.086, the root mean square 0.304, the mean −0.009, and the correlation 0.957.
- **By period.**

| | events | equal to three decimals | within 0.02 | root mean square | part of the difference |
|---|---|---|---|---|---|
| 1998–1999 | 26 | 1 | 18 | 0.364 | −0.150 |
| 2000–2005 | 142 | 0 | 12 | 0.384 | +0.146 |
| 2006–2009 | 96 | 2 | 15 | 0.218 | −0.027 |
| 2010–2015 | 181 | 80 | 98 | 0.260 | −0.162 |

- **Where it sits.** The periods pull in different directions, as the last column shows, and no one of them makes the gap. Composed alone they are −0.622, +0.258, −0.058 and −0.254 from GCP's. Without 1998 and 1999 the rest are 0.0445 apart, and without 2010–2015 they are 0.0414 apart, both inside the band.
- **A few events carry most of it.** #397 (−2.386) moves the composite by −0.113, #110 by −0.082, #45 by −0.081, #31 by −0.078; #49 and #155 move it by +0.065 and +0.057. Without the first four the composites would be 0.161 apart the other way.
- **No lean.** With differences of this size and random signs, the composite would land within 0.05 of GCP's in 13% of draws, and at least 0.1936 away in 52%.

**What GCP's pages say.** Read on 2026-12-26; none holds a trial value. The copies are the Internet Archive's.
1. **The tilde has a legend.** The results page of 2026-11-13 (`e13d7abe…`) says "Statistics for very recent events (marked with ∼) will change slightly when normalized calculations are done." The 2026-11-13 entry here says that the page has no legend for the tilde. That is wrong: the legend prints U+223C where the rows print "~".
2. **The other rows are normalised.** The copy of 2010-06-23 says "Statistical evaluations use a "normalized" database, with normalization based on an empirical estimate of variance for each egg", and "In addition we exclude all "bad data"". A comment in its source adds that recalculating "using normalized data lags the immediate analyses". The marked rows were 317 to 335 in that copy, 317 to 418 on 2012-06-26, 317 to 473 on 2014-02-02 and 317 to 513 on the page held here. So the normalising stopped at the end of 2009, and rows 1 to 316 are not what the pipeline computes.
3. **The event pages give the first value.**
   - *Before 2010,* three of the pages held since November belong to compared events. For #218 the page has χ² = 28,591 on 28,800 (Z −0.869), the table −0.909 and the pipeline −1.124. For #229 they have 0.644, 0.604 and 0.550; for #280, 1.686, 1.635 and 0.986. So normalising moved GCP's own value by 0.04 to 0.05, and something else moves ours further.
   - *After 2009,* ten do. On nine the page's Z is the table's (#348, #350, #365, #367, #392, #432, #488, #505 and #512). The tenth, #347, contradicts itself: its χ² gives Z = −0.186, its p −0.161, and its printed Z is −0.286. The table has −0.161.
   - *Twelve more,* of events 25 to 300, were opened to see how they print a value. Eleven give the original statistic, ten of them as a χ² on its degrees of freedom with up to two decimals. Their values were not compared with ours.
   - *How many there are.* The table links a page for 245 of the 264 compared events in rows 1 to 316, among them all 238 from 2000 on, and for 173 of the 181 after them.
   - *What the pages of #176 to #316 print.* All 128 were saved on 2026-12-27 (`event_pages/pages.json` lists them with their hashes; its own sha256 is `68915051322e9f9e52abb7aa2642ebf65824ff743da7d2facd6c34639653fad9`). Programs that printed no statistic read them (`pagescan.py`, `pagedf.py`, `pageself.py`, `pagecover.py`). 126 have a figure that fixes Z to within 0.005, all but #182 and #282, and 122 print Z to three decimals. The degrees of freedom are our window's seconds on 103 of the 109 pages that print them, one fewer on #296 and #305, and another window's on #194, #202, #254 and #267. On 88 of the 107 pages with both a χ² and a Z the two agree within their rounding, so GCP's Z is the normal score of its χ², as ours is. On eight more they are within 0.005, and on eleven further apart.
   - *So a first value can be had,* with the table of point 4, for 26 of the 26 compared events of 1998 and 1999, 141 of the 142 of 2000–2005, 95 of the 96 of 2006–2009, and all 181 after them.
4. **GCP's original table survives in an archive.** The copy of 2010-06-23 links "Original Version" and says that it "used theoretical normalization". GCP's site answers 404 for `results.orig.html`. The Internet Archive's copies of 2010-06-25 and 2011-06-07 are the same 139,449 bytes (sha256 `3c124f56d7501cd2dcad0b52737669714ac6d860a84112be7e14111599af5423`).
   - *What it is.* "This page contains a table with the original Chisquare based computation, now replaced by Normalized Results", and "This version of the GCP results is maintained to preserve a complete historical record." It has 175 rows, 1998-08-07 to 2004-06-24, each with GCP's number of eggs and a Z to three decimals.
   - *How it was opened.* By programs that printed the headings, titles and dates, and counts, and no statistic or egg count (`layout.py`, `layout2.py`, `rows.py`, `tableself.py`). No value or egg count in it was seen. The Z and the probability it prints agree on 174 of the 175 rows.
   - *Which event each row is.* Row n is the registry's event n. Every number the page prints, on 36 rows, is its row's, and by check 1's rule 171 of the 173 rows with a registry event agree with it on title and on date. The other two (#44 and #66) are events GCP does not include and check 2 does not compare (`pair.py`). So the table covers 136 of the 264 compared events before #317: all 26 of 1998 and 1999 and 110 of the 142 of 2000 to 2005.
   - *Another copy,* `results.2.html` of 2010-06-23, is the normalised table of early 2008. It says that "several early events, prior to December 1998 were recorded when the network was unstable, resulting in a risk of bias", and it gives its composite a second time without them.
5. **The daily files are day-after files.** `basket_CSV_v2.html`: "missing data in the CSV file denotes a sample not received by the basket at the time the CSV file was generated". `data_access.html`: "To provide time for late reporting eggs, the summaries are rebuilt about two days later." By the times in GCP's folder listings, the file served was built within 24 hours of the day's end for 94 to 100% of days in each year from 2001 on except 2011 (89%). It was 86% in 2000 and 34% in 1999.
6. **The error list grew.** Archived copies, with the rows each adds:

| copy | what it adds |
|---|---|
| 2006-09-03 | the rows up to 2006; the error page had egg 223 by 2003-12-12 |
| 2007-04-26 | four: eggs 231 and 1022 in February 2003, 2048 and 2013 in late 2006 |
| 2010-06-25 | seven, October 2007 to April 2010 |
| 2014-10-20 (on the error page) | those of 2011 to 2014, among them 224 from 2012-11-12, 1251 from 2014-03-14 and 2006 from 2014-07-19, the three without an end |

7. **The error page excludes in its text what its list does not have.** §8's error-list arm holds these: eight rows beside the list's 76. Four have no end: egg 223 from the start, 1000 from 2002-02-27, 2235 from 2003-06-23 and 2236 from 2003-11-09. Four are single days of 2000 and 2001. One or more touches the window of every compared event, and all four open ones touch every event after 2003-11-09, the 80 that equal GCP's value among them. Whether those eggs hold data then has not been looked at.
8. **The limits for impossible values changed.** The error page excludes "all data with values <50 or >150" in the copies of 2003-12-12, 2004-02-15 and 2006-09-01, and "<55 or >145" in that of 2007-04-16. §11's check removes 55 and 145 as well, as `gcpdata.html` words it ("deviate by 45 or more").
9. **The daily tables may hold nothing the files do not.** GCP's folders list `summary-<date>.html` for 359 of the 513 days the compared events touch, and for every day of 300 of the 445 events. But of all 4,575 listed, 4,529 are dated 2026-06-30 and 46 are dated 2026-04-27, while the daily files keep the dates of the days after they were taken. So the tables may have been made again this year from the same files. None was opened.

**What the differences look like.**
- **The mark matters.** 80 of the 181 marked events equal GCP's three decimals, and 3 of the 264 others (Fisher's exact test, two-sided, p = 3.5 × 10⁻³³).
- **An egg in or out fits their size; normalising alone and a shifted window do not.** From 2000 to 2009 their size does not change with the length of the window, from 60 seconds to 387,900 (correlation of |difference| with log length 0.005). One egg more or less among N moves Z by about √(2/N) at any length. Normalising grows as the square root of the length, and a window off by some seconds falls as one over it. By that measure the difference comes to about 5 eggs an event in 2000 and 2002, 4 in 2003, between 1 and 2 in the other years to 2010, 3 in 2011 and about 1 after that.
- **Our files hold fewer eggs in 1998 and 1999.** For the Recipe #2 events the verdict holds our number of eggs. It is GCP's for 18 of the 25, and lower for the other seven (#3, #5, #6, #11, #12, #27 and #31). It is never higher. The count does not account for every difference in those years: #8 and #35 have GCP's number (5 and 20) and are 0.62 and 0.21 off, and #31, with 20 for GCP's 21, is 1.64 off, where one egg moves Z by about 0.3.
- **By kind, from 2000 on,** the events that equal the table are 0 of 32 under 1 hour (one of these is after 2009), 21 of 137 of 1 to 6 hours, 45 of 148 of 6 to 24 and 16 of 102 of 24 or more; 12 of 63 on two or more UTC days, 0 of 9 with several windows (three after 2009), 2 of 5 from the override table and 32 of 222 with a listed egg. After 2009, windows of 24 hours or more match less often than the rest, 16 of 54 against 64 of 127 (two-sided p = 0.014).
- **2014.** None of the 13 events from #478 (16 April) to #490 (14 December) equals GCP's value, and 14 of the 20 from #491 (16 December) on do. Egg 1251 is on the list from 14 March 2014.
- **#96 and #110 move the composite by −0.105 between them.** Both are sets of windows that overlap in part. The registry calls them composites of 5 and 3 χ²s, and the pipeline joins their windows instead. That is not why they differ: on made-up windows given the event's own Z the two ways are less than 0.04 apart in nine sets of ten and 0.14 at most, and these two are 0.49 and 1.72 from GCP's (`composite.py`, 20,000 sets each). Without them the composites are 6.891 and 6.980, 0.089 apart.
- **Some events before 2010 have GCP's data.** Normalising moved those three pages' values by 0.00018 × √seconds on average. Allowing every event that shift, 16 of the 142 events of 2000–2005 are within 0.01 of the table, against 4 by chance, and 15 of the 96 of 2006–2009, against 2.
- **One prediction of late data fails.** If GCP's calculations used data that came after the file was built, events whose files were built late should match more often. They do not: 1 of the 15 with every file built more than 36 hours after its day is within 0.0015 of GCP's value, against 92 of the 430 others. So late data is a candidate and is not shown.

**The marks, tried on made-up events.** `marks_sim11.py`, kept with the diagnosis's record (sha256 `b26d00a633c433c6be56067485823ebdfaf3afbdcd4f43675048343dcc34fed6`), about ten seconds on 4 processes; 400 made-up sets a row; its seed is its constant `SEED`, set before any draw. Each set has the 419 compared events from 2000 on with their real lengths and kinds, a first value for all of them up to #175 and from #317 on and for 90% of those between (some of the 126 readings may differ), and a daily table for 67%. Data that GCP had and the files lack come in bunches, in amounts chosen so that about as many events match as the differences above suggest (a median of 12, 12 and 80 in the three periods). Five things were varied: the share of that data which covers part of a window only, the share that reached the daily tables, how fast it grows with a window's length, how often GCP's count is off by one, and on how many of the events 176 to 316 the later table's count differs from the one GCP first used (30% where not said). The marks are those of tests 2 (a) and 3 of amendment 2026-12-27. Test 1, the reading by hand, the search over causes, the choice of a definition for the count and the events of 1998 and 1999 are not in it.

| made-up pipeline | sets that meet all the marks |
|---|---|
| right; up to half of that data covers part of a window only, and the tables hold none of it (9 settings) | 97.8 to 100% |
| right; the same with three quarters (3 settings) | 12.8 to 21.2% |
| right; the tables hold half of it (12 settings) | 96.5 to 99.8% |
| right; GCP's count off by one on 3 events in 10 (2 settings) | 97.8 and 96.8% |
| right; the later table's count differs on none, 60 or 90% of events 176 to 316 (6 settings) | 97.5 to 98.8% |
| wrong on every event of 2000–2005, of 2006–2009, or of both | 0% each |
| wrong on every window under 1 hour, of 1 to 6 hours, of 6 to 24, of 24 or more | 74.0, 70.0, 93.5 and 94.8% |
| wrong on windows of 1 to 6 hours, 6 to 24, 24 or more, before 2010 only | 65.7, 95.8 and 98.0% |
| wrong on every event on two or more UTC days, with several windows, or from the override table | 98.8, 97.5 and 98.5% |
| wrong on every event with a listed egg in its window (all of 2000–2005 has one) | 0% |
| wrong on 70, 50, 30 or 15% of events at random | 9.8, 53.2, 84.3 and 95.0% |

So these two tests see a fault that spoils a period, and little that is smaller. A smaller one is for test 1.

**The choice of a definition for the count** (`select_sim.py`, sha256 `d341064c66f85a59e5bf3a75cfcc350b3993a93d12ae52cae0f84e28c2571603`). With made-up counts that have nothing to do with matching, taking in each period the one of eight readings that agrees on the most matches met test 3's marks in 0.5% of 1,500 sets or fewer, in nine settings.

**How chance is counted for a cause** (`chance_sim.py`, sha256 `05e1904813cda0290acba4dfe0fcd8b2fb4caa33b1b59b8258c72d9b40832fb7`; 4,000 sets a row, on the differences and window lengths of the 101 marked events that do not match).

| a cause that is not one | matches by accident | chance as counted | accepted wrongly |
|---|---|---|---|
| a window off by a second or an hour (cause 7), values moved by 0.05 to 0.20 | 3.4 | 0.6 | 16% |
| the same, by the rule adopted | 3.4 | 3.5 | 0.2% |
| three choices of listed eggs, by the rule adopted | 0.4 | 0.7 | 0% |
| another divisor, by the rule adopted | 0.2 | 0.3 | 0% |
| cause 5: four rows left out in every combination, and seven eggs alone and with them (17 tries), by the rule adopted | 1.8 | 2.4 | 0.05% |

A true cause of 5, 8, 12 or 20 of these events is accepted in 18, 58, 94 and 100% of sets if it is cause 7, in 70, 95, 100 and 100% if it is a listed egg, and in 16, 68, 98 and 100% if it is cause 5 with data in all four rows (`chance_sim2.py`, sha256 `eeebdaa3641a26bad1efe604d055692ca3017ddb4ce381f1853d13f966c112cc`).

**How far two right programs can part** (`rounding_sim.py`, sha256 `31e9034c231e0f245b12e0c281566f00276725006c52700bfecc87b7bf3f3187`; about 15 seconds; its seed is its constant `SEED`). Made-up Recipe #1 events of 60 seconds to 30 days were calculated in three ways: with decimal deviations summed second by second; with whole numbers summed backwards and other functions of the same library (SciPy); and with a tail probability summed term by term, with no library function for it. The Z of the first and those of the other two were never more than 4.1 × 10⁻¹³ apart. On an event of 14,400 seconds and 50 eggs, leaving out one of its 720,000 values moved Z by more than 10⁻⁶ in each of 200 tries, and by 0.0008 in the middle one. So test 1's 10⁻⁶ is wide for rounding and does not hide a missing value at that size.

**What was tried and dropped,** all before any first value of events 1 to 316 but the three above, or any egg count from 2000 on, was compared with ours:
- **a mark of 10 matches a period,** too near what a right pipeline would reach before 2010;
- **a mark on each kind of event.** The matches after 2009 already met it in every kind with 60 events or more, so it could not fail;
- **a share of matches among events whose records agree,** which data missing from part of a window would have failed often;
- **a kind of event judged against its period's rate of matches.** If windows of 24 hours or more really match less often, as after 2009, it would have failed a right pipeline in about half of the made-up sets;
- **two thirds of the events that do not match, pooled, and only records that agree on four matches in five.** Once the daily tables are taken to hold nothing new, a right pipeline met all the marks with this one in 65 to 83% of sets (`marks_sim7.py`), in about 1% or fewer where three quarters of the missing data covers part of a window only, and in 4% where GCP's count is off by one on 3 events in 10;
- **the event pages as the only source of first values before 2010,** before the original table was found;
- **a match to the last digit GCP prints.** On the 49 pages that print χ² to three decimals it would have asked for agreement about a hundred times closer than on a table's Z, and one missing sample would have broken it;
- **leaving out an event whose page contradicts itself.** That would have lost 19 of the 107 pages with both a χ² and a Z, most of them from 2006–2009;
- **a mark of its own for 2006–2009 in test 3 (b).** Every number of eggs there is the later table's. If that differs from the number GCP first used on none, 30, 60 or 90% of the events 176 to 316, a right pipeline would have met the marks with this one in 98, 94, 72 and 16% of sets (`marks_sim11b.py`, the same trial with that mark put back).

**The draft was read three times by Claude models that had not worked on it,** one after the other. Each reading changed the rules.
- *The first found twelve faults.* Among them: a mark that failed a right pipeline in about half of the made-up sets (the one judged against a period's rate, above); chance counted by moves too large to see near misses; one rule that would have blocked the release after a fix; nothing said of a program changed after it had read a file; and the slip about #347 corrected above.
- *The second found nine.* Among them: GCP's original table was linked and not named; a pass of the band after a fix would have ended the hold with the tests unread; the second program was not told to read the fetched files, and did not compare the eggs one by one; the divisor 7.071, which `analysis_chi.html` states, was not among the causes; and a floor was missing on how many events must have a first value.
- *Found while correcting it:* the exclusions in the error page's text (point 7) were not among the causes; and the match to the last digit and the leaving out of events, in the list above.
- *The third found twelve.* Among them: the draft said that the 26 events of 1998 and 1999 make most of the gap, where 2010–2015 makes as much of it; test 2 (b) as worded would have found fault with three events whose registry cells are known to say something else (#96, #110 and #241); a program could be changed for any reason after its result was seen; the hold as built would have opened on a pass of the band after a fix; the outcome's text called a failed reproduction reproduced; the mark for 2006–2009 above; and nothing said that a misreading common to both programs would pass all three tests. It then checked the corrections and found five smaller points in them, which are corrected too. No reader has checked those last corrections.

**What was looked at.** The verdict file, the registry, GCP's results table, the pages named above (the original table and the 128 event pages as said in points 4 and 3), and GCP's folder listings (names, dates and sizes). No daily file, daily table or request form was opened, and no trial value was seen.

**What this does not establish.**
- **The cause.** That the eggs differ fits the size of the differences. Which eggs, why, and on whose side is not shown.
- **That the pipeline is right.** 80 equal values from 2010 on show that it computes GCP's statistic on those events. Before 2010 nothing here shows it.
- **That the archived copies date a change.** Each gives a time by which a rule or a row stood, not when it was made or when GCP's calculations first used it.
- **The rates at which the marks are met on the real events.** The made-up sets show what the marks can tell apart, under amounts of missing data that are guesses fitted to the differences.

---

## 2026-12-27 — before any daily file is read: the programs of check 2's diagnosis are written, tried on made-up files and committed at `4b4f15cd56c4111e87b89891ba1d783f522605fa`; GCP's first values are listed and the list's hash recorded; the 68 windows read by hand are the pipeline's

**Status.** Amendment 2026-12-27 was filed as OSF Update 6 at 18:26 UTC on 2026-12-26, before anything below. No daily file, daily table or answer of the request form has been opened, and no first value has been compared with one of ours.

**The commit.** `4b4f15cd56c4111e87b89891ba1d783f522605fa`, on the branch `s1-check2-diagnosis`, folder `scripts/check2_diagnosis/`. It is not on `main`, and no later step imports it. Its `README.md` lists eleven small choices the rules leave to a program, such as which change an event is read by when two match. They were written before any of the above was opened.

**The filing.** OSF shows the text as sent but for two things it does itself. It drops what stands between angle brackets, so the name of the daily table reads `summary-.html`, and it writes `<` as `&lt;`. Neither changes the meaning, and a filed justification cannot be edited. Only the registration's summary changed; the answer on foreknowledge is the one of the first registration.

**The second program (test 1).**
- **Its author** is Claude Opus 5.6 at effort xhigh, as the amendment says; the log names no other model. The log shows no file opened outside the author's folder and the study's Python. The project's notes load by themselves when such an agent starts. They gave the author the two composites (6.932 and 7.126), the number of events and the fact that the egg counts differ, and no value of any event.
- **First the author wrote the calculation from GCP's pages and the registry alone** (`calculation.md`, sha256 `370f5509f10219af2f0ddbdd79ec43ec9ed134a043d6d05808ca846fabec103c`), and only then was given the amendment, the protocol, the error list, the override table and 13 made-up daily files.
- **The author's text and the amendment's give the same number on 441 of the 445 events.** The other four:
  - **#241.** The registry calls the prediction two-tailed. The amendment names this departure. GCP's own page for the event makes the test one-tailed, as the pipeline does, and prints both.
  - **#350, #488 and #505.** The author kept the registry's dates. §5.2 corrects them from GCP's event pages.
- **No point is settled by GCP's pages against the pipeline,** apart from what the amendment names. The author's list of differences is kept (sha256 `3e42eec95fa76c2fd167233a43a7c0380a684fc417beb529cdbcc2ed46bc2516`). Three of its points concern things no rule covers:
  - **#340 and #365** have a second line with a date and no time. §5.2 has a rule for a bare time only. The pipeline, the second program and the reader by hand all take the first line's hours.
  - **`recipe.html` says that from August 2002 "for an interim period" the formal result was a composite of two measures.** The registry names one. Only cause 4 can show it, where an event's page says so.
  - **#25** (1999, tuning set, not among the 445) is one 30-day window in the override table, and its recipe cell reads "Concat 2-min Z(s) 31 days". It is left as registered.
- **On the made-up files** the second program and the pipeline give the same eggs, counts, sums and degrees of freedom on all 11 events tried, and the same Z to 4 × 10⁻¹⁴. Their windows and recipes are the same on all 445.

**GCP's first values.**
- **Two readers read the 128 event pages of #176 to #316,** each alone, each started afresh, with the same instructions (sha256 `516108c44f4d61a0ac8f8e089225383d278ad8a7321f9017b8b453563fb93346`). What counts under the rules is the same for both on every page. A program found every quotation on its page.
- **444 of the 445 events have a first value.** #182 has none: its page gives no figure. 26 pages give more than one that counts.
- **The list:** `first_values.json`, sha256 `e1e61e4a490c07872a5323f3acb873cd7ca090961572b3fb89db3f487d27d01e`. `decide.py` refuses any other.
- **Cause 4 on these pages** is fixed too (sha256 `7bcc6518b41499207bdf76440eabff5be60e64ec71805354156d4d6d0a91fb811`). Both readers return words that give another window for seven events: #183, #202, #254, #263, #267, #282 and #309. On #194 only one reader did, so nothing is tried. The pages of other events are read for this only if the event matches nothing before it.

**The 68 windows (test 2 b).** A third reader, given the rows, §5.2 and the four event pages it cites, wrote down each window and recipe (sha256 `52e24f05fe6fc71c51868c3db2d955fe9a1c3baea9bc8dbcc8a25f8a1425e02e`). All 68 are what the pipeline used. The reader notes the three known departures, and that on #350 and #488 GCP's page gives a weekday and no usable date.

**How the programs were tried.** 40 tests on made-up files and events. The reference for every change of causes 1, 2, 5, 6 and 7 is a direct loop that shares nothing with the programs. 29 deliberate breaks, one at a time, are each noticed; the first round missed four, and the tests were added. The author's own 168 tests pass when run by someone else. Running the whole chain from the command line found an error in `archive_sums.py` that no test reached. It is fixed and has a test.

**What this does not establish.**
- **Anything about the cause.** Nothing real has been read.
- **That the programs read GCP's daily tables or its form.** Their layout is taken from GCP's descriptions. One of another shape stops the program, and the change would be shown on a made-up file and committed with its reason.
- **That the readers and the author are strangers to the pipeline.** All are Claude models, as the amendment says.

---

## 2026-12-27 (second entry) — the diagnosis of check 2 is run: the pipeline's sums are right on all 445 events, tests 2 and 3 are not met, and the hold stays

**Result.** By §11's rules (amendment 2026-12-27) this is "anything else": no fault of the pipeline's is found, the failure is not explained, and the hold stays. Whether the study ends there or goes on with the failure disclosed is for a further amendment. Check 2's own result stands: 6.932 against 7.126.

| test | read | met |
|---|---|---|
| 1. The pipeline's sums are right | the second program finds the same eggs, counts and sums, and Z to 10⁻⁶, on 445 of 445 events | yes |
| 2 (a). At least 5 matches in each period, p < 0.001 | 1998–1999: 2 of 26 (p = 0.17). 2000–2005: 15 of 141. 2006–2009: 37 of 96. 2010–2015: 94 of 181 (each p < 10⁻¹²) | **no** |
| 2 (b). The 68 windows read by hand | none differs, but for the three known departures | yes |
| 3 (a). At least half of the events that do not match show another number of eggs | 103 of 126, 54 of 59, 72 of 87 | yes |
| 3 (b). They show one more often than the matches do | 2000–2005: 103 of 126 against 13 of 15 matches (p = 0.79). 2010–2015: 72 of 87 against 83 of 94 (p = 0.90). Together p = 0.58 | **no** |

**The causes.** 132 events match as registered and 16 more under a cause, 148 of the 444 with a first value.

| cause | matches | expected by chance | accepted |
|---|---|---|---|
| 1. An egg not yet on GCP's error list | 12: #457, #458 (egg 2047), #461 to #463 (egg 224), #479, #481 to #483 and #485 to #487 (egg 1251) | 0.1 | yes |
| 2. Other limits for impossible values | 0 | 2.3 | no |
| 3. Other data behind the request form | 0; nothing differed | 0 | no |
| 4. The event's page gives another window | 4: #267, #309, #322, #415 | event by event | yes |
| 5. Exclusions in the text of the error page | 1 | 1.4 | no |
| 6. Another divisor | 4 | 4 | no |
| 7. The window a second or an hour off | 15 | 8 (p = 0.017) | no |

- **The request form** was asked for the first event of each year that does not match, 18 in all, and returned the daily files' rows exactly. By the rules it was not asked again.
- **GCP's daily tables** exist for 348 of the 500 days the windows touch. Their number of samples is our file's for every egg and block, 681,945 pairs. By the rules they tell nothing and are left out of test 3. Every one is dated 2026, so they were probably made from the files we hold.

**What the failed marks say.**
- **Test 3 could not do its work.** It supposed that a match means the same number of eggs. GCP's printed number is not ours on 83 of the 94 matches from 2010 on, mostly 1 to 3 higher, though Z agrees in the third decimal. So the printed number is not the number in GCP's sum, by any of the definitions fixed beforehand, and it cannot show where data are missing. The made-up sets the test was tried on did not have this.
- **1998 and 1999 are not reproduced to the third decimal.** Ten of the 26 are within 0.01, 15 within 0.05. GCP's first values and ours give nearly the same composite there, 1.26 against 1.22. Each event is listed below.

**The size of the differences,** described after the result was known. No rule was fixed for this.

| period | events | median difference in Z | within 0.05 | composite, ours | GCP's first values | GCP's table now |
|---|---|---|---|---|---|---|
| 1998–1999 | 26 | 0.024 | 15 | 1.217 | 1.261 | 1.839 |
| 2000–2005 | 141 | 0.163 | 46 | 4.068 | 4.735 | 3.833 |
| 2006–2009 | 96 | 0.055 | 47 | 4.098 | 4.699 | 4.156 |
| 2010–2015 | 181 | 0.007 | 110 | 3.846 | 4.100 | 4.100 |
| all | 444 | 0.054 | 218 | 6.948 | 7.776 | 7.155 |

Where a page gives several first values the closest to ours is used here, which favours us. With the first one listed, as in the record, GCP's composite is 8.163. From 2000 to 2009 GCP's first values are higher than ours and further from them than its present table is: its own normalisation has since lowered them. The part of check 2's gap made by events that neither match nor show another number of eggs is −0.173.

**1998 and 1999, event by event.** The number of eggs is by the definition that agrees most often.

| event | our Z | GCP's first Z | our eggs | GCP's eggs | match |
|---|---|---|---|---|---|
| 3 | 1.152 | 0.545 | 4 | 6 | no |
| 4 | 1.341 | 1.329 | 5 | 5 | no |
| 5 | 0.947 | 0.739 | 6 | 9 | no |
| 6 | -0.002 | 1.080 | 5 | 6 | no |
| 7 | -1.095 | -1.064 | 5 | 5 | no |
| 8 | 0.591 | 0.607 | 5 | 5 | no |
| 9 | 1.219 | 0.601 | 5 | 5 | no |
| 11 | -0.134 | -0.128 | 6 | 7 | no |
| 12 | -0.536 | -0.388 | 6 | 7 | no |
| 13 | -0.933 | -0.931 | 7 | 7 | no |
| 14 | -1.021 | -1.024 | 8 | 8 | no |
| 15 | -0.079 | -0.083 | 8 | 8 | no |
| 16 | -0.709 | -0.719 | 8 | 8 | no |
| 21 | 0.824 | 0.824 | 9 | 9 | yes |
| 22 | 0.208 | 0.210 | 10 | 10 | no |
| 23 | 1.693 | 1.695 | 12 | 12 | no |
| 24 | 0.371 | 0.372 | 12 | 12 | no |
| 26 | -0.840 | -0.845 | 11 | 11 | no |
| 27 | 0.020 | -0.716 | 15 | 17 | no |
| 28 | 0.506 | 0.459 | 17 | 17 | no |
| 29 | 1.438 | 1.728 | 17 | 17 | no |
| 31 | -0.293 | -0.353 | 20 | 21 | no |
| 32 | 1.820 | 1.995 | 17 | 17 | no |
| 35 | -0.382 | -0.482 | 20 | 20 | no |
| 36 | 1.094 | 1.094 | 21 | 21 | yes |
| 41 | -0.996 | -0.113 | 25 | 25 | no |

**Changes to the programs since `4b4f15cd56c4111e87b89891ba1d783f522605fa`,** each shown on a made-up file and committed with its reason. Everything was computed again, and the verdict is the same before and after.
- `77c5ac64`: the daily table prints "ones / trials" in one cell. The program had stopped on the first page.
- `9a6245a6`: a table that ends early (2013-11-05) has no samples in its missing blocks. Our file ends there too.
- `abf884d4`: cause 4 can average an event over several windows, as GCP's page describes #45.
- `b92d851d`: **a correction to the list of first values.** GCP's results table and its registry number three compared events differently: the table's rows 344 to 346 are events #345 to #347. Check 2 reads them by the committed list (`configs/published_results_correspondence.json`). `first_values.py` went by the bare number and gave the three events their neighbours' values and numbers of eggs. The list recorded in this day's first entry (`e1e61e4a…`) is wrong there and nowhere else. The corrected one is sha256 `248c9ec24aabbb9ed8bb1518c946c9fc31921c0136329d1a4e3368f96989550e`. It was made after the values had been compared, and the committed list of November leaves no choice in it. None of the three matches, before or after.
- **The matches:** 146 in the first run, 148 with the other pages read (#322 and #415 added), 148 with the corrected list.

**Cause 4 on the other events.** 218 events outside #176 to #316 matched under no earlier cause, and 200 have a page. Two readers, started afresh, read all 200. For #345 to #347 they were first given the wrong pages, by the same mistake in the numbers, and then read the right ones, where both find nothing (answers' sha256 `65a81897318cc7a78cad745608d0a4c59a668be47a730978ceaea7e021224493` and `650f42fd84ef7a003cba68fde0738e77983d8dee3850632a4b3a4fd20a823704`). Both return words of another calculation on 33. For 23 the words fix the change, and those were written down before any was computed (sha256 `d28e2dd805a5f7c5858afcb2cef94963be42fc9ad55fccb8e3df76c8a3990b4c`). By then the first run had been read, so the writer had seen the two values of the 22 events that differ most, eight of the 23 among them. The windows are the readers' own. On #350 the page agrees with the window used, and on nine the words do not fix a change.

**Checks.** A separate script that shares no code with `decide.py` counts the same 132 matches as registered. The record holds every event's first value, ours, the numbers of eggs and the cause that matches it (sha256 `46ffff9fe4107b1414c74a1da1f133b03c9d88db7b4f5939698ca723908b0e82`). The runs are Vanda jobs 1851752, 1851776 and 1851814.

**What this does not establish.**
- **That the pipeline is wrong.** An independent program gives the same sums from the same files, and the pipeline gives GCP's third decimal on 94 of 181 events from 2010 on.
- **That the pipeline is right in §11's sense.** Two of the three tests that were to show it are not met.
- **Why two thirds of the events differ.** Data that GCP had and these files lack would do it, but nothing here shows it.

---

## 2026-12-27 (third entry) — the program that compares every value of the cleaned archive with the files, tried on made-up files; every event's windows are the same in both programs

**Why.** Test 1 compared the values inside 445 events' windows. If the study goes on, Phases 3 to 5 read the whole main set. Before this was made a condition (amendment 2026-12-27, second entry), it was tried whether a right pipeline would meet it. Nothing real was read for it but GCP's registry page.

- **The program** is `scripts/check2_diagnosis/whole_archive.py` on the branch `s1-check2-diagnosis`, at commit `38f3fc884b0d3df5a9ed9a0cdf7fc45e9e5777ec`. It reads each daily file with the second program's own code and takes out what GCP's error list covers and what lies outside 0 to 200. It then compares each egg and second with the archive. A day on the list of days not held must have no value in the archive. The program gives numbers of values only.
- **On the made-up archive,** which the study's own cleaning made from 13 made-up files, all 9,561,062 values are equal and neither side holds one the other lacks. It takes about 1.7 core-seconds a day, so a few core-hours for the main set.
- **With faults put in, each is reported on the right day:** one value changed by 1; three values taken out; a day listed as not held that has values; a day without a file that is not listed; a file with a broken row. With an empty error list, the 405,818 values the list covers show on the five days it touches.
- **The error-list arm.** That arm adds 8 rows to GCP's list. None of them takes a value out of the made-up files that GCP's list leaves in, so a made-up exclusion of six hours was added to them. With the rows, all 9,539,873 values of the archive cleaned under them are equal. Without them, the 21,189 values they cover show, on the right day.
- **The windows.** The two programs read the same windows for all 510 events the pipeline takes from GCP's registry page, not only the 445. Both use the study's list of window corrections.
- **Its output was given to the code that ends the hold,** for the ten made-up files from 2000 on, cleaned under each arm's list: all 7,644,570 values are equal in each, and the first condition is met for both. This first showed a fault in the program: where the archive has no file for an early year, it wrote each later file's hash under another year's name, and the hold refused the comparison. It is corrected, with a test that fails without the correction, and the commit above has it. The main set's archive has a file for every year.

**What this does not establish.** That the real files hold no form that the made-up ones lack. The second program stops on a row it does not know, and it has read only the event days.

---

## 2026-12-27 (fourth entry) — §11's first condition for going on is met: every value of the main set's two cleaned archives is in the files as fetched

**What was run.** `scripts/check2_diagnosis/whole_archive.py` of the branch `s1-check2-diagnosis`, at the commit the third entry names, on Vanda (job `1853052`, 24 cores, 35 minutes, 14 core-hours), after R⁗ was filed as OSF Update 7. Its 17 tests passed there first, on made-up files. It read every daily file of the main set and the two archives cleaned for check 2 on 2026-12-26, the primary analysis's and §8's error-list arm's.

**What it gives.**

| archive | days compared | days not held | values in the archive | values in the files | equal | different |
|---|---|---|---|---|---|---|
| primary analysis | 5,814 | 30 | 25,259,657,730 | 25,259,657,730 | 25,259,657,730 | 0 |
| §8's error-list arm | 5,814 | 30 | 24,829,823,619 | 24,829,823,619 | 24,829,823,619 | 0 |

- No value is in one of the two only, none differs, and none is there twice. Every file could be read, and no day the study leaves out has a value in either archive.
- The code that judges the condition (`gcpsig.acquisition.failure_disclosed.comparison_failures`) finds nothing against either comparison. It was given them with the archives' own cleaning records, so the files read are the ones each archive was cleaned from. The same comparison with one equal value fewer on one day is refused.
- **The records:** `primary.json`, SHA-256 `3a2810a4a6e41aff7d57a224c29ec199975b44cb69af98d2e35912a0a2336c5e`, and `error_list.json`, `e557a410e6cb19a794c665008080dccde3bd7d1df421efd71c9bf313164e2c27`. They hold numbers of values by day and the files' SHA-256, no value and no sum.

**What it establishes.** The two archives hold what GCP's files hold, with GCP's error list and the limits 0 to 200 applied, at the same eggs and seconds. The pipeline's reading and cleaning and the second program's agree on all of it, baseline windows included. The comparison counts for the archives cleaned again from K″ if every yearly file has the same SHA-256, and is run again on them otherwise.

**What it does not.** It says nothing about data that GCP had and these files lack, and it does not explain why check 2 failed. Conditions 2 and 3 are read when §11's two checks run again from K″. Until then the hold stands.

**One thing out of order.** The Lock-in clause has a new registration commit filed with its difference from the one before. OSF takes no new files in an update, so Update 7 gave R⁗'s hash and described the change, and the difference itself is deposited with the next update, as those of R′, R″ and R‴ were with Update 5. The comparison ran in between. It is no code of R⁗'s, and no step has run at R⁗.
