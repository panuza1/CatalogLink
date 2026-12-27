# CatalogLink | Master plan

[PLAN.md](PLAN.md) · [PROGRESS.md](PROGRESS.md) · [HANDOFF.md](HANDOFF.md)

Revision 4 · P7 development complete · [P8 feasibility NO-GO](reports/p8-feasibility.md)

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

## 11. P7 proposal

Planning only. The P0–P6 study is closed. Its published test aggregates were known before this proposal. Section 7 remains the release standard. All P7 thresholds below are proposed development criteria. Keep strong suggestions disabled and require confirmation for every export.

### 11.1 Evidence and priorities

Audit baseline `ca58a97`. The private E03 bundle digest matched the [freeze record](reports/p3-ablation.md). This audit used aggregate reports and counted existing feature flags on train and validation. It did not rescore the locked test.

- **Ranking is the main replay bottleneck.** E03 retrieved 399/400 validation answers, ranked 231 first and 336 in the top three. That leaves one retrieval miss and 168 ranking misses. The published test has 142 ranking misses and zero retrieval misses. Keep retrieval, MiniLM, catalog assignment and the 20+20 budget fixed. E04's 2,000 extra negatives gained only 0.75 percentage points over E03, with a paired 95% interval from −2.75 to +4.25 points. [Validation results](reports/p3-ablation.json) · [Locked summary](reports/wdc80-small-unseen-v1/errors.md)
- **Hard negatives dominate pair errors.** At the validation F1 threshold of 0.1882, E03 accepted 531/1,000 hard negatives and 6/1,000 easy negatives. Validation recall was 87.2%, precision 44.8%, F1 0.592 and average precision 0.5725. Published test recall was 86.6% and precision 25.9%. Hard negatives grew from 1,000 to 3,000 for the same 500 positives, and their false-positive rate actually fell to 41.2%. Compare rates within strata and at a fixed recall before attributing the F1 gap to unseen entities. [Locked metrics](reports/wdc80-small-unseen-v1/metrics.json)
- **Code conflicts are noisy.** On the 500 validation positives and 1,000 hard negatives, the current disjoint-code flag fired on 113 and 398 respectively. At least one shared code occurred on 176 and 174. Capacity conflicts occurred on 9 and 117. Reproduce by counting the flags from `normalize_product` and `compare` by label and hardness on official validation pairs. The reported numeric slice only tests the winning candidate, so its empty denominator says little about extraction coverage. [Parser](src/cataloglink/matching/normalize.py) · [Slices](src/cataloglink/evaluation/metrics.py)
- **Scoring conflates two tasks.** The same pointwise logistic output thresholds official pairs and orders every SKU. All mixed alphanumeric tokens count as codes. Shared family tokens can hide conflicting suffixes, including X4 versus X4 Pro. Any common capacity can mask a storage conflict when RAM matches. A case keyword suppresses capacity extraction. Description evidence enters through MiniLM and a missingness flag. The verified bundle gives character similarity a negative coefficient and accessory mismatch a small positive coefficient. Correlated features make signs conditional. Test their incremental value before enforcing any veto. [Matcher](src/cataloglink/matching/model.py)
- **Selection needs independent checks.** The current selector compares top-1 and coverage, omits pair F1 from qualification and excludes E02 from selection. E02 changes retrieval while retaining the sparse scorer. Existing P2 samples are the first 20 failures per baseline. They cannot estimate E03 failure composition. Train and validation share all 500 entities despite disjoint offers. [Selector](src/cataloglink/evaluation/challengers.py) · [Sampling](src/cataloglink/evaluation/study.py) · [Split audit](reports/data-audit.md)

### 11.2 Protocol before fitting

