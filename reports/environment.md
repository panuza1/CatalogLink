# Phase 0 environment

Measured on 2026-12-27 on Windows 11 Education build 26300 with Git for Windows, CPython 3.11.9 and uv 0.14.0. The Core i5-12450H has 8 cores and 12 logical processors. Windows reported 31.7 GiB of visible RAM, 7.2 GiB available and 43.3 GiB of free C: storage at inspection. NVIDIA reported an RTX 3050 Laptop GPU with driver 617.42, 4,096 MiB VRAM and 3,652 MiB free. CUDA execution and CPU/GPU parity are pending.

Windows rejected directory creation under Documents. The clone succeeded in a dedicated directory under the user profile. The repo uses its own Python environment and the uv bootstrap was installed into a separate local virtual environment.

The CPU probe performed fictional character TF-IDF, cosine similarity and logistic regression with one thread. It passed in 0.031 seconds with 113.7 MiB process RSS at the final sample. These observations describe this smoke check. The release load test measures peak process-tree RAM and latency separately.

| Package | Version |
| --- | --- |
| NumPy | 2.4.6 |
| SciPy | 1.17.1 |
| scikit-learn | 1.9.1 |
| RapidFuzz | 3.14.7 |
| psutil | 7.2.2 |
| SQLite | 3.45.1 |

```powershell
uv sync --locked --python 3.11
uv run --no-sync python scripts/cpu_probe.py
```
