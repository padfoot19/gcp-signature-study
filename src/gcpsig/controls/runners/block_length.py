"""§9.3 block-bootstrap block-length calibration runner.

Wraps :func:`gcpsig.controls.calibration_utils.autocorrelation_block_length`
with the pre-registration's §9.3 conventions and packages the result
in the structured form the verdict writer consumes.

Per ``docs/pre_registration.md`` §9.3 (sup-window rule, amendment
2026-07-08), the block length for Phase 4's enrichment block bootstrap is
the smallest ``L`` with ``|ACF(k)| < 0.1`` for every lag ``k`` in
``[L, 24 h]``, capped at 24 hours. The runner exposes both the
selected value (to be written into ``configs/registered.yaml``) and a
``passed`` flag indicating whether the search succeeded *within the
evaluated lag range* — i.e. whether the ACF actually dropped below
``threshold`` rather than the search being capped. A capped result
triggers §10's "Phase 4 block bootstrap fails calibration" contingency:
the Phase 4 enrichment p-values are reported descriptively only.

This chunk's runner is callable today with any 1-D ``float64`` series;
it does **not** compute SigMahaKNN anomaly scores. Phase 4 will produce
the real input series later and feed it into this runner unchanged.

References
----------
- ``docs/pre_registration.md`` §9.3, §10 (block-bootstrap calibration
  failure contingency).
- ``docs/phase6_diagnostics.md``.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt

from gcpsig.controls.calibration_utils import autocorrelation_block_length

#: Identifier recorded in verdict files for this calibration step. Matches
#: the pre-registration section number so the audit trail is unambiguous.
CONTROL_ID: Final[str] = "§9.3"

#: Default ACF crossing threshold per ``docs/pre_registration.md`` §9.3.
DEFAULT_THRESHOLD: Final[float] = 0.1

#: 24-hour cap per ``docs/pre_registration.md`` §9.3.
DEFAULT_MAX_LAG_SECONDS: Final[int] = 86_400


@dataclass(frozen=True)
class BlockLengthResult:
    """Result bundle from :func:`calibrate_block_length`.

    Attributes
    ----------
    block_length_seconds
        Selected block length in seconds (the §9.3 sup-window rule):
        one lag beyond the largest lag ``k`` with ``|ACF(k)| ≥ threshold``,
        capped at ``max_lag_seconds`` (and at ``series_length − 1`` when
        the series is shorter than ``max_lag_seconds + 1``). ``1`` when
        ``|ACF|`` is below ``threshold`` at every lag.
    autocorrelation_at_block
        Value of the empirical ACF at the returned lag, using the same
        normalisation convention as
        :func:`gcpsig.controls.calibration_utils.autocorrelation_block_length`
        (autocovariance divided by the lag-0 autocovariance — i.e. the
        sum of squared centred deviations). Diagnostic only; the pass
        criterion uses ``|·|``.
    max_lag_evaluated
        The actual upper bound on the search, ``min(max_lag_seconds,
        series_length − 1)``. Equal to ``max_lag_seconds`` for any
        production-length input.
    series_length
        Number of samples in the input series. Recorded for audit only.
    passed
        ``True`` iff ``|ACF|`` stays below ``threshold`` out to the cap
        from the selected lag — i.e. ``|ACF(block_length_seconds)| <
        threshold`` (the sup-window search succeeded and the result is not
        the cap). ``False`` iff ``|ACF|`` still meets the threshold at the
        cap (the block length is driven to ``max_lag_evaluated``), which
        triggers the §10 "Phase 4 block bootstrap fails calibration"
        contingency — the honest outcome for a genuinely diurnal series.
    criterion
        Structured description of the §9.3 acceptance rule and the
        values that drove the verdict. Written verbatim into the
        verdict-file JSON so a reader can audit the decision without
        re-running the calibration.
    value_for_registered_yaml
        The integer to write into ``configs/registered.yaml`` for the
        Phase 4 block-bootstrap block length (Appendix A row
        "Block-bootstrap block length"). Always equal to
        ``block_length_seconds``; exposed as a separate field so the
        config-writer never needs to second-guess which attribute is
        the locked value.
    """

    block_length_seconds: int
    autocorrelation_at_block: float
    max_lag_evaluated: int
    series_length: int
    passed: bool
    criterion: Mapping[str, Any]
    value_for_registered_yaml: int


def calibrate_block_length(
    anomaly_score_series: Sequence[float] | npt.NDArray[np.floating],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    max_lag_seconds: int = DEFAULT_MAX_LAG_SECONDS,
) -> BlockLengthResult:
    """Select the §9.3 block-bootstrap block length from a 1-D score series.

    Parameters
    ----------
    anomaly_score_series
        One-dimensional time series of per-second (or per-stride)
        anomaly scores. When Phase 4 lands, this will be the
        SigMahaKNN score series over the tuning set; until then any
        1-D ``float`` series is accepted so the runner can be
        exercised against synthetic AR(1) processes (e.g. from
        :class:`gcpsig.controls.synthetic.TemporalCorrelationGenerator`).
    threshold
        Absolute ACF crossing threshold. Defaults to the §9.3 value
        of ``0.1``. Lowering it forces a longer block; raising it
        shortens.
    max_lag_seconds
        Upper bound on the search and on the returned block length.
        Defaults to 24 hours per §9.3. The §10 "calibration failure"
        contingency triggers iff the ACF has not crossed ``threshold``
        anywhere in ``[1, max_lag_seconds]``.

    Returns
    -------
    BlockLengthResult

    Raises
    ------
    ValueError
        Propagated from
        :func:`gcpsig.controls.calibration_utils.autocorrelation_block_length`:
        series shorter than 2 samples, non-finite values, zero
        variance, or threshold / max_lag_seconds out of range.
    """
    arr = np.asarray(anomaly_score_series, dtype=np.float64)
    block_length = autocorrelation_block_length(
        arr,
        threshold=threshold,
        max_lag_seconds=max_lag_seconds,
    )
    max_lag_evaluated = min(max_lag_seconds, arr.size - 1)
    acf_at_block = _acf_at_lag(arr, block_length)
    # `passed` is the substantive criterion: under the sup-window rule the
    # returned lag is the first lag of the "stays below threshold" region,
    # so |ACF(block)| < threshold whenever the search succeeded — and
    # |ACF(block)| >= threshold exactly when the ACF still meets the
    # threshold at the cap (the block length is driven to the cap: the ACF
    # never stays below). Checking the ACF value at the returned lag (rather
    # than comparing the integer against the cap) also handles the
    # series-shorter-than-cap case.
    passed = abs(acf_at_block) < threshold
    criterion: dict[str, Any] = {
        "name": "§9.3 block-bootstrap block length",
        "rule": (
            "sup-window: smallest L with |ACF(k)| < threshold for all k in "
            "[L, max_lag_seconds] (= 1 + largest lag with |ACF| >= threshold), "
            "capped at max_lag_seconds"
        ),
        "threshold": float(threshold),
        "max_lag_seconds": int(max_lag_seconds),
        "max_lag_evaluated": int(max_lag_evaluated),
        "series_length": int(arr.size),
        "selected_block_length_seconds": int(block_length),
        "autocorrelation_at_block": float(acf_at_block),
        "capped": not passed,
    }
    return BlockLengthResult(
        block_length_seconds=int(block_length),
        autocorrelation_at_block=float(acf_at_block),
        max_lag_evaluated=int(max_lag_evaluated),
        series_length=int(arr.size),
        passed=bool(passed),
        criterion=criterion,
        value_for_registered_yaml=int(block_length),
    )


def _acf_at_lag(x: npt.NDArray[np.float64], lag: int) -> float:
    """Empirical ACF of ``x`` at ``lag``, matching ``_acf_fft``'s normalisation.

    Mirrors :func:`gcpsig.controls.calibration_utils._acf_fft`: the
    autocovariance ``sum_i centred[i] * centred[i + lag]`` is divided by
    the lag-0 autocovariance ``sum_i centred[i]**2``. This is the same
    quantity ``autocorrelation_block_length`` thresholds against, so the
    two stay consistent.

    Lag 0 is permitted (returns 1.0 by construction); lag ≥ ``len(x)``
    is rejected — there is no overlap to compute.
    """
    if lag < 0:
        raise ValueError(f"lag must be >= 0; got {lag}")
    if lag >= x.size:
        raise ValueError(f"lag {lag} >= series length {x.size}; ACF undefined")
    centred = x - x.mean()
    var0 = float(np.dot(centred, centred))
    if var0 == 0.0:
        raise ValueError("series has zero variance; ACF is undefined")
    if lag == 0:
        return 1.0
    cov_k = float(np.dot(centred[:-lag], centred[lag:]))
    return cov_k / var0
