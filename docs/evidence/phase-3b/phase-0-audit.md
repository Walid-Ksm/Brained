# Phase 0 mock contract audit

**The Phase 0 mock checklist is present. Full parity with the provisional Section 8 contract is incomplete.** All eight routes are under `/api/v1`. Domain responses and errors are marked `mock: true`. Processing and review are separate English-enum fields, and completed results contain one `brain_surface` distance for each of the three regions. The reusable base-URL contract suite exercises these fields over HTTP. The exported schema matches the live mock schema. `docker compose config --quiet` passes.

| Gap | Evidence |
| --- | --- |
| Geometry and sequence metadata | A valid NIfTI with a shifted sform was accepted with HTTP 201. The mock checks the NIfTI signature and checksum and does not compare shape or affine, expose dimensions, spacing, affine or storage key, or emit `GEOMETRY_MISMATCH`. |
| Access control | An anonymous request read the newly created exam with HTTP 200. The mock has no identity, role, or ownership checks and does not emit `FORBIDDEN`. |
| Worker restart semantics | Jobs live in memory. The dev/test profile can return `MOCK_FAILURE` and exercise retry. `WORKER_RESTART` and stale-job recovery are absent. |
| Reusable contract coverage | The base-URL tests do not exercise duplicate-active-job rejection, a successful failed-job retry, or a mixed-version positive case. The mock tests cover those behaviors locally. There are no base-URL geometry, authorization or worker-restart checks. |

No mock code, schema, or contract test was changed during the audit. Real geometry intake, service authorization and persistent worker recovery belong to the later service implementation.

The full regression suite passed **47 tests**, including the seven base-URL contract tests against a live mock.
