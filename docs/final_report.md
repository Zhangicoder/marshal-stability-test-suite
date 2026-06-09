# Final Report: Stability and Correctness Testing of Python `marshal`

Repository: `https://github.com/Zhangicoder/marshal-stability-test-suite`

## 1. Project Overview

Python's `marshal` module serializes and deserializes selected internal Python
object types. It is mainly used for `.pyc` bytecode files and is explicitly not
intended as a stable interchange format across Python versions. This project
tests byte-level stability: for the same supported input object, repeated calls
to `marshal.dumps()` should produce hash-identical byte streams under the same
runtime conditions.

The test suite is implemented with `pytest`. It checks deterministic output,
round-trip correctness, recursive references, boundary-sized collections,
floating-point special values, `code` objects, `.pyc` marshal payloads,
malformed input handling, unsupported objects, and seeded fuzz cases.

The repository also includes a GitHub Actions matrix for Linux, macOS, and
Windows on Python 3.10 through 3.13. This matrix is the practical mechanism for
checking the operating-system and version dimensions requested by the task.

## 2. Testing Strategies

### Equivalence Partitioning

Inputs were divided into marshal-supported object classes: singleton values,
booleans, integers, floats, strings, bytes, lists, tuples, dictionaries, sets,
frozensets, recursive containers, and shared-reference containers. Unsupported
objects are tested separately because the expected behavior is rejection with an
exception rather than serialization.

This technique is appropriate because `marshal` has type-dependent encoding
paths. Testing at least one representative from each supported partition gives
coverage of the main behavioral classes without requiring exhaustive testing of
all possible Python objects.

### Boundary Value Analysis

Boundary tests cover empty collections, single-element collections, sizes around
common byte boundaries such as 255 and 256, and larger collections. Integer
values include zero, negative values, 32-bit boundaries, and values larger than
64-bit integers.

Boundary value analysis was selected because serialization formats often change
encoding strategy at size or numeric thresholds. These are likely places for
incorrect lengths, truncation, or non-deterministic behavior.

### Fuzzing

The suite includes seeded fuzz-style generation of marshal-supported acyclic
values. A fixed random seed makes the fuzz test reproducible. Each generated
value is serialized repeatedly and deserialized to check both byte stability and
round-trip correctness.

Fully unseeded fuzzing was not used in the required automated test because it
would make failures harder to reproduce. A future extension could add an
optional long-running unseeded fuzz target.

### Metamorphic Testing

The same named fixtures are marshalled in separate subprocesses. The expected
metamorphic relation is that independent executions of the same interpreter
produce the same SHA-256 digest for the same object. Additional subprocess tests
vary `PYTHONHASHSEED` for fixtures containing sets and dictionaries.

This is useful because Python hash randomization can change iteration order in
ordinary programs. A stable marshal implementation should not produce different
bytes merely because the process hash seed changes for the tested fixtures.

### White-Box-Inspired Testing

Although the implementation is in CPython's `Python/marshal.c`, this suite is
mostly black-box. However, tests were selected to exercise known implementation
concerns: reference tracking for recursive containers, different type tags,
length fields, floating-point encoding, and error paths for invalid streams and
unsupported objects. Additional tests cover `code` objects and `.pyc` payloads
because this is the main real-world use of `marshal`.

Full all-definitions/all-uses coverage was not attempted because it would
require instrumenting CPython itself rather than testing the installed module.
That is outside the scope of this project, but the chosen cases map to major
implementation branches.

## 3. Traceability Matrix

