# Marshal Stability Test Suite

This project tests the stability and correctness of Python's `marshal` module.
The main question is whether the same supported Python object always produces
the same serialized byte stream.

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pytest
```

Optional style check:

```bash
python -m pycodestyle tests tools
```

The included GitHub Actions workflow runs the same checks on Linux, macOS, and
Windows across Python 3.10 through 3.13.

## Repository link

Replace this placeholder before submission:

`https://github.com/Zhangicoder/marshal-stability-test-suite`

## Project layout

- `tests/test_marshal_stability.py`: deterministic, boundary, recursive, and
  fuzz-style tests for `marshal`.
- `tools/hash_marshal.py`: subprocess helper that returns a SHA-256 hash of a
  marshalled fixture object.
- `docs/final_report.md`: final report draft, including strategies,
  traceability matrix, findings, and limitations.
