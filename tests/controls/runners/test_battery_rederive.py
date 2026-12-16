"""The lock-in gate re-derives §9.4's battery verdict from the deposit beside it (option A, 2026-12-06).

The driver (``scripts/study1_battery_lockin.py``) deposits :func:`battery_lockin.decide`'s inputs
beside the verdict, each file named by its sha256, and composes the verdict from them; the gate
(:func:`aggregate_verdicts`) re-runs the same construction on the deposit
(:func:`battery_lockin.verdict_failures`) and refuses any difference, any rule constant not this
code's, and any §6.9.9 validation that is not the one the battery's lock read. Every case here runs
through :func:`aggregate_verdicts` on the gate's all-pass directory (``test_aggregator``), the
battery verdict replaced by one composed through the driver (``battery_records``).

Oracles:

- **The outcomes** of each hand-built record set, stated from §9.4's text (amendment 2026-11-30,
  second entry, the ladder; 2026-11-26, third entry, the two stages; 2026-12-04, the nulls at the
  locked minimums, demoted tests left out) on counts chosen by hand, each spelled out in
  ``battery_records.spec_records``: 360, 340 and 320 of 400 reach 80%, 300 and 200 do not; 14 of 250
  stops at the first stage and 15 does not; 0.15 exceeds 0.10. A value is a count over its
  replicates, written here as the fraction §9.4 defines, never read off the verdict.
- **The tampering cases**: each verdict or deposit edited by hand from one the gate accepts, the
  mirror.
"""

from __future__ import annotations

import hashlib
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import battery_lockin as bl
from gcpsig.controls.runners.aggregator import (
    LockInVerdict,
    aggregate_verdicts,
    battery_test_key,
)
from gcpsig.controls.runners.battery_lockin import CONTROL_ID as BATTERY_ID
from gcpsig.controls.runners.mask_family_validation import CONTROL_ID as MASK_ID
from gcpsig.paths.polynomial_feature import POLYNOMIAL_FEATURE_DIGEST
from tests.controls.runners import battery_records as br
from tests.controls.runners import mask_family_records
from tests.controls.runners import test_aggregator as _aggregator_suite
from tests.controls.runners.test_aggregator import _refusals

# The gate is read on the pre-registration with no R recorded, whatever its header says today
# (``tests/conftest.py``, ``gate_before_r``): the verdicts here are made up, and tied to no commit.
pytestmark = pytest.mark.usefixtures("gate_before_r")

verdict_dir = _aggregator_suite.verdict_dir
config_path = _aggregator_suite.config_path

ALL = ["§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4", "§6.9.9"]
P = br.P


def _without(section: str) -> list[str]:
    return [t for t in ALL if t != section]


#: Each set's verdict as §9.4 gives it on its counts (``battery_records.spec_records``):
#: (fallback adopted, joint rate, surviving tests, locked minimums, demoted section or None).
STATED: dict[str, tuple[bool, float, list[str], dict[str, int], str | None]] = {
    # §6.9.1 below 80% (300 of 400) on one reading raises all its minimums one step, where both
    # readings reach it (340 of 400); the nulls are read at the step, 3 of 250 each.
    "raised": (False, 3 / 250, ALL, br.R1, None),
    # §6.9.2 below 80%, and one step asks 25 contributing eggs of 24: demoted on the composition.
    "§6.9.2": (False, 156 / 2_000, _without("§6.9.2"), P, "§6.9.2"),
    # §6.9.4 below 80% has no minimum to raise; left out, the nulls' §6.9.4 rejections name nothing.
    "§6.9.4": (False, 0.0, _without("§6.9.4"), P, "§6.9.4"),
    # One category of 30 events: §6.9.3 underpowered on the composition before any power is read.
    "composition": (False, 156 / 2_000, _without("§6.9.3"), P, "§6.9.3"),
    # 14 of 250 stops at 250; 15 of 250 runs on, 150 of 2,000; the larger reading's is the rate.
    "two_stage": (False, 150 / 2_000, ALL, P, None),
    # 0.15 > 0.10 adopts the fallback; §6.9.3 climbs at 0.0125 to 40 events per category; the nulls
    # there name nothing at 0.0125.
    "fallback": (True, 0.0, ALL, br.R3, None),
}


def _battery_refusals(verdict: LockInVerdict) -> list[str]:
    """The gate's refusals, each of which must be the battery's."""
    refusals = _refusals(verdict)
    assert all(BATTERY_ID in r for r in refusals), refusals
    return refusals


# ---------------------------------------------------------------------------
# The oracle sets, through the gate
# ---------------------------------------------------------------------------


