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

from typing import Final

#: Pinned seed for all randomness in the pipeline.
#:
#: The numeric value is the ISO date on which the seed was first
#: committed (2026-05-06). It is recorded here only to give the seed a
#: traceable provenance; nothing in the pipeline depends on the
#: numerical magnitude. At OSF lock-in the same integer is recorded in
#: ``docs/pre_registration.md`` and treated as immutable thereafter.
RNG_SEED: Final[int] = 20_260_506
