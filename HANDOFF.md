# CatalogLink | GPT Sol implementation handoff

[PLAN.md](PLAN.md) · [PROGRESS.md](PROGRESS.md) · [HANDOFF.md](HANDOFF.md)

Revision 4 · P8 feasibility handoff

## Resume instruction

Read [feasibility evidence](reports/p8-feasibility.md), [PLAN section 12](PLAN.md#12-p8-independent-evaluation-and-data-quality), PROGRESS.md and the P8 resume point below. Stop before P8.3. All earlier build and test instructions are historical context.

The goal is to take a supplier CSV through retrieval, supervised ranking, human adjudication and an auditable export on a 4 GB RTX 3050 machine with 32 GB RAM. A retailer should be able to see why the top candidate may be wrong. A reviewer must confirm every exported link.

## First session after build authorization

1. Inspect the actual workspace, applicable instructions, Git root, status and existing docs. Select a dedicated CatalogLink directory if no project exists. Avoid initializing the entire Documents folder as a repository. Save these three Markdown bodies at project root, retaining Mermaid fences. Compare content before replacing any existing file. Mark the verified repository copy as canonical and record the transition in PROGRESS.
2. Record OS, CPU, thread count, available RAM and disk, Python and uv versions, NVIDIA driver and available GPU memory. Confirm a CPU-only environment works before introducing CUDA. Do not change global drivers to unblock this project.
3. Consult the [official WDC download page](https://webdatacommons.org/largescaleproductcorpus/wdc-products/) and record terms for intended local use and distribution. If rights remain unresolved, continue with fictional fixtures only and mark real-data gates blocked. Do not publish source offers or assume the repository code license covers data.
4. Identify prepared archives for the exact PLAN variant. Record final URLs and SHA-256 values. Inspect compressed JSON Lines member names, map field suffixes explicitly and verify group sizes, offer counts and label invariants. Restrict test access to structural checks. Do not inspect test predictions or tune against test labels.
5. Save reports/environment.md, reports/data-audit.md and a private var/manifests/wdc.json. Record P0 disposition. If access fails, log the exact failing step and continue independent synthetic work without marking P0 passed.

## Build contracts

| Component | Input | Output and invariant |
|---|---|---|
| Adapter | Raw supplier or WDC record | Validated identity plus separate text-only model input |
| Normalizer | Text fields | Normalized values and explicit attributes, deterministic and idempotent |
| Index builder | Catalog snapshot and fitted transforms | Immutable SKU ordering, sparse matrix and optional aligned dense matrix |
| Retriever | Normalized query and index | Unique SKU candidates with channel scores and stable ordering |
| Scorer | Query and candidate text | Fixed feature order, finite score and field evidence |
| Policy | Ordered scores, conflicts and policy version | Suggested match, review or possible-new with reason codes |
| Reviewer | Job row, expected revision, action and selected SKU | Append-only decision event plus current revision in one transaction |
| Exporter | Pinned job and decisions | One row per currently confirmed offer, deterministic order |

Keep the evaluator and app on the same matching functions. Separate ground-truth tables from inference records. Store model bundle metadata including train manifest hash, Git revision, package lock hash, seed, preprocessing version, ordered feature schema, encoder revision or disabled flag, thresholds and checksums. Refuse mismatched bundles at startup. Never silently drop dense features from a trained model. Switch to a separately validated sparse bundle if needed.

## Proposed interface inventory

These are design contracts for future work. No commands or routes exist yet.

- CLI stages in dependency order — audit, prepare, train, evaluate-validation, freeze, index, serve, evaluate-test, benchmark and export. Every offline stage takes explicit config and output paths, writes a run manifest and exits nonzero on a failed invariant. Test scoring requires a frozen bundle and a recorded study ID.
- POST /catalogs validates a complete snapshot. POST /jobs accepts an offer feed and idempotency key. Return 202 with job ID. Repeating the same key and payload returns the existing job. A changed payload under the same key returns 409. Invalid data returns 422 with row errors. Oversize input returns 413.
- GET /jobs/{id} reports pending, running, failed or complete with counts. GET /jobs/{id}/review shows original fields, top three candidates, conflicts, reason codes and a catalog lookup for missed candidates. Allow confirm, reject-all and defer. Require a SKU from the pinned catalog for confirmation.
- POST /jobs/{id}/decisions requires row key and revision. Stale writes return 409. Corrections append a new event. GET /jobs/{id}/export includes source, offer_id, sku_id, catalog version, bundle version, decision revision and UTC timestamp. Include only latest confirmations. GET /health and GET /ready support operations.
- SQLite tables — catalogs, catalog_items, bundles, jobs, job_rows, candidates and decision_events. Enforce foreign keys, unique job idempotency keys, unique job/row pairs, unique job/row/SKU candidates and monotonic per-row decision revisions. Keep one writer. Store only references to large matrices.

## Vertical slice and test fixtures

Use fictional SKUs A128, A256 and CASE for two Aster X4 capacity variants and a protective cover. Add a second brand, a near-identical model suffix, an unrelated item, absent model, blank brand, decimal measurement, duplicate ID and a title starting with a spreadsheet formula character.

First prove deterministic normalization, input rejection, conflict detection and export rules using controlled candidate scores. Then measure learned behavior separately. Do not hard-code fixture predictions. Verify an interrupted job resumes without duplicate rows. Confirm A256, revise to reject-all, and prove the next export removes the mapping while retaining both events. Submit a stale revision and verify no event is added.

## Experiment order and stop conditions

1. E00 exact title and E01 sparse logistic baseline. Save candidate misses separately from ranking misses. Check every metric on hand-counted synthetic examples.
2. E02 dense-only retrieval, E03 union plus dense feature, E04 train-only mined negatives. For each record seed, candidate budget, threshold scan, validation results, exclusions, memory and timing. Hold all unrelated choices fixed. Compare at equal candidate budgets as a sensitivity check.
3. Freeze the simplest model meeting PLAN section 7. If none meets gates, select the strongest documented research baseline with strong suggestions disabled where needed. Never lower gates retrospectively to claim success.
4. Run the service parity and recovery tests before final scoring. Save reports/<study-id>/metrics.json, errors.md, load.json and release.md. Keep row-level errors private. Distinguish operational target misses from model misses. Report failed gates in the README and disable unsupported functionality.
5. Prepare a three-minute demo showing a correct link, a near-duplicate conflict, an absent product, a correction and the resulting export. Include the baseline comparison, peak memory, limitations and a clean-machine reproduction path. Keep deployment local unless separately authorized.

## End every session

Update PROGRESS with evidence and a single next step. Update this handoff with current branch, commit, environment, active artifact IDs, last passing test, known failures and next command when those exist. Keep PLAN as decision authority and document any revisions. Do not report implementation, user impact or benchmark results without evidence.

## Completed P0–P6 baseline · 2026-12-27

Branch `main` in [panuza1/CatalogLink](https://github.com/panuza1/CatalogLink). P0 through P6 are complete for the human-reviewed research demo. The application and qualification commit is `b3ee7f3`. The checkout is under the Windows user profile.

Use Python 3.11.9 with uv and the lockfile. Ruff and 25 tests passed locally using a fresh pytest temp directory under `var/`. The freeze code is `ba447ca`. The private E03 bundle is under `var/studies/wdc80-small-unseen-v1-locked/` with SHA-256 `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`. The single locked test has run. Leave its outputs and thresholds intact. New confirmatory research requires a fresh holdout.

The [qualification report](reports/wdc80-small-unseen-v1/release.md) records the failed pair F1, top-1 and strong-route gates, passed CPU load checks and inconclusive CUDA parity. The [reproduction report](reports/p6-reproduction.md) records the offline image, local archive and restore drill. The current runnable entry point is `uv run --no-sync python scripts/demo.py --output var/demo-new` after a locked install.

## P8 resume point

Planning baseline [8aa868d](https://github.com/panuza1/CatalogLink/commit/8aa868d) on main. P7.0–P7.4 are complete. [P7 decisions](reports/p7.md) and [metrics](reports/p7-metrics.md) remain exploratory. Q passed the development ranking and quantity screens. Its F1 gain was 0.029129 and model discrimination failed. C and D are outside P8. E03 remains deployed with strong suggestions disabled and human confirmation mandatory.

**NO-GO for P8.3.** P8.0–2 feasibility review followed planning commit 74b2943 on main. No source is cleared. PriceRunner and ProMap are reference leads only. Reopen with a rights owner and independent custodian who can supply written scope, proof of catalog completeness, upstream lineage and protected historical coverage. Request aggregate feasibility evidence first, subject to authorization. No outreach, acquisition or annotation has begun.

Before committing collection effort, confirm that an existing protected historical exclusion index or equivalent attestation can cover the sealed study without reopening it. Verify Q artifact availability separately. P7 saved predictions and the benchmark refits Q. Never treat either as a frozen model. Missing rights, independence, artifact parity, reviewers or power means stop at feasibility.

| Future checkpoint | Evidence required to advance |
|---|---|
| P8.0–1 | Signed rights register, source lineage, independent overlap audit and component quarantine |
| P8.2 | Preregistered frame, reserve, power and decision rules before holdout labels. Minimum 4,000 answerable, 1,000 absent, 20,000 direct pairs and 500 family contests per variant type |
| P8.3 | Blinded independent labels, adjudication, agreement audit and sealed truth |
| P8.4 | Frozen E03 and Q, exact P7 cutoffs, private manifests and successful fictional rehearsal |
| P8.5 | External consumption record before scoring, common candidate digest, one paired comparison and aggregate disposition |

The only feasibility command is `python scripts/p8_feasibility.py` in the CPU environment. It uses invented outcomes and performs no model evaluation. The 500-family variant floor missed 80% power under moderate assumptions. The larger stress design exceeds the SKU cap. Verify dependency estimates, cost, two reviewers and a third adjudicator before approving any study. No sample size increase is authorized yet.

P7 logistic predictions matched the reference hash but no independent Q loader was verified. A later authorized freeze must preserve all 19 features and reproduce the pinned development scores exactly. Do not use the old qualification entry point, rerun P7 sweeps on new data, fit on holdout, tune thresholds or substitute WDC or synthetic examples. Keep P7.5 blocked until all independent confirmation prerequisites are met.
