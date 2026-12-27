# Qualification and disposition

**Research demo with mandatory confirmation.** Frozen study `wdc80-small-unseen-v1` used E03 and bundle `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`. It was scored once after the service and recovery checks passed. See [locked metrics](metrics.json), [error summary](errors.md) and [synthetic load report](load.json).

| Gate | Observed | Disposition |
| --- | --- | --- |
| Pair F1 ≥ 0.75 | 0.3991 | Fail |
| Candidate recall ≥ 95%, at most 40 | 400/400, max 40 | Pass |
| Top-1 ≥ 85% | 258/400, 64.5% | Fail |
| Strong precision ≥ 97% | Zero suggestions | Inconclusive |
| At least 100 strong suggestions | 0 | Fail |
| Strong coverage ≥ 30% | 0/500 | Fail |
| Absent false suggestions ≤ 2% | 0/100 with the strong route disabled | Pass |
| Answerable marked possible-new ≤ 5% | 6/400, 1.5% | Pass |
| Unconfirmed or duplicate exports | Zero in the synthetic integrity check | Pass |
| Warm CPU p95 ≤ 500 ms | 49.62 ms at 10,000 synthetic SKUs | Pass |
| 1,000-row batch ≤ 600 s | 26.41 s | Pass |
| Peak process-tree RAM ≤ 12 GiB | 0.522 GiB sampled | Pass |
| CPU/GPU ranking parity | CPU-only Torch runtime, no CUDA result | Inconclusive |

Cold model load took 10.70 s, the initial 10,000-item index build took 100.28 s and loading the pinned index took 0.23 s. The run used one CPU thread and 50 warmups followed by 500 sequential scoring queries. These performance measurements used fictional data on the host in the [environment report](../environment.md).

Ruff and 25 tests passed. Failure checks covered malformed and oversized input, an interrupted job, retry after a lost acknowledgement using the same idempotency key, conflicting decisions, missing model files, changed index contents, a read-only SQLite connection and revision-safe export. The frozen model assigned 490 queries to review and 10 to possible-new. Keeper decisions remain operator-confirmed and versioned. No supplier pilot or impact measurement occurred.
