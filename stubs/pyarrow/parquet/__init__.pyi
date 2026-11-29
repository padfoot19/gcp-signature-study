"""Local stubs for ``pyarrow.parquet`` covering the four functions the project uses.

PyArrow ships ``py.typed`` and a placeholder ``__init__.pyi`` but no
typed surface for the ``parquet`` submodule. The project uses
``read_table``, ``write_table``, ``read_schema``, and ``ParquetWriter``
from roughly twenty call sites across ``src/`` and ``tests/``;
without these stubs each site would need
``# type: ignore[no-untyped-call]``.

The argument and return annotations are deliberately loose: paths are
``str | os.PathLike[str]``, schemas / tables resolve to ``Any`` via
``pyarrow-stubs/__init__.pyi``'s ``__getattr__`` fallback. This is
enough to silence ``no-untyped-call`` at the call sites without
fabricating a richer Arrow type model that we don't actually consume.

If a future chunk starts depending on the rich Table / Schema API
(e.g. column-level type introspection), the right next step is to add
real stubs for those — not to widen this file further.
"""

import os
from typing import Any

import pandas as pd

_PathLike = str | os.PathLike[str]

class Table:
    """Just enough of ``pa.Table`` to type ``to_pandas``, ``Any`` for the rest.

    Same philosophy as the package-level ``__getattr__`` fallback: stub the surface that
    otherwise leaks ``Any`` into a typed signature, leave everything else alone. Without
    ``to_pandas`` typed, ``pq.read_table(...).to_pandas()`` is ``Any``, and a helper
    declared ``-> pd.DataFrame`` silently returns it — which is the same class of hole as
    the ``pandas.*`` ignore this stub was extended alongside (2026-08-25, review finding
    F5). Making ``Table`` fully concrete was rejected: ~20 call sites use ``.column``,
    ``.schema``, ``.to_pylist`` and friends, and turning those from ``Any`` into errors is
    a different piece of work from closing the pandas hole.
    """

    def to_pandas(self) -> pd.DataFrame: ...
    def __getattr__(self, name: str) -> Any: ...

def read_table(
    source: _PathLike,
    *,
    columns: list[str] | None = ...,
    use_threads: bool = ...,
    schema: Any = ...,
    use_pandas_metadata: bool = ...,
    memory_map: bool = ...,
    buffer_size: int = ...,
    partitioning: Any = ...,
    filesystem: Any = ...,
    filters: Any = ...,
    ignore_prefixes: list[str] | None = ...,
    pre_buffer: bool = ...,
    coerce_int96_timestamp_unit: str | None = ...,
    decryption_properties: Any = ...,
    thrift_string_size_limit: int | None = ...,
    thrift_container_size_limit: int | None = ...,
) -> Table: ...
def write_table(
    table: Any,
    where: _PathLike,
    *,
    row_group_size: int | None = ...,
    version: str = ...,
    use_dictionary: bool | list[str] = ...,
    compression: str | dict[str, str] = ...,
    write_statistics: bool | list[str] = ...,
    use_deprecated_int96_timestamps: bool | None = ...,
    coerce_timestamps: str | None = ...,
    allow_truncated_timestamps: bool = ...,
    data_page_size: int | None = ...,
    flavor: str | None = ...,
    filesystem: Any = ...,
    compression_level: int | dict[str, int] | None = ...,
    use_byte_stream_split: bool | list[str] = ...,
    column_encoding: str | dict[str, str] | None = ...,
    data_page_version: str = ...,
    use_compliant_nested_type: bool = ...,
    encryption_properties: Any = ...,
    write_batch_size: int | None = ...,
    dictionary_pagesize_limit: int | None = ...,
    store_schema: bool = ...,
    write_page_index: bool = ...,
    write_page_checksum: bool = ...,
    sorting_columns: Any = ...,
    store_decimal_as_integer: bool = ...,
    use_content_defined_chunking: bool | dict[str, int] = ...,
) -> None: ...
def read_schema(
    where: _PathLike,
    *,
    memory_map: bool = ...,
    decryption_properties: Any = ...,
    filesystem: Any = ...,
) -> Any: ...

class ParquetFile:
    """The members ``acquisition/reproduction.py`` and ``acquisition/phase1_run.py`` read.

    ``metadata`` and ``schema_arrow`` are ``Any``: ``phase1_run`` reads a row group's timestamp
    statistics through them, and the stubs model no more of the metadata than that needs.
    """

    def __init__(self, source: _PathLike) -> None: ...
    @property
    def num_row_groups(self) -> int: ...
    @property
    def metadata(self) -> Any: ...
    @property
    def schema_arrow(self) -> Any: ...
    def read_row_group(
        self, i: int, columns: list[str] | None = ..., use_threads: bool = ...
    ) -> Table: ...

class ParquetWriter:
    def __init__(
        self,
        where: _PathLike,
        schema: Any,
        *,
        version: str = ...,
        use_dictionary: bool | list[str] = ...,
        compression: str | dict[str, str] = ...,
        write_statistics: bool | list[str] = ...,
        use_deprecated_int96_timestamps: bool | None = ...,
        compression_level: int | dict[str, int] | None = ...,
        use_byte_stream_split: bool | list[str] = ...,
        column_encoding: str | dict[str, str] | None = ...,
        writer_engine_version: str | None = ...,
        data_page_version: str = ...,
        use_compliant_nested_type: bool = ...,
        encryption_properties: Any = ...,
        write_batch_size: int | None = ...,
        dictionary_pagesize_limit: int | None = ...,
        store_schema: bool = ...,
        write_page_index: bool = ...,
        write_page_checksum: bool = ...,
        sorting_columns: Any = ...,
        store_decimal_as_integer: bool = ...,
        use_content_defined_chunking: bool | dict[str, int] = ...,
    ) -> None: ...
    def write_table(self, table: Any, row_group_size: int | None = ...) -> None: ...
    def close(self) -> None: ...
    def __enter__(self) -> ParquetWriter: ...
    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None: ...
