"""Tests for ``gcpsig.controls.runners.null_control_verdict`` — both null controls' split-level arms.

Oracles: the arms' rule as amendment 2026-11-26 (fourth entry) states it, each stream by the K–S
test and the rate conjunct at α over the streams (α/3 for Test A's three, α/2 for Phase 5's two),
read on planted streams (``null_records``): stratified uniform streams pass every arm, and a stream
given excess values below 0.05 passes its K–S and fails its rate conjunct.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from typing import Any

import pytest

from gcpsig.controls.calibration_utils import ks_uniformity_test
from gcpsig.controls.runners import null_control_verdict
from gcpsig.controls.runners.null_control_verdict import (
    compose_null_control,
    null_control_verdict_failures,
)
from gcpsig.controls.runners.null_stream import NULL_CONTROL_REPLICATE_FLOOR
from tests.controls.runners import null_records as nr

ID = "§6.8.2"


def _envelope_of(replicates: Sequence[Any]) -> dict[str, Any]:
    """The envelope :func:`nr.envelope` writes, its result composed from ``replicates``."""
    doc = nr.envelope(ID)
    result = compose_null_control(replicates, config_echo=nr.ECHO)
    doc["result"] = json.loads(json.dumps(dataclasses.asdict(result)))
    return doc


class TestTheComposition:
    def test_uniform_streams_pass_both_arms_at_their_split_levels(self) -> None:
        result = compose_null_control(nr.replicates(), config_echo=nr.ECHO)
        assert result.passed and result.phase5_passed
        assert result.test_a_arm["level"] == pytest.approx(0.05 / 3)
        assert result.phase5_arm["level"] == pytest.approx(0.05 / 2)
        assert set(result.test_a_arm["streams"]) == {"central", "keep", "flip"}
        assert set(result.phase5_arm["streams"]) == {"central", "period"}
        assert result.config_echo["n_replicates"] == 200 and len(result.replicates) == 200

    @pytest.mark.parametrize(("field", "arm"), [("keep_p", "test_a"), ("p5_period_p", "phase5")])
    def test_a_rate_too_high_fails_its_arm_though_every_k_s_passes(
        self, field: str, arm: str
    ) -> None:
        result = compose_null_control(nr.replicates(excess={field: 12}), config_echo=nr.ECHO)
        streams = getattr(result, f"{arm}_arm")["streams"]
        name = {"keep_p": "keep", "p5_period_p": "period"}[field]
        assert all(s["ks"]["passed"] for s in streams.values())
        assert not streams[name]["rate"]["passed"]
        assert (result.passed, result.phase5_passed) == (
            (False, True) if arm == "test_a" else (True, False)
        )

    def test_d2_is_reported_by_its_k_s_and_gates_nothing(self) -> None:
        result = compose_null_control(nr.replicates(excess={"p5_d2_p": 60}), config_echo=nr.ECHO)
        want = ks_uniformity_test([r.p5_d2_p for r in nr.replicates(excess={"p5_d2_p": 60})])
        assert result.d2["p_value"] == want.p_value and result.passed and result.phase5_passed

    def test_fewer_replicates_than_the_floor_are_refused(self) -> None:
        with pytest.raises(ValueError):
            compose_null_control(nr.replicates(199), config_echo=nr.ECHO)


class TestTheGateReadsTheVerdict:
    @pytest.fixture(scope="class")
    def envelope(self) -> dict[str, Any]:
        return nr.envelope(ID)

    def test_the_verdict_as_written_has_no_failure(self, envelope: dict[str, Any]) -> None:
        assert null_control_verdict_failures(envelope, control_id=ID) == []

    def test_a_failing_arm_as_written_has_no_failure_either(self) -> None:
        """The re-derivation checks the verdict is honest, not that it passed: the gate reads
        ``passed`` and ``phase5_passed`` for that."""
        doc = nr.envelope(ID, excess={"keep_p": 12})
        assert null_control_verdict_failures(doc, control_id=ID) == []
        assert doc["result"]["passed"] is False

    @pytest.mark.parametrize(
        "change",
        [
            lambda r: r.update(passed=False),
            lambda r: r.update(phase5_passed=False),
            lambda r: r["test_a_arm"].update(passed=False),
            lambda r: r["phase5_arm"]["streams"]["period"].update(passed=False),
            lambda r: r["replicates"][0].update(keep_p=0.001),
            lambda r: r["replicates"].pop(),
            lambda r: r["replicates"][3].update(central_p=0.0),
            lambda r: r["replicates"][3].update(p5_period_p=1.5),
            lambda r: r["replicates"][3].update(flip_p=True),
            lambda r: r["config_echo"].update(n_replicates=201),
            lambda r: r["d2"].update(p_value=0.5),
        ],
        ids=[
            "passed",
            "phase5_passed",
            "an_arm",
            "a_stream",
            "a_value",
            "a_replicate",
            "a_zero",
            "above_one",
            "a_bool",
            "the_count",
            "d2",
        ],
    )
    def test_a_tampered_verdict_fails(self, envelope: dict[str, Any], change: Any) -> None:
        doc = nr.copied(envelope)
        change(doc["result"])
        assert null_control_verdict_failures(doc, control_id=ID)

    def test_another_control_id_fails(self, envelope: dict[str, Any]) -> None:
        assert null_control_verdict_failures(envelope, control_id="§6.8.1")

    @pytest.mark.parametrize("missing", ["config_echo", "replicates"])
    def test_a_result_lacking_its_replicates_or_its_echo_is_refused_not_raised(
        self, envelope: dict[str, Any], missing: str
    ) -> None:
        """Either part missing is one refusal, returned: the gate reads both null controls by this
        function and the drivers read their own verdict by it after composing, and a raise would
        take either down on one malformed file. Oracle: the docstring ("Return every way
        ``envelope`` is not a verdict :func:`compose_null_control` wrote")."""
        doc = nr.copied(envelope)
        del doc["result"][missing]
        assert len(null_control_verdict_failures(doc, control_id=ID)) == 1


class TestTheFloorAndTheRange:
    """§6.8's floor of 200 replicates, and every stream a p-value in (0, 1].

    Oracles: §6.8 items 1 and 2 (at least 200 replicates, ``NULL_CONTROL_REPLICATE_FLOOR``) and the
    range of a p-value. The suite's other verdicts hold exactly 200 replicates and p-values inside
    (0, 1), so a floor read the wrong way round, or a range closed at another bound, read each of
    them alike."""

    def test_more_replicates_than_the_floor_have_no_failure(self) -> None:
        assert null_control_verdict_failures(nr.envelope(ID, n=201), control_id=ID) == []

    def test_one_fewer_than_the_floor_is_refused_though_its_arms_are_honest(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """``compose_null_control`` refuses 199, so the verdict is composed here with the floor
        lowered for the composition alone: every arm, D⁽²⁾'s report and both passes are what its
        199 replicates give, and the echo counts them, so only the floor can refuse it."""
        with monkeypatch.context() as lowered:
            lowered.setattr(null_control_verdict, "NULL_CONTROL_REPLICATE_FLOOR", 199)
            doc = nr.envelope(ID, n=199)
        assert NULL_CONTROL_REPLICATE_FLOOR == 200
        assert len(null_control_verdict_failures(doc, control_id=ID)) == 1

    @pytest.mark.parametrize("field", ["combined_p", "p5_combined_p"])
    def test_a_combined_p_above_one_is_refused(self, field: str) -> None:
        """The arms' readers read the two combinations only for their rate below 0.05, without
        checking their range, and the composition reads them through those readers, so the
        re-derivation agrees with a verdict holding 1.05: the range check here is the one guard.
        Mirror: exactly 1 is a p-value."""
        replicates = nr.replicates()
        above: dict[str, Any] = {field: 1.05}
        at_one: dict[str, Any] = {field: 1.0}
        doc = _envelope_of([dataclasses.replace(replicates[0], **above), *replicates[1:]])
        assert len(null_control_verdict_failures(doc, control_id=ID)) == 1
        doc = _envelope_of([dataclasses.replace(replicates[0], **at_one), *replicates[1:]])
        assert null_control_verdict_failures(doc, control_id=ID) == []
