# P3 validation challengers

The fixed seed-42 replay contains 400 answerable and 100 absent queries. Training used only the official training files. Test access remained limited to the prior structural audit. See the [aggregate validation results](p3-ablation.json) for proportions, sample sizes, equal-budget results and paired bootstrap intervals.

| Experiment | Pair F1 | Candidate recall | Top-1 | Equal-budget top-1 | Replay p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| E01 sparse baseline | 0.5599 | 99.00% | 53.50% | 53.50% | 1.35 ms |
| E02 dense retrieval, sparse scorer | 0.5599 | 99.00% | 55.00% | 55.00% | 44.43 ms |
| E03 hybrid retrieval and dense feature | 0.5920 | 99.75% | 57.75% | 58.25% | 37.02 ms |
| E04 hybrid and train-only negatives | 0.5614 | 99.75% | 58.50% | 58.50% | 37.29 ms |
| E05 sparse and train-only negatives | 0.5542 | 99.00% | 55.50% | 55.50% | 1.35 ms |

The hybrid top-1 improved 4.25 percentage points over E01, with a 95% paired interval of 0.25 to 8.25 points. E05's 2-point estimate had an interval crossing zero. E04 added 0.75 points over E03, below the minimum improvement for another component. The two mining runs each added 2,000 unique cross-cluster train pairs. Neither flagged any pair using the study's high-score and conflict heuristic. The review of disputed labels remains limited to that heuristic.

E03 is frozen for the research study. No model qualified for the strong route, which remains disabled. The selected possible-new threshold is 0.30. Pair threshold is recorded separately in the validation JSON and frozen bundle. The latency above measures the 400-SKU validation replay on one CPU thread. The study used Torch 2.16.0+cpu with [the pinned MiniLM revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), 128 tokens and normalized 384-dimensional embeddings. The comparison ran in 104.3 seconds and finished at 580.2 MiB process RSS.

- Study `wdc80-small-unseen-v1`
- Freeze code `ba447cac083b19bf6708eb38c29bb9ff06a5dc1f`
- Package lock SHA-256 `d494cba63e98895df7fe95dee598fe6312574c2b36725e87c142d88a12df5a4d`
- Frozen bundle SHA-256 `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`
- Private location `var/studies/wdc80-small-unseen-v1-locked/`

Historical freeze command only. The study is closed and the original bundle remains frozen.

```powershell
uv run --no-sync python -m cataloglink.cli freeze --pair var/downloads/80pair.zip --weights var/models/all-MiniLM-L6-v2 --train-manifest var/manifests/wdc.json --lockfile var/manifests/p3-uv.lock --study-id wdc80-small-unseen-v1 --output var/studies/wdc80-small-unseen-v1-reproduction
```
