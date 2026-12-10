"""Tests for :mod:`gcpsig.registered` — ``configs/registered.yaml``'s schema, text and loader.

Oracles, by part:

- **The table** (:data:`REGISTERED_KEYS`): the real ``docs/pre_registration.md``. Each row's
  phrase is found in the section its clause names, and every Appendix A row tied to §9 is placed
  either in the table or in :data:`NOT_REGISTERED` (``docs/testing_instructions.md`` §2.8: the
  pattern is run against the document, and a known real row is asserted found).
- **The constants typed here**: their homes. The bracket grid's size is ``bracket_grid``'s length,
  and the provisional minimums and the joint false-positive target are Appendix A's cells.
- **The text**: the round trip (a value written and read back is the value), and PyYAML's own
  reading of the hazards, shown first to be real.
- **The domains**: each check is driven through :func:`load_registered` on a file that is valid
  but for one key, and the problem is pinned by its typed key, never by message text; the mirror
  (the same file, valid) loads.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from gcpsig.audit.post_lock_freeze import registration_commit
from gcpsig.controls.anchor import bracket_grid
from gcpsig.registered import (
    BRACKET_GRID_POINTS,
    DEFAULT_REGISTERED_PATH,
    JOINT_FP_TARGET,
    NOT_REGISTERED,
    PROVISIONAL_MINIMUMS,
    REGISTERED_KEYS,
    RegisteredValuesError,
    load_registered,
    parse_registered,
    registered_document,
    registered_text,
    value_at,
    write_registered,
)

_ROOT = Path(__file__).resolve().parents[1]
_PREREG = _ROOT / "docs" / "pre_registration.md"
_R = "0123456789abcdef0123456789abcdef01234567"


def _normalised(text: str) -> str:
    """The document's words: markup (backticks, asterisks, backslashes) dropped, spaces collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"[`*\\]", "", text))


def _section(text: str, clause: str) -> str:
    """The text of one section of the pre-registration, from its heading to the next of its rank."""
    if clause in ("Appendix A", "Lock-in clause"):
        start = text.index(f"\n## {clause}")
        end = text.find("\n## ", start + 1)
        return text[start : end if end >= 0 else len(text)]
    number = re.escape(clause.removeprefix("§"))
    heading = re.search(rf"(?m)^(#{{2,4}}) {number}\.?\s", text)
    assert heading is not None, clause
    rank = len(heading.group(1))
    following = re.search(rf"(?m)^#{{2,{rank}}} ", text[heading.end() :])
    end = heading.end() + following.start() if following else len(text)
    return text[heading.start() : end]


#: A table row of Appendix A: ``| Parameter | Symbol | Value | Section |``.
_ROW = re.compile(r"(?m)^\|(?P<cells>[^\n]*)\|\s*$")

#: The words by which Appendix A marks a value as §9's or as fixed at lock-in.
_MARKERS = (
    "selected at calibration",
    "anchor-gated",
    "provisional; §9.4",
    "§9.2's rule",
    "fixed at lock-in",
)


def _appendix_rows(text: str) -> dict[str, tuple[str, str]]:
    """``{parameter: (value, section cell)}`` for every data row of Appendix A."""
    rows: dict[str, tuple[str, str]] = {}
    for match in _ROW.finditer(text[text.index("## Appendix A") :]):
        cells = [c.strip() for c in match.group("cells").split("|")]
        if len(cells) != 4 or cells[0] in ("Parameter", "") or set(cells[0]) <= set("- :"):
            continue
        rows[cells[0]] = (cells[2], cells[3])
    return rows


def _tied_to_section_9(value: str, section: str) -> bool:
    return any(m in value for m in _MARKERS) or re.search(r"§9\.\d", section) is not None


