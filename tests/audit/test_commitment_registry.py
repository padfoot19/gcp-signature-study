"""The commitment-registry gate, run as a test so CI enforces it.

This is the check no other gate in the project can perform: ruff, mypy and the rest verify
the code that exists; this verifies that the code the protocol *committed to* exists, is
exercised, and is actually composed into a production path.

It fails on broken claims and never on honest absence — see
:mod:`gcpsig.audit.commitments` for why that asymmetry is deliberate.

Study 2's entries moved to a registry of their own on 2026-12-06 (the repository split, step 1),
and so did the three tests here that read Study 2's files; each left a counterpart below on a Study 1
file or a temporary repository. Both live in a private test file beside this one, which runs the
same gate on Study 2's registry.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from gcpsig.audit import commitments
from gcpsig.audit.commitments import (
    _STUDY2_PREFIX,
    BUILT_STATUSES,
    E1_SURFACE_CEILING,
    NOTE_REQUIRED_STATUSES,
    VALID_STATUSES,
    VERDICT_PIN_CEILING,
    _symbol_resolves,
    check_registry,
    check_section_scope,
    format_report,
    load_registry,
    prereg_section_labels,
)

REGISTRY_PATH_ABS = Path(__file__).resolve().parents[2] / "docs" / "commitment_registry.yaml"


def test_registry_claims_all_check_out() -> None:
    """THE GATE: every claim the registry makes about the codebase must be true."""
    report = check_registry()
    assert report.ok, "\n" + format_report(report)


def test_registry_census_is_reported(capsys: pytest.CaptureFixture[str]) -> None:
    """Print the census so the backlog is visible in CI output, not just on failure."""
    report = check_registry()
    with capsys.disabled():
        print("\n" + format_report(report))
    assert sum(report.census.values()) == len(load_registry())


def test_every_entry_has_a_unique_id_and_known_status() -> None:
    commitments = load_registry()
    ids = [entry.id for entry in commitments]
    assert len(ids) == len(set(ids)), "duplicate commitment ids"
    for entry in commitments:
        assert entry.status in VALID_STATUSES, f"{entry.id}: bad status {entry.status}"


def test_gaps_always_carry_a_reason() -> None:
    """An absence must be a recorded decision — never a silent one."""
    for entry in load_registry():
        if entry.status in NOTE_REQUIRED_STATUSES:
            assert entry.note, f"{entry.id}: {entry.status} with no note"


def test_the_registry_declares_its_own_incompleteness() -> None:
    """A registry implying completeness it lacks would be worse than none.

    The family-contrasts entry was found *outside* the 8-item ledger, which is the standing
    evidence that the unaudited scope is real rather than a formality.
    """
    root = Path(__file__).resolve().parents[2]
    document = yaml.safe_load((root / "docs/commitment_registry.yaml").read_text())
    coverage = document["coverage"]
    assert coverage["not_audited"], "coverage.not_audited must state what has not been checked"
    assert coverage["audited_sources"], "coverage.audited_sources must state what has"


def test_the_time_split_lesson_is_encoded() -> None:
    """The registry must be able to express 'built and tested but never called'.

    That state is what hid the time-split gap for two months; a schema unable to name it
    would reproduce the blindness this gate exists to remove.
    """
    assert "implemented_unwired" in VALID_STATUSES
    assert "implemented_unwired" in BUILT_STATUSES, "must still verify symbols and tests"
    assert "implemented_unwired" in NOTE_REQUIRED_STATUSES, "must explain why it is unwired"


def test_implemented_requires_a_real_composition(tmp_path: Path) -> None:
    """A synthetic registry pinning the gate's core rules, INCLUDING the wiring check.

    It did not reach the wiring check until 2026-09-08. `wired_into` was written as a path
    under `tmp_path`, and `check_registry` resolves it against the **repository root**, so the
    gate took the `not resolved.is_file()` branch and `_references_any` — the entire
    composition claim this registry exists to make — was never called. The assertion
    `"wired_into" in violation` matched the missing-file message just as happily, so the test
    reduced to "the repo root contains no file named fake_module.py". Deleting the fixture file
    left it green. Found by the vacuity lens.

    It now points at a real repository file that genuinely does not name the symbol, and
    asserts the message only the composition branch can produce.

    Declared `study: 1` so the composition violation is the ONLY one — a study-2 entry wired
    into a study-1 path also trips `_wired_into_own_study`, and `assert not report.ok` would
    then hold for a reason that has nothing to do with composition. That is what this test
    exists to isolate, and it is what distinguishes it from
    `test_the_wiring_check_is_not_satisfied_by_any_dotted_text`, which pins the predicate
    (a dot is not a leaf name) rather than the status rule.
    """
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "claims-wiring-it-lacks",
                        "study": 1,
                        "source": "test",
                        "statement": "s",
                        "status": "implemented",
                        "symbols": ["gcpsig.audit.commitments.check_registry"],
                        "exercised_by": ["tests/audit/test_commitment_registry.py"],
                        "wired_into": ["src/gcpsig/config.py"],
                    }
                ],
            }
        )
    )
    report = check_registry(registry)
    assert not report.ok
    assert [v for v in report.violations if "references none of its symbols" in v] == (
        report.violations
    ), f"the composition failure must be the only violation here: {report.violations}"


def test_unresolvable_symbol_is_a_violation(tmp_path: Path) -> None:
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "ghost",
                        "study": 1,
                        "source": "test",
                        "statement": "s",
                        "status": "implemented_unwired",
                        "symbols": ["gcpsig.audit.commitments.no_such_function"],
                        "exercised_by": ["tests/audit/test_commitment_registry.py"],
                        "note": "n",
                    }
                ],
            }
        )
    )
    report = check_registry(registry)
    assert not report.ok
    assert any("does not resolve" in violation for violation in report.violations)


def test_absence_alone_is_not_a_violation(tmp_path: Path) -> None:
    """The asymmetry that keeps the registry honest: gaps are reported, not punished."""
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "known-gap",
                        "study": 2,
                        "source": "test",
                        "statement": "something we have not built",
                        "status": "absent",
                        "note": "recorded, with a reason",
                    }
                ],
            }
        )
    )
    report = check_registry(registry)
    assert report.ok, "an honest, annotated gap must not fail the gate"
    assert report.outstanding == ["known-gap"]


def test_malformed_registry_fails_loudly(tmp_path: Path) -> None:
    """Reading zero commitments would pass everything — so it must raise instead."""
    registry = tmp_path / "reg.yaml"
    registry.write_text(yaml.safe_dump({"commitments": []}))
    with pytest.raises(ValueError, match="non-empty list"):
        load_registry(registry)


@pytest.mark.parametrize(
    "document",
    [
        {"coverage": {"audited_sources": ["x"]}},  # a mapping, but no 'commitments' key
        ["not", "a", "mapping"],
        "a bare string",
        None,
    ],
    ids=["mapping-without-key", "list", "string", "empty"],
)
def test_a_document_without_a_commitments_key_fails_loudly(
    tmp_path: Path, document: object
) -> None:
    """The other half of the malformed-registry guard, which had no case.

    ``test_malformed_registry_fails_loudly`` supplies ``{"commitments": []}`` — a
    dict *with* the key — so it is caught by the second check, never the first.
    The first check is ``not isinstance(document, dict) or "commitments" not in
    document``; weakened to ``and``, a mapping missing the key sails past it and
    dies on ``document["commitments"]`` with a ``KeyError`` instead of the
    ValueError the docstring promises. That matters because the caller
    (``check_registry``) is a CI gate: a structured failure is a failed gate, and
    an unexpected KeyError is a broken one.
    """
    registry = tmp_path / "reg.yaml"
    registry.write_text(yaml.safe_dump(document))
    # The TYPE is the whole assertion — a caller (`check_registry`, a CI gate) branches on it,
    # and the mutant this case exists for turns the `mapping-without-key` document into a
    # KeyError. The wording is not pinned: CLAUDE.md, "an exception's type is behaviour; its
    # message text is not". It was pinned until 2026-09-08, and making the message *more*
    # specific for the three non-mapping documents broke three passing cases.
    with pytest.raises(ValueError):
        load_registry(registry)


def _one_entry_registry(tmp_path: Path, *, entry_id: str, wired: list[str]) -> Path:
    """A one-entry `study: 1` `implemented` registry wired into the given repo paths."""
    registry = tmp_path / f"{entry_id}.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": entry_id,
                        "study": 1,
                        "source": "test",
                        "statement": "s",
                        "status": "implemented",
                        "symbols": ["gcpsig.audit.commitments.check_registry"],
                        "exercised_by": ["tests/audit/test_commitment_registry.py"],
                        "wired_into": wired,
                    }
                ],
            }
        )
    )
    return registry


def test_the_wiring_check_is_not_satisfied_by_any_dotted_text(tmp_path: Path) -> None:
    """``wired_into`` must look for the symbol's *leaf name*, not for the dot.

    ``_references_any`` splits each dotted symbol with ``rpartition(".")`` and
    searches for element ``[2]`` — the leaf. Element ``[1]`` is the separator, so a
    one-character slip turns the search into ``"." in text``, which is true of
    essentially every Python file: the composition check would pass unconditionally
    and the registry's central claim ("this commitment is actually wired into
    production code") would stop being checked at all.

    What kept that invisible was ``test_implemented_requires_a_real_composition``, which
    pointed ``wired_into`` at a path under ``tmp_path`` while the gate resolves it against the
    **repo root** — so that entry was rejected as ``wired_into file missing``,
    ``_references_any`` was never called, and its assertion (``"wired_into" in violation``)
    matched the missing-file message just as happily.

    *That sibling was repaired on 2026-09-08 and now names the same real file this one does*,
    so the two are no longer distinguished by their fixtures. They are distinguished by what
    they pin: the sibling pins the **status rule** (an ``implemented`` entry must carry a true
    composition, and that violation must be the only one it produces), and this one pins the
    **predicate** — that the search is for the symbol's leaf name and not for the dot that
    every Python file is full of. The premise is asserted below rather than asserted in prose.
    """
    wired = "src/gcpsig/config.py"
    source = (Path(__file__).resolve().parents[2] / wired).read_text(encoding="utf-8")
    assert "." in source and "check_registry" not in source  # the premise, stated not assumed
    registry = _one_entry_registry(tmp_path, entry_id="claims-wiring-it-lacks", wired=[wired])
    report = check_registry(registry)
    assert not report.ok
    assert any("references none of its symbols" in v for v in report.violations), (
        f"the composition claim is false but the gate accepted it: {report.violations}"
    )


def test_the_wiring_check_passes_when_the_leaf_name_is_present(tmp_path: Path) -> None:
    """The positive half: a module that does mention the leaf is accepted.

    Without this, the check above would also be satisfied by a predicate that
    returned False unconditionally — which disables the gate in the other
    direction, by making every composition claim a violation.
    """
    registry = _one_entry_registry(
        tmp_path, entry_id="genuinely-wired", wired=["src/gcpsig/audit/commitments.py"]
    )
    report = check_registry(registry)
    assert report.ok, f"a true composition claim was rejected: {report.violations}"


def _study_scope_registry(tmp_path: Path, wired: list[str]) -> Path:
    """A one-entry `study: 1` registry wired into the given real repo paths."""
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "s1-example",
                        "study": 1,
                        "source": "test",
                        "statement": "a Study 1 commitment",
                        "status": "implemented",
                        "symbols": ["gcpsig.mmd.permutation.require_prereg_permutations"],
                        "exercised_by": ["tests/audit/test_commitment_registry.py"],
                        "wired_into": wired,
                    }
                ],
            }
        )
    )
    return registry


def test_a_commitment_wired_only_into_the_other_study_fails_in_a_temporary_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A `study: 1` entry composed only into Study 2 code must fail the gate.

    The shape of the 2026-08-05 external-review finding: `s1-permutation-count`, the B >= 10,000
    floor, was `study: 1` and `implemented` with every `wired_into` path in Study 2's package, and
    every check the gate then had passed, because the files existed and each referenced the symbol.

    Run in a temporary repository whose files all reference the symbol, so the violation cannot be
    a missing file or a missing reference: Study 2's package is the gate's own prefix. The same case
    on the real Study 2 files moved to a private test file on 2026-12-06 (the repository split, step
    1), since the public repository holds none.
    """
    reference = (
        "from gcpsig.mmd.permutation import require_prereg_permutations\n\n"
        "require_prereg_permutations\n"
    )
    other = [f"{_STUDY2_PREFIX}sweep/phi.py", f"{_STUDY2_PREFIX}sweep/split.py"]
    own = "src/gcpsig/supervised/test_a.py"
    for rel in (*other, own, "tests/audit/test_commitment_registry.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(reference, encoding="utf-8")
    monkeypatch.setattr(commitments, "_repo_root", lambda: tmp_path)

    report = check_registry(_study_scope_registry(tmp_path, other))
    assert any("wired ONLY into study 2" in v for v in report.violations), report.violations
    # The other checks must pass, or the violation above could be incidental.
    assert not any("wired_into file missing" in v for v in report.violations)
    assert not any("references none of its symbols" in v for v in report.violations)

    # "At least one path in its own study", not "all paths".
    report = check_registry(_study_scope_registry(tmp_path, [other[0], own]))
    assert not any("wired ONLY" in v for v in report.violations), report.violations


class TestSymbolResolutionWalksDottedPaths:
    """A commitment implemented as a *method* must be nameable as one.

    Until 2026-08-25 ``_symbol_resolves`` split on the last dot only, so
    ``pkg.mod.Class.member`` produced a module path of ``pkg.mod.Class``, which does not
    import, and the symbol read as missing. The effect was pressure toward naming the
    enclosing class — coarser than this gate's purpose, since a class resolving says nothing
    about whether the promised method exists. Found while registering
    ``s1-out-of-bound-sensitivity``, whose commitment *is* a method.
    """

    @pytest.mark.parametrize(
        "dotted",
        [
            "gcpsig.paths.window",  # a module
            "gcpsig.paths.window.Window",  # a class
            "gcpsig.paths.window.Window.without_out_of_bound",  # a method
            "gcpsig.paths.window.Window.out_of_bound",  # a dataclass field WITH a default
            "gcpsig.paths.window.Window.trial_sums",  # a dataclass field WITHOUT one
        ],
    )
    def test_real_symbols_resolve(self, dotted: str) -> None:
        assert _symbol_resolves(dotted)

    @pytest.mark.parametrize(
        "dotted",
        [
            "gcpsig.paths.window.Window.no_such_method",
            "gcpsig.paths.window.NoSuchClass",
            "gcpsig.paths.window.Window.without_out_of_bound.no_such_attr",
            "gcpsig.no_such_module.thing",
            "",
        ],
    )
    def test_absent_symbols_do_not_resolve(self, dotted: str) -> None:
        """The half that matters: a resolver returning ``True`` for everything would make
        the whole gate vacuous while every test above still passed."""
        assert not _symbol_resolves(dotted)


# ---------------------------------------------------------------------------
# Section scope — the machine-checked counterpart to the prose `not_audited` block
# ---------------------------------------------------------------------------


def _scope_fixture(
    tmp_path: Path,
    *,
    reconciled: list[str],
    unreconciled: dict[str, list[str]],
    headings: list[str],
    cites: str = "docs/pre_registration.md §7.2",
    e1_surface: dict[str, object] | None = None,
    raw_headings: list[str] | None = None,
    verdict_surface: dict[str, object] | None = None,
) -> tuple[Path, Path]:
    """Write a registry + pre-registration pair for the section-scope gate.

    ``raw_headings`` are written verbatim, for the unnumbered headings the classification
    universe gained on 2026-09-08; ``headings`` keeps the numbered shorthand.

    ``e1_surface`` defaults to putting every unreconciled section in ``no_rules`` with
    ``remaining: 0``, which is a valid partition. That keeps the pre-existing scope tests
    testing what they were written to test; the burn-down assertions get their own fixtures
    below rather than riding along on someone else's.

    ``verdict_surface`` defaults to one pinned slot against the first heading — the minimum
    that satisfies the verdict gate without asserting anything. The block is REQUIRED rather
    than optional: making it skippable when absent would let the real registry lose its
    verdict denominator silently, which is the failure mode the whole ratchet exists against.
    """
    prereg = tmp_path / "pre_registration.md"
    lines = [f"## {h}. Section {h}" for h in headings] + list(raw_headings or [])
    prereg.write_text("\n\n".join(f"{line}\n\nbody" for line in lines))
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {
                    "audited_sources": ["x"],
                    "not_audited": ["y"],
                    "section_scope": {
                        "reconciled": reconciled,
                        "unreconciled": unreconciled,
                        "e1_surface": e1_surface
                        if e1_surface is not None
                        else {
                            # Conservative default: assume an unreconciled section MAY carry
                            # rules. Filing them under `no_rules` instead would forbid the
                            # very thing the registry permits — registering a commitment
                            # ahead of a full section sweep — and broke
                            # `test_an_unreconciled_section_with_an_entry_is_not_a_violation`.
                            "carries_commitments": sorted(
                                {x for v in unreconciled.values() for x in (v or [])}
                            ),
                            "no_rules": [],
                            "remaining": len({x for v in unreconciled.values() for x in (v or [])}),
                        },
                    },
                    "verdict_surface": verdict_surface
                    if verdict_surface is not None
                    else {
                        "slots": [
                            {
                                "id": "fixture-slot",
                                "source": headings[0],
                                "alphabet": 2,
                                "pinned": True,
                            }
                        ],
                        "open_sinks": [],
                        "remaining": 0,
                    },
                },
                "commitments": [
                    {
                        "id": "s1-probe",
                        "study": 1,
                        "source": cites,
                        "statement": "s",
                        "status": "absent",
                        "symbols": [],
                        "exercised_by": [],
                        "wired_into": [],
                        "note": "n",
                    }
                ],
            }
        )
    )
    return registry, prereg


