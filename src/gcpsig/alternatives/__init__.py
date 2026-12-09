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

Built 2026-11-20, each on any windows it is given and not yet called by a driver:

* :mod:`gcpsig.alternatives.stratified` — the statistic §6.9.1 and §6.9.3 share: Test A by
  stratum and the paired bootstrap over events.
* :mod:`gcpsig.alternatives.device_family` — §6.9.1 (primary). Its real verdict waits on the
  locked egg-host file, built from the device mapping the owner reviewed (2026-12-09; row 24
  open).
* :mod:`gcpsig.alternatives.event_category` — §6.9.3 (primary). Its real verdict waits on the
  two raters' coding.
* :mod:`gcpsig.alternatives.population_density` — §6.9.2 (primary), by egg at a site. Its real
  verdict waits on the same locked file; the raster is frozen.
* :mod:`gcpsig.alternatives.egghosts` — GCP's egg-host snapshot of 2026-11-20 parsed, and the
  periods §6.9.1 and §6.9.2 read through ``configs/device_family_mapping.yaml`` (reviewed by the
  owner, 2026-12-09).
* :mod:`gcpsig.alternatives.attribution` — §7.7's rules, which read the verdicts.

Built 2026-12-03, specified by amendment 2026-12-03 and not yet called by a driver:

* :mod:`gcpsig.alternatives.mask_family` — §6.9.9 (primary, for a base Outcome 8 alone): each
  pair's event excess by family class and the one-sided family-label permutation, its sign tier
  gated. Its validation is unbuilt (registry ``s1-battery-mask-family-validation``).

Two §6.9 tests are unbuilt. Both are exploratory and wait on unlocked codings (§6.9.7/§6.9.8);
see the §6.9 partition in ``docs/phase5_diagnostics.md``.

**§6.9.9** (mask-family-resolved pairwise structure) is different in two ways worth stating
rather than leaving to be rediscovered.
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