class TestTheTableAgainstThePreRegistration:
    def test_every_row_s_phrase_is_in_the_section_its_clause_names(self) -> None:
        """Oracle: the document. A row whose clause moved or whose words were amended fails."""
        text = _PREREG.read_text(encoding="utf-8")
        lost = [
            (k.key, k.clause)
            for k in REGISTERED_KEYS
            if _normalised(k.phrase) not in _normalised(_section(text, k.clause))
        ]
        assert lost == []

    def test_the_section_slicer_has_power(self) -> None:
        """A §9.1 phrase is not in §9.2, and a phrase one word off is in neither."""
        text = _PREREG.read_text(encoding="utf-8")
        nine_one = _normalised(_section(text, "§9.1"))
        nine_two = _normalised(_section(text, "§9.2"))
        assert "Select the c that maximises pass-2 power" in nine_one
        assert "Select the c that maximises pass-2 power" not in nine_two
        assert "Select the c that minimises pass-2 power" not in nine_one
        # §6.8.7 is a fourth-rank heading inside §6.8 and ends at §6.9.
        assert "N_cal active eggs per window" in _normalised(_section(text, "§6.8.7"))
        assert "Device-family stratification" not in _section(text, "§6.8.7")

    def test_every_appendix_a_row_tied_to_section_9_is_placed(self) -> None:
        """Each such row is a registered key's or is in :data:`NOT_REGISTERED`, and no other."""
        rows = _appendix_rows(_PREREG.read_text(encoding="utf-8"))
        tied = {p for p, (value, section) in rows.items() if _tied_to_section_9(value, section)}
        # Power (§2.8): real rows of each marking are found, so the pattern reads the document.
        assert {
            "φ-scaling parameter",
            "Period readings' floors",
            "Reproducibility seed",
            "Min events per category",
            "Joint false-positive target",
        } <= tied
        placed = {row for k in REGISTERED_KEYS for row in k.appendix_a} | set(NOT_REGISTERED)
        assert tied - placed == set()
        assert set(NOT_REGISTERED) <= tied
        assert {row for k in REGISTERED_KEYS for row in k.appendix_a} - set(rows) == set()

    def test_the_keys_are_the_file_s_keys(self, tmp_path: Path) -> None:
        """The table and the schema name the same values: every key resolves, and nothing else."""
        document = registered_document(load_registered(_written(_document(), tmp_path)))
        for entry in REGISTERED_KEYS:
            value_at(document, entry.key)
        leaves: set[str] = set()
        for top, value in document.items():
            if isinstance(value, dict):
                leaves.update(f"{top}.{name}" for name in value)
            elif top != "schema_version":
                leaves.add(top)
        assert leaves == {k.key for k in REGISTERED_KEYS}

    def test_every_unbuilt_producer_names_its_registry_entry(self) -> None:
        """§7.6's directional cells left this set on 2026-11-29, when their lock-in verdict was
        built (s1-test-b-trigger-cells-lock-in), §9.2's period floors on 2026-11-30
        (s1-period-rule-floors), and §9.4's battery on 2026-12-05 (s1-battery-power-calibration,
        s1-battery-joint-fp-fallback). §9.5's E joined it on 2026-12-06, its key added with its
        calibration unbuilt (amendment 2026-12-05, second entry), and left it on 2026-12-07 when
        K's writer read §9.5's verdict; since 2026-12-10 the writer writes it from the constant
        (amendment 2026-12-08, seventh entry), so no producer is unbuilt."""
        unbuilt = [k.producer for k in REGISTERED_KEYS if "not built" in k.producer]
        assert {m for p in unbuilt for m in re.findall(r"s1-[a-z0-9-]+", p)} == set()

    def test_e_is_held_to_the_era_check_s_grid(self, tmp_path: Path) -> None:
        """Oracle: §7.8-D2, "the grid {1, …, 10} that §9.5 searched" (amendment 2026-12-08, seventh
        entry; it was §9.5's "E ∈ {1, 2, …, 10}"): both ends load, each read back as written. The
        loader keeps the grid; ten, the rule, is K's writer's to hold, and it writes the constant
        (``tests/controls/runners/test_registered_writer.py``, ``TestTheEpochCountProducer``)."""
        for e in (1, 10):
            document = _document()
            document["era_check"]["epoch_count"] = e
            assert load_registered(_written(document, tmp_path)).era_check.epoch_count == e