@pytest.fixture
def _ceiling_clear_of_the_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hold the burn-down ceiling clear of fixtures that declare commitment-bearing sections.

    These tests exercise the partition, the section labels and the verdict block on a synthetic
    registry declaring one or two commitment-bearing sections. They were written while the live ceiling sat far above 1; since
    it reached 0 (2026-10-08, every commitment-bearing section reconciled) the ceiling check, which
    is not what they test, adds a violation of its own. The verdict ceiling reached 0 on 2026-12-15
    and does the same to the verdict block's one unpinned slot. Each ceiling keeps its own tests,
    which read the live value.
    """
    import gcpsig.audit.commitments as commitments

    monkeypatch.setattr(commitments, "E1_SURFACE_CEILING", 10)
    monkeypatch.setattr(commitments, "VERDICT_PIN_CEILING", 10)


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_section_scope_accepts_a_fully_classified_registry(tmp_path: Path) -> None:
    """The control: a guard rejecting everything would satisfy the four cases below."""
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
    )
    assert check_section_scope(registry, prereg) == []


def test_an_unclassified_section_is_a_violation(tmp_path: Path) -> None:
    """The protocol-growth case: a section added later must be classified.

    This is the gate's real power. It does not find the *first* unregistered commitment —
    §4.5 and the §8 out-of-bound arm both sat unregistered inside candidly-unreconciled
    sections for months — but a new section cannot silently escape the scope statement.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2", "7.9"],  # 7.9 added to the protocol, classified nowhere
    )
    failures = check_section_scope(registry, prereg)
    assert any("in no scope list" in f and "7.9" in f for f in failures)


