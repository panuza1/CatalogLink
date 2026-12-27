# CatalogLink

[![Synthetic tests and lint](https://github.com/panuza1/CatalogLink/actions/workflows/ci.yml/badge.svg)](https://github.com/panuza1/CatalogLink/actions/workflows/ci.yml)

**A local, human-reviewed SKU matching system.** CatalogLink ranks catalog items for each supplier offer, highlights conflicts and exports only the mappings a reviewer has confirmed.

A phone, its Pro edition and a case can share a model name. In the [closed E03 study](reports/wdc80-small-unseen-v1/release.md), retrieval found the correct SKU for all 400 answerable queries, but the ranker put it first only 258 times. That gap shaped v1. Reviewers can search beyond the shortlist, reject every candidate and correct a prior decision. Strong suggestions are disabled.

[Technical case study](reports/case-study.md) · [Review walkthrough](reports/demo.md) · [Model card](reports/model-card.md) · [Local runbook](reports/runbook.md)

## Run the fictional CPU demo

Use Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/) from the repository root. The first install needs network access or a populated package cache. The demo uses five fictional SKUs and a small sparse scorer. It needs no dataset, model download, GPU or API key.

```sh
uv sync --locked --python 3.11
uv run --no-sync python scripts/demo.py --output var/demo-v1
```

Choose a **new output directory** for each run. The script starts a temporary loopback server, submits five offers and simulates review actions. It revokes the first confirmation and checks that [offer `0004`](tests/fixtures/offers.csv) → [SKU `B250`](tests/fixtures/catalog.csv) is the only mapping left in `var/demo-v1/confirmed.csv`. Open `var/demo-v1/report.json` for the rollback and restore checks.

To make the decisions yourself, [start the browser UI](reports/runbook.md#open-the-review-ui). The scripted server stops on completion.

## Architecture

```mermaid
flowchart TD
    A[Catalog CSV] --> B[Versioned catalog index]
    C[Supplier CSV] --> D[Local scoring job]
    B --> D
    E[Verified model bundle] --> B
    D --> F[Character TF-IDF]
    D -. E03 only .-> G[MiniLM embeddings]
    F --> H[Merge candidate SKUs]
    G --> H
    H --> I[Logistic ranking and conflict flags]
    I --> J[Review top three or search catalog]
    B -. Catalog search .-> J
    J --> K[(SQLite decision history)]
    K --> L[Export latest confirmations to CSV]
```

- **Retrieval and ranking** · The [matcher](src/cataloglink/matching/model.py) combines up to 20 hits per channel in E03. The public demo uses only the sparse channel.
- **Recovery** · The [worker](src/cataloglink/storage/runtime.py) pins jobs to a catalog and bundle, then commits scored rows in chunks. [Backup and restore](src/cataloglink/storage/backup.py) verify historical exports.
- **Review** · The [FastAPI app](src/cataloglink/web/app.py) binds locally. The [store](src/cataloglink/storage/store.py) checks decision revisions so a stale browser tab cannot silently overwrite another decision.

## What the evidence supports

| Evidence | Result | Decision |
|---|---|---|
| [E03 locked test](reports/wdc80-small-unseen-v1/metrics.json) | Top-1 64.5%, top-three 89.0%, pair F1 0.3991 | Missed the 85% top-1 and 0.75 F1 targets. Keep mandatory review. |
| [P7 exploratory validation](reports/p7.md) | Quantity features raised top-1 from 57.75% to 60.50%. Boosting raised pair F1 from 0.5920 to 0.6352. | Different models improved different tasks. Neither replaced E03. |
| [P8 feasibility](reports/p8-feasibility.md) | No qualified independent source or verified historical exclusion coverage. The minimum variant sample fell short in simulation. | **NO-GO** before annotation. No new qualification. |

The historical [CPU load check](reports/wdc80-small-unseen-v1/load.json) measured 49.62 ms warm p95 on 10,000 fictional SKUs using E03. The public demo verifies workflow behavior only. The original study is closed. No supplier pilot, production deployment or business impact is claimed.

## Verify the checkout

After the demo creates `var/`, use a dedicated disposable test directory. Pytest clears `--basetemp` on each run. This avoids system temporary-directory permission issues on Windows.

```sh
uv run --no-sync ruff check .
uv run --no-sync pytest -q --basetemp var/pytest-v1
```

The [CI workflow](.github/workflows/ci.yml) runs lint and synthetic tests. Research data, trained bundles, private decisions and backups stay outside Git. See the [plan](PLAN.md), [checkpoint history](PROGRESS.md) and [handoff](HANDOFF.md) for the research boundaries.
