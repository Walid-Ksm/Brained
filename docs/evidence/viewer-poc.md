# Phase 2 viewer comparison

**Selected for the portals: NiiVue 0.69.0.** Both libraries loaded the same public `BRATS_457` FLAIR and expert label map. The source volume and mask had identical shape and affine, and visual review found the overlay followed the expected anatomy in axial, coronal and sagittal views. NiiVue's direct overlay support and built-in orientation labels reduce the integration work for the two portals. Cornerstone loaded faster in this check and provides finer per-label color control. See [dataset provenance](../DATASETS.md).

| Check | NiiVue 0.69.0 | Cornerstone3D core and NIfTI loader 5.29.5 |
| --- | --- | --- |
| Same-grid NIfTI MRI and expert mask | Passed | Passed |
| Axial, coronal, sagittal slice navigation | Passed | Passed |
| Mask on/off in each plane | Passed | Passed |
| Local first view ready | 2,170 ms | 798 ms |
| Rendering setup | Direct volume and overlay configuration | NIfTI loader registration, two volume actors, and explicit color and opacity transfers |

The ready time came from one local run in Edge 159.0.4402.55 with headless Chromium SwiftShader. It starts before the viewer module is requested and ends after rendering the initial slice. The local case consists of a 3,130,283-byte compressed FLAIR and 22,339-byte mask. Both runs met the proof-of-concept target of three seconds. This check does not measure remote network throughput or mobile performance. The browser script verified that each slice navigation and mask switch changed the rendered pixels. Screenshots are local under ignored `data/viewer-poc-evidence/`.

The static test serves the gzip payload as application data without `Content-Encoding: gzip`. Cornerstone's NIfTI metadata loader decompresses URLs ending in `.gz`, so a server that also declares HTTP gzip encoding causes the browser to decode the bytes before the loader receives them.

The Vite production build and Playwright browser checks passed. The complete Python regression suite passed 50 tests, including the ten mock contract tests over HTTP.

For portal delivery, the gateway can return private MRI and mask bytes after service-level authorization, using same-origin requests. An alternative is for the gateway to authorize each object and return a short-lived presigned GET URL. That approach moves the data transfer to object storage and requires an externally reachable storage endpoint, CORS for the portal origin, and expiry handling. In either setup the browser needs both grid-matched assets and the gzip payload should be delivered as file bytes. Neither delivery path is part of the static proof of concept.

[NiiVue volume loading](https://niivue.com/docs/guide/loading/) · [Cornerstone NIfTI loader](https://www.cornerstonejs.org/docs/api/nifti-volume-loader/functions/createniftiimageidsandcachemetadata/)
