"""Project-wide configuration constants.

The single source of truth for randomness in the entire pipeline is
``RNG_SEED``. Every randomised step — permutation tests, train/test
splits, window sampling, anomaly-scan bootstrap, synthetic-data
generation — derives its randomness from this seed via
``numpy.random.SeedSequence``.

Per ``docs/pre_registration.md`` §11, the value used at OSF lock-in is
appended to the pre-registration document at the moment of registration.
Until lock-in this value is the development seed; it is *not* changed
after lock-in.

References
----------
- ``CLAUDE.md`` (Code conventions § "One reproducibility seed").
- ``docs/pre_registration.md`` §11 and Appendix A.
"""

from __future__ import annotations

from datetime import date
from typing import Final

#: Pinned seed for all randomness in the pipeline.
#:
#: The numeric value is the ISO date on which the seed was first
#: committed (2026-05-06). It is recorded here only to give the seed a
#: traceable provenance; nothing in the pipeline depends on the
#: numerical magnitude. At OSF lock-in the same integer is recorded in
#: ``docs/pre_registration.md`` and treated as immutable thereafter.
RNG_SEED: Final[int] = 20_260_506

#: The sample splits of §4.3, first and last day inclusive, one owner for every module that reads
#: them. The main set was typed three times (the lock-in gate, the Phase-4 control's plan and its
#: calendar builder), with no test tying the copies (review, controls/runners chunk 6, R1).
#:
#: There are two. Until amendment 2026-11-15 the main set ended on 2014-12-31 and 2015 was a
#: third, held-out replication set; its 17 events could not carry §7.3's rule
#: (``docs/phase6_diagnostics.md`` 2026-11-14), and 2015 joined the main set.
TUNING_SET: Final[tuple[date, date]] = (date(1998, 8, 1), date(1999, 12, 31))
MAIN_SET: Final[tuple[date, date]] = (date(2000, 1, 1), date(2015, 12, 31))
