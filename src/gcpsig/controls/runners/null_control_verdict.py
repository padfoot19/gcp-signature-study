r"""§6.8.1's and §6.8.2's lock-in verdict: both split-level arms, composed from every replicate.

Since amendment 2026-11-26 (fourth entry) each null control reads Test A's three underlying
p-values (the central window's, the period rule's sign-keeping and sign-flipping halves'), each by
the K–S test and the Type-I rate conjunct at α/3, and Phase 5's two readings' (the central joint
headline's and the period reading's) at α/2. The two controls' replicates differ, a pseudorandom
clone a replicate for §6.8.1 and a placement of the tuning events for §6.8.2 (amendment 2026-11-29,
tenth entry), but their records name their streams alike, so one verdict serves both:

- :func:`compose_null_control` reads the arms
  (:func:`gcpsig.controls.runners.pseudorandom_substrate.read_test_a_arm`,
  :func:`~gcpsig.controls.runners.pseudorandom_substrate.read_phase5_arm`) and the reported D⁽²⁾
  stream's K–S, and keeps every replicate's record, so the gate can read the verdict again;
- :func:`null_control_verdict_failures` re-derives both arms from the stored replicates and names
  every way the verdict is not one :func:`compose_null_control` wrote.

``passed`` is the Test-A arm's and ``phase5_passed`` the Phase-5 arm's, as the gate has read both
keys since the Phase-5 arm was added (amendment 2026-09-26, fifth and eighth entries): a Test-A
arm failure blocks lock-in, a Phase-5 arm failure demotes Outcomes 1, 4, 6 and 8 (§10).

References
----------
- ``docs/pre_registration.md`` §6.8 items 1 and 2, §10, §12.1.
- ``docs/amendments.md`` 2026-11-26 (fourth entry); 2026-11-29 (tenth entry).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from types import SimpleNamespace
from typing import Any, Final

import numpy as np

from gcpsig.controls.calibration_utils import ks_uniformity_test
from gcpsig.controls.runners.null_stream import NULL_CONTROL_REPLICATE_FLOOR
from gcpsig.controls.runners.pseudorandom_substrate import (
    ARM_ALPHA,
    ArmVerdict,
    read_phase5_arm,
    read_test_a_arm,
)

#: Every stream a replicate record carries, the arms' and the combinations' and D⁽²⁾'s.
STREAM_FIELDS: Final[tuple[str, ...]] = (
    "central_p",
    "keep_p",
    "flip_p",
    "combined_p",
    "p5_central_p",
    "p5_period_p",
    "p5_combined_p",
    "p5_d2_p",
)


@dataclass(frozen=True)
class NullControlResult:
    """A null control's verdict: its echo, every replicate, both arms, and D⁽²⁾'s report."""

    config_echo: dict[str, Any]
    replicates: list[dict[str, Any]]
    test_a_arm: dict[str, Any]
    phase5_arm: dict[str, Any]
    #: D⁽²⁾'s K–S over its stream, reported and gating nothing (§12.1).
    d2: dict[str, Any]
    #: The Test-A arm's pass; a failure blocks lock-in.
    passed: bool
    #: The Phase-5 arm's pass; a failure demotes Outcomes 1, 4, 6 and 8 (§10).
    phase5_passed: bool


def _plain(value: Any) -> Any:
    return json.loads(json.dumps(value))


def _arm_dict(arm: ArmVerdict) -> dict[str, Any]:
    return dict(_plain(asdict(arm)))


def compose_null_control(
    replicates: Sequence[Any], *, config_echo: Mapping[str, Any]
) -> NullControlResult:
    """Compose a null control's verdict from its replicates.

    ``replicates`` are dataclass records naming the streams of :data:`STREAM_FIELDS`
    (:class:`gcpsig.controls.runners.pseudorandom_substrate.SubstrateReplicate`,
    :class:`gcpsig.controls.runners.shuffled_event.ShuffledReplicate`).

    Raises
    ------
    ValueError
        If there are fewer replicates than §6.8's floor, or as the arms' readers raise.
    """
    if len(replicates) < NULL_CONTROL_REPLICATE_FLOOR:
        raise ValueError(
            f"{len(replicates)} replicates, below §6.8's floor of {NULL_CONTROL_REPLICATE_FLOOR}"
        )
    test_a, phase5 = read_test_a_arm(replicates), read_phase5_arm(replicates)
    d2 = ks_uniformity_test([r.p5_d2_p for r in replicates])
    return NullControlResult(
        config_echo={**dict(config_echo), "n_replicates": len(replicates), "alpha": ARM_ALPHA},
        replicates=[_plain(asdict(r)) for r in replicates],
        test_a_arm=_arm_dict(test_a),
        phase5_arm=_arm_dict(phase5),
        d2=_plain(asdict(d2)),
        passed=test_a.passed,
        phase5_passed=phase5.passed,
    )


def null_control_verdict_failures(envelope: Mapping[str, Any], *, control_id: str) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_null_control` wrote.

    Its control id is ``control_id``; it holds at least §6.8's floor of replicates, each with
    every stream of :data:`STREAM_FIELDS` a p-value in (0, 1]; its echo's replicate count is
    theirs; and both arms, D⁽²⁾'s report and the two passes are what the replicates give. Empty if
    none. The echo's agreement with the registered construction is the gate's config audit.
    """
    if envelope.get("control_id") != control_id:
        return [f"its control id is {envelope.get('control_id')!r}, not {control_id!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    records, echo = result.get("replicates"), result.get("config_echo")
    if not isinstance(records, list) or not isinstance(echo, Mapping):
        return ["its result lacks the replicates or the echo"]
    if len(records) < NULL_CONTROL_REPLICATE_FLOOR:
        return [
            f"{len(records)} replicates recorded, below §6.8's floor of "
            f"{NULL_CONTROL_REPLICATE_FLOOR}"
        ]
    for record in records:
        if not isinstance(record, Mapping):
            return ["a replicate is not a record"]
        for field in STREAM_FIELDS:
            value = record.get(field)
            if not isinstance(value, int | float) or isinstance(value, bool):
                return [f"a replicate's {field} {value!r} is not a p-value in (0, 1]"]
            if not 0.0 < float(value) <= 1.0:
                return [f"a replicate's {field} {value!r} is not a p-value in (0, 1]"]
    failures = []
    if echo.get("n_replicates") != len(records):
        failures.append(
            f"its echo counts {echo.get('n_replicates')} replicates, not {len(records)}"
        )
    rows = [SimpleNamespace(**{f: float(r[f]) for f in STREAM_FIELDS}) for r in records]
    test_a, phase5 = read_test_a_arm(rows), read_phase5_arm(rows)
    d2 = ks_uniformity_test([r.p5_d2_p for r in rows])
    expected = {
        "test_a_arm": _arm_dict(test_a),
        "phase5_arm": _arm_dict(phase5),
        "d2": _plain(asdict(d2)),
        "passed": test_a.passed,
        "phase5_passed": phase5.passed,
    }
    for key, value in expected.items():
        if _plain(result.get(key)) != value:
            failures.append(f"its {key} is not what its replicates give")
    return failures


def stream(
    records: Sequence[Mapping[str, Any]], field: str
) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Return one stream of a verdict's stored replicates, for a report."""
    return np.asarray([float(r[field]) for r in records], dtype=np.float64)
