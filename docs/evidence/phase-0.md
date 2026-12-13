# Phase 0 verification

| Check | Outcome |
| --- | --- |
| HTTP contract suite against a live Uvicorn server | 7 passed |
| Mock integration and state tests | 5 passed |
| Exported OpenAPI versus the served schema | Match |
| `docker compose config --quiet` | Passed |
| Container build and startup | The Docker Desktop Linux engine was unavailable |

The test suite ran with Python 3.12.7 using its standard-library `unittest` runner. The Python 3.11 and pytest downloads could not resolve their hosts in this environment. The Dockerfile targets Python 3.11.

The HTTP tests used generated 2 × 2 × 2 NIfTI fixtures with millimetre units. They exercised upload checks, polling, review, and evolution. The mock-specific tests covered duplicate active jobs, development-only failure injection, retry, and mixed segmentation model versions. All returned measurements were simulated.
