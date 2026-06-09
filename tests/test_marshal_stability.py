"""Black-box and white-box inspired tests for Python's marshal module."""

from __future__ import annotations

import hashlib
import importlib.util
import marshal
import math
import os
import py_compile
import random
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[1]
HASH_SCRIPT = ROOT / "tools" / "hash_marshal.py"
SUPPORTED_ATOMS = [
    None,
    True,
    False,
    StopIteration,
    Ellipsis,
    0,
    1,
    -1,
    2**31 - 1,
    -(2**31),
    2**63,
    -(2**63),
    0.0,
    -0.0,
    1.5,
    math.inf,
    -math.inf,
    "",
    "ascii",
    "unicode-\u4e2d\u6587",
    b"",
    b"\x00\xffmarshal",
]


def digest(value: Any) -> str:
    """Return a SHA-256 digest for the marshal byte stream of value."""
    return hashlib.sha256(marshal.dumps(value)).hexdigest()


def dumps(value: Any) -> bytes:
    """Serialize with marshal using the interpreter default format."""
    return marshal.dumps(value)


def subprocess_digest(fixture: str, hash_seed: str = "random") -> str:
    """Hash a fixture in a clean Python subprocess."""
    env = os.environ.copy()
    env["PYTHONHASHSEED"] = hash_seed
    result = subprocess.run(
        [sys.executable, str(HASH_SCRIPT), fixture],
        check=True,
        capture_output=True,
        env=env,
        text=True,
    )
    return result.stdout.strip()


@pytest.mark.parametrize("value", SUPPORTED_ATOMS)
def test_supported_atoms_are_byte_stable_within_process(value: Any) -> None:
    first = dumps(value)
    for _ in range(20):
        assert dumps(value) == first


@pytest.mark.parametrize("fixture", [
    "none",
    "bools",
    "ints",
    "strings",
    "bytes",
    "floats",
    "containers",
    "nested",
])
def test_named_fixtures_are_stable_across_subprocesses(fixture: str) -> None:
    hashes = {subprocess_digest(fixture) for _ in range(8)}
    assert len(hashes) == 1


@pytest.mark.parametrize("fixture", ["containers", "nested"])
def test_hash_seed_does_not_change_supported_fixtures(fixture: str) -> None:
    hashes = {subprocess_digest(fixture, str(seed)) for seed in range(1, 9)}
    assert len(hashes) == 1


def test_round_trip_preserves_supported_values() -> None:
    value = {
        "numbers": [0, 1, -1, 2**80, 3.25],
        "text": ("", "hello", "unicode-\u4e2d\u6587"),
        "bytes": {b"", b"abc", b"\x00\xff"},
        "frozen": frozenset({1, 2, 3}),
    }
    assert marshal.loads(dumps(value)) == value


def test_nan_round_trip_remains_nan_and_byte_stable() -> None:
    value = float("nan")
    first = dumps(value)
    assert dumps(value) == first
    assert math.isnan(marshal.loads(first))


def test_distinct_nan_payloads_are_not_normalized() -> None:
    nan_a = float("nan")
    nan_b = math.copysign(float("nan"), -1.0)

    assert math.isnan(nan_a)
    assert math.isnan(nan_b)
    assert dumps(nan_a) != dumps(nan_b)


@pytest.mark.parametrize("size", [0, 1, 2, 255, 256, 1024])
def test_collection_size_boundaries_are_stable(size: int) -> None:
    value = list(range(size))
    first = digest(value)
    assert digest(value) == first
    assert marshal.loads(dumps(value)) == value


def test_recursive_list_is_reconstructed() -> None:
    value: list[Any] = []
    value.append(value)

    loaded = marshal.loads(dumps(value))

    assert isinstance(loaded, list)
    assert loaded[0] is loaded


def test_recursive_dict_is_reconstructed() -> None:
    value: dict[str, Any] = {}
    value["self"] = value

    loaded = marshal.loads(dumps(value))

    assert isinstance(loaded, dict)
    assert loaded["self"] is loaded


def test_shared_reference_identity_is_preserved() -> None:
    shared = ["same"]
    value = [shared, shared]

    loaded = marshal.loads(dumps(value))

    assert loaded[0] is loaded[1]


def test_unsupported_object_raises_value_error() -> None:
    with pytest.raises(ValueError):
        dumps(object())


def test_truncated_stream_raises_eof_error() -> None:
    data = dumps({"key": [1, 2, 3]})
    with pytest.raises(EOFError):
        marshal.loads(data[:-1])


