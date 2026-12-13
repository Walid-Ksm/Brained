# Phase 3 bootstrap inference

Measured on Windows with the pinned MONAI 0.5.4 checkpoint, MONAI 1.5.1, and the `BRATS_457` feasibility case. The inference timer covers checkpoint loading, window inference, and aggregation. Preprocessing, file writing, and distance measurements are outside the timer. Peak process RSS is the process-wide high-water mark. CUDA peak memory, when measured, is PyTorch's peak allocated CUDA tensor memory.

| Device | Hardware | PyTorch build | ROI | Inference (s) | Peak process RSS (bytes) | Peak CUDA allocated (bytes) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| CPU | Intel Core i5-12500H, 4 PyTorch threads | 2.13.0+cpu | 96 × 96 × 96 | 60.447 | 1360965632 | |
| CUDA | NVIDIA RTX 3050 Laptop GPU, 4096 MiB, driver 621.47 | 2.7.1+cu128 | 96 × 96 × 96 | 3.491 | 2386079744 | 316904960 |

The saved CPU mask has shape `240 × 240 × 155`, the original affine and millimetre units, and unsigned 8-bit labels in the Task01 legend.

A separate end-to-end HTTP run on the same case returned HTTP 201, the saved mask key, the pinned weight SHA-256, and the three brain-surface distance entries. This CPU service run measured 78.720 s and a peak process RSS of 1498693632 bytes. The resulting mask used the original grid. Its predicted volume was 53.652 cm³ and its 3D maximum voxel-centre diameter was 124.623 mm. These are prototype outputs on the public feasibility case.

The CUDA timing came from the same HTTP route and case. PyTorch reported 3466277684 bytes free before loading the model and 302.2 MiB peak tensor allocation. At 250 ms intervals, `nvidia-smi` sampled a whole-device peak of 1417 MiB, including the Windows display and other GPU use. The runtime stayed on CUDA and returned a mask on the original grid. A separate CPU-only test requested CUDA and verified a logged fallback with a valid output mask.
