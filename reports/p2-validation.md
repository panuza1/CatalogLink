# P2 validation baseline

Variant and archive hashes are recorded in the [data audit](data-audit.md). The scorer used official training pairs and a text transform fitted on the unique training offers. The validation benchmark scored every official pair directly. The separate seed-42 replay had 400 answerable and 100 absent queries. Candidate budget was 20.

| Validation measure | Exact title E00 | Sparse logistic E01 |
| --- | ---: | ---: |
| Pair F1 | 0.3333 | 0.5599 |
| Pair average precision | 0.2000 | 0.5191 |
| Candidate recall | 0.0% | 99.0% |
| Top-1 over all answerable queries | 0.0% | 53.5% |
| Top-three recall | 0.0% | 81.0% |
| Retrieval misses | 400 | 4 |
| Ranking misses | 0 | 182 |
| Strong suggestions | 0 | 1 |
| Warm scoring p95 over 400 indexed items | 0.06 ms | 1.52 ms |

The exact pair threshold selected by validation F1 marks all pairs positive because no individual exact-title score above zero identified a true pair. The sparse suggested route had one correct suggestion, so its measured 100% precision is based on one event. The sparse scorer fit in 0.53 seconds and the study process measured 146.3 MiB RSS at the end. The later [E03 load check](wdc80-small-unseen-v1/release.md) measured 10,000-item synthetic performance and process-tree peak RAM separately.

Reviewed the stored 20-row samples for each experiment. All sampled exact-title errors were retrieval misses. The first 20 sparse errors were ranking misses, including one top candidate flagged for a model-code conflict. The full sparse count includes four retrieval misses. Original record identifiers and error rows stay in the private run directory.

[Aggregate JSON](p2-validation.json) includes policy sweeps, Wilson intervals, error slices and 0%/40% absence sensitivity. A clean locked venv reproduced all recorded metrics, policy settings, replay checksums and private samples. Timing and RSS were measured separately from the equality check.

Historical development command, outside the public demo.

```powershell
uv run --locked --no-sync python -m cataloglink.cli evaluate-validation --pair var/downloads/80pair.zip --output var/runs/p2-reproduced.json --private-errors var/runs/p2-reproduced-errors.json
```
