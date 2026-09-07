"""The commitment-registry gate, run as a test so CI enforces it.

This is the check no other gate in the project can perform: ruff, mypy and the rest verify
the code that exists; this verifies that the code the protocol *committed to* exists, is
exercised, and is actually composed into a production path.

It fails on broken claims and never on honest absence — see
:mod:`gcpsig.audit.commitments` for why that asymmetry is deliberate.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from gcpsig.audit.commitments import (
    BUILT_STATUSES,
    E1_SURFACE_CEILING,
    NOTE_REQUIRED_STATUSES,
    VALID_STATUSES,
    _symbol_resolves,
    check_registry,
    check_section_scope,
    format_report,
    load_registry,
)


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
    """A synthetic registry pinning the gate's core rules — including the wiring check."""
    module = tmp_path / "fake_module.py"
    module.write_text("# mentions nothing\n")
    registry = tmp_path / "reg.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "coverage": {"audited_sources": ["x"], "not_audited": ["y"]},
                "commitments": [
                    {
                        "id": "claims-wiring-it-lacks",
                        "study": 2,
                        "source": "test",
                        "statement": "s",
                        "status": "implemented",
                        "symbols": ["gcpsig.audit.commitments.check_registry"],
                        "exercised_by": ["tests/audit/test_commitment_registry.py"],
                        "wired_into": [str(module.relative_to(tmp_path))],
                    }
                ],
            }
        )
    )
    # The wired_into path is resolved against the repo root, so point the check at a
    # registry whose claim is false in the same way a real bad claim would be.
    report = check_registry(registry)
    assert not report.ok
    assert any("wired_into" in violation for violation in report.violations)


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
    with pytest.raises(ValueError, match="expected a mapping with a 'commitments' key"):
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

    Two things kept that invisible. ``test_implemented_requires_a_real_composition``
    points ``wired_into`` at a path under ``tmp_path``, but ``wired_into`` is
    resolved against the **repo root** — so that entry is rejected as
    ``wired_into file missing`` and ``_references_any`` is never called; its
    assertion (``"wired_into" in violation``) matches the missing-file message just
    as happily. And its stand-in module is the single line ``# mentions nothing``,
    which contains no dot, so even reached the slipped predicate would be False
    there — for the wrong reason.

    This entry names a **real repository file** that genuinely does not mention
    ``check_registry`` and is full of dots.
    """
    registry = _one_entry_registry(
        tmp_path, entry_id="claims-wiring-it-lacks", wired=["src/gcpsig/config.py"]
    )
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


def test_a_commitment_wired_only_into_the_other_study_is_a_violation(tmp_path: Path) -> None:
    """A `study: 1` entry composed only into Study 2 code must fail the gate.

    This is the shape of the 2026-08-05 external-review finding, encoded so it cannot recur
    silently. `s1-permutation-count` — the B >= 10,000 floor, a CLAUDE.md do-not-list item —
    was `study: 1`, `status: implemented`, with both `wired_into` paths under
    `src/gcpsig/study2/`. Every check the gate had at the time passed: the files existed and
    each genuinely referenced the symbol. So CI affirmed a Study 1 commitment was live while
    the confirmatory study was the one place the floor was not enforced.

    Uses the real files rather than fixtures, so the test also fails if that wiring is ever
    removed — the negative case has to be genuinely negative for the positive one to mean
    anything.
    """
    only_study2 = _study_scope_registry(
        tmp_path,
        ["src/gcpsig/study2/gdelt/sweep/phi.py", "src/gcpsig/study2/gdelt/sweep/split.py"],
    )
    report = check_registry(only_study2)
    assert any("wired ONLY into study 2" in v for v in report.violations), report.violations
    # The other checks must pass, or the violation above could be incidental.
    assert not any("wired_into file missing" in v for v in report.violations)
    assert not any("references none of its symbols" in v for v in report.violations)

    # The rule is "at least one path in its own study", not "all paths": a commitment may
    # legitimately also be wired into shared or cross-study code.
    both = _study_scope_registry(
        tmp_path,
        ["src/gcpsig/study2/gdelt/sweep/phi.py", "src/gcpsig/supervised/test_a.py"],
    )
    report = check_registry(both)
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
) -> tuple[Path, Path]:
    """Write a registry + pre-registration pair for the section-scope gate.

    ``e1_surface`` defaults to putting every unreconciled section in ``no_rules`` with
    ``remaining: 0``, which is a valid partition. That keeps the pre-existing scope tests
    testing what they were written to test; the burn-down assertions get their own fixtures
    below rather than riding along on someone else's.
    """
    prereg = tmp_path / "pre_registration.md"
    prereg.write_text("\n\n".join(f"## {h}. Section {h}\n\nbody" for h in headings))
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
