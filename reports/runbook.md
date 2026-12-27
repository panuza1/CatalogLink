# Local runbook

## Install and run the fictional workflow

Use Python 3.11 and uv from the checkout. The Docker image and the native demo use the application with fictional fixtures. The demo captures a confirmation, an absent offer, a later correction, an export, a backup and restore, and a catalog-and-bundle rollback.

```powershell
uv sync --locked --python 3.11
uv run --no-sync python scripts/demo.py --output var/demo-first
```

Build and run the CPU image from a local Docker engine. Its demo runs with networking disabled after the initial image build.

```sh
docker build -t cataloglink:cpu .
docker run --rm --network none --entrypoint python cataloglink:cpu scripts/demo.py --output /demo/run
```

## Open the review UI

```powershell
$sum = uv run --no-sync python -m cataloglink.cli demo-bundle --output var/ui/demo.json
uv run --no-sync python -m cataloglink.cli serve --root var/ui/workspace --bundle var/ui/demo.json --bundle-sha $sum
```

Open <http://127.0.0.1:8765>. Upload `tests/fixtures/catalog.csv` and then `tests/fixtures/offers.csv`. The page includes catalog search, review controls and CSV export. Keep one service process per workspace and use the CLI when the service is stopped.

For local research reproduction, install the `dense` extra with the locked CPU Torch packages and place the approved MiniLM files and the official WDC archives under `var/`. Start the server with the validated private bundle, its SHA-256, `--weights var/models/all-MiniLM-L6-v2` and the matching `--validation-report` to enable route drift checks. The CLI has the `audit`, `prepare`, `evaluate-validation`, `freeze`, `evaluate-test` and `benchmark` commands. The [data](data-audit.md), [baseline](p2-validation.md) and [freeze](p3-ablation.md) reports give the input paths, provenance and commands. The test stage is once per locked study. The published [qualification report](wdc80-small-unseen-v1/release.md) is the evidence for the completed study.

Use `uv sync --locked --extra dense` for native research reproduction. Use `docker build --build-arg CATALOGLINK_DENSE=1 -t cataloglink:research-cpu .` to include the optional CPU encoder runtime in an image. The weights and archives are supplied separately from authorized local copies.

Obtain the pinned checkpoint files from the publisher if the local model directory is empty. The validation manifest records the hashes checked at load time. [Pinned checkpoint files](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

```powershell
uv run --no-sync hf download sentence-transformers/all-MiniLM-L6-v2 config.json config_sentence_transformers.json modules.json sentence_bert_config.json special_tokens_map.json tokenizer.json tokenizer_config.json vocab.txt 1_Pooling/config.json model.safetensors --revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41 --local-dir var/models/all-MiniLM-L6-v2
python -c "from pathlib import Path; import subprocess; Path('var/manifests/p3-uv.lock').write_bytes(subprocess.check_output(['git','show','ba447ca:uv.lock']))"
```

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
