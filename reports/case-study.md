# CatalogLink v1 · Finding the right SKU is only half the problem

[Project overview and architecture](../README.md#architecture) · [Try the demo](../README.md#run-the-fictional-cpu-demo) · [Evaluation record](wdc80-small-unseen-v1/release.md)

A supplier sends an **Aster X4 256GB graphite**. The catalog also has an X4 Pro with the same storage, an X4 with half the storage and a protective case. A useful shortlist can contain all four. Only one SKU should receive the supplier's stock.

The question for v1 was whether a CPU-based matcher could reliably place that exact SKU first and provide enough evidence for review. The system found the correct item consistently in the benchmark. Its first choice was too unreliable for strong suggestions.

## Design around a reversible decision

The research baseline, E03, combines character TF-IDF for spelling and identifiers with frozen MiniLM embeddings for semantic similarity. It merges the top 20 from each channel, removes duplicates and ranks up to 40 candidates with logistic regression. A separate policy checks evidence, conflicts and score gaps. A score is not a calibrated match probability.

The reviewer sees three candidates and can search the job's original catalog. A confirmation records the catalog, bundle and decision revision. A correction advances the revision. The next export includes only current confirmations, while the earlier decision remains auditable. [Service checks](p4-service.md) covered stale writes, interrupted batches, changed indexes and catalog replacements.

[![Fictional Aster X4 offer with the 256 GB SKU, Pro edition and a flagged 128 GB capacity conflict](review.png)](review.png)

*The public demo uses fictional examples and a sparse scorer. The capacity flag identifies the 128 GB conflict. A reviewer still needs to distinguish the Pro edition.*

## Diagnose the failure before adding complexity

The [closed WDC evaluation](wdc80-small-unseen-v1/metrics.json) asked two separate questions.

| Task | Evidence | Interpretation |
|---|---|---|
| Rank a catalog | 400 answerable queries and 100 intentionally absent. All 400 targets retrieved, 258 first and 356 in the top three. | Of 142 first-choice errors, 98 had the right answer in second or third place. Another 44 required looking beyond the visible shortlist. |
| Classify a pair directly | On 4,500 pairs, 433 true positives and 1,237 false positives yielded 25.9% precision, 86.6% recall and 0.3991 F1. | Hard negatives accounted for 1,235 false positives. More retrieved candidates would not fix this direct classification error. |

Top-1 was 64.5% (95% Wilson interval 59.7–69.0%). The frozen policy sent 490 queries to review and 10 to possible-new. Both routes require a decision. With zero strong suggestions, their precision is undefined. [Error analysis](wdc80-small-unseen-v1/errors.md)

## Test one change at a time

P7 kept the original test closed. A blinded first pass on 121 validation cases highlighted model suffixes and quantity differences. The study used five family-grouped training folds and fixed validation candidates. Training and validation shared product entities. Validation also informed feature design, so these comparisons remain exploratory.

| Validation comparison | What changed | Why it stopped |
|---|---|---|
| Quantity features (Q) | Top-1 rose from 231 to 242 of 400. The paired 95% interval for the gain was +0.50 to +5.25 percentage points. | F1 gained 0.029129 against a 0.03 minimum. Model-variant recall fell from 272/315 to 244/315. |
| Shallow boosting | F1 rose from 0.5920 to 0.6352. At 85% recall, hard false positives fell from 510 to 426 per 1,000. | Top-three fell from 336 to 327 of 400. |
| Pairwise reranking | Only 221/400 first choices were correct. | Worse than the validation control. |

The [six-configuration study](p7.md) found no combined winner. The [full tables](p7-metrics.md) include uncertainty, threshold choices and absence sensitivity. No result above updates the original test.

## Know when to stop

P8 found no approved independent catalog and supplier pair with verified natural absences. Existing archive checksums cannot exclude recurring product families. Q's saved predictions also cannot substitute for a verified, independently loadable scorer.

Under moderate **simulated** assumptions, 500 families per variant gave about 70% power to detect a five-point gain. The planned minimum required an estimated 1,268–2,537 person-hours of review. These are [feasibility assumptions](p8-feasibility.md), not supplier measurements. The decision was **NO-GO before annotation**.

V1 demonstrates reproducible local review, failure recovery and an explicit stop decision. It establishes neither a real supplier error rate nor time savings. The public [CPU demo](demo.md) exercises the workflow without exposing the research data.
