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
    NOTE_REQUIRED_STATUSES,
    VALID_STATUSES,
    check_registry,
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
