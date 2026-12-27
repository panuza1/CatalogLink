# CatalogLink | Master plan

[PLAN.md](PLAN.md) · [PROGRESS.md](PROGRESS.md) · [HANDOFF.md](HANDOFF.md)

Revision 1 · 27 December 2026 · Proposed design · No implementation or measured results

## 1. Product decision

Build a local application for a retailer onboarding supplier feeds. Given a supplier listing and a versioned catalog, suggest the exact sellable SKU, show the evidence, and route ambiguous or absent products to a reviewer. A wrong link can attach stock or pricing to a different variant. Success means fewer manual comparisons at a controlled false-link rate.

Example from a fictional feed — “Aster X4 256 GB graphite” should survive spelling changes, but the 128 GB edition and a case for the X4 must remain separate. Two indistinguishable catalog rows require review. The operator sees the best three options, differing attributes and a way to reject all three. Export only confirmed mappings. Preserve the original feeds.

Scope for v1 — English text, one local operator, one active catalog of up to 10,000 SKUs, up to 1,000 incoming rows per batch, many offers to one SKU. The catalog already has one row per SKU. Exclude catalog deduplication, images, crawling, inventory writes, hosted multi-tenancy and automatic retraining. These limits are design assumptions to validate.

## 2. Research and choices

| Candidate | Evidence and trade-off | Decision |
|---|---|---|
| Shopping search | [Amazon ESCI](https://github.com/amazon-science/esci-data) evaluates query relevance. A substitute can be useful in search yet wrong for stock reconciliation. | Reject for this use case. |
| Generic record linkage | [Splink](https://github.com/moj-analytical-services/splink) offers probabilistic linkage across multiple informative fields. Short titles often dominate our records and extracted fields are correlated. | Reconsider for richer structured feeds. |
| Exact product matching | [WDC Products paper](https://arxiv.org/abs/2301.09521) varies difficult examples, training size and unfamiliar products. Both candidate retrieval and final decisions can fail independently. | Select this task. |

[WDC downloads and results](https://webdatacommons.org/largescaleproductcorpus/wdc-products/) and the [benchmark repository](https://github.com/wbsg-uni-mannheim/wdcproducts) provide fixed splits. Use prepared files. Rebuilding the web corpus would add cost without testing the proposed system. The authors report performance loss on unseen products and roughly 4% sampled label noise. A score against these labels cannot certify operational precision.

[Ditto](https://github.com/megagonlabs/ditto) and its [paper](https://arxiv.org/abs/2004.00584) demonstrate learned classification of serialized record pairs. Reuse explicit field boundaries and challenging negatives. Defer transformer fine-tuning until error analysis shows a ranking problem that simpler models cannot solve.

[Sentence-BERT](https://arxiv.org/abs/1908.10084) motivates encoding the catalog once. The [Apache-2.0 MiniLM checkpoint](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) produces 384-dimensional vectors. Treat semantic similarity as a candidate signal. Similar names often mask different capacities. Keep the neural path only if it earns its runtime cost. Character TF-IDF and a supervised pair classifier are the CPU baseline.

## 3. Architecture

One Python package serves the CLI, evaluator and local web app. Use a single process with one bounded scoring worker. SQLite stores state. Immutable directories store large arrays and models. No paid APIs, separate vector service, broker or orchestration cluster.

```mermaid
flowchart LR
  W[WDC archives] --> V[Validate and fingerprint]
  V --> T[Train pairs]
  V --> D[Validation replay]
  V --> H[Sealed test]
  T --> F[Fit features and pair scorer]
  F --> D
  D --> B[Freeze model and policy]
  B --> E[Final evaluation]
  H --> E
  E --> R[Report and release decision]
```

```mermaid
flowchart TD
  C[Catalog CSV] --> I[Versioned sparse and dense indexes]
  O[Offer batch] --> N[Validate and normalize]
  N --> K[Retrieve candidates]
  I --> K
  K --> S[Score pairs and rank]
  S --> P{Policy}
  P -->|Strong evidence| A[Suggested match]
  P -->|Ambiguous| Q[Review]
  P -->|Weak evidence| X[Possible new product]
  A --> U[Operator decision]
  Q --> U
  X --> U
  U --> L[(SQLite audit log)]
  L --> Y[Confirmed mapping export]
```

Persist a job before acknowledging it. Pin catalog, model, preprocessing and policy versions at submission. Process 32 rows per transaction. Unique job and row keys make retries safe. Recover interrupted jobs from the last committed row. Publish a catalog only after validating all files and checksums, then switch the active version in one transaction. Keep old versions while jobs reference them. Refuse incompatible indexes.

## 4. Data and learning protocol

### Inputs and provenance

- Catalog requires sku_id and title. Offers require source, offer_id and title. Optional fields are brand and description. Read UTF-8 CSV, preserve IDs as strings, reject duplicate keys and blank titles, bound title to 512 characters and description to 4,096. Cap files at 25 MiB. Return row numbers and reasons. Reject invalid batches atomically.
- Start with WDC Products pairwise, 80% corner cases, small development set, 100% unseen test. Published counts are 2,500 train and 2,500 validation pairs, each with 500 positives, then 4,500 test pairs with 500 positives. Confirm filenames and counts before fitting. Use the corresponding multi-class records or deduplicate pair sides by offer ID to reconstruct offers. Check membership equality. Never concatenate overlapping variants.
- Record URL, retrieval date, terms, archive and member hashes, counts, schema, split overlap and missingness. Verify rights before use. Public download alone does not establish redistribution rights. Keep raw data and derived artifacts private pending verification. Publish original synthetic fixtures and acquisition instructions.
- Check that each ID has consistent text and cluster, pair labels agree with cluster equality, and no offer crosses splits. Verify test clusters are unseen in development. Report train/validation cluster reuse. Fail on mismatches. Flag identical text across IDs for analysis. Do not remove difficult examples silently.
- IDs, labels, cluster membership, hardness flags, split names and unseen flags are restricted to joins, sampling and evaluation. The model receives only brand, title and description. Exclude price because discounts and currencies vary. Never fit text transforms on validation or test.

### Retrieval and ranking

1. Keep raw text for display. Normalize Unicode with NFKC, case-fold, collapse whitespace and standardize unambiguous units. Preserve leading zeros, decimal points, model suffixes and pack counts. Missing values mean unknown. Parse explicit capacities and pack sizes conservatively. Distinguish device specifications from accessory compatibility.
2. Fit character word-boundary TF-IDF with n-grams 3–5, float32, L2 normalization and a 100,000-feature cap on unique train titles plus brands. Retrieve top 20 positive cosine hits. Monitor empty vectors. Compare to exact normalized title matching.
3. Encode labeled brand, title and description fields in that order with frozen MiniLM, 128-token cap, normalized vectors and cached catalog embeddings. Use exact matrix multiplication in chunks. Union top 20 dense and top 20 sparse hits by SKU. Break ties by SKU. Measure both branches and their union before reranking.
4. Compute symmetric pair features including sparse and dense cosine, token overlap, RapidFuzz character similarity, model-code overlap, brand agreement, numeric conflicts and missingness. Train regularized logistic regression on official train pairs. Compare shallow histogram gradient boosting only if validation errors suggest interactions. Keep scores as ranking signals, never present them as calibrated probabilities.
5. Run one hard-negative experiment. Retrieve within train only, exclude self and equal clusters, add up to two top different-cluster examples per anchor, deduplicate unordered pairs, log suspected mislabeled variants. Compare to the unchanged train baseline. Do not use reviewer feedback until independently adjudicated and assigned to a new dataset version.
6. Rank by score. A strong suggestion requires score ≥ high threshold, top-two gap ≥ margin, two or more candidates and no reliable specification conflict. Empty results or score below low threshold suggest a new product. Conflicts, close ties, missing critical evidence and singleton results go to review before score rules. Show actual field comparisons alongside the score. All routes require confirmation for export.

## 5. Stack and repository

Use Python 3.11, uv with committed lockfile, NumPy/SciPy, scikit-learn, RapidFuzz, optional Sentence Transformers and PyTorch, FastAPI, Uvicorn, Jinja2, SQLite, pytest, Ruff and psutil. Prefer standard csv, pathlib, logging and sqlite3. Pin the encoder revision and record platform-specific Torch builds. Start native on Windows. Add a CPU container for reproducibility at release.

```text
PLAN.md   PROGRESS.md   HANDOFF.md   README.md
pyproject.toml   uv.lock   Dockerfile
configs/           experiment and release policies
src/cataloglink/
  contracts.py     validated domain records
  data/            WDC adapter, manifests, CSV ingestion
  matching/        normalization, retrieval, features, scoring, policy
  evaluation/      replay, metrics, paired comparisons
  storage/         migrations, jobs, artifacts, audit
  web/             routes, templates, static assets
  cli.py           thin entry points
tests/             unit, integration, regression, synthetic fixtures
reports/           aggregate metrics, model card, runbook
var/               ignored downloads, bundles, indexes, DB, logs
.github/workflows/ CI with synthetic fixtures
```

## 6. Delivery sequence

Estimates assume one engineer familiar with Python. Each phase depends on the previous checkpoint. Record evidence in PROGRESS.md before advancing.

| Phase | Depends on | Effort | Deliverable | Exit checkpoint |
|---|---|---:|---|---|
| P0 Feasibility | Authorization to build | 4–6 h | Environment report, terms record, file manifest, hardware probe | Rights decision recorded, counts and split checks pass, CPU smoke test succeeds |
| P1 Data contracts | P0 | 6–10 h | Package, adapters, synthetic fixtures, deterministic replay generator, CI | Invalid inputs fail cleanly, leakage tests pass, repeated replay hashes match |
| P2 Baseline | P1 | 8–12 h | Exact and sparse retrieval, logistic scorer, evaluator, error table | Validation report includes pair and replay metrics, time and memory, reproducible from clean environment |
| P3 Challengers | P2 | 10–16 h | Dense branch, mined negatives, ablation table, frozen policy | Select simplest qualifying model on validation, record configuration and checksum before test |
| P4 Application | P3 | 14–22 h | Catalog import, resumable jobs, review UI, audit and export | Synthetic batch completes, restart and conflicting review tests pass, CLI and service agree |
| P5 Qualification | P4 | 8–14 h | Locked test report, load profile, fault tests, decision record | Every gate has pass, fail or inconclusive evidence and a release disposition |
| P6 Portfolio release | P5 | 6–10 h | CPU image, runbook, model card, architecture, short demo and reproduction guide | Clean install reproduces synthetic workflow offline, rollback verified, limitations published in package |

Total 56–90 hours, about 6–9 weeks at ten hours per week. External pilot collection is separate. A failed performance gate permits a documented research demo with the affected feature disabled.

## 7. Evaluation and release gates

All values below are proposed targets. Do not claim them as results.

**Pair benchmark.** Score every official pair directly, including pairs retrieval would miss. Choose a binary threshold on validation F1, breaking ties toward higher precision. Report positive-class precision, recall, F1, average precision, confusion counts and false positives on hard negatives. Target test F1 ≥ 0.75. Report the exact variant. Do not compare replay metrics with published pair F1.

**Catalog replay.** Independently within validation and test, group by cluster. Verify two distinct offers per cluster. Choose the lower seeded hash of offer ID as catalog representative and the other as query. For other group sizes, report exclusions and stop if the expected 500 two-offer groups are absent pending protocol review. Remove representatives for 20% of clusters by seeded cluster hash. Expect 400 catalog items, 400 answerable queries and 100 absent queries. Use seed 42. Save ID assignments in a private manifest. This synthetic absence rate is an assumption. Repeat validation at 0% and 40% absence for sensitivity. Never use cluster IDs in inference.

**Policy selection.** On validation only, sweep high scores 0.50–0.99 by 0.01 and margins 0–0.30 by 0.05. Maximize strong suggestion coverage subject to ≥ 97% precision and ≤ 2% absent-query false suggestions. Prefer higher precision on ties. Select the largest low threshold below high in 0.05 steps from zero that sends ≤ 5% of answerable queries to possible-new. Disable a route if no feasible policy exists. Freeze before test. Record both thresholds separately from the pair threshold.

| End-to-end measure | Proposed test gate |
|---|---|
| Candidate recall, true SKU in union divided by answerable queries | ≥ 95% with at most 40 candidates |
| Top-1 accuracy, correct first choice divided by all answerable queries including retrieval misses | ≥ 85% |
| Strong suggestion precision, correct strong suggestions divided by all strong suggestions including absent errors | ≥ 97% with ≥ 100 suggestions |
| Coverage, strong suggestions divided by all queries | ≥ 30% |
| Absent queries receiving strong suggestions | ≤ 2% of absent queries |
| Answerable queries marked possible-new | ≤ 5% of answerable queries |
| Export integrity | Zero unconfirmed or duplicate mappings |

Report review fraction, top-three recall, mean reciprocal rank with misses scored zero, candidates examined, and counts by missing brand, numeric conflict and title length. Zero denominators are inconclusive. Give Wilson 95% intervals for proportions and 2,000 paired query bootstrap replicates for model deltas conditional on the fixed catalog. A small absent set makes the error estimate imprecise. Inspect 20 validation failures by stage. Document disputed labels separately.

Compare sparse-only, dense-only, union, union with mining and the best simpler alternative under identical replay assignments. Retain extra complexity only for ≥ 2 percentage points better validation top-1 or ≥ 5 points more coverage at required precision, with latency gates met. Prefer simpler when uncertain. If retrieval fails, inspect missed identifiers before changing the scorer. If ranking fails, inspect variant conflicts. If policy fails, fall back to manual review. Run the sealed test once per locked study. After looking at test errors, require fresh holdout data for new confirmatory claims.

**Operational evidence.** WDC replay is small and lacks real supplier prevalence. A 10,000-item synthetic load test measures speed only. Before automation, obtain permission for a prospective supplier pilot with independently adjudicated random samples across routes, time and suppliers. Compare review time and error rate against manual lookup using randomly assigned comparable batches. Target ≥ 25% lower median review time without higher observed error. Require a one-sided 95% lower precision bound ≥ 99% on at least 300 independent strong suggestions plus owner approval for any future automatic linking. Account for supplier clustering or expand sampling. Automation remains outside v1.

## 8. Reliability, deployment and observability

- Unit tests cover normalization idempotence, symmetric features, empty strings, units, near-identical models, missing values, ties and boundary thresholds. Test no forbidden columns reach features. Integration tests exercise ingestion through export, replay reproducibility, bundle mismatch and rollback. Regression fixtures include accessories, bundles, unknown SKUs and duplicate titles.
- CI runs lint, unit and synthetic integration tests without model downloads. Run full ML and load checks locally before tagging. Test CPU/GPU ranking parity on fixed examples, document numerical ties. Test read-only disk, invalid CSV, missing weights, worker interruption, stale review and retry after timeout.
- Bind to loopback only, reject unexpected hosts and cross-origin writes, use CSRF protection, escape rendered text and neutralize spreadsheet formulas on export. Never load user-supplied serialized models. Restrict artifact paths and verify trusted bundle checksums. Exclude titles and file contents from logs. Require authentication and transport protection before any network exposure.
- Benchmark CPU with fixed thread count, record CPU model and versions. Use 50 warmups then 500 sequential queries over 10,000 synthetic SKUs. Target warm scoring p95 ≤ 500 ms, 1,000-row batch ≤ 10 minutes, peak process-tree RAM ≤ 12 GiB. Report cold load separately. No timing claims until measured.
- Emit JSON logs with run, job, version, stage, elapsed time, row counts, retries and result bucket. Health reports process status. Readiness checks active bundle, index and DB. Provide a local summary of p50/p95, queue age, missing fields, empty hits, conflicts, route mix and reviewer overrides. Investigate any failed job or a > 10 percentage point shift versus validation for two consecutive 200-row windows. Drift is a warning, not a quality estimate.
- Back up SQLite via its backup API with referenced bundles and catalog versions before migrations. Restore into a temporary directory and verify row counts and export checksums. Roll back by reactivating the previous compatible bundle and catalog. Preserve historical decisions. Document retention with the operator before real feeds.

## 9. Resource and risk budget

| Resource or risk | Estimate and response |
|---|---|
| RTX 3050 4 GB | Optional frozen inference only. Start batch 8, inference mode, measure peak allocated and reserved memory plus device usage. Aim below 3 GiB process VRAM. Halve batches on allocation failure, then use CPU. No training dependency on CUDA. |
| 32 GB system memory | 10,000 × 384 × 4 bytes ≈ 14.65 MiB dense index. A 32 × 10,000 score block is ≈ 1.22 MiB. These exclude runtime, sparse matrices and model. Measure full RSS. Avoid all-pairs materialization. |
| Storage and spend | Reserve 10–20 GB for environments, cached weights, data and image. Existing PC, local SQLite and local CI imply $0 required paid services. Electricity example at 0.15 kW × 60 hours = 9 kWh times local tariff. No GPU rental budget. |
| Domain shift and ambiguous labels | Keep review mandatory, audit disagreements, track supplier slices and use a fresh pilot. |
| Limited text and variant collisions | Prefer abstention. Request richer fields in a later data contract if repeated errors justify it. |
| Scope growth | Defer approximate search until exact retrieval misses the latency target after batching. Defer cloud hosting and fine-tuning until a measured bottleneck justifies them. |

## 10. Handoff boundary

HANDOFF.md defines the build sequence for GPT Sol. PROGRESS.md records evidence and outstanding decisions. Keep all three synchronized at checkpoint boundaries. This revision authorizes planning only.
