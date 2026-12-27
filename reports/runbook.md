# Local runbook

## Install and run the fictional workflow

Use Python 3.11 and [uv](https://docs.astral.sh/uv/getting-started/installation/) from the repository root. The first sync needs network access or cached packages. Each demo run needs a new output path. Keep the generated files under ignored `var/`. The Docker image and the native demo use the application with fictional fixtures. The demo captures a confirmation, an absent offer, a later correction, an export, a backup and restore, and a catalog-and-bundle rollback.

```powershell
uv sync --locked --python 3.11
uv run --no-sync python scripts/demo.py --output var/demo-first
```

Check `var/demo-first/report.json` for five scored offers, four decision events, one current export row, successful rollback and one verified restored export. `confirmed.csv` should contain only `0004` mapped to `B250`. UTC timestamps change between runs, so compare checksums only within a restore drill.

### Optional Docker demo

Build and run the CPU image from a local Docker engine. Its demo runs with networking disabled after the initial image build.

```sh
docker build -t cataloglink:cpu .
docker run --rm --network none --entrypoint python cataloglink:cpu scripts/demo.py --output /demo/run
```

## Open the review UI

After the locked install, use a separate fictional workspace. In PowerShell run the following from the checkout. For a fresh review session, choose an unused directory in place of `var/ui` throughout.

```powershell
$sum = uv run --no-sync python -m cataloglink.cli demo-bundle --output var/ui/demo.json
uv run --no-sync python -m cataloglink.cli serve --root var/ui/workspace --bundle var/ui/demo.json --bundle-sha $sum
```

On macOS or Linux, use this shell equivalent instead.

```sh
sum=$(uv run --no-sync python -m cataloglink.cli demo-bundle --output var/ui/demo.json)
uv run --no-sync python -m cataloglink.cli serve --root var/ui/workspace --bundle var/ui/demo.json --bundle-sha "$sum"
```

Open <http://127.0.0.1:8765>. Upload `tests/fixtures/catalog.csv` and then `tests/fixtures/offers.csv`. The page includes catalog search, review controls and CSV export. Keep one service process per workspace and use the CLI when the service is stopped.

Follow the [walkthrough](demo.md). Stop the server with Ctrl+C. Keep the service on loopback. The demo does not provide network authentication.

## Research boundary

E03 is the frozen reference for the [completed study](wdc80-small-unseen-v1/release.md). Its weights and private artifacts are outside this checkout. The public demo uses a separate [fictional sparse bundle](../src/cataloglink/demo.py). Historical audit and evaluation commands in the research reports are provenance only. Leave the original test closed.

## Operate and recover

- `/health` reports the worker process status. `/ready` verifies the active catalog and matching bundle. `/summary` gives scoring latency, queue age, route mix, empty results, missing brand, conflicts, review corrections and overrides. With the matching validation report loaded, look for route shifts greater than ten percentage points across both recent 200-row windows. Investigate failed jobs and drift alerts. Raw descriptions and titles are excluded from service logs.
- Retry an interrupted submission with the same idempotency key and identical file. The job row count and prior decisions remain intact. Retry a failed job from its review screen after resolving the reported condition. The worker resumes after the last committed chunk.
- Back up before a migration or catalog replacement. Stop writes during administrative maintenance and select an output directory under private storage.
- Set a feed and backup retention period with the operator before working with real feeds. Preserve decision history and referenced artifacts while they are in use.

```powershell
uv run --no-sync python -m cataloglink.cli backup --root var/ui/workspace --output var/ui/backup-before-change
uv run --no-sync python -m cataloglink.cli restore --backup var/ui/backup-before-change --output var/ui/restored
uv run --no-sync python -m cataloglink.cli activate --root var/ui/workspace --catalog-version PREVIOUS_CATALOG_SHA256
```

For a dense backup or rollback, pass the local model directory with `--weights`. Restore verifies every copied hash, SQLite integrity, referenced indexes and deterministic export checksums. It creates a new workspace. To roll back, reactivate the previous catalog after verification. Its pinned bundle becomes active for new jobs and historical jobs keep their existing versions and decisions.
