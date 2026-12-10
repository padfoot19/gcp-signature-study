"""§7.8-D2's era freeze: the merge plan from placements, the freeze record, and Phase 3's admission.

Oracles:

- **the merge rule itself:** :func:`merge_plan` with every group's baseline floor known is
  :func:`gcpsig.controls.runners.era_check.merge_small_epochs` on the same table, and the groups it
  reports owed are the ones that rule asks about, in its order, worked by hand here;
- **the freeze's own content:** a record read back is the record written, and a record whose merged
  epochs are not its plan's, or that misses a placement digest, is refused;
- **the decision's re-derivation:** a verdict whose decision is not the one its own p-values give,
  computed again by :func:`era_check_verdict`, is refused, as is each other way it can fail to be
  the registered check's verdict on the committed freeze (one cell each);
- **§6.8.2's placement and the amendment's words** for a group's placement: every moved date in the
  group's span, every baseline in the whole pool, and the record a placement is written as reads
  back as the same contrast.
"""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from gcpsig.controls import era_freeze as ef
from gcpsig.controls.runners.era_check import MergedEpoch, merge_small_epochs
from gcpsig.eventset.epochs import RosterEpochs
from tests.controls import era_records as er

HEAD = "c" * 40
COUNTS = [("e00", 5), ("e01", 1), ("e02", 4)]


def _placed(table: dict[tuple[str, ...], int]) -> ef.Placed:
    return table.get


class TestTheMergePlan:
    def test_with_every_floor_known_it_is_the_merge_rule(self) -> None:
        table = {("e00",): 30, ("e02",): 1, ("e00", "e01"): 40, ("e00", "e01", "e02"): 60}
        want = merge_small_epochs(COUNTS, smallest_baselines=lambda g: table[g])
        assert ef.merge_plan(COUNTS, _placed(table)) == want
        assert want == (MergedEpoch(("e00", "e01", "e02"), 10),)
        assert ef.pending_groups(COUNTS, _placed(table)) == ()

    def test_first_every_lone_epoch_the_rule_will_ask_about(self) -> None:
        """e01 has one event, so the rule merges it without asking; e00 and e02 are asked."""
        assert ef.pending_groups(COUNTS, _placed({})) == (("e00",), ("e02",))

    def test_then_the_merged_group_the_rule_asks_about_next(self) -> None:
        """e00 passes; e01 is too small and joins e00; the rule asks about e00+e01 next."""
        table: dict[tuple[str, ...], int] = {("e00",): 30, ("e02",): 30}
        assert ef.pending_groups(COUNTS, _placed(table)) == (("e00", "e01"),)
        with pytest.raises(ef.PendingGroupsError) as owed:
            ef.merge_plan(COUNTS, _placed(table))
        assert owed.value.groups == (("e00", "e01"),)

    def test_a_merged_group_is_owed_alone_while_a_lone_epoch_waits(self) -> None:
        """e00 placed and passing, e01 joins it before e02 is reached: the rule's next question
        is e00+e01, and only that group is owed; e02 is asked after it."""
        assert ef.pending_groups(COUNTS, _placed({("e00",): 30})) == (("e00", "e01"),)
        then = {("e00",): 30, ("e00", "e01"): 40}
        assert ef.pending_groups(COUNTS, _placed(then)) == (("e02",),)

    def test_a_lone_epoch_already_placed_is_not_owed_again(self) -> None:
        counts = [("e00", 5), ("e01", 4), ("e02", 4)]
        assert ef.pending_groups(counts, _placed({("e01",): 30})) == (("e00",), ("e02",))

    def test_a_floor_too_small_to_test_merges(self) -> None:
        """e02's sets have one matched baseline: below two, it joins e00+e01."""
        table = {("e00",): 30, ("e02",): 1, ("e00", "e01"): 40}
        assert ef.pending_groups(COUNTS, _placed(table)) == (("e00", "e01", "e02"),)


