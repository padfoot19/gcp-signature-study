"""Tests for the byte-identity harness — it is about to be a rework's only witness.

A harness that silently passes is worse than none, because it converts an unverified
refactor into an apparently-verified one. So these tests are mostly *sensitivity* tests:
each mutates one property and asserts the harness notices. The dtype / sign-of-zero / NaN
cases matter most, because those are exactly where ``==`` would pass and bytes must not.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pytest

from gcpsig.audit.byte_identity import (
    MISSING,
    assert_same_digests,
    compare_digests,
    digest_array,
    digest_fields,
    digest_sequence,
)


@dataclass
class _Struct:
    a: np.ndarray
    b: np.ndarray
    n: int


FIELDS = ("a", "b", "n")


def _struct() -> _Struct:
    return _Struct(a=np.arange(6, dtype=np.int64), b=np.linspace(0, 1, 5), n=7)


# --------------------------------------------------------------------------- it agrees


def test_identical_structures_have_identical_digests() -> None:
    assert digest_fields(_struct(), FIELDS) == digest_fields(_struct(), FIELDS)
    assert_same_digests(digest_fields(_struct(), FIELDS), digest_fields(_struct(), FIELDS))


def test_a_view_matches_its_materialised_equal() -> None:
    """Layout is an implementation detail; content is not. A rework may legitimately
    return a slice where the old code returned a fresh array."""
    base = np.arange(20, dtype=np.int64)
    assert digest_array(base[::2]) == digest_array(np.ascontiguousarray(base[::2]))


def test_python_int_matches_its_numpy_equivalent() -> None:
    assert digest_array(7) == digest_array(np.int64(7))


# --------------------------------------------------------------------------- it notices


def test_one_changed_element_is_caught() -> None:
    before = digest_fields(_struct(), FIELDS)
    other = _struct()
    other.a[3] += 1
    changed, unchanged = compare_digests(before, digest_fields(other, FIELDS))
    assert changed == ["a"]
    assert unchanged == ["b", "n"]


def test_dtype_change_is_caught_though_values_are_equal() -> None:
    """``np.int32(1) == np.int64(1)``, so a value comparison would pass this."""
    before = digest_fields(_struct(), FIELDS)
    other = _struct()
    other.a = other.a.astype(np.int32)
    assert np.array_equal(other.a, _struct().a)  # the premise: values are equal
    changed, _ = compare_digests(before, digest_fields(other, FIELDS))
    assert changed == ["a"]


def test_shape_change_is_caught_though_buffer_is_equal() -> None:
    """A reshape leaves ``tobytes()`` identical — shape must be in the digest."""
    flat = np.arange(6, dtype=np.int64)
    assert flat.tobytes() == flat.reshape(2, 3).tobytes()  # the premise
    assert digest_array(flat) != digest_array(flat.reshape(2, 3))


def test_negative_zero_is_caught_though_it_compares_equal() -> None:
    """``-0.0 == 0.0`` is True; the bytes differ, and a changed sign of zero is a change."""
    assert -0.0 == 0.0  # the premise being guarded against
    assert digest_array(np.array([0.0])) != digest_array(np.array([-0.0]))


def test_nan_fields_compare_equal_to_themselves() -> None:
    """``np.nan != np.nan``, so ``==`` cannot certify an all-NaN field. Bytes can."""
    nan_a = np.full(4, np.nan)
    nan_b = np.full(4, np.nan)
    assert not (nan_a == nan_b).any()  # the premise: value comparison is useless here
    assert digest_array(nan_a) == digest_array(nan_b)


def test_a_changed_nan_payload_is_caught() -> None:
    """Distinct NaN bit patterns are indistinguishable by value but not by bytes."""
    quiet = np.array([np.nan])
    other = np.array([np.frombuffer(b"\x01\x00\x00\x00\x00\x00\xf8\x7f", dtype=np.float64)[0]])
    assert np.isnan(quiet[0]) and np.isnan(other[0])  # both are NaN
    assert digest_array(quiet) != digest_array(other)


def test_byte_order_is_caught() -> None:
    native = np.arange(4, dtype="<i8")
    swapped = native.astype(">i8")
    assert np.array_equal(native, swapped)  # the premise: values are equal
    assert digest_array(native) != digest_array(swapped)


# --------------------------------------------------------------------------- missing fields


def test_a_removed_field_reads_as_changed_not_as_an_error() -> None:
    """A refactor that renames a field has changed the structure; the failure should name
    the field rather than blow up inside the harness."""
    before = digest_fields(_struct(), FIELDS)

    @dataclass
    class _Renamed:
        a: np.ndarray
        b: np.ndarray

    after = digest_fields(_Renamed(a=_struct().a, b=_struct().b), FIELDS)
    assert after["n"] == MISSING
    changed, unchanged = compare_digests(before, after)
    assert changed == ["n"]
    assert unchanged == ["a", "b"]


# --------------------------------------------------------------------------- the message


def test_failure_names_every_changed_field_and_counts_the_rest() -> None:
    before = digest_fields(_struct(), FIELDS)
    other = _struct()
    other.a[0] += 1
    other.n = 8
    with pytest.raises(AssertionError) as exc:
        assert_same_digests(before, digest_fields(other, FIELDS), label="my struct")
    message = str(exc.value)
    assert "my struct" in message
    assert "2 field(s) changed, 1 unchanged" in message
    assert "\n  a: " in message and "\n  n: " in message
    assert " -> " in message  # both digests shown, not just "differs"


def test_passing_is_silent() -> None:
    assert_same_digests(digest_fields(_struct(), FIELDS), digest_fields(_struct(), FIELDS))


# ----------------------------------------------------------- object arrays (found 2026-08-03)
#
# The golden-reference gate's first run produced run-to-run-unstable digests. The cause was
# digest_array on an object-dtype array: tobytes() there serialises POINTERS, not values. That
# is the one failure a verification harness must not have — a meaningless digest that looks
# like a real one. digest_array now refuses; digest_sequence is the path for such data.


def test_object_arrays_are_refused_not_silently_digested() -> None:
    strings = np.array(["a", "b", "c"], dtype=object)
    with pytest.raises(ValueError, match="pointers, not"):
        digest_array(strings)


def test_the_refusal_premise_object_bytes_really_are_unstable() -> None:
    """Documents *why* the refusal exists: equal object arrays have different bytes."""
    a = np.array([f"value-{i}" for i in range(8)], dtype=object)
    b = np.array([f"value-{i}" for i in range(8)], dtype=object)
    assert (a == b).all()  # equal by value
    assert a.tobytes() != b.tobytes()  # but not by bytes — these are addresses


def test_digest_sequence_is_stable_and_value_based() -> None:
    a = [f"value-{i}" for i in range(8)]
    b = [f"value-{i}" for i in range(8)]
    assert digest_sequence(a) == digest_sequence(b)


def test_digest_sequence_distinguishes_none_from_the_string_none() -> None:
    assert digest_sequence([None]) != digest_sequence(["None"])
    assert digest_sequence([None, "x"]) != digest_sequence(["x", None])


def test_digest_sequence_does_not_collide_across_element_boundaries() -> None:
    """``["a", "b"]`` must not hash like a single element that spans the join."""
    assert digest_sequence(["a", "b"]) != digest_sequence(["ab"])
    assert digest_sequence(["a", "b"]) != digest_sequence(["a\x00b"])


def test_digest_sequence_length_is_part_of_the_digest() -> None:
    assert digest_sequence(["a"]) != digest_sequence(["a", "a"])
