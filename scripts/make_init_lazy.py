r"""Rewrite a package ``__init__.py`` to resolve its re-exports lazily (PEP 562).

**The problem.** ``gcpsig``'s package inits re-export eagerly, so importing one leaf module
imports the package's whole surface — and transitively, most of the codebase. Measured
2026-08-04: ``import gcpsig.study2.gdelt.sweep.lattice`` loads **78 modules in 1.39 s**, and
``lattice.py`` itself imports nothing outside the sweep. Twelve packages do this, so the
effect compounds: ``sweep`` reaches ``l2``, which reaches ``chunked.py``.

Two costs. Every CLI invocation pays the import; and **no subset of the codebase can be
imported in isolation**, which is what forced the Study 2 review branch to ship as a
non-runnable reading surface (its closure was ~19,400 lines against an 8,000-line limit).

**The transform.** Module-level ``__getattr__`` (PEP 562) resolves each re-export on first
access and caches it in ``globals()``. ``from pkg import Name`` behaves identically; what
changes is only *when* the submodule is imported. The original import block is preserved
verbatim under ``if TYPE_CHECKING:`` so mypy and IDEs see exactly what they saw before.

**What this cannot change.** Only import timing. No call is moved, no value recomputed. The
verification is nonetheless mechanical, not argued: ``--verify`` re-imports the package and
asserts every ``__all__`` name resolves to the *same object* it did before the rewrite.

Usage::

    python scripts/make_init_lazy.py src/gcpsig/study2/gdelt/sweep/__init__.py
    python scripts/make_init_lazy.py --verify gcpsig.study2.gdelt.sweep
"""

from __future__ import annotations

import argparse
import ast
import importlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_TEMPLATE = '''{docstring}

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
{typing_block}

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {{
{exports}
}}


def __getattr__(name: str) -> Any:
    """Resolve a re-export on first access, then cache it in the module globals (PEP 562)."""
    try:
        module, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {{__name__!r}} has no attribute {{name!r}}") from None
    value = getattr(importlib.import_module(f".{{module}}", __name__), attribute)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Keep tab-completion and ``dir()`` working despite the lazy resolution."""
    return sorted(__all__)


__all__ = [
{all_entries}
]
'''


def _rewrite(path: Path) -> str:
    """Build the lazy replacement for ``path``'s eager re-export block."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    package = ".".join(path.parent.parts[path.parent.parts.index("gcpsig") :])

    docstring = ast.get_docstring(tree, clean=False)
    if docstring is None:
        raise SystemExit(f"{path}: no module docstring; refusing to rewrite")

    exports: dict[str, tuple[str, str]] = {}
    import_lines: list[str] = []
    all_entries: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith(package):
            submodule = node.module[len(package) :].lstrip(".")
            if not submodule:
                continue  # `from . import x` — not a name re-export
            for alias in node.names:
                exports[alias.asname or alias.name] = (submodule, alias.name)
            import_lines.append(ast.get_source_segment(source, node) or "")
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets
        ):
            value = node.value
            if isinstance(value, ast.List):
                all_entries = [e.value for e in value.elts if isinstance(e, ast.Constant)]

    if not exports:
        raise SystemExit(f"{path}: no package-internal re-exports found; nothing to do")
    missing = sorted(set(all_entries) - set(exports))
    if missing:
        raise SystemExit(f"{path}: __all__ names with no import: {missing}")

    return _TEMPLATE.format(
        docstring=f'"""{docstring}"""',
        typing_block="\n".join(
            "\n".join(f"    {line}" for line in block.splitlines()) for block in import_lines
        ),
        exports="\n".join(
            f'    "{name}": ("{mod}", "{attr}"),' for name, (mod, attr) in sorted(exports.items())
        ),
        all_entries="\n".join(f'    "{name}",' for name in sorted(all_entries or exports)),
    )


def _verify(package: str, before: dict[str, str]) -> None:
    """Assert every ``__all__`` name still resolves to the same object."""
    module = importlib.import_module(package)
    after = {name: _identity(getattr(module, name)) for name in module.__all__}
    if set(before) != set(after):
        raise SystemExit(f"{package}: __all__ changed: {set(before) ^ set(after)}")
    drifted = {k for k in before if before[k] != after[k]}
    if drifted:
        raise SystemExit(
            f"{package}: {len(drifted)} name(s) resolve differently: {sorted(drifted)}"
        )
    print(f"  {package}: {len(after)} exports resolve identically")


def _identity(obj: object) -> str:
    """Describe what a name resolves to, stably (module + qualname, else repr)."""
    mod = getattr(obj, "__module__", None)
    qual = getattr(obj, "__qualname__", None)
    return f"{mod}.{qual}" if mod and qual else f"{type(obj).__name__}:{obj!r}"


def main() -> int:
    """Rewrite the named ``__init__.py`` files, or verify a package's exports."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", help="__init__.py paths, or packages with --verify")
    parser.add_argument(
        "--verify", action="store_true", help="compare exports against HEAD (via a temp worktree)"
    )
    args = parser.parse_args()

    if args.verify:
        # The baseline is captured from a throwaway git worktree at HEAD. Before
        # 2026-08-25 the snapshot subprocess ran in the CURRENT tree, so `--verify`
        # compared the tree to itself and could not fail on the drift it names —
        # demonstrated with a package whose `alpha` resolved to `beta`: it reported
        # "2 exports resolve identically" and exited 0. Eighteen of twenty-three
        # `__init__.py` under `src/gcpsig/` were rewritten by this tool, and this was
        # the only stated check on the transform.
        with tempfile.TemporaryDirectory() as tmp:
            add = subprocess.run(
                ["git", "worktree", "add", "--detach", "-q", tmp, "HEAD"],
                capture_output=True,
                text=True,
                check=False,
            )
            if add.returncode != 0:
                raise SystemExit(f"cannot create a HEAD worktree for the baseline\n{add.stderr}")
            try:
                env = {**os.environ, "PYTHONPATH": str(Path(tmp) / "src")}
                for package in args.targets:
                    probe = subprocess.run(
                        [sys.executable, "-c", _SNAPSHOT % package],
                        capture_output=True,
                        text=True,
                        check=False,
                        cwd=tmp,
                        env=env,
                    )
                    if probe.returncode != 0:
                        raise SystemExit(f"{package}: HEAD snapshot failed\n{probe.stderr}")
                    baseline = dict(
                        line.split("\t", 1) for line in probe.stdout.splitlines() if "\t" in line
                    )
                    if not baseline:
                        raise SystemExit(
                            f"{package}: HEAD snapshot produced no exports — the baseline would "
                            "be empty and the comparison vacuous"
                        )
                    _verify(package, baseline)
            finally:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", tmp], capture_output=True, check=False
                )
        return 0

    for target in args.targets:
        path = Path(target)
        path.write_text(_rewrite(path), encoding="utf-8")
        print(f"  rewrote {path}")
    return 0


#: Run in a subprocess inside a git worktree at HEAD — that worktree is what makes this
#: the *pre-rewrite* tree. `PYTHONPATH` points at the worktree's `src/` so the import
#: resolves there rather than through the editable install of the working tree.
_SNAPSHOT = """
import importlib
m = importlib.import_module(%r)
for n in m.__all__:
    o = getattr(m, n)
    mod = getattr(o, '__module__', None); q = getattr(o, '__qualname__', None)
    print(n + '\\t' + (mod + '.' + q if mod and q else type(o).__name__ + ':' + repr(o)))
"""

if __name__ == "__main__":
    sys.exit(main())