class TestTheConstantsTypedHere:
    def test_the_bracket_grid_size_is_the_anchor_s(self) -> None:
        """Oracle: ``bracket_grid`` at N_cal = 30, T* = 900 s, whose 11 points Appendix A states."""
        assert BRACKET_GRID_POINTS == len(bracket_grid(n_eggs=30, T_w_seconds=900.0)) == 11

    def test_the_provisional_minimums_are_appendix_a_s(self) -> None:
        rows = _appendix_rows(_PREREG.read_text(encoding="utf-8"))
        cell = {
            "eggs_per_family_per_event": "Min eggs per family per event",
            "events_per_family": "Min events per family",
            "events_per_egg": "Min events per egg (§6.9.2)",
            "contributing_eggs": "Min eggs for powered verdict",
            "events_per_category": "Min events per category",
        }
        from_document = {name: int(rows[row][0].split()[0]) for name, row in cell.items()}
        assert (
            from_document
            == PROVISIONAL_MINIMUMS
            == {
                "eggs_per_family_per_event": 4,
                "events_per_family": 30,
                "events_per_egg": 30,
                "contributing_eggs": 20,
                "events_per_category": 30,
            }
        )

    def test_the_joint_false_positive_target_is_appendix_a_s(self) -> None:
        value, _ = _appendix_rows(_PREREG.read_text(encoding="utf-8"))[
            "Joint false-positive target"
        ]
        assert value.startswith("≤ 0.10,") and JOINT_FP_TARGET == 0.10


# ---------------------------------------------------------------------------
# A valid document, and files written from it
# ---------------------------------------------------------------------------

_GRID = [1.42e-05 * 1.8**i for i in range(11)]


def _point(i: int) -> dict[str, Any]:
    power = min(1.0, 0.05 + 0.1 * i)
    return {
        "rho": _GRID[i],
        "power": power,
        "ci": [power * 0.9, min(1.0, power + 0.02)],
        "n_replicates": 800,
    }


def _document() -> dict[str, Any]:
    """A registered.yaml document every check passes, at the 2026-08-24 provisional values."""
    curve = [_point(i) for i in range(11)]
    return {
        "schema_version": 1,
        "registration_commit": _R,
        "c_phi": 0.5,
        "effect_threshold": 2.59e-4,
        "rho_star": 4.11e-4,
        "floors": {
            "test_c_auc": 0.534,
            "phase5_joint_rbf": 2.239e-3,
            "period_keep": 4.528e-6,
            "period_flip": 7.403e-6,
            "period_test_c_auc": 0.5241,
            "period_phase5": 1.437e-3,
        },
        "test_b_family_wise": "max_statistic",
        "deliverables": {
            "power_curve": curve,
            "power_at_xi0": copy.deepcopy(curve[2]),
            "power_at_rho_w": copy.deepcopy(curve[8]),
            "level_mmds_per_replicate": [[0.0, 7.5e-6, 5.1e-6, 9.7e-5, 4.1e-5]] * 3,
        },
        "battery": {
            "fallback_adopted": False,
            "joint_false_positive_rate": 0.078,
            "surviving_tests": ["§6.9.1", "§6.9.3", "§6.9.4"],
            "minimums": dict(PROVISIONAL_MINIMUMS),
        },
        "fixed": {
            "B": 10_000,
            "bootstrap_resamples": 10_000,
            "phase5_null_draws": 1_000,
            "seed": 20_260_506,
            "c_grid": [0.25, 0.5, 1.0, 1.5, 2.0, 3.0],
        },
        "geometry": {"n_cal": 30, "m_events": 467},
        "day_of_year": {"fixed_date_unit": 1.5745e-2},
        "era_check": {"epoch_count": 10},
    }


_COUNTER = iter(range(10**6))


def _written(document: Any, directory: Path) -> Path:
    """Dump ``document`` with plain ``yaml.safe_dump`` (no help from the writer) under ``directory``."""
    path = directory / f"registered_{next(_COUNTER)}.yaml"
    path.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


def _set(document: dict[str, Any], key: str, value: Any) -> dict[str, Any]:
    changed = copy.deepcopy(document)
    head, _, rest = key.partition(".")
    if rest:
        changed[head][rest] = value
    else:
        changed[head] = value
    return changed


def _problem_keys(path: Path) -> frozenset[str]:
    with pytest.raises(RegisteredValuesError) as refused:
        load_registered(path)
    return refused.value.keys


class TestTheValidDocument:
    def test_it_loads(self, tmp_path: Path) -> None:
        values = load_registered(_written(_document(), tmp_path))
        assert (values.c_phi, values.floors.period_flip, values.battery.surviving_tests) == (
            0.5,
            7.403e-6,
            ("§6.9.1", "§6.9.3", "§6.9.4"),
        )
        assert values.deliverables.power_at_rho_w.rho == _GRID[8]

    def test_its_text_reads_back_as_the_same_values(self, tmp_path: Path) -> None:
        """Oracle: the round trip. The writer's own text, loaded, is the value written."""
        values = load_registered(_written(_document(), tmp_path))
        path = tmp_path / "out.yaml"
        write_registered(values, path)
        assert load_registered(path) == values
        assert registered_document(load_registered(path)) == registered_document(values)