def test_code_object_is_stable_and_round_trips() -> None:
    source = """
def add(left, right):
    return left + right

result = add(19, 23)
"""
    code = compile(source, "sample_module.py", "exec")
    first = dumps(code)

    assert dumps(code) == first

    loaded = marshal.loads(first)
    namespace: dict[str, Any] = {}
    exec(loaded, namespace)

    assert isinstance(loaded, types.CodeType)
    assert loaded.co_code == code.co_code
    assert loaded.co_names == code.co_names
    assert namespace["result"] == 42


def test_pyc_marshal_payload_loads_to_code_object(tmp_path: Path) -> None:
    source_path = tmp_path / "sample_module.py"
    pyc_path = tmp_path / "sample_module.pyc"
    source_path.write_text(
        "VALUE = sum([1, 2, 3])\n"
        "def get_value():\n"
        "    return VALUE\n",
        encoding="utf-8",
    )

    py_compile.compile(
        str(source_path),
        cfile=str(pyc_path),
        doraise=True,
        invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH,
    )

    pyc_bytes = pyc_path.read_bytes()
    code = marshal.loads(pyc_bytes[16:])
    namespace: dict[str, Any] = {}
    exec(code, namespace)

    assert pyc_bytes.startswith(importlib.util.MAGIC_NUMBER)
    assert isinstance(code, types.CodeType)
    assert namespace["get_value"]() == 6


def test_recompiled_pyc_marshal_payload_is_stable(tmp_path: Path) -> None:
    source_path = tmp_path / "stable_module.py"
    first_pyc = tmp_path / "first.pyc"
    second_pyc = tmp_path / "second.pyc"
    source_path.write_text(
        "def square(value):\n"
        "    return value * value\n"
        "ANSWER = square(7)\n",
        encoding="utf-8",
    )

    for pyc_path in [first_pyc, second_pyc]:
        py_compile.compile(
            str(source_path),
            cfile=str(pyc_path),
            doraise=True,
            invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH,
        )

    first_payload = first_pyc.read_bytes()[16:]
    second_payload = second_pyc.read_bytes()[16:]

    assert hashlib.sha256(first_payload).digest() == hashlib.sha256(
        second_payload
    ).digest()


@pytest.mark.parametrize("data", [
    b"",
    b"\xff",
    b"?not-a-valid-type-tag",
    b"s\xff\xff\xff\x7f",
    b"[\x02\x00\x00\x00i\x01\x00",
])
def test_malformed_streams_raise_clean_exceptions(data: bytes) -> None:
    with pytest.raises((EOFError, ValueError)):
        marshal.loads(data)


def test_random_malformed_streams_do_not_load_successfully() -> None:
    rng = random.Random(20260609)
    for _ in range(100):
        data = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 32)))
        try:
            value = marshal.loads(data)
        except (EOFError, ValueError):
            continue
        assert dumps(value) != data


def random_value(rng: random.Random, depth: int = 0) -> Any:
    """Generate marshal-supported acyclic values for fuzz-style testing."""
    if depth >= 4:
        return rng.choice(SUPPORTED_ATOMS)

    choice = rng.randrange(8)
    if choice == 0:
        return rng.choice(SUPPORTED_ATOMS)
    if choice == 1:
        return [random_value(rng, depth + 1) for _ in range(rng.randrange(5))]
    if choice == 2:
        return tuple(
            random_value(rng, depth + 1) for _ in range(rng.randrange(5))
        )
    if choice == 3:
        return {
            str(index): random_value(rng, depth + 1)
            for index in range(rng.randrange(5))
        }
    if choice == 4:
        return bytes(rng.randrange(256) for _ in range(rng.randrange(16)))
    if choice == 5:
        return rng.randrange(-(2**70), 2**70)
    if choice == 6:
        return rng.uniform(-1e100, 1e100)
    return frozenset(rng.randrange(20) for _ in range(rng.randrange(5)))


def equivalent_for_fuzz(left: Any, right: Any) -> bool:
    """Compare fuzz values, treating NaN values as equivalent."""
    if isinstance(left, float) and isinstance(right, float):
        if math.isnan(left) and math.isnan(right):
            return True
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            equivalent_for_fuzz(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, tuple) and isinstance(right, tuple):
        return len(left) == len(right) and all(
            equivalent_for_fuzz(a, b) for a, b in zip(left, right)
        )
    if isinstance(left, dict) and isinstance(right, dict):
        if left.keys() != right.keys():
            return False
        return all(equivalent_for_fuzz(left[key], right[key]) for key in left)
    return left == right


def test_seeded_fuzz_values_are_stable_and_round_trip() -> None:
    rng = random.Random(20260603)
    for _ in range(200):
        value = random_value(rng)
        first = dumps(value)
        assert dumps(value) == first
        assert equivalent_for_fuzz(marshal.loads(first), value)
