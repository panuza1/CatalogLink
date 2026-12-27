# CatalogLink

CatalogLink is a local supplier-feed matching project. The operator will review candidate SKUs and confirm each mapping before export. See [PLAN.md](PLAN.md), [PROGRESS.md](PROGRESS.md) and [HANDOFF.md](HANDOFF.md).

## Run the current checks

Use Python 3.11 and uv from the repository root.

```sh
uv sync --locked --python 3.11
uv run --no-sync ruff check .
uv run --no-sync pytest
uv run --no-sync python scripts/cpu_probe.py
```

Tests use fictional records. For the research benchmark, download the official pairwise and multi-class archives to `var/downloads/` using the links in the [audit](reports/data-audit.md). The archives, private replay assignments and learned artifacts belong under the ignored `var/` directory.
