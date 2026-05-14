# Cleanup Diagnostics

Running notes on out-of-band cleanup chunks that don't belong to any
single Phase's diagnostics file. Items here are *implementation-time*
records — what was non-green about the project state, what shape the
fix took, and any compromises (`# type: ignore` lines, stub files) the
fix introduced. Future cleanup chunks land their own dated entries
here.

## 2026-05-15 — Bring project to `mypy --strict` clean

### Initial error count and distribution

The Phase 4 chunk-1 commit message noted 29 pre-existing
`mypy --strict` errors across 10 files. Verified before starting:
exactly 29 errors across 10 files, distribution as follows by error
code:

| Error code             | Count | Files                                                                                                |
|------------------------|------:|------------------------------------------------------------------------------------------------------|
| `no-untyped-call`      |    13 | `tests/paths/test_window.py` (×4), `tests/controls/test_synthetic.py` (×6), `tests/acquisition/test_clean.py` (×2), `tests/acquisition/test_validate.py` (×1) |
| `arg-type`             |     7 | `tests/supervised/test_test_d.py`                                                                    |
| `type-arg`             |     6 | `tests/supervised/test_test_{a,b,c}.py`                                                              |
| `unused-ignore`        |     2 | `tests/controls/runners/test_verdict.py`                                                             |
| `no-any-return`        |     1 | `tests/mmd/test_statistic.py`                                                                        |

All 29 errors live under `tests/`. No `src/` module had a strict-mode
error before this chunk, though several carried inline
`# type: ignore[no-untyped-call]` for `pyarrow.parquet` calls — those
are revisited in the stub group below.

### Fix groups

Applied smallest-first so a regression would surface quickly. Each
group is purely annotation changes; no function logic, signature
semantics, test assertions, or new tests were touched.

1. **`unused-ignore` × 2** in `tests/controls/runners/test_verdict.py`.
   Both `# type: ignore[arg-type]` comments sat on calls to
   `write_verdict(result, ...)` where `result: Any` — there is nothing
   to ignore. Removed both.

2. **`no-any-return` × 1** in `tests/mmd/test_statistic.py:50`. The
   helper `_unbiased_linear_mmd_brute(X, Y) -> float` was typed
   `X: np.ndarray, Y: np.ndarray` (bare generic) which made
   `X.shape[0]` propagate as `Any`. Tightened to
   `npt.NDArray[np.floating[Any]]` and explicitly coerced
   `n, m = int(X.shape[0]), int(Y.shape[0])` so the closing
   `sxx / (n * (n - 1))` is unambiguously `float / int → float`. No
   behavioural change — the runtime arithmetic was already float by
   composition.

3. **`type-arg` × 6** in `tests/supervised/test_test_{a,b,c}.py`. The
   five `_null_pair` / `_signal_pair` helpers in tests A/B/C had
   return type `tuple[list, list]` (bare `list`). Replaced with the
   concrete element type these helpers return:
   `tuple[list[npt.NDArray[np.float64]], list[npt.NDArray[np.float64]]]`.
   Added `import numpy.typing as npt` to each file.

   The sixth was `list[dict] = []` in test C's nested-CV grid-capture
   monkeypatch. The sklearn `param_grid` semantically maps parameter
   names to heterogeneous value-spaces (sequences, distributions,
   sklearn objects), so the narrowest correct annotation is
   `list[dict[str, Any]]`, **not** a more specific value type.
   Narrowing to a single value type breaks the
   `tuple(grid["clf__C"]) == C_GRID` assertion three lines below
   (mypy then complains that `tuple()` cannot accept `object`). Added
   a comment naming the reason at the declaration site.

