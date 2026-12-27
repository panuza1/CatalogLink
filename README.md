# CatalogLink

CatalogLink is a local research demo for matching supplier offers to a versioned SKU catalog. Import CSV files, review the ranked candidates and confirm each mapping before export. See [PLAN.md](PLAN.md), [PROGRESS.md](PROGRESS.md) and [HANDOFF.md](HANDOFF.md).

## Run the demo

Use Python 3.11 and uv from the repository root.

```sh
uv sync --locked --python 3.11
uv run --no-sync python scripts/demo.py --output var/demo-first
```

The [runbook](reports/runbook.md) covers the loopback UI, the CPU image, recovery and backup. Follow the [three-minute walkthrough](reports/demo.md) with the fictional catalog and offers. [Offline reproduction and restore results](reports/p6-reproduction.md)

## Verification

```sh
uv run --no-sync ruff check .
uv run --no-sync pytest
uv run --no-sync python scripts/cpu_probe.py
```

The frozen research model retrieved the correct SKU for 400/400 answerable test queries and ranked it first for 258. Pair F1 was 0.399 against a target of 0.75. Strong suggestions remain disabled. The synthetic CPU load test passed with a 49.6 ms warm p95 and a 26.4 s 1,000-row batch. [Model card](reports/model-card.md) · [Qualification and limitations](reports/wdc80-small-unseen-v1/release.md)

For research reproduction, download the official pairwise and multi-class archives to `var/downloads/` using the [data audit](reports/data-audit.md). The archives, replay assignments, weights, learned artifacts and operational data stay under the ignored `var/` directory.