1. **P7.0 — seal and reproduce.** Allow only the audited train and validation members through the development loader. Deny test access in P7 commands and CI, including alternate WDC variants and private test errors. Record code, lock, feature order, encoder, archive member digests and seed 42. Reproduce E03's confusion counts (436 TP, 537 FP, 64 FN, 1,463 TN), replay counts above and the P1 validation assignment digest. Save an ordered per-query list of union SKU IDs and both similarities privately. Stop on unexplained differences. Use retrieval-only ordering with SKU tie breaks. Every challenger must receive identical candidates and original retrieval inputs, even when scoring normalization changes.
2. **P7.1 — label errors before designing features.** Draw a seeded sample without replacement within each validation stratum. Review 40 hard false positives, 20 false negatives, 20 misses at ranks 2–3, 20 deeper ranking misses, the retrieval miss and 20 matched correct controls. Include every available case for small strata. Record overlap and denominators. Blind reviewers to scores and predictions on the first pass. Compare query, true SKU and leading rival. Tag suffix, storage/RAM, pack, size, accessory, brand, ambiguous text, disputed label or other. Record which fields support each tag, conflicts on both positive and rival, score components and gaps. Require a second review for disputes. Retain disputed rows in primary metrics. Publish aggregate counts only. Select at most two recurrent, actionable families supported by at least ten distinct errors each. If none qualify, document the evidence gap and stop feature expansion.
3. **P7.2 — control leakage.** Build five deterministic, balanced product-family folds inside train using cluster membership and conservative near-duplicate grouping. Keep both sides of every positive together. For each fold train only on pairs entirely outside it and evaluate only within it. Exclude crossing negatives from that fold and report retained counts and hardness mix. Check zero entity and duplicate overlap, both classes and usable hard negatives per fold. Stop if invalid. Fit vocabulary, rarity weights, scaling, mining and learned preprocessing inside each fitting partition. Use text-only features. IDs, labels, flags, ranks of the true SKU and reviewer annotations are evaluation or sampling metadata. Separate fold indexes from the validation cache. Freeze choices on training folds, then refit on train and compare on the full official validation set. Validation has already informed the design and remains exploratory.

### 11.3 Bounded experiment sequence

| Checkpoint | Controlled comparison | Required evidence |
| --- | --- | --- |
| P7.3 / A | Refit E03 logistic as control. Compare its frozen cutoff with a validation F1 sweep and a precision–recall operating point at ≥85% recall. | Full confusion table, AP, hard/easy false-positive rates and score distributions. Threshold changes alone cannot improve ordering. |
| P7.3 / B | Add each supported feature family separately to A, then both together. Keep the same regularization and frozen embeddings. | Per-family ablation, extraction coverage, precision of disagreement flags, false conflicts on positives and newly corrected versus broken examples. |
| P7.4 / C | If B leaves recurring interactions, compare one shallow histogram gradient booster with the best logistic model on identical features. Cap at 7 leaves, 60 iterations, learning rate 0.05, minimum 20 samples per leaf, fixed seed, no random early-stop split. | Compare against the simplest surviving model. Require reproducible, safe bundle loading before any service trial. |
| P7.4 / D | If ranking still fails, fit a linear pairwise reranker on train-only replay. For each answerable anchor with a retrieved positive, contrast it with up to two highest retrieval rivals from different clusters. Use both signs of the feature difference, balanced per anchor, L2 logistic loss and no intercept. | Rank candidates by the learned linear utility. Log skipped anchors, deduplicate comparisons and use no in-sample classifier scores. Keep the separate binary head for direct pairs. Do not pass ranking utilities into existing route thresholds. |

For B, prioritize typed model family, suffix and exact part-number agreement with punctuation and leading zeros preserved. Distinguish explicit contradictions from unknown values. For quantity evidence compare like roles and units, separating memory, storage, device compatibility, pack count and dimensions. Add description corroboration only for explicit compatible fields. Prefer the families supported by P7.1. Require paired fictional positive and negative controls for each, including spacing changes, missing fields, multi-capacity titles, accessory compatibility and ambiguous variants. Assert symmetry, deterministic ties and parity between direct and indexed pair features within 1e-6.