class TestYamlHazards:
    """PyYAML's readings, shown real first, then refused or avoided."""

    def test_the_hazards_are_real(self) -> None:
        """The premise: without care PyYAML reads each of these as something else."""
        read = yaml.safe_load("a: yes\nb: 1e-05\nc: no\nd: 0755\ne: 1234567890\n")
        assert read == {"a": True, "b": "1e-05", "c": False, "d": 493, "e": 1234567890}
        assert yaml.safe_load("k: 1\nk: 2\n") == {"k": 2}

    @pytest.mark.parametrize(
        "value", [1e-05, 1e20, 1.5e16, 4.528e-06, 1e-300, 2.5866e-4, 123456789012345678.0]
    )
    def test_every_float_reads_back_as_itself(self, tmp_path: Path, value: float) -> None:
        """The writer spells ``1e-05`` as ``1.0e-05``, which PyYAML reads as the float."""
        values = load_registered(_written(_set(_document(), "floors.period_keep", value), tmp_path))
        path = tmp_path / "out.yaml"
        write_registered(values, path)
        assert load_registered(path).floors.period_keep == value

    def test_every_string_value_is_quoted(self, tmp_path: Path) -> None:
        """A commit of digits alone, which PyYAML would read as an integer, stays a string."""
        digits = "1234567890" * 4
        values = load_registered(
            _written(_set(_document(), "registration_commit", digits), tmp_path)
        )
        text = registered_text(values)
        assert f"registration_commit: '{digits}'" in text
        assert "test_b_family_wise: 'max_statistic'" in text
        assert "- '§6.9.1'" in text or "['§6.9.1'" in text
        path = tmp_path / "out.yaml"
        write_registered(values, path)
        assert load_registered(path).registration_commit == digits

    @pytest.mark.parametrize(
        ("line", "key"),
        [
            ("c_phi: yes", "c_phi"),
            ("c_phi: '0.5'", "c_phi"),
            ("effect_threshold: 1e-4", "effect_threshold"),
            ("test_b_family_wise: no", "test_b_family_wise"),
        ],
    )
    def test_a_hand_edited_misreading_is_refused(self, tmp_path: Path, line: str, key: str) -> None:
        """Each line as PyYAML misreads it: a bool, a quoted number, a string, a bool."""
        text = _written(_document(), tmp_path).read_text(encoding="utf-8")
        head = line.split(":", 1)[0]
        edited = re.sub(rf"(?m)^{head}: .*$", line, text)
        assert edited != text
        path = tmp_path / "edited.yaml"
        path.write_text(edited, encoding="utf-8")
        assert _problem_keys(path) == {key}

    def test_a_key_given_twice_is_refused(self, tmp_path: Path) -> None:
        text = _written(_document(), tmp_path).read_text(encoding="utf-8")
        path = tmp_path / "twice.yaml"
        path.write_text(text + "c_phi: 1.0\n", encoding="utf-8")
        assert _problem_keys(path) == {"<document>"}
        # The mirror: the same value given once loads.
        once = tmp_path / "once.yaml"
        once.write_text(re.sub(r"(?m)^c_phi: .*$", "c_phi: 1.0", text), encoding="utf-8")
        assert load_registered(once).c_phi == 1.0

    def test_text_that_is_not_yaml_is_refused(self, tmp_path: Path) -> None:
        path = tmp_path / "broken.yaml"
        path.write_text("c_phi: [0.5\n", encoding="utf-8")
        assert _problem_keys(path) == {"<document>"}


