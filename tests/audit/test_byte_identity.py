"""Tests for the byte-identity harness — it is about to be a rework's only witness.

A harness that silently passes is worse than none, because it converts an unverified
refactor into an apparently-verified one. So these tests are mostly *sensitivity* tests:
each mutates one property and asserts the harness notices. The dtype / sign-of-zero / NaN
cases matter most, because those are exactly where ``==`` would pass and bytes must not.
"""

from __future__ import annotations

import re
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
    # The *counts* are contract — how many changed, and how many were positively verified
    # unchanged (a run that verified nothing is its own failure; see below). The prose between
    # the number and "unchanged" is not: CLAUDE.md, "an exception's type is behaviour; its
    # message text is not".
    assert re.search(r"\b2 field\(s\) changed\b", message)
    assert re.search(r"\b1 [a-z ]*unchanged\b", message)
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


# ------------------------------------------------- nothing verified (found 2026-09-08)
#
# The harness passed when EVERY field was absent, and counted absences toward the "unchanged"
# number its own docstring calls "what makes a passing run meaningful rather than vacuous".
# A typo in `FIELDS`, a renamed dataclass field, or the wrong object handed to the capture all
# read as "verified byte-identical" — a total absence of data returning the healthiest possible
# value. That matters because the four production call sites are the tests standing behind
# `docs/optimization_ledger.md`'s "all 7 NoveltyInputs digests IDENTICAL on 5.9M real articles".


def test_a_run_that_verified_nothing_is_not_a_pass() -> None:
    """The degenerate that used to return the healthiest value."""

    class _Empty:
        pass

    before = digest_fields(_Empty(), FIELDS)
    assert set(before.values()) == {MISSING}  # the premise: nothing was digested
    with pytest.raises(AssertionError):
        assert_same_digests(before, digest_fields(_Empty(), FIELDS), label="nothing at all")


def test_a_misspelled_field_name_does_not_certify_two_different_objects() -> None:
    """The reachable form: `FIELDS` names a field the object does not have."""
    a, b = _struct(), _struct()
    b.a = b.a + 1  # genuinely different objects
    assert not np.array_equal(a.a, b.a)  # the premise
    with pytest.raises(AssertionError):
        assert_same_digests(digest_fields(a, ("aa",)), digest_fields(b, ("aa",)))


def test_an_empty_field_set_is_not_a_pass() -> None:
    with pytest.raises(AssertionError):
        assert_same_digests({}, {})


def test_the_verified_count_excludes_absent_fields() -> None:
    """The count is contract; an absence is not a verification.

    Two of the three fields change and the third is absent on both sides, so the honest
    report is "2 changed, 0 verified unchanged" — it used to read "1 unchanged".
    """
    a, b = _struct(), _struct()
    b.a = b.a + 1
    b.n = 8
    fields = ("a", "n", "never_existed")
    with pytest.raises(AssertionError) as exc:
        assert_same_digests(digest_fields(a, fields), digest_fields(b, fields), label="s")
    assert re.search(r"\b2 field\(s\) changed\b", str(exc.value))
    assert re.search(r"\b0 [a-z ]*unchanged\b", str(exc.value))


def test_a_real_verification_still_passes() -> None:
    """The other half of the power test: the tightening must not break the live call sites."""
    assert_same_digests(digest_fields(_struct(), FIELDS), digest_fields(_struct(), FIELDS))


def test_the_vacuity_guard_survives_a_json_round_trip() -> None:
    """The recorded "before" is reloaded from disk, and `is MISSING` does not survive that.

    The module header prescribes recording the "before" digests ("commit / record this"), and
    `tests/study2/gdelt/l2/test_golden_reference.py` does exactly that — `json.loads` on a
    golden file, then `assert_same_digests(stored[...], computed[...])`. `"<missing>"` is not
    auto-interned, so the round-2 guard tested the sentinel by identity and passed vacuously
    on the one code path this harness exists to protect. Found by the seams lens, 2026-09-08.
    """
    import json

    class _Empty:
        pass

    before = digest_fields(_Empty(), FIELDS)
    with pytest.raises(AssertionError):
        assert_same_digests(json.loads(json.dumps(before)), digest_fields(_Empty(), FIELDS))


def test_the_two_sentinel_comparisons_agree() -> None:
    """`compare_digests` uses value semantics on MISSING; `assert_same_digests` must too."""
    reloaded = {"a": str(MISSING), "b": "deadbeef"}
    current = {"a": str(MISSING), "b": "deadbeef"}
    changed, unchanged = compare_digests(reloaded, current)
    assert changed == [] and unchanged == ["a", "b"]
    with pytest.raises(AssertionError):  # only "b" was really verified... and "a" was not
        assert_same_digests({"a": str(MISSING)}, {"a": str(MISSING)})
