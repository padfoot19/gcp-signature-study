"""A scratch repository built through the R′ route one commit at a time.

The Lock-in clause, "How R′ is made, recorded and checked" (amendment 2026-12-10, seventh entry):
R, the header recording it (H1), K, §7.8-D2's freeze F, the commit at which §11's check 2 fails;
then R′, made from that commit with K's two files and the freeze removed and the fix applied, its
amendment entry listing the files the fix changes; the header recording R′ after R (H2); and K′,
adding ``registered.yaml`` again. Each test moves one commit off this line to make the cell it
needs. The tests of the route's readers build their histories here
(``tests/audit/test_rprime_route.py``, ``tests/controls/runners/test_carry_over.py``,
``tests/audit/test_configs_held_to_k.py``).
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType

from gcpsig.audit.post_lock_freeze import (
    CALIBRATION_RECORD_REL,
    ERA_FREEZE_REL,
    REGISTERED_REL,
)
from tests._system_path import SYSTEM_PATH

_ROOT = Path(__file__).resolve().parents[2]

#: The lock date the header carries once registered.
LOCKED = "2027-01-10"
#: The date of R′'s amendment entry, after the lock.
FIX_DATE = "2027-02-01"
#: R′'s entry as the header names it beside R′'s hash.
FIX_ENTRY = f"amendment {FIX_DATE}"
#: The module the fix changes, and the module it leaves alone.
FIXED = "src/gcpsig/b.py"
UNTOUCHED = "src/gcpsig/a.py"
DRIVER = "scripts/drv.py"
CONFIG = "configs/rotten.txt"
#: The prime the header writes a later registration commit with, "R\u2032".
PRIME = "\u2032"

PREREG = """# Pre-Registration

**Status:** {status}
**Date:** {date}
**Companion code:** {code}

---

## 4. Sampling Plan

### 4.3 Sample splits (locked)

Main 2000-2015; tuning 1998-1999.

## 7. Inference Criteria

### 7.1 Decision zones

Clean rejection at p < 0.005.

## Appendix A — Locked Hyperparameter Table