#: (key, a value its domain refuses). Each is a cell of the key's own check.
_REFUSED: list[tuple[str, Any]] = [
    ("c_phi", 0.75),
    ("c_phi", True),
    ("c_phi", "0.5"),
    ("effect_threshold", 0.0),
    ("effect_threshold", -2.59e-4),
    ("effect_threshold", float("nan")),
    ("effect_threshold", float("inf")),
    ("rho_star", 0.0),
    ("floors.test_c_auc", 1.5),
    ("floors.test_c_auc", -0.01),
    ("floors.phase5_joint_rbf", 0.0),
    ("floors.period_keep", 0.0),
    ("floors.period_flip", -1.0),
    ("floors.period_test_c_auc", 1.01),
    ("floors.period_phase5", "1.437e-3"),
    ("test_b_family_wise", "minP"),
    ("deliverables.level_mmds_per_replicate", []),
    ("deliverables.level_mmds_per_replicate", [[0.0, 1.0, 2.0, 3.0]]),
    ("deliverables.level_mmds_per_replicate", [[0.0, 1.0, "x", 3.0, 4.0]]),
    ("battery.fallback_adopted", "false"),
    ("battery.fallback_adopted", 0),
    ("battery.joint_false_positive_rate", 1.2),
    ("battery.surviving_tests", ["§6.9.5"]),
    ("battery.surviving_tests", ["§6.9.3", "§6.9.1"]),
    ("battery.surviving_tests", ["§6.9.1", "§6.9.1"]),
    ("fixed.B", 1_000),
    ("fixed.B", 10_000.0),
    ("fixed.bootstrap_resamples", 5_000),
    ("fixed.phase5_null_draws", 100),
    ("fixed.seed", 1),
    ("fixed.c_grid", [1.0, 1.5, 2.0, 3.0]),
    ("geometry.n_cal", 0),
    ("geometry.m_events", True),
    ("day_of_year.fixed_date_unit", 0.0),
    ("day_of_year.fixed_date_unit", -1.5745e-2),
    ("day_of_year.fixed_date_unit", "1.5745e-2"),
    ("era_check.epoch_count", 0),
    ("era_check.epoch_count", 11),
    ("era_check.epoch_count", 5.0),
    ("era_check.epoch_count", True),
    ("era_check.epoch_count", "5"),
    ("registration_commit", _R[:12]),
    ("registration_commit", _R.upper()),
]


class TestEachKeysDomain:
    @pytest.mark.parametrize(("key", "value"), _REFUSED)
    def test_a_value_outside_its_domain_is_refused_through_the_loader(
        self, tmp_path: Path, key: str, value: Any
    ) -> None:
        assert _problem_keys(_written(_set(_document(), key, value), tmp_path)) == {key}

    @pytest.mark.parametrize(
        ("key", "value"),
        [
            ("c_phi", 1),  # an int spelling of a grid point
            ("c_phi", 3.0),
            ("floors.phase5_joint_rbf", None),  # ρ*_P5 undefined
            ("floors.test_c_auc", 1.0),
            ("battery.surviving_tests", []),
            ("battery.surviving_tests", ["§6.9.1", "§6.9.2", "§6.9.3", "§6.9.4", "§6.9.9"]),
            ("test_b_family_wise", "bonferroni"),
        ],
    )
    def test_a_value_inside_its_domain_loads(self, tmp_path: Path, key: str, value: Any) -> None:
        """The mirror: a check that refused everything would fail here."""
        load_registered(_written(_set(_document(), key, value), tmp_path))

    def test_a_raised_minimum_loads_and_a_lowered_one_does_not(self, tmp_path: Path) -> None:
        """§9.4 may raise a minimum ("raised until the power target is met"), never lower it."""
        raised = _set(
            _document(), "battery.minimums", {**PROVISIONAL_MINIMUMS, "contributing_eggs": 25}
        )
        assert load_registered(_written(raised, tmp_path)).battery.minimums.contributing_eggs == 25
        lowered = _set(
            _document(), "battery.minimums", {**PROVISIONAL_MINIMUMS, "contributing_eggs": 19}
        )
        assert _problem_keys(_written(lowered, tmp_path)) == {"battery.minimums"}
        floated = _set(
            _document(), "battery.minimums", {**PROVISIONAL_MINIMUMS, "events_per_egg": 30.0}
        )
        assert _problem_keys(_written(floated, tmp_path)) == {"battery.minimums"}

    @pytest.mark.parametrize(
        "change",
        [
            "ten_points",
            "descending",
            "ci_misses_power",
            "power_above_one",
            "no_replicates",
            "extra_field",
        ],
    )
    def test_a_curve_off_its_form_is_refused(self, tmp_path: Path, change: str) -> None:
        document = _document()
        curve = document["deliverables"]["power_curve"]
        if change == "ten_points":
            del curve[-1]
        elif change == "descending":
            curve[3]["rho"], curve[4]["rho"] = curve[4]["rho"], curve[3]["rho"]
        elif change == "ci_misses_power":
            curve[5]["ci"] = [curve[5]["power"] + 0.01, 1.0]
        elif change == "power_above_one":
            curve[5]["power"] = 1.2
        elif change == "no_replicates":
            curve[5]["n_replicates"] = 0
        else:
            curve[5]["median"] = 1.0
        assert "deliverables.power_curve" in _problem_keys(_written(document, tmp_path))


