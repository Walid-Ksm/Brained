# Phase 3 bootstrap inference

Measured on Windows with the pinned MONAI 0.5.4 checkpoint, MONAI 1.5.1, and the `BRATS_457` feasibility case. The inference timer covers checkpoint loading, window inference, and aggregation. Preprocessing, file writing, and distance measurements are outside the timer. Peak process RSS is the process-wide high-water mark. CUDA peak memory, when measured, is PyTorch's peak allocated CUDA tensor memory.

| Device | Hardware | PyTorch build | ROI | Inference (s) | Peak process RSS (bytes) | Peak CUDA allocated (bytes) |
| --- | --- | --- | --- | ---: | ---: | ---: |
| CPU | Intel Core i5-12500H, 4 PyTorch threads | 2.13.0+cpu | 96 × 96 × 96 | 60.447 | 1360965632 | |

The saved CPU mask has shape `240 × 240 × 155`, the original affine and millimetre units, and unsigned 8-bit labels in the Task01 legend.