### 11.4 Decisions and limits

- **Pair head.** Screen on the same 2,500 validation pairs. Advance only for ≥0.03 absolute F1 gain over E03, AP at least baseline and ≥5 percentage points lower hard-negative false-positive rate at matched ≥85% recall. Use the highest cutoff achieving that recall for each model. Report the F1-optimal cutoff separately with section 7 tie-breaking. Report raw counts and fixed-mix sensitivity. Keep the existing head if these checks fail.
- **Variant discrimination.** Before fitting, lock a score-independent slice of comparable variants from development using explicit attributes and blinded review. Include correct controls and hard negatives. Require ≥50 positive and ≥50 negative pairs for a claim about a family. At the chosen pair cutoffs require ≥5 points lower slice false-positive rate with ≤2 points positive recall loss. For ranking, report true SKU versus closest same-family rival win rate on a fixed list with ties worth half. Require ≥5 points improvement across ≥50 such queries. Sparse evidence is inconclusive. Report all slices, including unknown attributes.
- **Ranking.** Require ≥2 points top-1 gain over E03 (at least 239/400) and over the simpler incumbent for added complexity, with unchanged 399/400 candidate hits, top-three ≥84% and MRR ≥0.72249. Count all answerable misses. Report 0% and 40% absence sensitivity and effects on absent queries. Keep new scores in offline evaluation until policy validation. Force manual review for any unvalidated route. Recheck the ≤5% answerable possible-new limit before enabling that route.
- **Uncertainty and stopping.** Report 2,000 paired seed-42 bootstrap replicates over replay queries conditional on the fixed catalog. For pair deltas resample product groups together, weighting cross-group pairs by both endpoint multiplicities and within-group pairs once. Hold cutoffs fixed in resamples. Require a positive lower 95% bound on the primary F1 or top-1 gain for the corresponding head. Report fold dispersion and Wilson intervals for proportions. These are development screens subject to selection bias. Prefer the simpler incumbent on uncertainty. Report partial wins by task. No combined success claim unless all three screens pass.
- **Budget.** At most six configurations including A, three B variants, C and D. One CPU thread per run, one run at a time, ≤4 CPU-hours for the sweep, ≤5 GiB additional private cache, ≤12 GiB peak process-tree RAM, no paid compute. Cache frozen embeddings. Recheck section 8 on the finalist at 10,000 SKUs, 50 warmups and 500 queries, p95 ≤500 ms, batch ≤600 s. Require CLI/service parity, safe rollback and confirmed-only export before deployment. Stop on budget breach. Transformer training is outside P7. Consider a separate proposal only after residual analysis demonstrates semantic errors with sufficient adjudicated examples and lightweight methods plateau.
- **P7.5 — confirmation boundary.** No fresh holdout is established. Before any new confirmatory claim, acquire authorized, independently adjudicated unseen products and offers with realistic absent cases and same-family negatives. Screen against all historical splits and training sources via an independent custodian using protected overlap manifests, entity families, text fingerprints and near-duplicate checks. Quarantine overlaps. A new seed, resplit or other overlapping WDC variant cannot qualify. Preregister sampling, prevalence, minimum slice sizes, power for paired gains, metrics, decision rules and exclusions before label access. Freeze one finalist and E03, thresholds, code, data and candidate manifests. Record consumption by holdout digest outside the run directory because the [existing guard](src/cataloglink/evaluation/qualification.py) is directory-local. Evaluate both once on identical examples. Apply section 7 gates separately from improvement screens. With no qualified holdout, close as exploratory only. Preserve the v1 bundle and study in every outcome.

## 12. P8 Independent Evaluation and Data Quality

