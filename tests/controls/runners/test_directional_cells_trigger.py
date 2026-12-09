"""§7.6's directional cells re-run at lock-in for §10's Test B trigger: the runner and its verdict.

Oracles, by part:

- **The cells and the construction**: the verification's plan as its own docstring lists the
  directional cells and as its job's guard pins its seed and count (``(SEED, N_SIM) ==
  (2026091703, 200)``); the event count §6.8.7's M = 465 with ten baselines an event (amendment
  2026-11-30, third entry; the owner's decision of 2026-12-03 moved the cells' lock-in run from the
  recorded verification's 450 / 4,500); Appendix A's B = 10,000; §7.6's c = 0.5 "whatever c §9.1
  locks". §10 (amendment 2026-11-14, third entry): "each directional cell".
- **The seeds**: §11 (amendment 2026-10-08) and amendment 2026-10-21: the root is ``RNG_SEED`` and
  a stream no dated measurement drew; the dated verification's root, computed by its own function,
  is compared against every replicate's.
- **A replicate**: the verification's own record on the same draws (``measure_replicate`` with the
  same seed): its p-values exactly, and production Test B's shares to a relative 1e-9. That is
  self-consistency (``docs/testing_instructions.md`` §3), labelled: it shows this is the
  verification's construction, and leaves Test B's arithmetic to ``tests/supervised/``.
- **The reading**: the exact one-sided McNemar p by hand, 2⁻ᵏ for k discordant replicates all on
  Bonferroni's side (``tests/controls/runners/cells_records.py``).
- **The audit**: each tamper changes one thing a reader relies on, against the untampered mirror.

Every test runs the level permutation at B = 10,000: at the small geometries here a replicate takes
under a second, so none reduces B.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners import directional_cells_trigger as d
from gcpsig.controls.runners import level_locus_verification as v
from gcpsig.controls.runners._verdict import read_verdict_envelope
from tests.controls.runners.cells_records import passing_envelope, record, records

_ROOT = Path(__file__).resolve().parents[3]
CELLS = d.trigger_cells()
LABELS = (
    "push_mean_z_matched",
    "push_netvar_matched",
    "push_0.1",
    "push_0.3",
    "push_0.5",
    "push_1.0",
)


class TestTheCells:
    def test_they_are_the_verifications_directional_cells(self) -> None:
        assert tuple(c.label for c in CELLS) == LABELS
        assert all(c.role is v.Role.DIRECTIONAL and c.generator == "push" for c in CELLS)
        deltas = [c.delta for c in CELLS]
        assert deltas[:2] == [v.delta_mean_z_matched(), v.delta_netvar_matched()]
        assert deltas[2:] == [0.1, 0.3, 0.5, 1.0]

    def test_the_echo_is_the_verifications_construction_at_the_one_seed(self) -> None:
        echo = d.REGISTERED_ECHO
        # §6.8.7's M = 467 since the owner's decision of 2026-12-08 (item 20 (a)); 465 before.
        assert (echo["n_sim"], echo["n_event"], echo["n_baseline"]) == (200, 467, 4670)
        assert (echo["n_eggs"], echo["T_seconds"], echo["depth"], echo["sub_window_tau"]) == (
            30,
            900,
            5,
            3,
        )
        assert (echo["c_phi"], echo["B"], echo["alpha"], echo["mcnemar_level"]) == (
            0.5,
            10_000,
            0.05,
            0.05,
        )
        assert (echo["seed"], echo["stream"]) == (RNG_SEED, 7_601)
        assert list(echo["cells"]) == list(LABELS)


class TestTheSeeds:
    def test_the_root_is_the_one_seed_its_stream_the_label_and_the_index(self) -> None:
        for cell in CELLS:
            entropy = d.trigger_seed_sequence(cell, 7).entropy
            assert entropy == [RNG_SEED, 7_601, v.label_word(cell), 7]

    def test_no_replicate_draws_a_stream_the_dated_verification_drew(self) -> None:
        """The verification's root, by its own function, for every cell and replicate: neither the
        root nor the first child's state is ever the lock-in run's."""
        for cell in CELLS:
            for replicate in range(v.N_SIM):
                ours = d.trigger_seed_sequence(cell, replicate)
                dated = v.replicate_seed_sequence(cell, replicate)
                assert ours.entropy != dated.entropy
                a = ours.spawn(1)[0].generate_state(2)
                b = dated.spawn(1)[0].generate_state(2)
                assert not np.array_equal(a, b)

    def test_the_stream_tag_is_used_by_no_other_module(self) -> None:
        """Amendment 2026-10-21: a lock-in control draws streams no measurement read."""
        pattern = re.compile(r"\b7_?601\b")
        holders = sorted(
            str(p.relative_to(_ROOT))
            for top in ("src", "scripts")
            for p in (_ROOT / top).rglob("*.py")
            if pattern.search(p.read_text(encoding="utf-8"))
        )
        assert holders == ["src/gcpsig/controls/runners/directional_cells_trigger.py"]


class TestAReplicate:
    @pytest.mark.parametrize("index", [1, 3])
    def test_it_is_the_verifications_draw(self, index: int) -> None:
        cell = CELLS[index]
        ours = d.measure_trigger_replicate(
            cell, 0, n_event=8, n_baseline=12, seed_sequence=v.replicate_seed_sequence(cell, 0)
        )
        theirs = v.measure_replicate(cell, 0, n_event=8, n_baseline=12)
        for key in ("test_a_p", "test_b_p_unadjusted", "test_b_p_fwer"):
            assert ours[key] == theirs[key], key
        for key in ("level_share", "level_share_unscaled"):
            np.testing.assert_allclose(ours[key], theirs[key], rtol=1e-9, atol=1e-12)
        assert ours["total"] == pytest.approx(theirs["total"], rel=1e-9)

    def test_it_is_deterministic_and_names_its_seed_and_geometry(self) -> None:
        cell = CELLS[2]
        first = d.measure_trigger_replicate(cell, 1, n_event=8, n_baseline=12)
        assert first == d.measure_trigger_replicate(cell, 1, n_event=8, n_baseline=12)
        assert first["entropy"] == [RNG_SEED, 7_601, v.label_word(cell), 1]
        assert (first["n_event"], first["n_baseline"]) == (8, 12)
        assert first != d.measure_trigger_replicate(cell, 2, n_event=8, n_baseline=12)

    def test_a_direction_free_cell_is_refused(self) -> None:
        free = next(c for c in v.verification_plan() if c.role is v.Role.DIRECTION_FREE)
        with pytest.raises(ValueError):
            d.measure_trigger_replicate(free, 0, n_event=8, n_baseline=12)
        with pytest.raises(ValueError):
            d.measure_trigger_replicate(CELLS[0], -1, n_event=8, n_baseline=12)

    def test_a_small_run_composes_and_its_verdict_reads_back(self, tmp_path: Path) -> None:
        """End to end on real draws: four replicates a cell, composed, written, read back.

        Four, since at this size the GCP-scale cell's first positive total is its fourth, and a
        cell with none cannot be read."""
        drawn = {
            cell.label: [
                d.measure_trigger_replicate(cell, i, n_event=8, n_baseline=12) for i in range(4)
            ]
            for cell in CELLS
        }
        result = d.compose_directional_cells(drawn, n_sim=4)
        assert (result.config_echo["n_sim"], result.config_echo["n_event"]) == (4, 8)
        path = tmp_path / d.VERDICT_FILE
        d.write_directional_cells_verdict(result, path, git_commit="a" * 40)
        envelope = read_verdict_envelope(path)
        assert d.directional_cells_verdict_failures(envelope) == []
        readings = d.read_directional_cells_verdict(envelope)
        assert [r.injection for r in readings] == list(LABELS)
        assert [r.fired for r in readings] == [c["reading"]["fired"] for c in result.cells]
        with pytest.raises(FileExistsError):
            d.write_directional_cells_verdict(result, path, git_commit="a" * 40)


class TestTheReading:
    @pytest.mark.parametrize(("k", "fired"), [(5, True), (4, False)])
    def test_a_cell_fires_at_mcnemars_level(self, k: int, fired: bool) -> None:
        result = d.compose_directional_cells(records(firing={"push_0.1": k}))
        (cell,) = [c for c in result.cells if c["label"] == "push_0.1"]
        assert cell["reading"]["mcnemar_p"] == 2.0**-k
        assert cell["reading"]["fired"] is fired and cell["reading"]["level"] == 1
        assert result.any_fired is fired
        others = [c["reading"]["fired"] for c in result.cells if c["label"] != "push_0.1"]
        assert others == [False] * 5

    def test_the_level_is_the_cells_largest_median_share(self) -> None:
        shifted = records(levels=(1e-4, 1e-4, 5e-4, 1e-4, 1e-4))
        result = d.compose_directional_cells(shifted)
        assert {c["reading"]["level"] for c in result.cells} == {3}


def _edit(drawn: dict[str, list[dict[str, Any]]], label: str, i: int, **change: Any) -> None:
    drawn[label][i].update(change)


#: One change each that makes the records not compose; the untampered records compose.
_BAD_RECORDS: dict[str, Callable[[dict[str, list[dict[str, Any]]]], Any]] = {
    "a_missing_cell": lambda r: r.pop("push_0.5"),
    "an_extra_cell": lambda r: r.update(coherence_rho_w=r["push_0.5"]),
    "a_short_cell": lambda r: r["push_0.5"].pop(),
    "a_duplicate_replicate": lambda r: r["push_0.5"].__setitem__(
        1, copy.deepcopy(r["push_0.5"][0])
    ),
    "another_cells_record": lambda r: _edit(r, "push_0.5", 3, cell="push_0.3"),
    "the_dated_seed": lambda r: _edit(r, "push_0.5", 3, entropy=[2026091703, 0, 0, 3]),
    # The root is right and the tail names another replicate: only the record's own check sees it.
    "a_seed_of_another_replicate": lambda r: r["push_0.5"][3]["entropy"].__setitem__(3, 4),
    "another_root_for_one_cell": lambda r: [
        rec["entropy"].__setitem__(0, RNG_SEED + 1) for rec in r["push_0.5"]
    ],
    "another_geometry_for_one_cell": lambda r: [rec.update(n_event=8) for rec in r["push_0.5"]],
    "a_total_off_its_levels": lambda r: _edit(r, "push_0.5", 3, total=1.0),
    "a_share_off_its_levels": lambda r: _edit(r, "push_0.5", 3, level_share=[1, 0, 0, 0, 0]),
    "a_p_outside_0_1": lambda r: _edit(r, "push_0.5", 3, test_a_p=0.0),
    "four_p_values": lambda r: _edit(r, "push_0.5", 3, test_b_p_fwer=[0.002] * 4),
}


class TestComposition:
    def test_complete_records_compose(self) -> None:
        result = d.compose_directional_cells(records())
        assert [c["label"] for c in result.cells] == list(LABELS)
        assert all(len(c["records"]) == 200 for c in result.cells)
        assert result.config_echo == d.REGISTERED_ECHO

    @pytest.mark.parametrize("name", sorted(_BAD_RECORDS))
    def test_records_that_are_not_the_cells_are_refused(self, name: str) -> None:
        drawn = records()
        _BAD_RECORDS[name](drawn)
        with pytest.raises(ValueError):
            d.compose_directional_cells(drawn)

    def test_each_cells_non_positive_totals_are_counted(self) -> None:
        """The owner's decision (2026-11-29): replicates whose level total is not positive stay
        out of the cell's reading and are disclosed by count. Oracle: the records planted."""
        drawn = records()
        negative = (-1e-4, 1e-5, 1e-5, 1e-5, 1e-5)
        (cell,) = [c for c in CELLS if c.label == "push_0.5"]
        for i in (4, 9):
            drawn["push_0.5"][i] = record(cell, i, levels=negative)
        cells = {c["label"]: c for c in d.compose_directional_cells(drawn).cells}
        assert cells["push_0.5"]["non_positive_totals"] == 2
        assert {k: c["non_positive_totals"] for k, c in cells.items() if k != "push_0.5"} == {
            k: 0 for k in cells if k != "push_0.5"
        }

    def test_a_cell_with_no_positive_total_cannot_be_read(self) -> None:
        drawn = records(levels=(-1e-4, 1e-5, 1e-5, 1e-5, 1e-5))
        with pytest.raises(ValueError):
            d.compose_directional_cells(drawn)