class TestTheFreezeRecord:
    def test_it_reads_back_as_written(self) -> None:
        data = er.freeze_bytes()
        freeze = ef.read_freeze(data)
        assert freeze.plan == er.PLAN
        assert freeze.calendar == er.CALENDAR
        assert freeze.merged == er.CALENDAR.merged([m.members for m in er.PLAN])
        assert freeze.doc["epoch_count"] == er.EPOCH_COUNT
        assert ef.freeze_bytes(freeze.doc) == data

    def _tampered(self, change: Any) -> bytes:
        doc = er.freeze_doc()
        change(doc)
        return ef.freeze_bytes(doc)

    @pytest.mark.parametrize(
        "change",
        [
            lambda d: d.update(schema=2),
            lambda d: d.pop("plan"),
            lambda d: d["placements"].pop("e00"),
            lambda d: d.update(merged_epochs=er.CALENDAR.as_record()),
        ],
        ids=["schema", "no-plan", "no-placement-digest", "merged-not-the-plan-s"],
    )
    def test_a_record_that_is_not_whole_is_refused(self, change: Any) -> None:
        with pytest.raises(ValueError):
            ef.read_freeze(self._tampered(change))


def _envelope(tmp_path: Path, data: bytes, **kw: Any) -> dict[str, Any]:
    path = er.write_era_verdict(tmp_path / "era_check.json", data, git_commit=HEAD, **kw)
    doc: dict[str, Any] = json.loads(path.read_text())
    return doc


