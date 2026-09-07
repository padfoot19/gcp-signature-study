"""Byte-identity harness — pin a computed structure before a refactor, verify it after.

Three reworks in this project have had to prove that a *performance* change altered no
output byte: the name interner (``families/intern.py``), ``_finalize_reach``'s int32 rework
(``docs/study2_l2_diagnostics.md``, 2026-08-01), and the ``load_novelty_inputs`` array
rework. Each time the capture was hand-rolled. This is that capture, written once.

Why a digest rather than a stored copy
--------------------------------------
The structures are large — a real ``NoveltyInputs`` over the full span is ~20 GB — so the
reference cannot be an artifact. A per-field SHA-256 is a few hundred bytes, is safe to
commit, and is exactly as strong for the question being asked (*did anything change?*).

Why **bytes** and not values
----------------------------
Byte comparison is deliberately **stricter** than ``==``, and both directions matter here:

* ``NaN != NaN``, so a value comparison silently passes over a field that is all-``NaN``
  in one version and all-``NaN`` in the other **for different reasons**. Bytes catch a
  changed NaN payload; more importantly they do not *hide* the field.
* ``-0.0 == 0.0`` but the bytes differ, and ``np.int32(1)`` equals ``np.int64(1)`` while
  the dtypes differ. A refactor that changes a dtype or a sign of zero has changed the
  artifact even where arithmetic is unaffected, and the reviewer should be told.

The dtype string (which encodes byte order) and the shape are folded into the digest, so a
reshape or an endianness change cannot collide with the data bytes.

Usage
-----
Capture with the **old** code still present — after it is deleted, "before" is
unreproducible::

    before = digest_fields(old_result, FIELDS)     # commit / record this
    ...                                            # do the rework
    after = digest_fields(new_result, FIELDS)
    assert_same_digests(before, after, label="NoveltyInputs, 2020 sub-span")
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

#: Digest of a field that is absent from the object (distinct from any real value).
MISSING: str = "<missing>"


def digest_array(value: Any) -> str:
    """SHA-256 over ``dtype`` + ``shape`` + the raw buffer of an array or scalar.

    Non-contiguous arrays are copied first, so a view and its materialised equal are
    reported the same — layout is an implementation detail, content is not. Python scalars
    are digested through their ``numpy`` equivalent so ``int`` and ``np.int64`` agree.

    Raises
    ------
    ValueError
        If the array has ``object`` dtype. ``tobytes()`` on an object array serialises the
        **pointers**, not the values, so the digest would vary run to run and mean nothing —
        and it would do so *quietly*, which is the one failure a verification harness must
        never have. String columns reach here easily via
        ``pyarrow.Column.to_numpy(zero_copy_only=False)``; use :func:`digest_sequence`.
        (Caught 2026-08-03 by the golden-reference gate, on its first run.)
    """
    arr = np.ascontiguousarray(value)
    if arr.dtype == object:
        raise ValueError(
            "digest_array received an object-dtype array — its bytes are pointers, not "
            "values, so the digest would be meaningless and unstable. Use digest_sequence()."
        )
    h = hashlib.sha256()
    # dtype.str carries byte order (e.g. "<i8"), so endianness cannot collide with content
    h.update(arr.dtype.str.encode("ascii"))
    h.update(repr(arr.shape).encode("ascii"))
    h.update(arr.tobytes())
    return h.hexdigest()


def digest_sequence(values: Sequence[Any]) -> str:
    """SHA-256 over a sequence of Python values — the path for strings and other objects.

    Each element is rendered with :func:`repr` and followed by a delimiter that ``repr``
    output cannot contain unescaped, so a two-element sequence cannot collide with a
    one-element sequence whose text happens to span the join. ``None`` is given its own
    marker so it is distinguishable from the string ``"None"``, and the length is folded in
    first so a prefix cannot collide with the whole.
    """
    h = hashlib.sha256()
    h.update(f"seq[{len(values)}]".encode("ascii"))
    for value in values:
        h.update(b"\x00null\x00" if value is None else repr(value).encode("utf-8"))
        h.update(b"\x00\x01")
    return h.hexdigest()


def digest_fields(obj: Any, fields: Sequence[str]) -> dict[str, str]:
    """Digest each named attribute of ``obj``; absent attributes map to :data:`MISSING`.

    Absence is recorded rather than raised so that a field *removed* by a refactor shows up
    as a diff in :func:`assert_same_digests` instead of as an error at capture time — the
    failure should name the field, not the harness.
    """
    return {
        name: (digest_array(getattr(obj, name)) if hasattr(obj, name) else MISSING)
        for name in fields
    }


def compare_digests(
    before: Mapping[str, str], after: Mapping[str, str]
) -> tuple[list[str], list[str]]:
    """Return ``(changed, unchanged)`` field names, both sorted.

    Fields present in only one mapping count as changed — a refactor that renames a field
    has changed the structure even if every byte of the data survived.
    """
    names = set(before) | set(after)
    changed = sorted(n for n in names if before.get(n, MISSING) != after.get(n, MISSING))
    unchanged = sorted(n for n in names if n not in changed)
    return changed, unchanged


def assert_same_digests(
    before: Mapping[str, str], after: Mapping[str, str], *, label: str = "structure"
) -> None:
    """Raise :class:`AssertionError` naming every field whose bytes moved.

    The message lists the changed fields with both digests and states how many were
    verified unchanged — a diff that says only "not equal" sends the reader back to the
    debugger, and the count is what makes a *passing* run meaningful rather than vacuous.
    """
    changed, unchanged = compare_digests(before, after)

    # A field that is MISSING on both sides is not a verification — it is an absence, and
    # counting it toward "unchanged" is what turns a passing run vacuous. `digest_fields`
    # returns MISSING for any name the object does not carry, so one typo in a FIELDS tuple,
    # one renamed dataclass field, or the wrong object entirely made every field MISSING on
    # both sides and this function returned silently: byte-identity "verified" between two
    # objects that were never compared. Measured 2026-09-08 on four MISSING fields.
    #
    # This module's own header says an object-dtype digest "would do so *quietly*, which is
    # the one failure a verification harness must never have". The same standard applies to
    # verifying nothing at all.
    # `!=` and not `is not`: the sibling `compare_digests` uses value semantics on this
    # same sentinel, and a recorded "before" is routinely reloaded from JSON — the module
    # header prescribes exactly that ("commit / record this"), and
    # `tests/study2/gdelt/l2/test_golden_reference.py` does it. `"<missing>"` is not
    # auto-interned, so a deserialised sentinel is never `is MISSING` and the vacuity guard
    # below silently passed on it. Found by the seams lens, 2026-09-08.
    verified = [name for name in unchanged if before.get(name) != MISSING]
    if not verified and not changed:
        raise AssertionError(
            f"{label}: nothing was verified. "
            f"{len(unchanged)} field(s) are absent on both sides "
            f"({', '.join(sorted(unchanged)) or 'none at all'}), so this comparison "
            "establishes nothing. Check the field names against the object."
        )
    if not changed:
        return
    lines = [f"{label}: {len(changed)} field(s) changed, {len(verified)} verified unchanged:"]
    lines += [
        f"  {name}: {before.get(name, MISSING)[:16]} -> {after.get(name, MISSING)[:16]}"
        for name in changed
    ]
    raise AssertionError("\n".join(lines))