def test_a_reconciled_section_with_no_citing_entry_is_a_violation(tmp_path: Path) -> None:
    """Declaring a section reconciled is a claim; this holds it."""
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2", "6.1"],  # 6.1 claimed reconciled, nothing cites it
        unreconciled={"narrative": ["1"]},
        headings=["1", "6.1", "7.2"],
    )
    failures = check_section_scope(registry, prereg)
    assert any("cited by no Study-1 entry" in f and "6.1" in f for f in failures)


def test_a_section_classified_both_ways_is_a_violation(tmp_path: Path) -> None:
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1", "7.2"]},
        headings=["1", "7.2"],
    )
    assert any("both ways" in f for f in check_section_scope(registry, prereg))


def test_a_scope_list_naming_an_absent_section_is_a_violation(tmp_path: Path) -> None:
    """Catches a renumbered or deleted section leaving a stale classification behind."""
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1", "4.9"]},  # 4.9 is not in the document
        headings=["1", "7.2"],
    )
    assert any(
        "absent from pre_registration.md" in f for f in check_section_scope(registry, prereg)
    )


# ---------------------------------------------------------------------------
# The E1 burn-down — the bound that makes review terminate
# ---------------------------------------------------------------------------


def _burn_down_fixture(tmp_path: Path, surface: dict[str, object]) -> tuple[Path, Path]:
    return _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"why": ["6.1", "10"]},
        headings=["7.2", "6.1", "10"],
        e1_surface=surface,
    )


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_burn_down_accepts_an_exact_partition(tmp_path: Path) -> None:
    registry, prereg = _burn_down_fixture(
        tmp_path,
        {"carries_commitments": ["6.1"], "no_rules": ["10"], "remaining": 1},
    )
    assert check_section_scope(registry, prereg) == []