4. **`arg-type` × 7** in `tests/supervised/test_test_d.py`. The
   `_make_factory` helper was annotated `-> object`, which doesn't
   satisfy `run_test_d`'s `baseline_windows_factory:
   Callable[[Window], Sequence[Window]]` parameter. Narrowed to
   `-> Callable[[Window], list[Window]]` (`list` is `Sequence`-
   compatible). Added `from collections.abc import Callable`.

5. **`no-untyped-call` × 13** across four test files, plus 8
   companion sites in `src/`. All `pyarrow.parquet.{read_table,
   write_table, read_schema, ParquetWriter}` calls. PyArrow ships
   `py.typed` and a placeholder `__init__.pyi`
   (`def __getattr__(name: str) -> Any: ...`), but its `parquet`
   submodule has no typed surface. Existing `src/` precedent was
   to suppress each call site with
   `# type: ignore[no-untyped-call]` (8 such inline ignores), and
   the test sites carried the same pattern without ignores — hence
   the 13 strict failures.

   Per the cleanup chunk's spec ("Only worth doing for libraries
   where we use more than a couple of functions; one-off escapes
   can stay `# type: ignore`"), 21 sites across `src/` + `tests/` is
   clearly past the threshold. Replaced all of them with a local
   stub directory:

   - `stubs/pyarrow/__init__.pyi` — keeps the `__getattr__ -> Any`
     fallback so non-parquet attributes (`pa.Table`, `pa.Schema`,
     `pa.array`, …) still resolve to `Any`, matching the pre-chunk
     behaviour.
   - `stubs/pyarrow/parquet/__init__.pyi` — typed surface for
     `read_table`, `write_table`, `read_schema`, `ParquetWriter`.
     Argument annotations are deliberately loose (paths as
     `str | os.PathLike[str]`, schema / table arguments as `Any`):
     the project consumes the pyarrow API mostly via the schema
     constants already defined in `gcpsig.acquisition._gcp_format`
     and `gcpsig.acquisition.clean`, so a richer Arrow type model
     would be fabricated rather than load-bearing. If a future
     chunk starts using column-level type introspection, that's the
     trigger to expand these stubs.

   Wired the stubs into mypy via `mypy_path = "stubs"` in
   `[tool.mypy]` of `pyproject.toml`. Removed the 8 unused inline
   `# type: ignore[no-untyped-call]` from `src/`.

   **Gotcha noted in the stub docstring**: the directory is named
   `stubs/pyarrow/`, not `stubs/pyarrow-stubs/`. PEP 561's stub-only
   package naming convention (`-stubs` suffix) is only honoured by
   mypy for *installed* stub packages discovered in
   `site-packages`; for stubs discovered via `mypy_path`, mypy
   1.20.2 looks for a directory literally named after the package.
   The `-stubs` form was tried first and silently fell through to
   the installed `pyarrow` source. Documented in
   `stubs/pyarrow/__init__.pyi`.

### `# type: ignore` lines added or removed

- **Added**: 0.
- **Removed**: 10 total —
  2 × `# type: ignore[arg-type]` in `tests/controls/runners/test_verdict.py`,
  and 8 × `# type: ignore[no-untyped-call]` across `src/gcpsig/acquisition/{clean,validate}.py`,
  `src/gcpsig/paths/window.py`, and `src/gcpsig/controls/synthetic.py`.

### Stub files added

| File                                       | Functions covered                                        |
|--------------------------------------------|----------------------------------------------------------|
| `stubs/pyarrow/__init__.pyi`               | (fallback only — `__getattr__ -> Any`)                   |
| `stubs/pyarrow/parquet/__init__.pyi`       | `read_table`, `write_table`, `read_schema`, `ParquetWriter` (with `write_table`, `close`, `__enter__`, `__exit__`) |

### Final state

- **Error count: 0.** `mypy --strict src/gcpsig tests` exits `Success:
  no issues found in 74 source files`.
- **One residual note**: `pyproject.toml: note: unused section(s):
  module = ['matplotlib.*', 'seaborn.*', 'tqdm.*']`. These three
  `[[tool.mypy.overrides]]` entries set `ignore_missing_imports = true`
  for visualization libraries that the codebase doesn't import yet
  (no `import matplotlib`, `import seaborn`, or `import tqdm`
  anywhere under `src/` or `tests/`). The note is informational (no
  error code, exit status 0); kept the entries in place because
  visualization will land with the Phase 7 / final-reporting chunks.
  If a future chunk wants the note suppressed, the cleanest move is
  to delete the three entries and re-add them at the moment the
  first viz import lands.
- **Test outcomes unchanged**: 571 passed, 3 xfailed
  (same `xfail` reasons — GCP archive still under repair).
- **Ruff**: `check` and `format --check` both clean across `src/`,
  `tests/`, `stubs/`, and the new diagnostics file.

### Files touched

Source (only `# type: ignore` removals):

- `src/gcpsig/acquisition/clean.py`
- `src/gcpsig/acquisition/validate.py`
- `src/gcpsig/controls/synthetic.py`
- `src/gcpsig/paths/window.py`

Tests:

- `tests/controls/runners/test_verdict.py`
- `tests/mmd/test_statistic.py`
- `tests/supervised/test_test_a.py`
- `tests/supervised/test_test_b.py`
- `tests/supervised/test_test_c.py`
- `tests/supervised/test_test_d.py`

New files:

- `stubs/pyarrow/__init__.pyi`
- `stubs/pyarrow/parquet/__init__.pyi`
- `docs/cleanup_diagnostics.md` (this file)

Config:

- `pyproject.toml` — added `mypy_path = "stubs"` to `[tool.mypy]`,
  with a comment naming the reason and pointing at this file.

### Future strict failures

Future `mypy --strict` regressions should land their own dated entry
here with the same structure: initial error count, grouping, fix
shape, any `# type: ignore` or stub files added, final count.