class TestTheOracleSets:
    @pytest.mark.parametrize("spec", sorted(STATED))
    def test_each_set_s_verdict_is_section_9_4_s_and_the_gate_re_derives_it(
        self, verdict_dir: Path, config_path: Path, spec: str
    ) -> None:
        fallback, rate, surviving, minimums, demoted = STATED[spec]
        result = br.write(verdict_dir, spec)["result"]
        assert result["fallback_adopted"] is fallback
        assert result["joint_false_positive_rate"] == rate
        assert result["joint_false_positive_target_met"] is True
        assert result["surviving_tests"] == surviving
        assert result["minimums"] == minimums
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        want = {} if demoted is None else {demoted: (battery_test_key(demoted),)}
        assert verdict.demoted_tests == want

    def test_the_two_stages_are_read_as_section_9_4_reads_them(self, verdict_dir: Path) -> None:
        """A null 14 of 250 within target stops there; one at 15 runs on to 2,000, its first
        stage reported beside its count; each reading's rate is its largest null's."""
        joint = br.write(verdict_dir, "two_stage")["result"]["joint_at_alpha"]
        stopped = joint["nulls"]["central"]["null"]
        assert (stopped["count"], stopped["n"], stopped["first_stage"]) == (14, 250, 14)
        assert stopped["upper_bound"] == bl.upper_bound(14, 250) < 0.10
        ran_on = joint["nulls"]["period_flip"]["missing_null_cell~r0.05"]
        assert (ran_on["count"], ran_on["n"], ran_on["first_stage"]) == (150, 2_000, 15)
        assert joint["by_reading"] == {
            "central": 14 / 250,
            "period_keep": 0.0,
            "period_flip": 150 / 2_000,
        }

    def test_the_fallback_is_read_at_alpha_then_re_read_at_its_level(
        self, verdict_dir: Path
    ) -> None:
        """At α the rate is the central plain null's 300 of 2,000; under the fallback §6.9.3 is
        read at 0.0125 at the provisional minimums (200 of 400, below), then one step up."""
        result = br.write(verdict_dir, "fallback")["result"]
        assert result["joint_at_alpha"]["rate"] == 300 / 2_000
        assert result["joint_at_alpha"]["minimums"] == P
        under = result["joint_under_fallback"]
        assert (under["level"], under["minimums"], under["rate"]) == (0.0125, br.R3, 0.0)
        steps = [
            (s["level"], s["minimums"], s["reached"]) for s in result["power"]["event_category"]
        ]
        assert steps == [(0.05, P, True), (0.0125, P, False), (0.0125, br.R3, True)]

    def test_a_failing_validation_demotes_6_9_9_in_the_battery_and_at_the_gate(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§6.9.9's ``passed`` false (its instrumental tier at 300 of 400 sets, 0.75 < 0.80): the
        battery's lock reads it, §6.9.9 leaves the surviving tests, and the gate, reading the
        validation itself, demotes it; the two agree and lock-in proceeds."""
        path = verdict_dir / br.VALIDATION_FILE
        path.write_text(json.dumps(mask_family_records.envelope(instrumental=300)))
        result = br.write(verdict_dir)["result"]
        assert result["config_echo"]["mask_family_passed"] is False
        assert result["surviving_tests"] == _without("§6.9.9")
        assert result["outcomes"]["§6.9.9"] == "demoted: its validation failed"
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.demoted_tests == {"§6.9.9": (MASK_ID,)}


# ---------------------------------------------------------------------------
# Tampering, refused at the gate
# ---------------------------------------------------------------------------


def _doc(directory: Path) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((directory / br.VERDICT_FILE).read_text())
    return doc


def _put(directory: Path, doc: dict[str, Any]) -> None:
    (directory / br.VERDICT_FILE).write_text(json.dumps(doc))


def _deposited(directory: Path, key: str) -> Path:
    return bl.deposit_path(directory, _doc(directory)["result"]["deposit"][key])


def _reseal(directory: Path, key: str, data: bytes) -> None:
    """Replace a deposit file by ``data`` under its own sha256, and name it in the verdict: the
    seal redone by hand, so only the re-derivation can tell."""
    sha256 = hashlib.sha256(data).hexdigest()
    bl.deposit_path(directory, sha256).write_bytes(data)
    doc = _doc(directory)
    doc["result"]["deposit"][key] = sha256
    _put(directory, doc)


class TestTampering:
    """Mirror for every case: the verdict as written, which the gate permits (``TestTheOracleSets``,
    and ``test_the_untouched_verdict_is_permitted`` here)."""

    def test_the_untouched_verdict_is_permitted(self, verdict_dir: Path, config_path: Path) -> None:
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        assert verdict.demoted_tests == {}

    def test_an_outcome_flipped_by_hand_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """§6.9.4 demoted for power, set surviving in its outcomes and its surviving tests alike, so
        the verdict agrees with itself and the gate's agreement check alone would pass it."""
        doc = br.write(verdict_dir, "§6.9.4")
        doc["result"]["outcomes"]["§6.9.4"] = "survives"
        doc["result"]["surviving_tests"] = ALL
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 2  # its outcomes and its surviving tests
        # A verdict that does not re-derive is read as none: its four tests are demoted.
        assert set(verdict.demoted_tests) == {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"}

    def test_a_count_changed_to_agree_with_its_own_rate_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The plain null's 156 of 2,000 made 196, its rate, bound and every rate above it made
        to agree: 0.098, still within 0.10, so nothing in the verdict disagrees with itself."""
        doc = _doc(verdict_dir)
        joint = doc["result"]["joint_at_alpha"]
        null = joint["nulls"]["central"]["null"]
        null.update(count=196, rate=196 / 2_000, upper_bound=bl.upper_bound(196, 2_000))
        joint["by_reading"]["central"] = joint["rate"] = 196 / 2_000
        doc["result"]["joint_false_positive_rate"] = 196 / 2_000
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 2  # the rate and joint_at_alpha

    def test_a_deposited_row_edited_breaks_its_seal(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """A field decide does not read, so only the sha256 the file is named by can tell."""
        path = _deposited(verdict_dir, "records_sha256")
        document = json.loads(path.read_bytes())
        document["records"]["central"][bl.minimums_key(P)]["null"][0]["note"] = "edited"
        path.write_text(json.dumps(document))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1

    def test_a_deposited_row_edited_and_resealed_is_refused_by_the_re_derivation(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The plain null's replicate 0, which named a mechanism, set to name none, and the deposit
        resealed under the edit's sha256: decide now counts 155 of 2,000, not the verdict's 156."""
        path = _deposited(verdict_dir, "records_sha256")
        document = json.loads(path.read_bytes())
        levels = document["records"]["central"][bl.minimums_key(P)]["null"][0]["levels"]
        assert levels[str(bl.LEVEL)]["timing_archive"] == "consistent"
        levels[str(bl.LEVEL)]["timing_archive"] = "not_supported"
        _reseal(
            verdict_dir,
            "records_sha256",
            bl.deposit_bytes(document["records"], [], document["sizing"]),
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 2  # the rate and joint_at_alpha

    def test_a_rule_constant_changed_in_the_echo_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        doc = _doc(verdict_dir)
        doc["result"]["rules"]["power_target"] = 0.75
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1

    def test_a_verdict_made_under_another_target_is_refused(
        self, verdict_dir: Path, config_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """§6.9.2's cell at 310 of 400 (77.5%) survives a target of 0.75 and not §9.4's 0.80: the
        verdict the driver composes under 0.75 echoes it and is refused under this code's."""
        read = br.validation_read(verdict_dir)
        records, _, _ = br.spec_records("passing")
        for reading in bl.READINGS:
            records[reading][bl.minimums_key(P)]["population"] = br.power_cell(
                "population_density", 310, P
            )
        with monkeypatch.context() as m:
            m.setattr(bl, "POWER_TARGET", 0.75)
            built = br.compose(records, br.spec_lock("passing", read))
        assert built[0]["result"]["rules"]["power_target"] == 0.75
        assert "§6.9.2" in built[0]["result"]["surviving_tests"]
        br.install(verdict_dir, built)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert _battery_refusals(verdict)

    def test_a_composition_swapped_and_resealed_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The lock's gate geometry recoded to one category of 30 events, the deposit resealed:
        §6.9.3 is underpowered on that composition, and the verdict's §6.9.3 survives."""
        path = _deposited(verdict_dir, "lock_sha256")
        lock = json.loads(path.read_bytes())
        swapped = br.spec_lock("composition", lock["mask_family"])
        lock["plan"]["geometries"] = swapped["plan"]["geometries"]
        _reseal(verdict_dir, "lock_sha256", (json.dumps(lock) + "\n").encode("utf-8"))
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert _battery_refusals(verdict)

    def test_a_composition_swapped_without_resealing_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The same swap written over the deposited lock, under its old name: the seal refuses it."""
        path = _deposited(verdict_dir, "lock_sha256")
        lock = json.loads(path.read_bytes())
        swapped = br.spec_lock("composition", lock["mask_family"])
        lock["plan"]["geometries"] = swapped["plan"]["geometries"]
        path.write_text(json.dumps(lock) + "\n")
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1

    @pytest.mark.parametrize("which", ["records_sha256", "lock_sha256"])
    def test_a_missing_deposit_file_is_refused(
        self, verdict_dir: Path, config_path: Path, which: str
    ) -> None:
        _deposited(verdict_dir, which).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1

    @pytest.mark.parametrize("deposit", [None, {"records_sha256": "../" + "0" * 61}])
    def test_a_verdict_naming_no_deposit_or_another_path_is_refused(
        self, verdict_dir: Path, config_path: Path, deposit: Any
    ) -> None:
        doc = _doc(verdict_dir)
        if deposit is None:
            del doc["result"]["deposit"]
        else:
            doc["result"]["deposit"] = {**doc["result"]["deposit"], **deposit}
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert _battery_refusals(verdict)


class TestTheValidationIsTheBatterys:
    """§9.4 records §6.9.9's validation as its own, and the battery's lock read it by its file's
    sha256: the gate refuses a directory whose validation is not that file. Mirror: the all-pass
    directory, whose battery was composed on its validation (``test_aggregator``'s fixture), and
    a failing validation with the battery composed on it (``TestTheOracleSets``)."""

    def test_another_passing_validation_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The same verdict, re-serialised: its records and ``passed`` the same, its bytes not."""
        path = verdict_dir / br.VALIDATION_FILE
        data = path.read_bytes()
        compact = json.dumps(json.loads(data)).encode("utf-8")
        assert compact != data
        path.write_bytes(compact)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1
        # Read as no verdict: its four tests demoted; §6.9.9 is the validation's own, which passes.
        four = ("§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4")
        assert verdict.demoted_tests == {t: (battery_test_key(t),) for t in four}

    def test_a_missing_validation_is_refused(self, verdict_dir: Path, config_path: Path) -> None:
        (verdict_dir / br.VALIDATION_FILE).unlink()
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1


class TestTheGateRunsDecide:
    def test_the_gate_s_re_derivation_calls_decide_itself_on_the_deposit(
        self, verdict_dir: Path, config_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No second copy of the rule: the gate reaches :func:`battery_lockin.decide`, and with it
        replaced by one that decides otherwise (§6.9.1 demoted), the verdict no longer re-derives."""
        seen: list[Any] = []
        real = bl.decide

        def spy(records: Any, **kwargs: Any) -> bl.Decision:
            seen.append(records)
            return real(records, **kwargs)

        monkeypatch.setattr(bl, "decide", spy)
        assert aggregate_verdicts(verdict_dir, config_path).lock_in_permitted
        deposited, _, _ = bl.read_deposit(verdict_dir, _doc(verdict_dir)["result"]["deposit"])
        assert seen == [deposited]

        def otherwise(records: Any, **kwargs: Any) -> bl.Decision:
            decision = real(records, **kwargs)
            assert decision.verdict is not None
            verdict = {**decision.verdict}
            verdict["outcomes"] = {**verdict["outcomes"], "§6.9.1": "demoted: by hand"}
            return bl.Decision(decision.owed, verdict)

        monkeypatch.setattr(bl, "decide", otherwise)
        assert not aggregate_verdicts(verdict_dir, config_path).lock_in_permitted


# ---------------------------------------------------------------------------
# The seeds, audited (review round 4, K1)
# ---------------------------------------------------------------------------


def _replan(
    verdict_dir: Path,
    *,
    seeds: dict[str, int] | None = None,
    plan_seed: int | None = None,
    manifest: dict[str, Any] | None = None,
    values: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Re-plan the all-pass battery with its lock's ``seeds`` or its central plan's ``seed``
    replaced, and compose it through the driver: a lock written by other code than the ``plan``
    step, which draws both from ``RNG_SEED``. Or planned at other (c, threshold, N, keep floor)
    ``values``, as the ``plan`` step plans it from verdicts re-made since. The records are the
    same, so it re-derives."""
    read = br.validation_read(verdict_dir)
    records = br.spec_records("passing")[0]
    lock = br.spec_lock("passing", {**read, "path": br.VALIDATION_FILE}, values)
    lock["seeds"] = {**lock["seeds"], **(seeds or {})}
    if plan_seed is not None:
        lock["plan"]["seed"] = plan_seed
    return br.install(verdict_dir, br.compose(records, lock), manifest=manifest)


#: The registered seeds, from the driver's stated construction (``TestTheSeedsAreTheRegisteredOnes``).
REGISTERED_SEEDS: dict[str, int] = {
    reading: int(np.random.SeedSequence(RNG_SEED, spawn_key=(stream,)).generate_state(1)[0])
    for reading, stream in (("central", 9_401), ("period", 9_402))
}

#: Each case's lock: an echoed seed changed (the config audit's), or the central plan's (the
#: re-derivation's, since the echo does not carry it).
OFF_SEED: dict[str, dict[str, Any]] = {
    "central": {"seeds": {"central": 1}},
    "period": {"seeds": {"period": 2}},
    "both": {"seeds": {"central": 1, "period": 2}, "plan_seed": 1},
    "plan": {"plan_seed": 1},
}


class TestTheSeedsAreTheRegisteredOnes:
    """§11: every calibration whose result the lock-in gate reads "draws its randomness from"
    ``RNG_SEED``, "and the lock-in gate audits the seed each verdict echoes". The battery had no
    row in the gate's audit table, its re-derivation compared no seed, and a battery re-planned at
    seeds 1 and 2 was permitted before and after K, its four values locked (review round 4, K1).

    Oracle: the seeds the driver's docstring states, ``SeedSequence(RNG_SEED, spawn_key=(9_401,))``'s
    first word for the central harness and the same at 9_402 for the period harness, computed here
    from ``RNG_SEED``. The two guards are told apart by the gate's typed fields: an echoed seed is
    the config audit's (``config_audit_passed``), the central plan's the re-derivation's, which
    reads the battery as unread and demotes its four tests. Mirror: the all-pass directory, planned
    at the registered seeds (``TestTampering.test_the_untouched_verdict_is_permitted``)."""

    def test_the_registered_seeds_are_the_driver_s(self) -> None:
        """The gate's seeds and the ``plan`` step's are typed in two places (the driver is the
        battery producer's file); both are the stated construction. They are the harnesses'
        seeds, not the readings': one period seed draws both halves (amendment 2026-12-09, first
        entry). Beside them the echo holds the form both harnesses compute the §5.1 feature in and
        the map's digest (amendment 2026-12-10, sixth entry, typed from its text)."""
        assert bl.REGISTERED_ECHO == {
            "seeds": REGISTERED_SEEDS,
            "feature_form": "polynomial",
            "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
        }
        assert {r: bl.lock_seed(r) for r in bl.LOCK_STREAMS} == REGISTERED_SEEDS
        driver = br.driver()
        assert {r: driver.lock_seed(r) for r in driver.STREAMS} == REGISTERED_SEEDS
        assert driver.STREAMS == bl.LOCK_STREAMS

    def test_the_all_pass_battery_was_planned_at_them(self, verdict_dir: Path) -> None:
        doc = _doc(verdict_dir)
        assert doc["result"]["config_echo"]["seeds"] == REGISTERED_SEEDS
        _, lock, _ = bl.read_deposit(verdict_dir, doc["result"]["deposit"])
        assert lock["plan"]["seed"] == REGISTERED_SEEDS["central"]

    @pytest.mark.parametrize("case", sorted(OFF_SEED))
    def test_a_battery_planned_at_other_seeds_is_refused(
        self, verdict_dir: Path, config_path: Path, case: str
    ) -> None:
        change = OFF_SEED[case]
        _replan(verdict_dir, **change)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        refusals = _battery_refusals(verdict)
        echoed, planned = "seeds" in change, "plan_seed" in change
        assert len(refusals) == echoed + planned
        assert verdict.config_audit_passed is not echoed
        assert len(verdict.config_audit_failures) == echoed
        assert all(BATTERY_ID in f for f in verdict.config_audit_failures)
        four = {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"}
        assert set(verdict.demoted_tests) == (four if planned else set())

    def test_a_battery_planned_at_other_seeds_is_refused_after_k(
        self,
        verdict_dir: Path,
        config_path: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """K's writer reads the battery's four values and not its seeds, so K's two files can be
        written from the re-planned battery; the gate after K reads them, and refuses."""
        _replan(verdict_dir, **OFF_SEED["both"])
        _aggregator_suite.stand_in_unbuilt_producers(monkeypatch)
        registered, record = _aggregator_suite._k_files(verdict_dir, tmp_path)
        verdict = aggregate_verdicts(verdict_dir, registered, lock_record=record)
        assert verdict.registered_audit_passed is True
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 2
        assert verdict.config_audit_passed is False


#: Each case's lock: one of the values §9.4 sizes the battery at, planned other than the all-pass
#: directory's, as the ``plan`` step plans it from an event-set or period-floors verdict re-made
#: since: the 4e-4 threshold and 2e-6 keep floor the fixture's lock carried until review round 4's
#: I1, and a c and an N_cal, which K's writer held and the gate did not.
OFF_REFERENCE: dict[str, dict[str, Any]] = {
    "threshold": {"threshold": 4e-4},
    "keep_floor": {"keep_floor": 2e-6},
    # Each period half is sized to its own floor (amendment 2026-12-09, first entry).
    "flip_floor": {"flip_floor": 2e-6},
    "c_phi": {"c_phi": 1.0},
    "n_cal": {"n_cal": 31},
}


def _registered_reference(directory: Path) -> dict[str, Any]:
    """The values K takes from ``directory`` that §9.4 sizes the battery to, by the battery
    echo's names, read from the verdicts they come from."""
    event_set = json.loads((directory / "event_set.json").read_text())["result"]
    floors = json.loads((directory / "period_floors.json").read_text())["result"]
    return {
        "c_phi": event_set["selection"]["selected_c"],
        "threshold": event_set["threshold"]["median_mmd"],
        "n_cal": event_set["config_echo"]["n_eggs"],
        "keep_floor": floors["floors"]["period_keep"],
        "flip_floor": floors["floors"]["period_flip"],
    }


class TestTheBatteryIsSizedAtKsReference:
    """§9.4: each injection is "calibrated to the §9.2 reference (… the numeric value is locked at
    §9-time)", the central cells sized to the §9.2 threshold at the selected c and N_cal, the
    period half to the keep floor. The battery's lock plan reads those values from the event-set
    and period-floors verdicts it is given as files, and nothing held them to the ones in the
    directory K is composed from: on the all-pass directory, whose battery was planned at 4e-4 and
    2e-6, the K step registered 2.5866e-4 and 4.53e-6 beside the battery's four values, and the
    gate permitted it (review round 4, I1). §6.8.6's validation is held to the threshold and c
    exactly; the battery now is too.

    Oracle: the values K registers, read from the event-set and period-floors verdicts of the
    directory (``effect_threshold``, ``c_phi``, ``geometry.n_cal``, ``floors.period_keep``). The
    re-planned battery re-derives from its deposit, so the refusal is this check's alone. Mirror:
    the all-pass directory's battery, sized at them, permitted
    (``TestTampering.test_the_untouched_verdict_is_permitted``)."""

    def test_the_all_pass_battery_was_sized_at_them(self, verdict_dir: Path) -> None:
        echo = _doc(verdict_dir)["result"]["config_echo"]
        reference = _registered_reference(verdict_dir)
        assert {name: echo[name] for name in reference} == reference
        assert all(OFF_REFERENCE[name][name] != reference[name] for name in reference)

    @pytest.mark.parametrize("field", sorted(OFF_REFERENCE))
    def test_a_battery_sized_at_another_reference_is_refused(
        self, verdict_dir: Path, config_path: Path, field: str
    ) -> None:
        _replan(verdict_dir, values=OFF_REFERENCE[field])
        echo = _doc(verdict_dir)["result"]["config_echo"]
        assert echo[field] == OFF_REFERENCE[field][field]
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1
        assert set(verdict.demoted_tests) == {"§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4"}
        assert verdict.config_audit_passed is True  # not the seeds' audit: this check's alone


def _install_passing(
    verdict_dir: Path,
    records: bl.Records | None = None,
    sized: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """The all-pass battery, or ``records`` and ``sized`` in its place, composed through the
    driver on the directory's validation and installed: the envelope written."""
    held = br.spec_records("passing")[0] if records is None else records
    mask_family = {"path": br.VALIDATION_FILE, **br.validation_read(verdict_dir)}
    return br.install(verdict_dir, br.compose(held, br.spec_lock("passing", mask_family), sized))


#: The central outage null at 0.01, where §6.9.4 is planted to read consistent with no rule
#: naming a mechanism (review round 10, K2).
OUTAGE = "missing_null_outage~r0.01"
#: The plain null's replicates on each reading where §6.9.4 is planted to read consistent with no
#: rule naming a mechanism (delta round, PA-K1): the central one's 10 inside its first 250 and 40
#: past it, 7 and 11 on the halves.
PLAIN: dict[str, tuple[int, ...]] = {
    "central": (*range(200, 210), *range(300, 340)),
    "period_keep": tuple(range(7)),
    "period_flip": tuple(range(11)),
}


class TestTheVerdictStatesWhatSection94Records:
    """Review round 10. Oracles: §9.4 (amendment 2026-12-09, tenth entry), "§6.9.4's own rejection
    rate on each of the seven is reported", where it read "on the six" (amendment 2026-11-22,
    second entry; K2, and the delta round's PA-K1 of 2026-12-11 for the plain null); §9.4, "A
    mechanism that cannot bring it there within its search range (Appendix A) is recorded as
    unreachable … and the record states that the mechanism could not produce the headline effect
    on its own" (K4); the Lock-in clause's tie of a verdict to the code it ran, which for the
    battery is the code that drew its replicates (I2). Counts are planted by hand; each case runs
    through the gate, and each edit by hand is refused, the mirror being the composed verdict,
    permitted."""

    @staticmethod
    def _planted() -> bl.Records:
        """The all-pass records, §6.9.4 consistent in the outage null's first 40 of 250 and
        §6.9.2 underpowered there, so §7.7's rule 1 names no mechanism in them (K2's repro)."""
        records = br.spec_records("passing")[0]
        for r in records["central"][bl.minimums_key(P)][OUTAGE][:40]:
            r["levels"][str(bl.LEVEL)]["timing_archive"] = "consistent"
            r["levels"][str(bl.LEVEL)]["population_density"] = "underpowered"
        return records

    @staticmethod
    def _quiet(row: dict[str, Any], level: float) -> None:
        """§6.9.4 consistent in ``row`` at ``level`` with §6.9.2 underpowered, so §7.7's rule 1
        names no mechanism there (K2's repro): §6.9.4's own rejection, no false positive."""
        row["levels"][str(level)]["timing_archive"] = "consistent"
        row["levels"][str(level)]["population_density"] = "underpowered"

    def _planted_plain(
        self,
        records: br.Records,
        minimums: dict[str, int],
        level: float,
        planted: dict[str, tuple[int, ...]],
    ) -> None:
        """The plain null's own rejections, by hand, on every reading at ``minimums``: at ``level``
        §6.9.4 rejects where no rule names a mechanism, in the replicates ``planted`` lists. A
        plain null of 250 is drawn on to 300, its last 50 rejecting too, so a count over more
        than the 250 the null's rate is read at shows."""
        for reading, replicates in planted.items():
            rows = records[reading][bl.minimums_key(minimums)]["null"]
            if len(rows) == bl.NULL_STAGES[0]:
                rows.extend(br.null_rows((), minimums, n=300)[len(rows) :])
                replicates = (*replicates, *range(250, 300))
            for r in replicates:
                self._quiet(rows[r], level)

    def test_each_missing_data_null_reports_section_6_9_4_s_own_rejections(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        records = self._planted()
        doc = _install_passing(verdict_dir, records)
        nulls = doc["result"]["joint_at_alpha"]["nulls"]
        entry = nulls["central"][OUTAGE]
        # The rule names no mechanism in any of the 250; §6.9.4 itself rejects in 40 of them.
        assert (entry["count"], entry["n"]) == (0, 250)
        assert entry["timing_archive"] == {"count": 40, "n": 250, "rate": 40 / 250}
        for reading in bl.READINGS:
            for cell in bl.NULL_CELLS[1:]:
                rows = records[reading][bl.minimums_key(P)][cell][: nulls[reading][cell]["n"]]
                own = sum(
                    r["levels"][str(bl.LEVEL)]["timing_archive"] == "consistent" for r in rows
                )
                assert nulls[reading][cell]["timing_archive"]["count"] == own
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        doc["result"]["joint_at_alpha"]["nulls"]["central"][OUTAGE]["timing_archive"]["count"] = 0
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted and _battery_refusals(verdict)

    def test_the_plain_null_reports_section_6_9_4_s_own_rejections_on_every_reading(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The plain null carries the background since the tenth entry, so §6.9.4 runs there and
        its rate is the seventh (delta round, PA-K1). Read on the replicates the null's rate is
        read at: the central one's 2,000, its 156 named and the 50 planted at 200-209 and
        300-339, 206; each half's 250, not the 300 drawn. The unthinned twins (``br.compose``
        copies each reading's rows to its twin) read each null's first 250: 156 + 10 = 166 on the
        central one. The null's own count is unmoved: §6.9.4's planted rejections name nothing."""
        records = br.spec_records("passing")[0]
        self._planted_plain(records, P, bl.LEVEL, PLAIN)
        doc = _install_passing(verdict_dir, records)
        gate = doc["result"]["joint_at_alpha"]["nulls"]
        unthinned = doc["result"]["unthinned"]["joint_at_alpha"]["nulls"]
        stated = {
            # reading: (count, n, §6.9.4's own at n), (its unthinned own at 250)
            "central": ((156, 2_000, 206), 166),
            "period_keep": ((0, 250, 7), 7),
            "period_flip": ((0, 250, 11), 11),
        }
        for reading, ((count, n, own), twin) in stated.items():
            entry = gate[reading]["null"]
            assert (entry["count"], entry["n"]) == (count, n), reading
            assert entry["timing_archive"] == {"count": own, "n": n, "rate": own / n}, reading
            assert unthinned[reading]["null"]["timing_archive"] == {
                "count": twin,
                "n": 250,
                "rate": twin / 250,
            }, reading
        assert doc["result"]["joint_false_positive_rate"] == 156 / 2_000
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        # The plain null's own count edited by hand, in the gate's report and in the unthinned.
        for unthinned_report in (False, True):
            edited = json.loads(json.dumps(doc))
            result = edited["result"]["unthinned"] if unthinned_report else edited["result"]
            result["joint_at_alpha"]["nulls"]["period_flip"]["null"]["timing_archive"]["count"] = 0
            _put(verdict_dir, edited)
            verdict = aggregate_verdicts(verdict_dir, config_path)
            assert not verdict.lock_in_permitted and _battery_refusals(verdict)

    def test_under_the_fallback_the_plain_null_reports_it_at_the_fallback_s_level(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The fallback set: at α the central plain null names a mechanism in 300 of 2,000, each by
        §6.9.4, so its own is 300 of 2,000; under the fallback the nulls are read at R3 and 0.0125,
        where §6.9.4 is planted to reject, naming nothing, in 5, 7 and 11 of each plain null's
        250 (each drawn on to 300). The gate's and the unthinned twins' read the same 250."""
        own = {"central": 5, "period_keep": 7, "period_flip": 11}
        records = br.spec_records("fallback")[0]
        planted = {reading: tuple(range(k)) for reading, k in own.items()}
        self._planted_plain(records, br.R3, bl.FALLBACK_LEVEL, planted)
        doc = _install_passing(verdict_dir, records)
        result = doc["result"]
        assert result["fallback_adopted"] is True
        at_alpha = result["joint_at_alpha"]["nulls"]
        assert at_alpha["central"]["null"]["timing_archive"] == {
            "count": 300,
            "n": 2_000,
            "rate": 300 / 2_000,
        }
        for reading in ("period_keep", "period_flip"):
            assert at_alpha[reading]["null"]["timing_archive"] == {
                "count": 0,
                "n": 250,
                "rate": 0.0,
            }
        for joint in (result["joint_under_fallback"], result["unthinned"]["joint_under_fallback"]):
            assert (joint["level"], joint["minimums"], joint["rate"]) == (0.0125, br.R3, 0.0)
            for reading, k in own.items():
                entry = joint["nulls"][reading]["null"]
                assert (entry["count"], entry["n"]) == (0, 250), reading
                assert entry["timing_archive"] == {"count": k, "n": 250, "rate": k / 250}, reading
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons

    def test_an_unreachable_mechanism_is_stated_as_unreachable(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        sized = br.sizing({("period_flip", "population"): bl.UNREACHABLE})
        doc = _install_passing(verdict_dir, sized=sized)
        result = doc["result"]
        assert result["sizing"]["period_flip"]["population"] == {
            "status": "unreachable",
            "magnitude": 1.0,
        }
        assert all(
            entry["status"] == "sized"
            for reading, cells in result["sizing"].items()
            for cell, entry in cells.items()
            if (reading, cell) != ("period_flip", "population")
        )
        (statement,) = result["unreachable"]
        assert statement.startswith("period_flip population: unreachable")
        assert "could not produce the headline effect on its own" in statement
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        doc["result"]["unreachable"] = []
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted and _battery_refusals(verdict)

    def test_a_final_kappa_of_exactly_three_fifths_keeps_section_6_9_3(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """I4, through the lock the ``plan`` step writes: κ = 3/5 recorded as ``kappa`` 0.6 and
        ``kappa_exact`` "3/5". §10 demotes on κ < 0.6, and 3/5 is not below it; the float 0.6 read
        as a fraction is, so a decision on ``kappa`` would demote it."""
        mask_family = {"path": br.VALIDATION_FILE, **br.validation_read(verdict_dir)}
        lock = br.lock(mask_family=mask_family, kappa=Fraction(3, 5))
        assert (lock["kappa"], lock["kappa_exact"]) == (0.6, "3/5")
        doc = br.install(verdict_dir, br.compose(br.spec_records("passing")[0], lock))
        assert doc["result"]["outcomes"]["§6.9.3"] == "survives"
        assert (
            doc["result"]["kappa_exact"] == "3/5" and "§6.9.3" in doc["result"]["surviving_tests"]
        )
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons

    def test_the_outage_arm_s_central_top_is_stated_beside_its_sizing(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """Amendment 2026-12-09, eleventh entry: "The lock record carries the top and each rung's
        two medians, beside the sizing." Composed, the gate permits it; the top edited by hand is
        refused."""
        doc = _install_passing(verdict_dir)
        stated = doc["result"]["sizing"]["central"]["missing_outage"]
        top = br.outage_top()
        assert stated == {
            "status": "sized",
            "magnitude": top["top"],
            "outage_top": {k: top[k] for k in ("top", "background_median", "rungs")},
        }
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert verdict.lock_in_permitted, verdict.lock_in_failure_reasons
        stated["outage_top"]["top"] = 0.008
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted and _battery_refusals(verdict)

    @pytest.mark.parametrize("case", ["no top", "sized above it", "drawn at another commit"])
    def test_an_outage_sizing_outside_its_computed_range_is_refused_at_compose(
        self, verdict_dir: Path, case: str
    ) -> None:
        sized = br.sizing()
        entry = sized["central"]["missing_outage"]
        if case == "no top":
            del entry["outage_top"]
        elif case == "sized above it":
            entry["magnitude"] = 2 * entry["outage_top"]["top"]
        else:
            entry["outage_top"]["commit"] = "feedface"
        with pytest.raises(ValueError):
            _install_passing(verdict_dir, sized=sized)

    def test_a_mechanism_with_no_sizing_is_refused_at_compose(self, verdict_dir: Path) -> None:
        sized = br.sizing()
        del sized["central"]["family:Orion"]
        with pytest.raises(ValueError):
            _install_passing(verdict_dir, sized=sized)

    @pytest.mark.parametrize("where", ["a replicate", "a sizing"])
    def test_replicates_drawn_at_two_commits_are_refused_at_compose(
        self, verdict_dir: Path, where: str
    ) -> None:
        records = br.spec_records("passing")[0]
        sized = br.sizing()
        if where == "a replicate":
            records["period_flip"][bl.minimums_key(P)]["null"][7]["commit"] = "feedface"
        else:
            sized["period_flip"]["population"]["commit"] = "feedface"
        with pytest.raises(ValueError):
            _install_passing(verdict_dir, records, sized)

    def test_a_verdict_composed_at_another_commit_than_its_replicates_is_refused(
        self, verdict_dir: Path, config_path: Path
    ) -> None:
        """The verdict's ``git_commit``, whose import manifest the tie holds to R, must be the one
        its replicates were drawn at; the deposit names that one on every row."""
        doc = _doc(verdict_dir)
        assert doc["result"]["records_commit"] == doc["git_commit"] == br.COMMIT
        doc["git_commit"] = "feedface"
        _put(verdict_dir, doc)
        verdict = aggregate_verdicts(verdict_dir, config_path)
        assert not verdict.lock_in_permitted
        assert len(_battery_refusals(verdict)) == 1
