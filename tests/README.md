# Tests

Lightweight regression tests for SALCA's pure helper functions.

The SALCA modules import `salcaconnector` and build a database context at import
time, so they cannot be imported directly without the SALCAfuture database. To
test the self-contained helper functions (which depend only on numpy / the
standard library), `conftest.py` extracts a single top-level function from a
module's source via `ast` and runs only that definition — without triggering the
module-level database setup.

## Running

```bash
pip install -r requirements-dev.txt
pytest
```

Some assertions are marked `xfail` because they document behaviour fixed in
separate, still-open pull requests; remove the markers once those merge.