def _first_record(e: dict[str, Any], cell: int = 2) -> dict[str, Any]:
    rec: dict[str, Any] = e["result"]["cells"][cell]["records"][0]
    return rec


def _recount(e: dict[str, Any]) -> None:
    """Make replicate 0 of push_0.1 Bonferroni-only, without touching its reading."""
    _first_record(e)["test_b_p_fwer"][0] = 0.06


#: One change each to a verdict that the audit must refuse; the untampered verdict reads.
_TAMPERS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "control_id": lambda e: e.update(control_id="§6.8.7+§9.1+§9.2 (event-set)"),
    "no_result": lambda e: e.update(result=[]),
    "fired_flipped": lambda e: e["result"]["cells"][2]["reading"].update(fired=True),
    "level_changed": lambda e: e["result"]["cells"][2]["reading"].update(level=2),
    "any_fired_flipped": lambda e: e["result"].update(any_fired=True),
    "a_p_value_under_its_reading": _recount,
    "a_share": lambda e: _first_record(e).update(level_share=[0.2] * 5),
    "a_total": lambda e: _first_record(e).update(total=0.5),
    "a_root": lambda e: _first_record(e)["entropy"].__setitem__(1, 7_602),
    "a_seed_of_another_cell": lambda e: _first_record(e)["entropy"].__setitem__(2, 12345),
    "a_record_dropped": lambda e: e["result"]["cells"][2]["records"].pop(),
    "cells_reordered": lambda e: e["result"]["cells"].reverse(),
    "echo_n_sim": lambda e: e["result"]["config_echo"].update(n_sim=199),
    "echo_seed": lambda e: e["result"]["config_echo"].update(seed=RNG_SEED + 1),
    "echo_geometry": lambda e: e["result"]["config_echo"].update(n_event=8),
    "non_positive_count_off": lambda e: e["result"]["cells"][2].update(non_positive_totals=1),
    "non_positive_count_float": lambda e: e["result"]["cells"][2].update(non_positive_totals=0.0),
    "non_positive_count_dropped": lambda e: e["result"]["cells"][2].pop("non_positive_totals"),
}


class TestTheVerdictAudit:
    def test_the_composed_verdict_reads(self) -> None:
        envelope = passing_envelope()
        assert d.directional_cells_verdict_failures(envelope) == []
        readings = d.read_directional_cells_verdict(envelope)
        assert [(r.level, r.mcnemar_p, r.fired) for r in readings] == [(1, 1.0, False)] * 6

    @pytest.mark.parametrize("name", sorted(_TAMPERS))
    def test_one_change_is_refused(self, name: str) -> None:
        envelope = passing_envelope()
        _TAMPERS[name](envelope)
        assert d.directional_cells_verdict_failures(envelope)
        with pytest.raises(ValueError):
            d.read_directional_cells_verdict(envelope)

    def test_a_record_of_its_own_definition_is_the_modules(self) -> None:
        """The fixture's record (written from the definitions) is the one the module composes."""
        cell = CELLS[0]
        composed = d.compose_directional_cells(records(n_sim=1), n_sim=1)
        assert composed.cells[0]["records"][0] == record(cell, 0)