class TestTheChecksThatReadTwoKeys:
    def test_rho_star_must_lie_on_the_curve(self, tmp_path: Path) -> None:
        for outside in (_GRID[0] / 2, _GRID[-1] * 2):
            path = _written(_set(_document(), "rho_star", outside), tmp_path)
            assert _problem_keys(path) == {"rho_star"}
        load_registered(_written(_set(_document(), "rho_star", _GRID[-1]), tmp_path))

    def test_the_anchor_points_must_be_points_of_the_curve(self, tmp_path: Path) -> None:
        document = _document()
        document["deliverables"]["power_at_xi0"]["power"] = 0.06
        assert _problem_keys(_written(document, tmp_path)) == {"deliverables.power_at_xi0"}
        swapped = _document()
        d = swapped["deliverables"]
        d["power_at_xi0"], d["power_at_rho_w"] = d["power_at_rho_w"], d["power_at_xi0"]
        assert _problem_keys(_written(swapped, tmp_path)) == {"deliverables.power_at_rho_w"}

    def test_a_joint_rate_above_the_target_needs_the_fallback(self, tmp_path: Path) -> None:
        """§9.4: "If the measured rate exceeds 0.10, the §7.7 Bonferroni fallback ... is adopted"."""
        above = 0.10 + 2**-20
        without = _set(_document(), "battery.joint_false_positive_rate", above)
        assert _problem_keys(_written(without, tmp_path)) == {"battery.joint_false_positive_rate"}
        at = _set(_document(), "battery.joint_false_positive_rate", 0.10)
        load_registered(_written(at, tmp_path))
        with_fallback = _set(without, "battery.fallback_adopted", True)
        load_registered(_written(with_fallback, tmp_path))


class TestTheDocumentsShape:
    @pytest.mark.parametrize(
        ("change", "key"),
        [
            (lambda d: d.pop("c_phi"), "c_phi"),
            (lambda d: d["floors"].pop("period_flip"), "floors.period_flip"),
            (lambda d: d.update(extra=1), "<document>"),
            (lambda d: d["fixed"].update(L=5), "fixed"),
            (lambda d: d.update(schema_version=2), "schema_version"),
            (lambda d: d.update(schema_version=True), "schema_version"),
            (lambda d: d.update(battery=[1]), "battery"),
        ],
    )
    def test_a_key_missing_or_unknown_is_refused(
        self, tmp_path: Path, change: Any, key: str
    ) -> None:
        document = _document()
        change(document)
        assert key in _problem_keys(_written(document, tmp_path))

    def test_every_problem_is_listed_not_only_the_first(self, tmp_path: Path) -> None:
        document = _set(_set(_document(), "c_phi", 0.75), "fixed.B", 1)
        assert _problem_keys(_written(document, tmp_path)) == {"c_phi", "fixed.B"}

    def test_a_document_that_is_not_a_mapping_is_refused(self) -> None:
        with pytest.raises(RegisteredValuesError):
            parse_registered([1, 2])


class TestWritingAndTheRepository:
    def test_an_existing_file_is_never_overwritten(self, tmp_path: Path) -> None:
        values = load_registered(_written(_document(), tmp_path))
        path = tmp_path / "registered.yaml"
        path.write_text("kept\n", encoding="utf-8")
        with pytest.raises(FileExistsError):
            write_registered(values, path)
        assert path.read_text(encoding="utf-8") == "kept\n"

    def test_the_default_path_is_the_repository_s_and_is_absent_before_registration(self) -> None:
        """CLAUDE.md: pre-lock the file is absent by design. Read while no R is recorded."""
        assert DEFAULT_REGISTERED_PATH == _ROOT / "configs" / "registered.yaml"
        if registration_commit(_PREREG.read_text(encoding="utf-8")) is None:
            assert not DEFAULT_REGISTERED_PATH.exists()

    def test_a_missing_file_raises_file_not_found(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_registered(tmp_path / "absent.yaml")