**NO-GO before P8.3.** The [feasibility review](reports/p8-feasibility.md) covers P8.0–2 against baseline 8aa868d and planning commit 74b2943. No source, exclusion audit or powered study design passed admission. P8 is the path to the P7.5 confirmation gate. Keep E03 deployed unchanged, strong suggestions off and every export human-confirmed. Q stays offline. No other challenger, hybrid, new feature, retraining on holdout, calibration, threshold search or second look. No access to the original locked test, including for overlap checks. Earlier test instructions are historical.

Reopen feasibility only with documented source permission, independent historical coverage and an aggregate capacity estimate. Verify Q availability and staffing before committing annotation effort. The remaining sections define unchanged future requirements. No selection, enrollment or preregistration is active.

### Audit and scope

[Development evidence](reports/p7.md) and [tables](reports/p7-metrics.md) identify Q as a secondary comparison on reused validation. Its 242/400 first choices versus 231 and 0.029129 F1 gain motivate independent evaluation. Model recall fell by 28/315. The small change at 40% absence and the single reviewer's second pass argue for real absences and independent adjudication. These observations are exploratory. They supply no P8 results.

- [Sweep](src/cataloglink/evaluation/p7/sweep.py) saves scores, while [timing](src/cataloglink/evaluation/p7/timing.py) fits Q in memory. [Bundle loading](src/cataloglink/matching/bundle.py) expects the original feature schema. A frozen Q artifact has yet to be verified.
- [Replay](src/cataloglink/evaluation/replay.py) assumes two offers per cluster and removes catalog rows to simulate absence. [Slices](src/cataloglink/evaluation/p7/slices.py) approximate families from text. P8 needs a separately adjudicated catalog manifest with natural absences and explicit sibling relationships.
- [Qualification](src/cataloglink/evaluation/qualification.py) opens the old test and guards only its output directory. Never invoke it for P8. [Structural audit](reports/data-audit.md) records file hashes, insufficient for entity exclusion. No comprehensive protected overlap index is established by these reports.

### P8.0 — rights and source decision

