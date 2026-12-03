r"""§6.8.1's and §6.8.2's two-part rule on a null p-value stream, and the controls' ids.

The rule (:func:`null_stream_rule`): the K–S test against U(0, 1) at α, and the Type-I rate
conjunct (:func:`type_i_rate_check`). §6.8.1's and §6.8.2's arms read it at their split levels
(amendment 2026-11-26, fourth entry), and §7.8-D2's era check reads it by reference.

It lives apart from :mod:`gcpsig.controls.runners.uniformity`, which re-exports every name here,
because that module's synthetic stand-in runners draw through
:mod:`gcpsig.controls.runners.power_sweep` and so reach :mod:`gcpsig.controls.anchor`. The lock-in
runners read the real tuning archive, and §7.8-D3's quarantine keeps real-data code off the anchor
(``tests/controls/test_anchor_quarantine.py``). Moved here unchanged on 2026-12-03, when the
§6.8.2 lock-in driver was found reaching the anchor through ``uniformity``.

References
----------
- ``docs/pre_registration.md`` §6.8 items 1-2, Appendix A; §7.8-D2, §7.8-D3.
- ``docs/amendments.md`` 2026-09-25 (fourth entry); 2026-09-26 (seventh entry); 2026-11-26
  (fourth entry).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt
from scipy import stats

from gcpsig.controls.calibration_utils import KSResult, ks_uniformity_test, validate_p_values

#: Identifier for the pseudorandom-null uniformity control.
PSEUDORANDOM_CONTROL_ID: Final[str] = "§6.8.1"

#: Identifier for the shuffled-event uniformity control.
SHUFFLED_EVENT_CONTROL_ID: Final[str] = "§6.8.2"

#: K-S decision threshold per ``docs/pre_registration.md`` §6.8.1/§6.8.2.
DEFAULT_KS_ALPHA: Final[float] = 0.05

#: §6.8.1/§6.8.2's registered minimum replicate count (amendment 2026-09-25, fourth entry;
#: Appendix A), and both runners' default. The lock-in gate reads this one constant; it was typed
#: there and at both defaults (reuse lens R7, 2026-09-25).
NULL_CONTROL_REPLICATE_FLOOR: Final[int] = 200

#: The Type-I rate conjunct's reading level: Test A's null p-values are counted below it
#: (amendment 2026-09-26, seventh entry).
TYPE_I_RATE_LEVEL: Final[float] = 0.05

#: The rate conjunct's own size: its exact binomial p-value must exceed this. Appendix A registers
#: it in its own row. Producer and gate had each borrowed it from a different source — the
#: runner's K–S ``alpha`` and ``DEFAULT_KS_ALPHA`` — which agree only because the gate audits the
#: echoed α (review, chunk 3, reuse R3).
TYPE_I_RATE_ALPHA: Final[float] = 0.05


@dataclass(frozen=True)
class TypeIRateCheck:
    """The §6.8.1/§6.8.2 Type-I rate conjunct on one Test-A null p-value stream."""

    count: int
    n: int
    binomial_p_value: float
    passed: bool


def type_i_rate_check(
    p_values: npt.ArrayLike, *, alpha: float = TYPE_I_RATE_ALPHA
) -> TypeIRateCheck:
    """Whether Test A's null rejection rate at :data:`TYPE_I_RATE_LEVEL` is nominal.

    Counts the p-values below the level and tests the count one-sided against
    ``Binomial(n, level)``; the conjunct fails iff the exact binomial p-value is at most
    ``alpha``. At n = 200 that is a count of 16 or more, size 0.044.

    Why a second conjunct beside the K–S: against a Test A at twice nominal Type-I whose excess
    sits where Test A rejects, the 200-replicate K–S fails it 22 % of the time, this test 86 %
    (``docs/phase6_diagnostics.md`` 2026-09-26, fourth entry; amendment 2026-09-26, seventh
    entry, the owner's decision on review finding I3). The lock-in gate re-derives it from the
    recorded p-values through this function, so a verdict written before the conjunct existed
    cannot pass on the K–S alone.

    Raises
    ------
    ValueError
        If the stream is empty or not one-dimensional, or carries a value no p-value can be
        (non-finite, outside [0, 1]) — the shared check (``validate_p_values``), which this kept
        a copy of without the range: a stream of 2.0s passed here, and the lock-in gate re-derives
        the rate conjunct through this function (review, controls/runners chunk 6, R2).
    """
    arr = validate_p_values(p_values)
    count = int(np.sum(arr < TYPE_I_RATE_LEVEL))
    result = stats.binomtest(count, int(arr.size), TYPE_I_RATE_LEVEL, alternative="greater")
    p = float(result.pvalue)
    return TypeIRateCheck(count=count, n=int(arr.size), binomial_p_value=p, passed=p > alpha)


@dataclass(frozen=True)
class NullStreamVerdict:
    """§6.8.1/§6.8.2's two-part rule read on one null p-value stream."""

    ks: KSResult
    rate: TypeIRateCheck
    passed: bool


def null_stream_rule(
    p_values: npt.ArrayLike, *, alpha: float, rate_alpha: float = TYPE_I_RATE_ALPHA
) -> NullStreamVerdict:
    """§6.8.1/§6.8.2's rule: the K–S against U(0, 1) at ``alpha`` and the Type-I rate conjunct.

    The one place the rule is composed. §6.8.1/§6.8.2's Test-A and Phase-5 M_b arms read it, and so
    does §7.8-D2's era check, which applies "the §6.8.1/§6.8.2 rule" by reference. An amendment
    that changes the rule therefore changes all three, and its "Sections affected" must name
    §7.8-D2. It was composed at each site, so a conjunct added at one would have left the others
    behind with no test failing (review, ``controls/runners/`` chunk 5, reuse R3).

    Raises
    ------
    ValueError
        As :func:`type_i_rate_check`.
    """
    arr = np.asarray(p_values, dtype=np.float64)
    ks = ks_uniformity_test(arr, alpha=alpha)
    rate = type_i_rate_check(arr, alpha=rate_alpha)
    return NullStreamVerdict(ks=ks, rate=rate, passed=bool(ks.passed and rate.passed))
