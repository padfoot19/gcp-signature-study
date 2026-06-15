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

The remaining five §6.9 tests wait on lock-in human/metadata artefacts
(§6.9.1/§6.9.3) or external rasters (§6.9.2) or unlocked codings
(§6.9.7/§6.9.8); see the §6.9 partition in ``docs/phase5_diagnostics.md``.
"""

from __future__ import annotations
