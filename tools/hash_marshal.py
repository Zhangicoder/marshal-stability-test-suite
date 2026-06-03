"""Hash selected marshal fixtures in a separate Python process."""

from __future__ import annotations

import argparse
import base64
import hashlib
import marshal
import math
from typing import Any


MARSHAL_VERSION = marshal.version


def build_fixture(name: str) -> Any:
    """Return a supported marshal object for the named fixture."""
    fixtures = {
        "none": None,
        "bools": (True, False),
        "ints": (0, 1, -1, 2**31 - 1, -(2**31), 2**63, -(2**63)),
        "strings": ("", "ascii", "unicode-\u4e2d\u6587"),
        "bytes": (b"", b"\x00\xffmarshal"),
        "floats": (0.0, -0.0, 1.5, math.inf, -math.inf),
        "containers": ([], (), {}, set(), frozenset()),
        "nested": {"alpha": [1, 2, (3, 4)], "beta": frozenset({5, 6})},
    }
    try:
        return fixtures[name]
    except KeyError as exc:
        raise ValueError(f"unknown fixture: {name}") from exc


def marshal_digest(value: Any) -> str:
    """Return the SHA-256 digest of marshal.dumps(value)."""
    data = marshal.dumps(value)
    return hashlib.sha256(data).hexdigest()


def marshal_base64(value: Any) -> str:
    """Return marshal.dumps(value) encoded as base64 for diagnostics."""
    return base64.b64encode(marshal.dumps(value)).decode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", choices=[
        "none",
        "bools",
        "ints",
        "strings",
        "bytes",
        "floats",
        "containers",
        "nested",
    ])
    parser.add_argument("--bytes", action="store_true")
    args = parser.parse_args()

    value = build_fixture(args.fixture)
    if args.bytes:
        print(marshal_base64(value))
    else:
        print(marshal_digest(value))


if __name__ == "__main__":
    main()