| Requirement / Risk | Test Case(s) | Technique | Expected Result |
| --- | --- | --- | --- |
| Same input gives same bytes in one process | `test_supported_atoms_are_byte_stable_within_process`, fuzz test | Equivalence partitioning, fuzzing | Repeated `marshal.dumps()` calls are byte-identical |
| Same input gives same bytes in independent processes | `test_named_fixtures_are_stable_across_subprocesses` | Metamorphic testing | All subprocess SHA-256 hashes match |
| Hash randomization does not affect selected fixtures | `test_hash_seed_does_not_change_supported_fixtures` | Metamorphic testing | Hashes match across `PYTHONHASHSEED` values |
| Correct deserialization of supported values | `test_round_trip_preserves_supported_values`, fuzz test | Equivalence partitioning, fuzzing | `marshal.loads(marshal.dumps(x))` is equivalent to `x` |
| Floating-point special cases | `test_nan_round_trip_remains_nan_and_byte_stable`, `test_distinct_nan_payloads_are_not_normalized` | Boundary/special value testing | NaN remains NaN; repeated serialization is stable |
| Empty and large collections | `test_collection_size_boundaries_are_stable` | Boundary value analysis | Stable bytes and correct round trip |
| Recursive structures | `test_recursive_list_is_reconstructed`, `test_recursive_dict_is_reconstructed` | White-box-inspired structural testing | Cycles are reconstructed |
| Shared references | `test_shared_reference_identity_is_preserved` | White-box-inspired structural testing | Shared identity is preserved after load |
| Unsupported objects | `test_unsupported_object_raises_value_error` | Negative testing | Serialization fails with `ValueError` |
| Corrupt/truncated input | `test_truncated_stream_raises_eof_error` | Robustness testing | Deserialization fails with `EOFError` |
| Code objects | `test_code_object_is_stable_and_round_trips` | Real-use equivalence testing | Compiled code object is stable and executable after load |
| `.pyc` marshal payloads | `test_pyc_marshal_payload_loads_to_code_object`, `test_recompiled_pyc_marshal_payload_is_stable` | Real-use scenario testing | `.pyc` payload loads as a code object and repeated compilation is payload-stable |
| Malformed byte streams | `test_malformed_streams_raise_clean_exceptions`, `test_random_malformed_streams_do_not_load_successfully` | Robustness testing | Invalid data raises clean exceptions or does not round-trip as the same bytes |

## 4. Findings

The suite found no byte-level non-determinism for the selected objects on the
tested interpreter. Repeated serialization in the same process and in separate
subprocesses produced identical SHA-256 hashes.

The tests also confirmed expected correctness behavior for recursive lists,
recursive dictionaries, and shared references: `marshal.loads()` reconstructs
cycles and preserves shared identity for the tested cases.

The extended suite also confirmed that compiled `code` objects can be serialized
and loaded back into executable code. For `.pyc` files, the tests skip the
16-byte header and validate that the remaining marshal payload loads to a code
object. Recompiling the same source with checked-hash invalidation produced the
same marshal payload digest in the tested environment.

One important observation concerns NaN values. Repeated serialization of the
same NaN value was stable, but positive and negative NaN values did not produce
the same byte stream. This is not necessarily a bug because the assignment
defines equality by byte identity rather than logical equivalence, and NaN
payload/sign details are part of the binary floating-point representation.

As expected, unsupported objects are rejected, and truncated marshal streams
raise an error instead of silently producing incorrect values.
Additional malformed streams, including empty bytes, invalid type tags, damaged
length fields, and random byte sequences, were rejected cleanly or failed to
round-trip as the same bytes.

## 5. Limitations

The current suite primarily tests the installed Python interpreter. It does not
itself execute a full operating-system or Python-version matrix unless the CI
workflow is enabled in the public repository.

The fuzzing is intentionally bounded and seeded. This improves reproducibility
but reduces input diversity. The suite also does not include CPython source
instrumentation, so it cannot claim all-definitions or all-uses coverage of
`Python/marshal.c`.

Very large objects are not tested aggressively because such tests may consume
significant memory and slow down normal CI. A separate stress-test profile could
be added for large-scale performance and memory behavior.

The `.pyc` tests focus on the marshal payload rather than proving that full
`.pyc` files are byte-identical. This is intentional because `.pyc` headers can
contain metadata independent from the marshal serialization payload.

## 6. How to Run

Install dependencies and run:

```bash
python -m pip install -r requirements.txt
python -m pytest
python -m pycodestyle tests tools
```

Before final submission, replace the repository placeholder with the actual
public GitHub or GitLab URL.
