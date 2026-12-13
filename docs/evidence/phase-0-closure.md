# Phase 0 contract verification

The mock validates finite 3D NIfTI sequences with millimetre units on the same grid. It exposes geometry, checksum, and a simulated storage key, and rejects a shifted affine with `GEOMETRY_MISMATCH`. All public responses keep `mock: true`. Test-only controls exercise `FORBIDDEN`, `WORKER_RESTART`, successful retry, and mixed model versions through the same HTTP client used by the contract suite. Actual access controls and persistent restart recovery await Phase 4.

- `python -m tests.run_live_mock` passed **50 tests**, including ten live HTTP contract tests.
- The exported OpenAPI matched the live schema.
- `docker compose build mock-api` passed, and `docker compose up --no-build --wait mock-api` reported the Python 3.11 container healthy. A request inside the container returned HTTP 200 with `{"mock":true,"status":"ok"}`.