def test_burn_down_catches_a_section_in_neither_list(tmp_path: Path) -> None:
    """The check that makes the count mean anything.

    Without it a section leaves the burn-down by being unclassified, so ``remaining`` falls
    without any reconciliation having happened — a bound that shrinks by omission is not a
    bound. This is the same failure shape as a roster-driven gate whose roster silently
    narrows, which is this project's most-rediscovered defect.
    """
    registry, prereg = _burn_down_fixture(
        tmp_path,
        {"carries_commitments": ["6.1"], "no_rules": [], "remaining": 1},
    )
    failures = check_section_scope(registry, prereg)
    assert any("in neither list" in f and "10" in f for f in failures), failures


def test_burn_down_catches_a_partition_naming_a_section_that_is_not_unreconciled(
    tmp_path: Path,
) -> None:
    """The converse of the neither-list check, and it survived a mutation without this.

    A partition that names a *reconciled* section — or one absent from the protocol — would
    inflate ``remaining`` with sections that are not on the surface at all, making the
    burn-down look larger than it is and its progress look slower. Found by mutating
    ``extra`` to the empty set: every other burn-down test still passed.
    """
    registry, prereg = _burn_down_fixture(
        tmp_path,
        {
            "carries_commitments": ["6.1", "7.2"],  # 7.2 is reconciled, not unreconciled
            "no_rules": ["10"],
            "remaining": 2,
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("not unreconciled" in f and "7.2" in f for f in failures), failures


def test_burn_down_catches_a_count_that_disagrees_with_its_list(tmp_path: Path) -> None:
    registry, prereg = _burn_down_fixture(
        tmp_path,
        {"carries_commitments": ["6.1"], "no_rules": ["10"], "remaining": 7},
    )
    assert any("remaining=7" in f for f in check_section_scope(registry, prereg))


def test_burn_down_catches_a_count_above_the_ceiling(tmp_path: Path) -> None:
    """The bound may only decrease; growing it must require editing the pinned constant."""
    sections = [f"6.{i}" for i in range(1, E1_SURFACE_CEILING + 3)]
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"why": sections},
        headings=["7.2", *sections],
        e1_surface={
            "carries_commitments": sections,
            "no_rules": [],
            "remaining": len(sections),
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("exceeds E1_SURFACE_CEILING" in f for f in failures), failures


def test_burn_down_catches_a_no_rules_section_that_is_a_commitment_source(
    tmp_path: Path,
) -> None:
    """A section declared to carry no rules cannot be what a commitment derives from.

    If it is, the section was misfiled and the E1 surface has been under-counted — the
    burn-down would report fewer sections remaining than actually carry rules.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"why": ["6.1", "10"]},
        headings=["7.2", "6.1", "10"],
        cites="docs/pre_registration.md §10",
        e1_surface={"carries_commitments": ["6.1"], "no_rules": ["10"], "remaining": 1},
    )
    failures = check_section_scope(registry, prereg)
    assert any("carry no rules" in f and "10" in f for f in failures), failures


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_a_no_rules_section_merely_discussed_in_a_note_is_not_misfiled(
    tmp_path: Path,
) -> None:
    """The near-miss, and the reason the check reads ``source`` rather than the whole entry.

    ``prereg_sections_cited`` scans ``source``, ``statement`` and ``note``. That looser set is
    correct for "a reconciled section must be cited somewhere" and wrong for this restrictive
    check: a section *discussed* in a note has not been filed against. Measured on the gate's
    first run — ``s1-permutation-count`` mentions §6 in prose about the §6.9 battery, and the
    loose set reported a misfiling that does not exist.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"why": ["6.1", "10"]},
        headings=["7.2", "6.1", "10"],
        cites="docs/pre_registration.md §7.2",
        e1_surface={"carries_commitments": ["6.1"], "no_rules": ["10"], "remaining": 1},
    )
    assert check_section_scope(registry, prereg) == []


def test_the_real_registry_declares_the_burn_down(tmp_path: Path) -> None:
    """Power: the shipped registry must actually carry the block, not just the fixtures.

    Guards the case where every assertion above passes on synthetic data while the real
    registry has no ``e1_surface`` at all — `docs/testing_instructions.md` §2.8.
    """
    import yaml as _yaml

    scope = _yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "docs" / "commitment_registry.yaml").read_text(
            encoding="utf-8"
        )
    )["coverage"]["section_scope"]
    surface = scope["e1_surface"]
    bearing = set(surface["carries_commitments"])
    unreconciled = {x for v in scope["unreconciled"].values() for x in (v or [])}
    assert surface["remaining"] == len(bearing) <= E1_SURFACE_CEILING
    assert bearing | set(surface["no_rules"]) == unreconciled
    # The two E2s the 2026-08-27 mmd/ round found sat in §6.7 and §6.9.4. The check that
    # matters is that neither can be LOST — filed as rule-free, or dropped from the scope
    # lists entirely — because that is how a burn-down shrinks by omission instead of by work.
    #
    # It must NOT assert they stay in `carries_commitments`. That set is by construction the
    # *unreconciled* commitment-bearing sections (`_check_e1_surface` enforces
    # `carries_commitments | no_rules == unreconciled`), so requiring membership would freeze
    # both sections as permanently unreconcilable — forbidding the one act the burn-down
    # exists to perform. The 2026-09-01 §6.9 round hit exactly that: reconciling §6.9.4 turned
    # this gate red, and the gate was mine. Found by RUNNING a registry proposal against it,
    # not by reading it.
    classified = bearing | set(scope["reconciled"])
    assert {"6.7", "6.9.4"} <= classified, (
        "§6.7 / §6.9.4 must stay classified — reconciled or on the surface, never dropped"
    )
    assert not ({"6.7", "6.9.4"} & set(surface["no_rules"])), (
        "§6.7 / §6.9.4 carry commitments; filing either as rule-free under-counts the surface"
    )


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_an_unreconciled_section_with_an_entry_is_not_a_violation(tmp_path: Path) -> None:
    """The near-miss that must NOT trip.

    Registering a commitment ahead of a full section sweep is exactly what the registry's
    "add an entry when a commitment is made, not when it is built" rule asks for. Flagging
    it would punish the behaviour the registry wants.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=[],
        unreconciled={"not yet swept": ["1", "7.2"]},
        headings=["1", "7.2"],
        cites="docs/pre_registration.md §7.2",
    )
    assert check_section_scope(registry, prereg) == []


def test_a_section_cited_for_another_document_does_not_count_as_coverage(
    tmp_path: Path,
) -> None:
    """Attribution is by nearest preceding document, not by bare `§` proximity.

    An entry may legitimately cite `proposal_v2.tex §8` and `pre_registration.md §5` in one
    source string — `s1-out-of-bound-sensitivity` does. Counting the first as
    pre-registration coverage would invent coverage that is not there.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
        cites="docs/proposal_v2.tex §7.2 (the proposal's section, not the protocol's)",
    )
    failures = check_section_scope(registry, prereg)
    assert any("cited by no Study-1 entry" in f and "7.2" in f for f in failures)


