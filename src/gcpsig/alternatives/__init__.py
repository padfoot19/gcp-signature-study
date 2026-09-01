"""§6.9 alternative-mechanism battery.

Parallel to :mod:`gcpsig.controls`, but with the opposite polarity: the §6.8
controls under ``controls/`` *gate* signal outcomes (a control rejection demotes
a signal claim), whereas the §6.9 battery here *populates confound outcomes* (a
battery rejection is evidence *for* a mechanism-attribution outcome, per the
§7.7 signature mapping). Battery tests therefore do not enter the lock-in
aggregator's demotion sets; their verdicts are recognised and provenance-audited
like any other, but feed the (later) §7.7 attribution rule, not the gating logic.

This chunk implements the **archive-only-auxiliary tier** — the three statistics
needing nothing beyond the cleaned archive's own integrity layer:

* :mod:`gcpsig.alternatives.timing_archive` — §6.9.4 (primary; the sole trigger
  coordinate for Outcome 10).
* :mod:`gcpsig.alternatives.day_of_week` — §6.9.5 (exploratory; descriptive).
* :mod:`gcpsig.alternatives.spectral_band` — §6.9.6 (exploratory; descriptive).

The remaining **six** §6.9 tests are unbuilt. Five are data-gated — lock-in
human/metadata artefacts (§6.9.1/§6.9.3), an external raster (§6.9.2), or
unlocked codings (§6.9.7/§6.9.8); see the §6.9 partition in
``docs/phase5_diagnostics.md``.

The sixth is **§6.9.9** (mask-family-resolved pairwise structure), and it is
different in two ways worth stating rather than leaving to be rediscovered.
It is a **primary** test — per §6.9 "Battery composition" the five primaries
are §6.9.1–§6.9.4 *and* §6.9.9 — and it is the *only* coordinate that can
attribute a base Outcome 8, which the aggregate-stratifying §6.9.1–§6.9.4
battery cannot see. And **its blocker is not the archive**: §6.9.9's own
Calibration paragraph specifies "a synthetic power validation, runnable now",
with only the two real verdicts staged on `egghosts_locked.csv` and mask-phase
metadata. So the half of §6.9.9 that §10 keys its demotion contingency to has
been buildable since it was created.

*This paragraph said "the remaining five" and listed only the data-gated ones
until 2026-09-01.* It was written 2026-06-15 and never revisited; §6.9.9 was
created on 2026-07-08, and the amendment's cascade reached §6.9 "Battery
composition" and §7.7 but not here — nor `docs/phase5_diagnostics.md` ("All
eight sub-batteries") nor `docs/alternatives_diagnostics.md` ("the remaining
five"). A primary test vanished from every record that enumerates the battery.
Registered since 2026-09-01 as `s1-battery-mask-family-pairwise`.
"""

from __future__ import annotations