| B | 10,000 |
"""


def header(*recorded: tuple[str, str | None]) -> str:
    """The pre-registration with ``recorded`` in its header: each ``(hash, entry named or None)``.

    R is written as R is recorded today ("the registration commit R `<hash>`"); each later one in
    the same form, "the registration commit R′ `<hash>`", with its entry named beside it.
    """
    if not recorded:
        return PREREG.format(status="DRAFT", date="_to be filled_", code="_tbd_")
    parts = []
    for index, (sha, named) in enumerate(recorded):
        mark = "R" + PRIME * index
        parts.append(f"the registration commit {mark} `{sha}`" + (f" ({named})" if named else ""))
    return PREREG.format(
        status="REGISTERED", date=LOCKED, code="the repository; " + "; ".join(parts)
    )


def entry(
    heading: str,
    *,
    declared: Sequence[str] | None,
    sections: str = f"the Lock-in clause; `{REGISTERED_REL}`, which R{PRIME} removes",
) -> str:
    """An amendment entry; ``declared`` is its "Files the fix changes" list, ``None`` for none."""
    text = (
        f"\n## {heading} — §11's check 2 failed on the code: a new registration commit R{PRIME}\n\n"
        "**Status of analysis at time of amendment:** post-lock; check 2 failed.\n\n"
        f"**Sections affected:** {sections}. No cascade into `proposal_v2.tex`.\n\n"
        "**Measurements affected:** none.\n"
    )
    if declared is not None:
        text += "\n**Files the fix changes:** " + ", ".join(f"`{p}`" for p in declared) + ".\n"
    return text


class History:
    """A git repository standing in for the project, built along the R′ route."""

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True)
        self.git("init", "-q")
        self.r = self.h1 = self.k = self.f = self.r_prime = self.h2 = self.k_prime = ""

    def git(self, *args: str) -> str:
        env = {"PATH": SYSTEM_PATH, "HOME": str(self.root), "GIT_CONFIG_NOSYSTEM": "1"}
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=self.root,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()

    def change(self, changes: Mapping[str, str | None]) -> None:
        for rel, text in changes.items():
            path = self.root / rel
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")

    def commit(self, message: str, changes: Mapping[str, str | None] | None = None) -> str:
        self.change(changes or {})
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def blob(self, commit: str, rel: str) -> str:
        return self.git("rev-parse", f"{commit}:{rel}")

    @property
    def prereg(self) -> Path:
        return self.root / "docs" / "pre_registration.md"

    def prereg_text(self) -> str:
        return self.prereg.read_text(encoding="utf-8")

    def record(self, *recorded: tuple[str, str | None], message: str = "the header") -> str:
        """Commit the header recording ``recorded``."""
        return self.commit(message, {"docs/pre_registration.md": header(*recorded)})

    # ------------------------------------------------------------------ the route, step by step

    def register(self, extra: Mapping[str, str] | None = None) -> History:
        """R, and H1, the header recording it."""
        self.r = self.commit(
            "R",
            {
                "docs/pre_registration.md": header(),
                "docs/amendments.md": "# Amendments\n",
                "src/gcpsig/__init__.py": "",
                UNTOUCHED: "A = 1\n",
                FIXED: "B = 1\n",
                DRIVER: "# the driver\n",
                CONFIG: "list\n",
                ".gitignore": ".venv/\n",
                **(extra or {}),
            },
        )
        self.h1 = self.record((self.r, None), message="H1: the header records R")
        return self

    def calibrate(self, record: str = "a lock record stand-in\n") -> str:
        """K (or K′): ``registered.yaml`` and the lock record, added."""
        return self.commit(
            "K", {REGISTERED_REL: "schema_version: 1\n", CALIBRATION_RECORD_REL: record}
        )

    def to_failure(self, record: str = "a lock record stand-in\n") -> History:
        """K, then F, the freeze, the commit at which check 2 fails."""
        self.k = self.calibrate(record)
        self.f = self.commit("F", {ERA_FREEZE_REL: "{}\n"})
        return self

    def make_r_prime(
        self,
        *,
        fix: Mapping[str, str | None] | None = None,
        declared: Sequence[str] | None = (FIXED,),
        heading: str = FIX_DATE,
        log: str | None = None,
        remove: Sequence[str] = (REGISTERED_REL, CALIBRATION_RECORD_REL, ERA_FREEZE_REL),
    ) -> str:
        """R′ from HEAD: K's files and the freeze removed (as given), the fix applied, the entry.

        ``log`` replaces the whole amendment log when given; otherwise the entry headed
        ``heading`` with ``declared`` is appended to it.
        """
        amendments = self.root / "docs" / "amendments.md"
        text = (
            log
            if log is not None
            else amendments.read_text(encoding="utf-8") + entry(heading, declared=declared)
        )
        changes: dict[str, str | None] = dict.fromkeys(remove)
        changes.update(fix if fix is not None else {FIXED: "B = 2  # the fix\n"})
        changes["docs/amendments.md"] = text
        self.r_prime = self.commit("R-prime: the fix", changes)
        return self.r_prime

    def record_r_prime(self, named: str | None = FIX_ENTRY) -> str:
        """H2: the header recording R and then R′, with its entry named beside it."""
        self.h2 = self.record((self.r, None), (self.r_prime, named), message="H2: R-prime recorded")
        return self.h2

    def route(
        self,
        *,
        fix: Mapping[str, str | None] | None = None,
        declared: Sequence[str] | None = (FIXED,),
    ) -> History:
        """The whole line to H2: R, H1, K, F, R′ (with ``fix`` and ``declared``), H2."""
        self.register().to_failure()
        self.make_r_prime(fix=fix, declared=declared)
        self.record_r_prime()
        return self


def load_script(rel: str, name: str) -> ModuleType:
    """Load the script at ``rel`` as module ``name``, registered so its dataclasses resolve."""
    sys.modules.pop(name, None)
    spec = importlib.util.spec_from_file_location(name, _ROOT / rel)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
