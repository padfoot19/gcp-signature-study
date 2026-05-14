"""Local stubs for the ``pyarrow`` package.

Discovered via ``mypy_path = "stubs"`` in ``pyproject.toml``. The
directory is named ``pyarrow`` rather than ``pyarrow-stubs`` because
mypy's ``mypy_path``-based discovery (1.20.2) only honours the
``<package>-stubs`` suffix for installed stub packages — for stubs on
``mypy_path`` mypy looks for a directory literally named after the
package. The PEP 561 ``-stubs`` form was tried first and silently
fell through to the installed ``pyarrow`` source; documenting the
gotcha so a future contributor who tidies "this should be
``pyarrow-stubs`` per PEP 561" reverts and rediscovers the same
behaviour.

PyArrow itself ships a ``py.typed`` marker plus a placeholder
``__init__.pyi`` whose only content is
``def __getattr__(name: str) -> Any: ...`` — every attribute access on
the installed package resolves to ``Any``. We keep the same fallback
here so mypy continues to type everything that is **not** covered by
an explicit stub (``pa.Table``, ``pa.Schema``, ``pa.array``, etc.) as
``Any``, exactly as it did before this stubs directory existed.

The reason this stubs directory exists at all is the
``pyarrow.parquet`` submodule, where four functions
(``read_table``, ``write_table``, ``read_schema``, ``ParquetWriter``)
are called from ~20 sites across ``src/`` and ``tests/``. PyArrow ships
no stub for that submodule, so each call site previously had to carry
``# type: ignore[no-untyped-call]``. Replacing 20 inline ignores with
one stub is the case the cleanup chunk's spec calls "more than a
couple of functions". See ``stubs/pyarrow/parquet/__init__.pyi`` for
the typed surface; everything else resolves to ``Any`` via this
``__getattr__`` fallback.
"""

from typing import Any

def __getattr__(name: str) -> Any: ...
