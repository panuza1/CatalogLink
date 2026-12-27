# CatalogLink | GPT Sol implementation handoff

[PLAN.md](PLAN.md) · [PROGRESS.md](PROGRESS.md) · [HANDOFF.md](HANDOFF.md)

Revision 2 · P7 planning handoff

## Resume instruction

Read PROGRESS.md for the closed study, then section 11 of [PLAN.md](PLAN.md) and this handoff. P7 is a proposal only. Await implementation authorization. The P0–P6 instructions below are historical context.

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

## P7 resume point

Audited `main` at `ca58a97`. No P7 training, threshold selection, implementation or new test scoring has occurred. Keep `wdc80-small-unseen-v1` closed, strong suggestions disabled and every mapping human-confirmed. The prior test aggregates informed this plan. Do not invoke `evaluate-test`, reopen test examples, overwrite the study or create a second run directory for that holdout.

**First authorized checkpoint** — reproduce E03 on validation only. Start with `read_development`, `build_replay`, the verified frozen bundle and `evaluate_replay`. The existing `evaluate-validation` command runs E00/E01. Confirm validation assignment SHA-256 `d1b5e5cd1ee8b20991d221ff7bbbe893d1b06348a7540a32743188fef1545362`, 399 candidate hits, 231 first positions and 336 top-three hits out of 400 answerable queries. Reconcile pair counts against [E03 evidence](reports/p3-ablation.json). Stop on unexplained drift.

1. Save a private development manifest and fixed candidate sets. Verify the development-only access guard and entity-disjoint training folds before fitting. Keep per-row examples and learned artifacts under ignored `var/`.
2. Complete the blinded P7.1 review and lock the variant slices. Record error counts, ambiguous labels, extraction coverage and false conflicts. Select at most two supported feature families.
3. Run A–D in section 11 order with the stated stop conditions. Compare each head to E03 and the simpler incumbent. Report pair, variant and ranking decisions separately with uncertainty, resource use and failure cases. Preserve existing service behavior during research.
4. Update PROGRESS and this handoff at future execution checkpoints. Publish aggregate evidence only. If an eligible independent holdout is unavailable, record exploratory results and stop before confirmation. Any later one-shot comparison requires the P7.5 protocol and a new study ID.