**Blocked.** The [source register review](reports/p8-feasibility.md#p80--source-screen) adds PriceRunner, ProMap, Leipzig and Alaska. No reviewed public release establishes the required complete catalog, independently authored offers and verified natural absences. Prioritize a rights-cleared prospective catalog and supplier pair with both variant types.

The data owner and custodian must sign a source register before acquiring records. Record provider, release/date, collection method, field list, territories, exact terms URL and archived terms digest, commercial restrictions, allowed local processing, matching, independent annotation, retention/deletion, derived labels, publication, attribution and revocation procedure. Verify the applicable release and any conflicting notices. Restrict to approved English product fields. Exclude personal data, images, reviews, credentials and unlicensed third-party text. Keep inputs, evidence, identifiers, artifacts and row outputs private. Publish permitted aggregates and required credits only. No scraping, paid API or data upload.

| Candidate | Evidence and decision |
|---|---|
| [USDA FoodData Central](https://fdc.nal.usda.gov/api-guide/) branded foods | USDA identifies FDC data as CC0 1.0. Cite USDA and pin a [bulk release](https://fdc.nal.usda.gov/download-datasets/). [Field documentation](https://fdc.nal.usda.gov/docs/Download_Field_Descriptions_Oct2020.pdf) explains repeated GTIN updates. Collapse revisions. Use as a quantity-rich food catalog only with separately authorized supplier offers. Limit inference to that domain. |
| [Amazon Berkeley Objects](https://registry.opendata.aws/amazon-berkeley-objects/) | Registry lists CC BY 4.0. Check the exact archive, retain attribution, [license link](https://creativecommons.org/licenses/by/4.0/) and change notices. Screen English listing metadata only. Translations and copied marketplace descriptions cannot supply the second source. |
| Authorized prospective pilot | Preferred if public sources lack independent offers. Obtain written permission from both catalog and supplier rights holders for dated, independently authored feeds, SKU evidence, reviewer access and aggregate reporting. Prefer recently launched families with documented provenance. No external contact without authorization. |
| Original fictional data | Use authored SKU families, unit changes, suffixes, bundles and missing values for rubric rehearsal and pipeline tests only. Generated paraphrases, WDC variants and public catalog self-joins cannot confirm real matching performance. |

Select one domain and fixed source pair before sampling. Require independent provenance, a complete dated catalog, enough evidence to verify absence and a feasible review budget. If rights or independence are uncertain, stop that source. No source is approved by this plan.

### P8.1 — prove independence before inclusion

**Unverified.** No comprehensive protected index or signed equivalent was identified in the audited project evidence. Overlap counts remain unknown. An independent custodian must demonstrate coverage without accessing the original test. Perform no enrollment on file hashes alone.

An independent custodian inventories historical supervised training, mining, validation, reviewed examples, pilots, annotation calibration and prior evaluations. Require an **existing** protected exclusion manifest or independently issued equivalent attestation covering the sealed study, including family keys and near-duplicate coverage. Never rebuild it from the old test, query that split or disclose its rows. If coverage is missing, stop confirmation. Document opaque MiniLM pretraining separately. Restrict claims to audited task data and record residual pretraining uncertainty.

1. Pin snapshot digests and source lineage. Normalize identifiers with check digits and leading zeros preserved, resolve brand aliases, manufacturer part numbers, family stems and revisions. Link shared IDs, canonical URLs, known aliases and family evidence. Treat identifier collisions as disputes.
2. Compare normalized exact fingerprints and blocked character 3-gram similarity on title and descriptive text. Block by multiple keys including rare tokens and manufacturer stems. Flag Jaccard ≥0.85 or compact-title edit similarity ≥0.90, plus near-identical templates with changed quantities. Validate blocking on disjoint seeded controls, including unit and punctuation rewrites. Require every planted overlap found and audit 100 randomly sampled unflagged families. A detected miss invalidates screening until corrected before sealing.
3. Form transitive components. Quarantine entire historical matches and unresolved links. Keep each new family in exactly one of rehearsal, reserve or evaluation. Within evaluation retain independently written true pairs and genuine sibling negatives together. Remove mirrored listings, translations, revisions and duplicate catalog SKUs. Never split a family to fill quotas.
4. File signed coverage, rule versions, counts by exclusion reason, remaining independent components and zero unresolved cross-partition links. Return only eligibility and aggregate counts to researchers. A zero count without coverage is insufficient.

### P8.2 — preregister the sample and analysis

**Insufficient evidence.** The [synthetic sensitivity calculation](scripts/p8_feasibility.py) found roughly 70% marginal power for each 500-family variant slice under moderate assumptions. A 6,000/1,500 study with 1,000 families per slice is a costing scenario only. Higher dependence can make the required design exceed the catalog cap. Preserve all floors and safeguards below. Require independent evidence for discordance, design effects, staffing and feasibility before registering any final size.

Before holdout label access, lock the target population, source/time strata, sampling frame, seed 42, ordered reserve, catalog, rubric, exclusions, endpoints, uncertainty, multiplicity and failure rules. Use a disjoint rehearsal for workload and power assumptions. No score-based sampling. One English query per independent family, sampled by seeded hash within strata. Freeze a real catalog of at most 10,000 unique SKUs. Require a single exact sellable target or verified natural absence. Preserve an audit of the source mix and rejection rates.

| Minimum usable evidence after exclusions | Purpose |
|---|---|
| 4,000 answerable and 1,000 genuinely absent queries from distinct families | Fixed 80/20 challenge mix. At least 250 absences have a plausible sibling. Report conditional rates, never infer supplier prevalence from quotas. |
| 20,000 adjudicated direct pairs | For each answerable query include its target, two distinct hard negatives and two easy negatives. Hard means same brand and family or same brand/category with a confusable specification. Easy means a different category without a plausible match. Choose by metadata and seeded order, independent of retrieval. Verify every label. |
| Each of quantity and model/suffix | ≥500 distinct answerable families each with an explicit comparable positive and a verified same-family conflicting negative, hence ≥500 positives, ≥500 negatives and ≥500 rival contests per slice. Allow overlap across slices, report unknown and accessory cases separately. |

These are design floors, not measured power. For paired top-1 with discordance 0.20, a two-sided 5% test at 80% power for +0.02 needs approximately (1.96 + 0.84)² × 0.20 / 0.02² = 3,920 independent families. At a 5% event rate 1,000 absences give approximately ±1.35 points before clustering. Before sealing, use only unrelated rehearsal estimates or conservative assumptions to simulate paired family outcomes for F1 +0.03, top-1 +0.02 and each intended slice claim. Include reuse of negatives, design effects, multiplicity, exclusions and attrition. Require ≥80% power to detect each intended gain against zero and document joint gate sensitivity separately. Increase targets before collection or mark the study feasibility-only. Do not extend the sample after opening. If the frame cannot support these quotas or human hours, stop at feasibility.

### P8.3 — independent reference labels

- Rehearse on ≥100 unrelated families including absences and both variant types. Freeze a versioned rubric with fictional positive, negative and ambiguous examples. Use local CSV and an append-only decision log. Two independent reviewers see randomized, masked records and authorized evidence, never model outputs, sampling tags, proposed answers or each other's judgments.
- Define exact SKU by manufacturer, model/revision, sellable pack, size, storage versus RAM, region, color and included components when SKU-defining. Normalize equivalent units. Different sellable variants, accessories and bundles are negatives. Missing evidence is unknown. Verified identifiers support a decision but cannot override contradictory specifications.
- Independently search the full catalog by identifiers, aliases, family and specifications. Log search coverage and supporting evidence. Require both reviewers to support absence with catalog-wide evidence, including supplier crosswalk or owner verification. A retrieval miss cannot establish absence. Multiple plausible SKUs, uncertain identity and insufficient evidence go to adjudication.
- Record pseudonymous item and reviewer IDs, snapshot, rubric version, timestamp, match/nonmatch/uncertain, target/absent/unresolved, variant role, evidence reference, reason and revision history. A third reviewer resolves every disagreement and audits a stratified random 10% of agreements. Preserve originals. Quarantine unresolved families and replace only from the preordered same-stratum reserve before sealing. Audit one target per answerable query and no positive/negative contradictions.
- Require pre-adjudication raw agreement ≥95% and Cohen's κ ≥0.80 separately for pair and answerability labels, ≥95% exact target agreement among jointly answerable cases, ≤2% overturned audited agreements and ≤5% unresolved families before replacements. Report class counts and disagreements by slice. Undefined κ, failed QA or missing reviewers blocks confirmation. Revise only on separate development material. Sign and seal labels separately from input text.

### P8.4 — freeze and rehearse

Complete model freeze before either scorer sees any holdout record. Keep both models offline for this study. Verify E03 bundle SHA-256 `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`. Require the exact Q coefficients, intercept, ordered quantity features, vocabulary, IDF, preprocessing and pinned encoder. If missing, a separately authorized preparation step may reconstruct Q once using only the original P7 training recipe and pinned train data, before holdout access. Require byte-identical P7 Q predictions on the pinned development validation set against the original private development reference and direct/index parity within 1e-6. No new model selection. If unavailable or different, stop. Freeze a checksum-verified, non-executable offline artifact, code commit, lockfile, runtime, inputs, labels, analysis and seeds. Never change the live bundle loader.

Lock pair cutoffs from [P7](reports/p7-metrics.md) at E03 **0.18821465133464257** and Q **0.25526611746040334**, inclusive. No new cutoff sweep or holdout-matched recall. Use the same original E03 retrieval text, frozen vectorizer and MiniLM, top 20 per channel, deduplicated union ≤40. Cache one ordered list per query with both similarities, ties by SKU. Hash it before either head ranks. Sort final scores descending then SKU. Only approved text enters scoring. Strip explicit linkage keys and injected identifiers from both sources consistently while retaining genuine model specifications.

On fictional data verify manifest mismatch rejection, identical candidate IDs and similarities, duplicate and absent handling, deterministic ties, missing-target penalties, direct scoring outside retrieval, disabled routes, confirmed-only export and refusal of duplicate consumption across directories. Use one local CPU thread, ≤12 GiB peak tree RAM, ≤5 GiB additional working cache, ≤4 CPU-hours for scoring and analysis, no paid services or network inference. Estimate annotation hours from rehearsal and obtain staffing commitments. If limits fail, do not open.

### P8.5 — consume once and decide

The custodian holds labels and an append-only registry outside all worktrees and output directories. Register canonical content and family digests independent of path, row order, run name and model version. Reject previously consumed data or overlapping components. Atomically reserve and mark consumed **before first holdout scoring**, including retrieval. Only the authorized sealed process may run. Score every direct pair and every query for both models once, verify candidate identity, seal predictions and then join labels once. No previews, interim metrics, retries, relabeling, threshold changes or added rows. Failures after consumption remain recorded as invalid or inconclusive and require new independent data. Release only approved aggregate counts, hashes, exclusions, resource use and decisions.

| Endpoint | Preregistered decision |
|---|---|
| Primary ranking | Q minus E03 top-1 ≥2 percentage points with paired 95% lower bound >0. Denominator is every answerable query, including retrieval misses. Require shared candidate recall ≥95%, no decline in top-three or MRR. Report misses as zero reciprocal rank. |
| Pair classification | At frozen cutoffs require F1 gain ≥0.03 with paired lower bound >0, AP at least E03, hard FPR reduction ≥5 points and recall loss ≤2 points. Show TP/FP/FN/TN, precision, recall, AP and hard/easy FPR with supports. Report absences separately from the fixed pair mix. |
| Variant discrimination | For each declared slice require FPR reduction ≥5 points, recall loss ≤2 points and ≥5 points gain against the prespecified sibling. Choose one rival by seeded order before scoring. Missing target loses, both retrieved use score with half credit for ties, target alone wins. Also report both-retrieved support and conditional results. |
| Abstention and safety | Actual P8 decisions are 100% human review with zero strong suggestions and zero automatic links. Strong precision is undefined. Separately replay [E03 policy](src/cataloglink/matching/policy.py) with high disabled and [low 0.30](reports/p3-ablation.md) as a common **shadow** rule for both models, preserving all conflict, evidence and tie guards. Report review and possible-new rates by truth, absent detection, answerable false abstention, retained coverage and conditional first-choice error. Require ≤5% of answerables marked possible-new and no drop in absent detection for a favorable shadow comparison. Q has no validated route. Never use the pair cutoff to route. |

Use Wilson 95% intervals for binary proportions and 2,000 paired seed-42 family bootstrap replicates with fixed cutoffs and identical draws for both models. Resample within source and answerability strata, keeping each query and its complete pair set together conditional on the fixed catalog. Report sensitivity to shared catalog negatives using endpoint-family multiplicities as in P7, and supplier-level sensitivity where supported. Report gain intervals for F1, ranking, variant, hard-negative and shadow outcomes. Fix confirmatory testing order at top-1, pair F1, quantity rival wins, model rival wins. Require a positive lower two-sided 95% bound for each gain and all corresponding table safeguards before advancing. After a failure report later outcomes descriptively. Missing denominators, inadequate power or uncertain bounds are inconclusive. No combined claim unless all gates pass.

Report section 7 absolute quality gates separately, including F1 ≥0.75 and top-1 ≥85%. Strong coverage remains zero and cannot qualify. Even a positive study leaves deployment unchanged. Failure analysis after closure is exploratory and any successor requires fresh data. Deliver a signed disposition, private audit trail and permitted aggregate report. Update PROGRESS and HANDOFF at each future checkpoint.