def test_a_phantom_symbol_is_caught_under_any_status(tmp_path: Path) -> None:
    """A broken claim wearing an absence status is still a broken claim.

    The symbol and `exercised_by` checks sat inside the `BUILT_STATUSES` branch until
    2026-09-08, so a `deferred` or `absent` entry could name a function and a test file that
    do not exist and the gate stayed green. That defeats this module's own stated asymmetry —
    "fails on broken claims, never on honest absence" — because the gate could not tell a
    phantom symbol from an honest gap.

    Honest absence remains free: it is `symbols: []`, asserted by the sibling test below.
    """
    registry = tmp_path / "registry.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "deferred-with-phantoms",
                        "study": 1,
                        "source": "synthetic",
                        "statement": "s",
                        "status": "deferred",
                        "symbols": ["gcpsig.audit.commitments.no_such_function"],
                        "exercised_by": ["tests/audit/no_such_file.py"],
                        "note": "deferred, with a reason",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    report = check_registry(registry)
    assert not report.ok
    joined = " ".join(report.violations)
    assert "does not resolve" in joined
    assert "exercised_by file missing" in joined


def test_an_honest_absence_carrying_no_claims_still_passes(tmp_path: Path) -> None:
    """The other half of the asymmetry: `symbols: []` under an absence status is correct."""
    registry = tmp_path / "registry.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "honestly-absent",
                        "study": 1,
                        "source": "synthetic",
                        "statement": "s",
                        "status": "absent",
                        "symbols": [],
                        "exercised_by": [],
                        "note": "not built; this is the backlog",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert check_registry(registry).ok


# --------------------------------------------------------------------------------------
# The classification universe — found 2026-09-08 by the invariants lens (I5, I8)
# --------------------------------------------------------------------------------------


def test_an_unnumbered_section_added_to_the_protocol_must_be_classified(tmp_path: Path) -> None:
    """The gate's stated guarantee is "every section", and it meant "every numbered section".

    The universe came from a regex requiring a leading digit, so the single most
    commitment-dense block of the protocol — `## Appendix A — Locked Hyperparameter Table`,
    40+ pre-committed values — could be neither `reconciled` nor `unreconciled` nor counted in
    `E1_SURFACE_CEILING`, while a `## 14.` failed loudly. A future `## Appendix B` escaped.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
        raw_headings=["## Appendix B — Locked Hyperparameter Table II"],
    )
    failures = check_section_scope(registry, prereg)
    assert any("in no scope list" in f and "Appendix B" in f for f in failures), failures


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_an_unnumbered_section_is_classified_by_its_label_not_its_title(tmp_path: Path) -> None:
    """So retitling a section does not silently unclassify it — or classify a phantom."""
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"], "appendices": ["Appendix B"]},
        headings=["1", "7.2"],
        raw_headings=["## Appendix B — a title nobody classified against"],
    )
    assert check_section_scope(registry, prereg) == []


def test_a_heading_inside_a_fenced_block_is_not_a_section(tmp_path: Path) -> None:
    """§13 documents the amendment format by SHOWING it — a fenced `## YYYY-MM-DD — <title>`.

    A template is not a section. Numbered-only matching never saw it; a heading universe does,
    so the fence strip is load-bearing rather than defensive.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
    )
    prereg.write_text(
        prereg.read_text() + "\n\n## 13. Amendment Log\n\n```\n## YYYY-MM-DD — <short title>\n```\n"
    )
    failures = check_section_scope(registry, prereg)
    assert any("13" in f for f in failures), "premise: the real §13 heading IS seen"
    assert not any("YYYY" in f for f in failures), failures


def test_the_live_protocol_has_its_unnumbered_sections_classified() -> None:
    """Exercised against the real document, not a fixture in the shape the pattern expects.

    `docs/testing_instructions.md` §2.8: a pattern that scans a real document must be run
    against that document. The oracle is the file — grep it for `##` headings that carry no
    number and check the universe reports exactly those.
    """
    from gcpsig.audit.commitments import PRE_REGISTRATION_PATH, prereg_section_labels

    labels = prereg_section_labels()
    unnumbered = {label for label in labels if not label[0].isdigit()}
    assert unnumbered == {"Appendix A", "Lock-in clause"}, sorted(unnumbered)
    text = (Path(__file__).resolve().parents[2] / PRE_REGISTRATION_PATH).read_text()
    assert "## Appendix A — Locked Hyperparameter Table" in text  # the premise
    assert check_section_scope() == []


@pytest.mark.parametrize(
    "document",
    ["commitments:\n  - \n", "commitments:\n  - just a bare string\n"],
    ids=["empty-list-item", "scalar-list-item"],
)
def test_a_malformed_entry_raises_value_error_not_a_type_error(
    tmp_path: Path, document: str
) -> None:
    """The `Raises` section promises ValueError for every malformed document, and the
    distinction is load-bearing: a structured failure is a failed gate, an unexpected one is a
    broken gate. An empty list item reached `set(None)` and a scalar reached `"str".get`,
    raising TypeError and AttributeError respectively.
    """
    registry = tmp_path / "reg.yaml"
    registry.write_text(document)
    with pytest.raises(ValueError):
        load_registry(registry)


def test_an_unparseable_registry_fails_the_scope_gate_rather_than_crashing_it(
    tmp_path: Path,
) -> None:
    """`check_section_scope` read `document.get` off `None` on an empty file."""
    registry = tmp_path / "reg.yaml"
    registry.write_text("")
    with pytest.raises(ValueError):
        check_section_scope(registry)