class TestTheVerdictIsReDerived:
    def test_a_faithful_verdict_has_no_failure(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        assert ef.era_verdict_failures(_envelope(tmp_path, data), ef.read_freeze(data)) == []

    def _fails(self, envelope: dict[str, Any], data: bytes) -> None:
        assert ef.era_verdict_failures(envelope, ef.read_freeze(data)) != []

    def test_a_flipped_decision(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["adopt_era_augmented_match"] = True
        self._fails(env, data)

    def test_p_values_that_do_not_give_the_decision(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["epochs"][0]["p_values"] = [1e-4] * 200
        self._fails(env, data)

    def test_failing_epochs_that_are_not_the_p_values(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data, failing=("e00",))
        env["result"]["check"]["failing_epochs"] = ["e01+e02"]
        self._fails(env, data)

    def test_a_dry_run_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        self._fails(_envelope(tmp_path, data, kind=ef.STAND_IN), data)

    def test_another_freeze_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        other = er.freeze_bytes(parquet={"x.parquet": "9" * 64})
        self._fails(_envelope(tmp_path, other), data)

    def test_an_unregistered_one(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["result"]["check"]["registered"] = False
        self._fails(env, data)

    def test_a_faithful_verdict_below_the_floors(self, tmp_path: Path) -> None:
        """Fifty replicates an epoch, composed with a reason: the decision is the one its p-values
        give and it records itself unregistered, consistently, so only the registered check
        refuses it."""
        data = er.freeze_bytes()
        plan = ef.read_freeze(data).plan
        env = _envelope(
            tmp_path,
            data,
            p_values=er.era_p_values(plan, n=50),
            exploratory_reason="a sub-floor verdict",
        )
        assert env["result"]["check"]["registered"] is False
        self._fails(env, data)

    def test_another_control_s(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        env["control_id"] = "§6.8.2"
        self._fails(env, data)

    def test_a_config_echo_that_cannot_be_read(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        env = _envelope(tmp_path, data)
        del env["result"]["check"]["config_echo"]["B"]
        self._fails(env, data)


class TestAdmission:
    """:func:`admit_era_verdict`, the library half of the era check's hold (the driver's half is
    ``tests/supervised/phase3/test_era_hold.py``)."""

    def _admit(
        self, tmp_path: Path, verdict: Path | None, data: bytes, **kw: Any
    ) -> ef.EraDecision:
        args: dict[str, Any] = {
            "freeze_bytes_committed": data,
            "git_head": HEAD,
            "processed_dir": tmp_path / "processed",
            "c_phi": 0.5,
            "epoch_count": er.EPOCH_COUNT,
        }
        return ef.admit_era_verdict(verdict, **{**args, **kw})

    def test_a_passing_verdict_releases_without_the_era_match(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        decision = self._admit(tmp_path, path, data)
        assert decision.adopted is False and decision.epochs is None
        assert decision.record["freeze_sha256"] == ef.read_freeze(data).sha256

    def test_a_failing_verdict_releases_with_the_merged_epochs(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD, failing=("e00",))
        decision = self._admit(tmp_path, path, data)
        assert decision.adopted is True
        assert decision.epochs == RosterEpochs(
            labels=("e00", "e01+e02"),
            starts=(date(2000, 1, 1), date(2005, 1, 1)),
            last_day=date(2015, 12, 31),
        )
        assert decision.record["failing_epochs"] == ["e00"]

    @pytest.mark.parametrize(
        "cell",
        [
            "none",
            "absent",
            "other-commit",
            "dry-freeze",
            "archive",
            "c",
            "E",
            "unreadable-freeze",
            "not-json",
        ],
    )
    def test_each_failure_holds_the_run(self, tmp_path: Path, cell: str) -> None:
        data = er.freeze_bytes()
        path: Path | None = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        kw: dict[str, Any] = {}
        if cell == "none":
            path = None
        elif cell == "absent":
            path = tmp_path / "nothing.json"
        elif cell == "other-commit":
            kw["git_head"] = "d" * 40
        elif cell == "dry-freeze":
            kw["freeze_bytes_committed"] = er.freeze_bytes(kind=ef.STAND_IN)
            path = er.write_era_verdict(
                tmp_path / "w.json", kw["freeze_bytes_committed"], git_commit=HEAD
            )
        elif cell == "archive":
            (tmp_path / "processed").mkdir()
            (tmp_path / "processed" / "2001.parquet").write_bytes(b"not the frozen archive")
        elif cell == "c":
            kw["c_phi"] = 1.0
        elif cell == "E":
            kw["epoch_count"] = er.EPOCH_COUNT + 1
        elif cell == "unreadable-freeze":
            kw["freeze_bytes_committed"] = b"{not json"
        elif cell == "not-json":
            assert path is not None
            path.write_text("[1, 2]")
        with pytest.raises(ef.EraCheckHoldError):
            self._admit(tmp_path, path, kw.pop("freeze_bytes_committed", data), **kw)

    def test_the_mirror_releases(self, tmp_path: Path) -> None:
        """Each cell's mirror: the same verdict with nothing changed is let through."""
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD)
        assert self._admit(tmp_path, path, data).adopted is False


class TestERateIsReportedAndDecidesNothing:
    """The verdict carries E′ and a clean archive's adoption probability at it, the pair §7.8-D2
    reports (amendment 2026-12-08, seventh entry), and the rate decides nothing: the decision the
    era hold releases a run on is the same whatever rate the verdict carries, or none. Oracle: the
    amendment's formula 1 − (1 − 0.0924)^E′, written out here; this freeze is cut at E = 3 and
    merged to E′ = 2, so a rate at E is told from the rate at E′."""

    def _admit(self, tmp_path: Path, path: Path, data: bytes) -> ef.EraDecision:
        return ef.admit_era_verdict(
            path,
            freeze_bytes_committed=data,
            git_head=HEAD,
            processed_dir=tmp_path / "processed",
            c_phi=0.5,
            epoch_count=er.EPOCH_COUNT,
        )

    def test_the_verdict_carries_e_prime_and_its_rate(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        result = _envelope(tmp_path, data)["result"]
        assert er.EPOCH_COUNT == 3 and len(er.PLAN) == 2
        assert result["merged_epoch_count"] == 2
        assert result["clean_adoption_rate"] == pytest.approx(1 - (1 - 0.0924) ** 2, rel=1e-12)

    def test_the_rate_is_derived_never_passed(self) -> None:
        """A run cannot record a rate for another count: the field is not an argument."""
        with pytest.raises(TypeError):
            ef.EraCheckRun(  # type: ignore[call-arg]
                kind=ef.REAL,
                freeze_sha256="0" * 64,
                check=None,  # type: ignore[arg-type]
                audit={},
                merged_epoch_count=2,
                clean_adoption_rate=0.5,
            )

    @pytest.mark.parametrize("rate", [0.0, 0.5, 1.0, "not a rate", "absent"])
    @pytest.mark.parametrize("failing", [(), ("e00",)], ids=["not_adopted", "adopted"])
    def test_the_decision_is_the_same_whatever_rate_it_carries(
        self, tmp_path: Path, failing: tuple[str, ...], rate: object
    ) -> None:
        data = er.freeze_bytes()
        path = er.write_era_verdict(tmp_path / "v.json", data, git_commit=HEAD, failing=failing)
        before = self._admit(tmp_path, path, data)
        envelope = json.loads(path.read_text())
        if rate == "absent":
            del envelope["result"]["clean_adoption_rate"]
        else:
            envelope["result"]["clean_adoption_rate"] = rate
        path.write_text(json.dumps(envelope))
        assert ef.era_verdict_failures(envelope, ef.read_freeze(data)) == []
        after = self._admit(tmp_path, path, data)
        assert after.adopted is before.adopted is bool(failing)
        assert after.epochs == before.epochs
        unchanged = [k for k in before.record if k != "sha256"]
        assert {k: after.record[k] for k in unchanged} == {k: before.record[k] for k in unchanged}
        assert after.record["sha256"] != before.record["sha256"]  # the file did change


class TestOneDecisionForPhases3And5:
    """:func:`era_record_failures`, the composer's check that Phase 3's and Phase 5's records took
    one era decision (amendment 2026-12-06, fourth entry; the composer's half is
    ``tests/supervised/test_main_set_outcome.py``). Oracle: the records :func:`admit_era_verdict`
    writes, one per verdict, here on one freeze and two verdicts that differ by their decision."""

    def _record(self, tmp_path: Path, name: str, data: bytes, **kw: Any) -> dict[str, Any]:
        path = er.write_era_verdict(tmp_path / name, data, git_commit=HEAD, **kw)
        return dict(
            ef.admit_era_verdict(
                path,
                freeze_bytes_committed=data,
                git_head=HEAD,
                processed_dir=tmp_path / "processed",
                c_phi=0.5,
                epoch_count=er.EPOCH_COUNT,
            ).record
        )

    def test_one_verdict_read_by_both_agrees_whatever_its_path(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        record = self._record(tmp_path, "a.json", data, failing=("e00",))
        assert ef.era_record_failures(record, {**record, "path": "/elsewhere/era.json"}) == []
        assert ef.era_record_failures(None, None) == []

    def test_another_verdict_freeze_or_decision_is_refused(self, tmp_path: Path) -> None:
        data = er.freeze_bytes()
        adopts = self._record(tmp_path, "a.json", data, failing=("e00",))
        passes = self._record(tmp_path, "b.json", data)
        assert ef.era_record_failures(adopts, passes)
        assert ef.era_record_failures(adopts, {**adopts, "freeze_sha256": "e" * 64})
        assert ef.era_record_failures(adopts, {**adopts, "sha256": "b" * 64})

    @pytest.mark.parametrize("field", ef.ERA_RECORD_FIELDS)
    def test_a_record_without_a_field_or_with_none_is_refused(
        self, tmp_path: Path, field: str
    ) -> None:
        record = self._record(tmp_path, "a.json", er.freeze_bytes())
        short = {k: v for k, v in record.items() if k != field}
        assert ef.era_record_failures(record, short) and ef.era_record_failures(short, record)
        assert ef.era_record_failures(record, None) and ef.era_record_failures(None, record)


class TestTheCommittedFreeze:
    def test_head_without_one_is_not_found(self, tmp_path: Path) -> None:
        import subprocess

        subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, timeout=60)
        with pytest.raises(FileNotFoundError):
            ef.committed_freeze(tmp_path)


class TestGroups:
    def test_a_group_s_span_and_events(self) -> None:
        planned = ef.main_set_plan(er.small_registry())
        cal = RosterEpochs(
            labels=("e00", "e01", "e02"),
            starts=(er.SMALL_FIRST, date(2001, 3, 1), date(2001, 5, 1)),
            last_day=er.SMALL_LAST,
        )
        assert ef.group_span(cal, ("e01", "e02")) == (date(2001, 3, 1), er.SMALL_LAST)
        by_epoch = ef.events_by_epoch(planned, cal)
        assert {k: [w.event_id for w in v] for k, v in by_epoch.items()} == {
            "e00": [1, 2, 3],
            "e01": [4, 5],
            "e02": [6, 7, 8],
        }
        assert [w.event_id for w in ef.group_events(planned, cal, ("e01", "e02"))] == [
            4,
            5,
            6,
            7,
            8,
        ]
        for members in (("e00", "e02"), ("e01", "e00"), ()):
            with pytest.raises(ValueError):
                ef.group_span(cal, members)

    def test_seeds_differ_by_group_and_replicate(self) -> None:
        states = {
            tuple(ef.placement_seed(g, r).generate_state(2))
            for g in ("e00", "e01", "e00+e01")
            for r in range(20)
        }
        assert len(states) == 60


class TestAGroupsPlacement:
    def test_dates_in_the_group_baselines_in_the_pool_and_the_record_reads_back(self) -> None:
        registry = er.small_registry()
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(
            labels=("e00", "e01"), starts=(er.SMALL_FIRST, date(2001, 4, 1)), last_day=er.SMALL_LAST
        )
        index = er.full_index()
        outside = 0
        for r in range(3):
            placement = ef.draw_group_placement(
                registry,
                planned,
                cal,
                ("e00",),
                index=index,
                pool=(er.SMALL_FIRST, er.SMALL_LAST),
                replicate=r,
            )
            record = ef.placement_record(("e00",), r, placement)
            assert record["group"] == "e00" and record["replicate"] == r
            contrast = ef.placement_contrast(record)
            assert [w for w, _ in contrast] == [e.t_window for e in placement.events]
            assert [m for _, m in contrast] == list(placement.test_a)
            assert ef.set_baselines(record) == sum(len(m.baselines) for m in placement.test_a)
            for window, match in contrast:
                assert er.SMALL_FIRST <= window.t_start.date() < date(2001, 4, 1)
                for b in match.baselines:
                    assert er.SMALL_FIRST <= b.date() <= er.SMALL_LAST
                    outside += b.date() >= date(2001, 4, 1)
            assert json.loads(json.dumps(record)) == record
        assert outside > 0  # the pool reaches past the group: baselines are found there

        # A record frozen before item 20 (a) carries no capacities: it reads back with none, and
        # the rest of each match as written. Mirror: the record above read them back (equality).
        capacities = (
            "pool_capacity",
            "pool_capacity_without_coverage",
            "pool_capacity_without_share",
            "exact_pool_capacity",
        )
        assert all(m.pool_capacity is not None for m in placement.test_a)
        older = json.loads(json.dumps(record))
        for doc in older["test_a"]:
            for key in capacities:
                del doc[key]
        for (_, read), drawn in zip(ef.placement_contrast(older), placement.test_a, strict=True):
            assert all(getattr(read, key) is None for key in capacities)
            assert read == dataclasses.replace(
                drawn,
                pool_capacity=None,
                pool_capacity_without_coverage=None,
                pool_capacity_without_share=None,
                exact_pool_capacity=None,
            )

    def test_the_same_replicate_draws_the_same_placement(self) -> None:
        registry = er.small_registry()
        planned = ef.main_set_plan(registry)
        cal = RosterEpochs(labels=("e00",), starts=(er.SMALL_FIRST,), last_day=er.SMALL_LAST)
        draw = [
            ef.placement_record(
                ("e00",),
                1,
                ef.draw_group_placement(
                    registry,
                    planned,
                    cal,
                    ("e00",),
                    index=er.full_index(),
                    pool=(er.SMALL_FIRST, er.SMALL_LAST),
                    replicate=1,
                ),
            )
            for _ in range(2)
        ]
        assert draw[0] == draw[1]

    def test_the_group_digest_is_order_sensitive(self) -> None:
        assert ef.group_digest([b"a", b"b"]) != ef.group_digest([b"b", b"a"])
