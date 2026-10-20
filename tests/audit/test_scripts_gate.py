"""The scripts gate (``gcpsig.audit.scripts_gate``): imports, main guards, and a mypy ratchet.

The live checks read the real ``scripts/`` tree. The power cases build a scratch tree whose scripts
fail in exactly the ways the gate exists for: a script importing a name ``src`` no longer has, and
one that does its work at import.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gcpsig.audit.scripts_gate import (
    import_failures,
    load_baseline,
    mypy_error_counts,
    ratchet_failures,
    script_files,
    unguarded,
)


def test_every_script_guards_its_work() -> None:
    assert unguarded() == []


@pytest.mark.slow
def test_every_script_imports() -> None:
    failures = import_failures()
    assert not failures, "\n".join(failures)


@pytest.mark.slow
def test_no_script_type_checks_worse_than_recorded() -> None:
    failures = ratchet_failures(load_baseline(), mypy_error_counts())
    assert not failures, "\n".join(failures)


def test_the_gate_covers_the_scripts_and_leaves_out_the_mutation_harness() -> None:
    covered = {str(p) for p in script_files()}
    assert "scripts/study1_phase4_control_run.py" in covered
    assert "scripts/diagnostics/float_reproducibility_probe.py" in covered
    assert not any(p.startswith("scripts/mutation/") for p in covered)


def _tree(tmp_path: Path, scripts: dict[str, str]) -> Path:
    (tmp_path / "scripts").mkdir()
    for name, text in scripts.items():
        (tmp_path / "scripts" / name).write_text(text)
    return tmp_path


def test_catches_a_script_whose_src_import_is_gone(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        {
            "good.py": 'from gcpsig.config import RNG_SEED\n\nif __name__ == "__main__":\n    print(RNG_SEED)\n',
            "renamed.py": 'from gcpsig.config import NO_SUCH_NAME\n\nif __name__ == "__main__":\n    pass\n',
        },
    )
    failures = import_failures(root)
    assert len(failures) == 1 and failures[0].startswith("scripts/renamed.py")


def test_catches_a_script_that_works_at_import(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        {
            "guarded.py": 'def main() -> None:\n    pass\n\n\nif __name__ == "__main__":\n    main()\n',
            "bare.py": "import sys\nscale = float(sys.argv[1])\n",
        },
    )
    assert unguarded(root) == ["scripts/bare.py"]
    assert len(import_failures(root)) == 1  # the bare script reads its own path as a float


def test_the_ratchet_refuses_a_rise_and_a_fall_left_unrecorded() -> None:
    baseline = {"scripts/a.py": 3, "scripts/b.py": 1}
    assert ratchet_failures(baseline, {"scripts/a.py": 3, "scripts/b.py": 1}) == []
    rise = ratchet_failures(baseline, {"scripts/a.py": 4, "scripts/b.py": 1})
    assert len(rise) == 1 and "a.py" in rise[0]
    fall = ratchet_failures(baseline, {"scripts/a.py": 3})
    assert len(fall) == 1 and "b.py" in fall[0]
    new = ratchet_failures(baseline, {"scripts/a.py": 3, "scripts/b.py": 1, "scripts/c.py": 1})
    assert len(new) == 1 and "c.py" in new[0]