# --------------------------------------------------------------------------------------
# Found 2026-09-08 by the seams lens (S4, S7, S8)
# --------------------------------------------------------------------------------------


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_an_unnumbered_section_can_actually_be_reconciled(tmp_path: Path) -> None:
    """The burn-down must be dischargeable for every section it contains.

    Round 2 put `Appendix A` and `Lock-in clause` into `carries_commitments`, and
    `check_section_scope` requires every `reconciled` section to be cited by a Study-1 entry —
    but the citation pattern was digits-only. So those two were **unreconcilable by
    construction**: moving either to `reconciled` produced a failure clearable only by moving
    it back, i.e. by undoing the work. The `§Label` citation form is the decision recorded in
    `_PREREG_CITATION`; the protocol is silent on it.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2", "Appendix A"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
        raw_headings=["## Appendix A — Locked Hyperparameter Table"],
        cites="docs/pre_registration.md §7.2 and §Appendix A",
    )
    assert check_section_scope(registry, prereg) == []


def test_a_bare_label_is_not_a_citation() -> None:
    """`§` is required, or any sentence mentioning the table becomes a filing claim."""
    from gcpsig.audit.commitments import Commitment, prereg_sections_cited

    def _entry(source: str) -> Commitment:
        return Commitment(
            id="x",
            study=1,
            source=source,
            statement="s",
            status="absent",
            symbols=(),
            exercised_by=(),
            wired_into=(),
            note="",
        )

    assert prereg_sections_cited(_entry("pre_registration.md §Appendix A")) == frozenset(
        {"Appendix A"}
    )
    assert prereg_sections_cited(_entry("pre_registration.md Appendix A")) == frozenset()
    assert prereg_sections_cited(
        _entry("pre_registration.md §7.6 and §Lock-in clause")
    ) == frozenset({"7.6", "Lock-in clause"})


def test_a_docstring_mention_does_not_discharge_a_wiring_claim(tmp_path: Path) -> None:
    """`_references_any` was a substring test, so prose — and a *longer* identifier — passed.

    Measured across all 57 live entries: exactly one `wired_into` claim was carried by nothing
    else. `s2-03-signature-object` claimed `study2/gdelt/sweep/engine.py`, whose only match was
    the string `MmdReducer` in three docstrings, two of them `LevelMmdReducer` — a different
    class in a different module. The composition is real but runs through the
    `SignatureProvider` / `StatisticReducer` protocols, which the entry now names.
    """
    from gcpsig.audit.commitments import _references_any

    module = tmp_path / "m.py"
    module.write_text(
        '"""Docstring naming LevelMmdReducer and MmdReducer and nothing else."""\n\n'
        "def run(provider, reducer):\n    return provider, reducer\n"
    )
    assert not _references_any(module, ("pkg.mod.MmdReducer",))
    module.write_text("from pkg.mod import MmdReducer\n\ndef run():\n    return MmdReducer()\n")
    assert _references_any(module, ("pkg.mod.MmdReducer",))


def test_a_leaf_name_is_not_matched_inside_a_longer_identifier(tmp_path: Path) -> None:
    """The substring hole specifically: `LevelMmdReducer` must not discharge `MmdReducer`."""
    from gcpsig.audit.commitments import _references_any

    module = tmp_path / "m.py"
    module.write_text("from pkg.mod import LevelMmdReducer\n\nx = LevelMmdReducer()\n")
    assert not _references_any(module, ("pkg.mod.MmdReducer",))


def test_the_two_export_rosters_agree() -> None:
    """`__all__` is written out for ruff's re-export analysis, so a test closes the drift.

    Kept as this package's own instance; the general case — all 18 lazy packages, both
    directions, plus "every declared name resolves" — is `tests/audit/test_lazy_export_rosters.py`
    (the l2/ chunk-2 reuse lens, R6: the rule was written once and applied to one package,
    then a second, while sixteen had no guard).
    """
    import gcpsig.audit as package

    assert set(package.__all__) == set(package._EXPORTS)


def test_the_source_scan_applies_the_attribution_rule(tmp_path: Path) -> None:
    """`_sections_in_source` fed the `misfiled` check and dropped the attribution rule.

    It tested `"pre_registration.md" in entry.source` and then took EVERY `§` in the field, so
    a source naming two documents credited both to the pre-registration — the exact error
    `_CITED_DOCS`' docstring warns about 200 lines above it. Measured on the live registry: 4 of
    57 entries over-collected, one of them crediting a real `proposal_v2.tex §8` as
    `pre_registration.md §8`. The remedy the `misfiled` message prescribes is to move a section
    into `carries_commitments`, i.e. to inflate the E1 burn-down on a citation to another
    document. Found by the reuse lens 2026-09-08.
    """
    from gcpsig.audit.commitments import Commitment, _sections_in_source

    entry = Commitment(
        id="x",
        study=1,
        status="absent",
        statement="s",
        note="",
        source=(
            "docs/proposal_v2.tex §9 (fixed robustness set, item 4) and "
            "docs/pre_registration.md §7.2 AS AMENDED by docs/amendments.md 2026-08-21"
        ),
        symbols=(),
        exercised_by=(),
        wired_into=(),
    )
    assert _sections_in_source(entry) == {"7.2"}


def test_a_live_entry_naming_two_documents_files_against_only_one() -> None:
    """Exercised against the real registry, per `docs/testing_instructions.md` §2.8.

    This asserted `_sections_in_source(e) - prereg_sections_cited(e) == set()` for every live
    entry until 2026-09-08, and that difference is **identically empty for every possible
    entry**: both call the same helper, and the second is given a superset of the first's text,
    which the nearest-preceding-document rule makes prefix-monotone. The reference computation
    was the code under test on a superset of its own input — `testing_instructions.md` §2.3.
    Deleting the attribution rule from the shared helper left it green, because both sides
    over-collected together. Found by the vacuity lens.

    The oracle is now the registry: `s1-out-of-bound-sensitivity`'s source names
    `proposal_v2.tex §9` and `pre_registration.md §8` and §5, so §9 must NOT be filed against
    the pre-registration, which has a §9 of its own. (This said §7.2 until 2026-09-08 — copied
    from the synthetic fixture in the sibling test above, so the stated oracle disagreed with the
    assertion beneath it. It read proposal §8 until 2026-10-08, when the §8 reconciliation found
    the entry citing the proposal's decision tree for its robustness set.)
    """
    from gcpsig.audit.commitments import _sections_in_source

    entry = next(e for e in load_registry() if e.id == "s1-out-of-bound-sensitivity")
    assert "proposal_v2.tex §9" in entry.source  # the premise
    assert _sections_in_source(entry) == {"5", "8"}, (
        f"§9 belongs to proposal_v2.tex; filed sections were {sorted(_sections_in_source(entry))}"
    )


# --------------------------------------------------------------------------------------
# `check_registry`'s own violation branches — found 2026-09-08 by the mutation campaign
#
# Eight `report.violations.append(...)` calls in `check_registry` could each be replaced by
# `pass` with the whole audit suite green (300 mutants over `src/gcpsig/audit/`, 80.3% killed).
# Several of the properties ARE tested — but by looping over `load_registry()` directly, which
# is `docs/testing_instructions.md` §2.5 exactly: "test every guard through its real entry
# point, not just the validator directly — mutate the CALL SITE to check, because a guard
# nothing calls is decoration and a green suite cannot tell the difference." A duplicate id
# and an unknown status were both asserted against the registry and never against the gate.
# --------------------------------------------------------------------------------------


def _registry_with(tmp_path: Path, entries: list[dict[str, object]]) -> Path:
    """A registry carrying exactly the given entries, with a well-formed coverage block."""
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": entries,
            }
        )
    )
    return registry


def _entry(**overrides: object) -> dict[str, object]:
    """A clean `implemented` entry that `check_registry` passes, before overrides."""
    base: dict[str, object] = {
        "id": "s1-clean",
        "study": 1,
        "source": "test",
        "statement": "s",
        "status": "implemented",
        "symbols": ["gcpsig.audit.commitments.check_registry"],
        "exercised_by": ["tests/audit/test_commitment_registry.py"],
        "wired_into": ["src/gcpsig/audit/commitments.py"],
    }
    base.update(overrides)
    return base


def test_an_exercise_claim_needs_a_test_that_names_a_symbol_on_a_study_one_file(
    tmp_path: Path,
) -> None:
    """A built entry whose ``exercised_by`` files name none of its symbols is a false claim.

    Until 2026-09-12 the gate checked only that the files existed, and four built entries listed
    test files naming none of their symbols (the l2/ chunk-2 commitments lens). The fixture's file
    is a real Study 1 test, so the violation cannot be the missing-file one; its premise is
    asserted, not assumed. The original case's file was a Study 2 test, and it moved with it to a
    private test file on 2026-12-06 (the repository split, step 1).
    """
    unrelated = "tests/paths/test_window.py"
    text = (Path(__file__).resolve().parents[2] / unrelated).read_text(encoding="utf-8")
    assert "check_registry" not in text  # the premise: this file names no symbol of the entry
    report = check_registry(_registry_with(tmp_path, [_entry(exercised_by=[unrelated])]))
    assert [v for v in report.violations if "no exercised_by file references" in v], format_report(
        report
    )

    # lenient grain: one file naming a symbol carries the claim for a list that also has others
    both = [unrelated, "tests/audit/test_commitment_registry.py"]
    assert check_registry(_registry_with(tmp_path, [_entry(exercised_by=both)])).ok

    # built statuses only: an `absent` entry's exercised_by documents the gap, it claims nothing
    absent = _entry(
        status="absent", exercised_by=[unrelated], wired_into=[], note="documents the gap"
    )
    report = check_registry(_registry_with(tmp_path, [absent]))
    assert not [v for v in report.violations if "no exercised_by file references" in v]


def test_the_clean_fixture_passes_the_gate(tmp_path: Path) -> None:
    """The control: a guard rejecting everything would satisfy every case below."""
    report = check_registry(_registry_with(tmp_path, [_entry()]))
    assert report.ok, format_report(report)


@pytest.mark.parametrize(
    ("case", "entries", "expected"),
    [
        (
            "duplicate-id",
            [_entry(), _entry()],
            "duplicate id",
        ),
        (
            "unknown-status",
            [_entry(status="nearly-done")],
            "unknown status",
        ),
        (
            "absence-without-a-note",
            [_entry(status="absent", symbols=[], exercised_by=[], wired_into=[], note="")],
            "requires a note",
        ),
        (
            "built-with-no-symbols",
            [_entry(symbols=[])],
            "no symbols listed",
        ),
        (
            "built-with-nothing-exercising-it",
            [_entry(exercised_by=[])],
            "exercised_by",
        ),
        (
            "implemented-with-no-production-path",
            [_entry(wired_into=[])],
            "wired_into is empty",
        ),
        (
            "symbol-that-does-not-resolve",
            [_entry(symbols=["gcpsig.audit.commitments.no_such_function"])],
            "does not resolve",
        ),
        (
            "exercised-by-a-file-that-is-not-there",
            [_entry(exercised_by=["tests/audit/test_nothing_here.py"])],
            "exercised_by file missing",
        ),
    ],
)
def test_check_registry_reports_each_violation_through_the_gate(
    tmp_path: Path, case: str, entries: list[dict[str, object]], expected: str
) -> None:
    """Each branch is exercised through `check_registry`, not through its own property."""
    report = check_registry(_registry_with(tmp_path, entries))
    assert not report.ok, f"{case}: the gate passed a registry that violates it"
    assert any(expected in violation for violation in report.violations), (
        f"{case}: expected a violation mentioning {expected!r}, got {report.violations}"
    )


def test_a_symbol_whose_root_package_is_absent_does_not_resolve() -> None:
    """The final `return False` of `_symbol_resolves`, reached only when NO prefix imports.

    `test_absent_symbols_do_not_resolve` uses paths like `gcpsig.paths.window.NoSuchThing`,
    where the module DOES import and the inner `return False` fires. Flipping the outer one to
    `return True` — making every unresolvable symbol resolve, and the registry's symbol check
    unable to fail at all — survived the whole suite.
    """
    assert not _symbol_resolves("notapackage.thing")
    assert not _symbol_resolves("notapackage")


def test_a_two_part_symbol_resolves() -> None:
    """The loop's lower bound: `range(len(parts), 0, -1)` must reach a split of 1.

    With the stop mutated to 1 the single-part module prefix is never tried, so a
    `module.NAME` symbol stops resolving — inside this function's stated contract
    ("``pkg.mod``, ``pkg.mod.NAME`` or ``pkg.mod.Class.member``"). Every symbol in the live
    registry is longer, so nothing caught it. A stdlib pair is used deliberately: it needs a
    *one-part* importable prefix, and every `gcpsig` symbol has at least two.
    """
    assert _symbol_resolves("json.loads")
    assert not _symbol_resolves("json.no_such_name")


def test_burn_down_catches_a_section_in_both_partitions(tmp_path: Path) -> None:
    """`carries_commitments` and `no_rules` are a partition; overlap is a violation.

    `test_a_section_classified_both_ways_is_a_violation` covers the *scope* lists
    (reconciled / unreconciled), which is a different check one level up.
    """
    registry, prereg = _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"narrative": ["1"]},
        headings=["1", "7.2"],
        e1_surface={"carries_commitments": ["1"], "no_rules": ["1"], "remaining": 1},
    )
    failures = check_section_scope(registry, prereg)
    assert any("both carries_commitments and no_rules" in f for f in failures), failures


def test_an_attribute_reference_counts_as_using_a_symbol(tmp_path: Path) -> None:
    """`_code_identifiers` collects `node.attr`; dropping that line survived the suite.

    A module that composes a helper as `mod.helper(...)` rather than importing its name would
    stop counting as wired, which is a false failure — the outcome `_references_any`'s own
    docstring calls worse than a false pass.
    """
    from gcpsig.audit.commitments import _references_any

    module = tmp_path / "m.py"
    module.write_text("import pkg.mod\n\ndef run():\n    return pkg.mod.MmdReducer()\n")
    assert _references_any(module, ("pkg.mod.MmdReducer",))


def test_the_section_scope_gate_is_wired_into_the_registry_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`check_registry()` must actually run `check_section_scope()`, not merely coexist with it.

    Two mutants survived here — dropping the `extend` call, and inverting the `path is None`
    guard that decides when it runs. Neither is observable through the live registry, which is
    clean: the scope gate returning nothing and the scope gate never running look identical.
    That is `docs/testing_instructions.md` §2.1's worked example in miniature — a control whose
    verdict no test reads — so the wiring is asserted directly.
    """
    import gcpsig.audit.commitments as module

    monkeypatch.setattr(module, "check_section_scope", lambda: ["sentinel: scope gate ran"])
    report = module.check_registry()
    assert "sentinel: scope gate ran" in report.violations, (
        "check_registry() did not run check_section_scope(); the scope gate is unwired"
    )


def test_the_burn_down_ceiling_is_tight() -> None:
    """The ceiling must equal the surface, not merely bound it.

    `_check_e1_surface` fails only when `remaining > E1_SURFACE_CEILING`, so raising the
    constant by one is invisible — and a ceiling sitting above the truth is a ratchet with
    slack in it, which is what the constant exists to prevent ("the burn-down may only
    shrink"). Reconciling a section must lower both in the same commit, which is the discipline
    `GRANDFATHERED` and `PINNED` already carry. Found by the mutation campaign, 2026-09-08.
    """
    surface = yaml.safe_load(REGISTRY_PATH_ABS.read_text())["coverage"]["section_scope"][
        "e1_surface"
    ]
    assert surface["remaining"] == E1_SURFACE_CEILING, (
        f"remaining={surface['remaining']} but E1_SURFACE_CEILING={E1_SURFACE_CEILING}; "
        "lower the constant in the same commit that shrinks the surface"
    )


# ---------------------------------------------------------------------------
# The verdict surface — the denominator for the `verdict` stake class
# ---------------------------------------------------------------------------


def _verdict_fixture(tmp_path: Path, surface: dict[str, object]) -> tuple[Path, Path]:
    return _scope_fixture(
        tmp_path,
        reconciled=["7.2"],
        unreconciled={"why": ["6.1", "10"]},
        headings=["7.2", "6.1", "10"],
        verdict_surface=surface,
    )


@pytest.mark.usefixtures("_ceiling_clear_of_the_fixture")
def test_verdict_surface_accepts_a_well_formed_block(tmp_path: Path) -> None:
    registry, prereg = _verdict_fixture(
        tmp_path,
        {
            "slots": [
                {"id": "a", "source": "7.2", "alphabet": 5, "pinned": True},
                {"id": "b", "source": "6.1", "alphabet": 2, "pinned": False},
            ],
            "open_sinks": [],
            "remaining": 1,
        },
    )
    assert check_section_scope(registry, prereg) == []


def test_verdict_surface_catches_a_count_that_disagrees_with_its_list(tmp_path: Path) -> None:
    """The check that found a real error before the gate it belongs to was finished.

    The block was written declaring ``remaining: 31`` against 30 slots. A count that can
    drift from the list it counts is not a denominator.
    """
    registry, prereg = _verdict_fixture(
        tmp_path,
        {
            "slots": [
                {"id": "a", "source": "7.2", "alphabet": 5, "pinned": False},
                {"id": "b", "source": "6.1", "alphabet": 2, "pinned": False},
            ],
            "open_sinks": [],
            "remaining": 7,
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("remaining=7" in f and "unpinned" in f for f in failures), failures


def test_verdict_surface_catches_a_count_above_the_ceiling(tmp_path: Path) -> None:
    """The bound may only decrease; growing it must require editing the pinned constant."""
    slots = [
        {"id": f"slot-{i}", "source": "7.2", "alphabet": 2, "pinned": False}
        for i in range(VERDICT_PIN_CEILING + 2)
    ]
    registry, prereg = _verdict_fixture(
        tmp_path, {"slots": slots, "open_sinks": [], "remaining": len(slots)}
    )
    failures = check_section_scope(registry, prereg)
    assert any("exceeds VERDICT_PIN_CEILING" in f for f in failures), failures


def test_verdict_surface_catches_a_slot_citing_a_section_that_does_not_exist(
    tmp_path: Path,
) -> None:
    """A renumbered section must not leave a slot pointing at nothing."""
    registry, prereg = _verdict_fixture(
        tmp_path,
        {
            "slots": [{"id": "a", "source": "99.9", "alphabet": 2, "pinned": True}],
            "open_sinks": [],
            "remaining": 0,
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("not a pre-registration heading" in f for f in failures), failures


def test_verdict_surface_catches_a_slot_missing_its_pinned_flag(tmp_path: Path) -> None:
    """A slot without ``pinned`` would be silently uncounted rather than loudly wrong."""
    registry, prereg = _verdict_fixture(
        tmp_path,
        {
            "slots": [{"id": "a", "source": "7.2", "alphabet": 2}],
            "open_sinks": [],
            "remaining": 0,
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("missing" in f and "pinned" in f for f in failures), failures


def test_verdict_surface_catches_a_duplicate_slot_id(tmp_path: Path) -> None:
    registry, prereg = _verdict_fixture(
        tmp_path,
        {
            "slots": [
                {"id": "a", "source": "7.2", "alphabet": 2, "pinned": True},
                {"id": "a", "source": "6.1", "alphabet": 2, "pinned": True},
            ],
            "open_sinks": [],
            "remaining": 0,
        },
    )
    failures = check_section_scope(registry, prereg)
    assert any("duplicate slot id" in f for f in failures), failures


def test_the_verdict_ceiling_is_tight() -> None:
    """The ceiling must EQUAL the surface, not merely bound it.

    ``_check_verdict_surface`` fails only when ``remaining > VERDICT_PIN_CEILING``, so
    raising the constant by one is invisible — and a ceiling sitting above the truth is a
    ratchet with slack in it, which is what the constant exists to prevent. Pinning a slot
    must lower both in the same commit. Same discipline as
    ``test_the_burn_down_ceiling_is_tight``, which the 2026-09-08 mutation campaign added
    to ``E1_SURFACE_CEILING`` for exactly this reason.
    """
    surface = yaml.safe_load(REGISTRY_PATH_ABS.read_text())["coverage"]["verdict_surface"]
    assert surface["remaining"] == VERDICT_PIN_CEILING, (
        f"remaining={surface['remaining']} but VERDICT_PIN_CEILING={VERDICT_PIN_CEILING}; "
        "lower the constant in the same commit that pins a slot"
    )


def test_the_real_verdict_surface_is_well_formed() -> None:
    """Power test against the shipped registry, not a fixture.

    Every slot names a real pre-registration section, ids are unique, and the declared
    count is the number actually unpinned.
    """
    surface = yaml.safe_load(REGISTRY_PATH_ABS.read_text())["coverage"]["verdict_surface"]
    slots = surface["slots"]
    labels = prereg_section_labels()

    assert len({s["id"] for s in slots}) == len(slots), "duplicate slot ids"
    unknown = sorted({s["source"] for s in slots} - labels)
    assert not unknown, f"slots cite sections that are not headings: {unknown}"
    assert surface["remaining"] == sum(1 for s in slots if not s["pinned"])
    # §7.5 is excluded as a SINK, not forgotten: it emits a label from a closed pair and
    # nothing routes out of it into a stamp.
    assert surface["open_sinks"] == ["7.5"]


def test_a_study_one_shell_driver_in_wired_into_is_a_violation_not_a_crash(
    tmp_path: Path,
) -> None:
    """The identifier check parses Python; a driver path made the gate raise SyntaxError.

    ``load_registry`` promises that a malformed document is a *failed* gate, not a broken one, and
    the same holds for a claim the checker cannot read (K2, the ``scripts/hpc/`` drivers
    commitments lens, 2026-09-24). The original case named the second study's acquisition drivers
    and moved with them to a private test file on 2026-12-06 (the repository split, step 1); these
    are Study 1's own, a shell script and a job file.
    """
    for driver in (
        "scripts/hpc/gate/vanda_gate.sh",
        "scripts/hpc/calibration/study1_calibration.pbs",
    ):
        for field in ("wired_into", "exercised_by"):
            report = check_registry(_registry_with(tmp_path, [_entry(**{field: [driver]})]))
            assert [v for v in report.violations if "not a Python file" in v], format_report(report)


def test_an_entry_key_the_gate_does_not_read_is_refused(tmp_path: Path) -> None:
    """An unknown field was dropped silently — even one naming a file that does not exist (K2)."""
    with pytest.raises(ValueError):
        load_registry(_registry_with(tmp_path, [_entry(driven_by=["scripts/hpc/nowhere.sh"])]))
