# CatalogLink v1 · Maintainer handoff

[Overview](README.md) · [Technical case study](reports/case-study.md) · [Progress](PROGRESS.md) · [Plan](PLAN.md)

## Release boundary

V1 is complete as a **local human-reviewed research portfolio**. The documentation pass started at `1779843` on `main`. No application, policy or model changes were required. There is no active training, pilot, qualification or deployment task. The [original build handoff](https://github.com/panuza1/CatalogLink/blob/1779843/HANDOFF.md) remains in Git history.

The public workflow uses a fictional sparse bundle. E03 is the unchanged frozen research reference. Keep strong suggestions disabled. Review and possible-new both require a person to decide. Only the latest confirmed revision for each offer belongs in an export.

## Verify or present the project

1. Follow the [CPU quick start](README.md#run-the-fictional-cpu-demo) in a clean checkout. Python 3.11 and the default locked dependencies are sufficient. Always choose a fresh output path.
2. Verify five scored rows, four decision events and the single remaining mapping `0004` → `B250`. The script checks rollback and restored export integrity. UTC timestamps make cross-run export hashes unsuitable for comparison.
3. For a live walkthrough use the [loopback UI](reports/runbook.md#open-the-review-ui) and [fictional fixtures](reports/demo.md). Stop the service before administrative maintenance. Keep the workspace private.
4. Run the [synthetic checks](README.md#verify-the-checkout) and check [CI](https://github.com/panuza1/CatalogLink/actions/workflows/ci.yml). The documentation pass verified 55 tests with a dedicated pytest temporary directory, Ruff, a native CPU demo, browser rendering and CLI backup/restore. Docker verification is historical [P6 evidence](reports/p6-reproduction.md).

## Preserve the research record

- [E03](reports/model-card.md) was frozen with bundle SHA-256 `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`. The [closed study](reports/wdc80-small-unseen-v1/release.md) missed ranking and pair quality targets. Do not open or rescore its test, even for overlap checks. Historical commands are provenance only.
- [P7](reports/p7.md) is exploratory. Q improved ranking and C improved pair F1 on reused validation. No replacement qualified. Q predictions are not a portable scorer.
- [P8](reports/p8-feasibility.md) is **NO-GO before P8.3**. P7.5 remains blocked. No external contact, acquisition, annotation or scoring is pending. The synthetic planning script estimates statistical sensitivity and workload only.

Only reopen feasibility under separate authorization with a rights owner and independent custodian. Follow [section 12](PLAN.md#12-p8-independent-evaluation-and-data-quality) for existing protected historical coverage, a complete catalog and independent offers, staffing, power, Q artifact verification and one-shot controls. No overlapping WDC split or synthetic fixture can establish independent performance.
