import argparse
import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from cataloglink.contracts import MAX_CSV_BYTES
from cataloglink.data.csv_feed import InvalidFeed
from cataloglink.data.wdc import AuditError, audit, read_development
from cataloglink.demo import fictional_bundle
from cataloglink.evaluation.challengers import run_challengers
from cataloglink.evaluation.load import benchmark
from cataloglink.evaluation.qualification import evaluate_test
from cataloglink.evaluation.replay import build_replay
from cataloglink.evaluation.study import validation_study
from cataloglink.matching.bundle import sha256, write_bundle
from cataloglink.storage.backup import backup_workspace, restore_workspace
from cataloglink.storage.runtime import Workspace
from cataloglink.storage.store import Conflict, MissingRecord


def _workspace_stages(stages) -> None:
    demo = stages.add_parser("demo-bundle", help="train the offline fictional demo bundle")
    demo.add_argument("--output", type=Path, required=True)
    index = stages.add_parser("index", help="import a catalog into the workspace")
    serve = stages.add_parser("serve", help="start the loopback review application")
    for stage in (index, serve):
        stage.add_argument("--bundle", type=Path, required=True)
        stage.add_argument("--bundle-sha", required=True)
    index.add_argument("--catalog", type=Path, required=True)
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--validation-report", type=Path)
    score = stages.add_parser("score", help="submit and score a supplier CSV locally")
    score.add_argument("--offers", type=Path, required=True)
    score.add_argument("--key", required=True)
    export = stages.add_parser("export", help="export current confirmations for a job")
    export.add_argument("--job", required=True)
    export.add_argument("--output", type=Path, required=True)
    activate = stages.add_parser("activate", help="reactivate a compatible catalog version")
    activate.add_argument("--catalog-version", required=True)
    backup = stages.add_parser("backup", help="back up SQLite and all referenced private artifacts")
    backup.add_argument("--output", type=Path, required=True)
    restore = stages.add_parser("restore", help="verify and restore a backup into a new workspace")
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--output", type=Path, required=True)
    for stage in (index, serve, score, export, activate, backup):
        stage.add_argument("--root", type=Path, required=True)
        stage.add_argument("--weights", type=Path)


def _workspace_command(args) -> None:
    if args.command == "demo-bundle":
        print(fictional_bundle(args.output))
        return
    if args.command == "restore":
        print(json.dumps(restore_workspace(args.backup, args.output), sort_keys=True))
        return
    workspace = Workspace(args.root, weights=args.weights)
    if args.command in ("index", "serve"):
        bundle = workspace.add_bundle(args.bundle, args.bundle_sha)
        if args.command == "index":
            version, rows = workspace.import_catalog(_read_csv(args.catalog), bundle.version)
            print(json.dumps({"catalog_version": version, "rows": rows}))
        else:
            from cataloglink.web.app import serve

            if args.validation_report:
                workspace.monitor_reference(args.validation_report, bundle.version)
            serve(workspace, bundle.version, args.port)
    elif args.command == "score":
        job_id, _ = workspace.submit(args.key, _read_csv(args.offers))
        if workspace.store.job(job_id)["state"] == "failed":
            workspace.store.retry(job_id)
        if workspace.store.job(job_id)["state"] != "complete":
            workspace.store.set_job_state(job_id, "running")
            workspace.process(job_id)
        print(json.dumps(workspace.store.job(job_id)))
    elif args.command == "export":
        _write(args.output, workspace.store.export(args.job).encode("utf-8"))
    elif args.command == "activate":
        workspace.index(args.catalog_version, verify=True)
        workspace.store.activate(args.catalog_version)
        print(f"Activated {args.catalog_version}")
    else:
        result = backup_workspace(workspace, args.output)
        print(json.dumps({"counts": result["counts"], "exports": len(result["exports"])}))


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as destination:
        destination.write(content)


def _read_csv(path: Path) -> bytes:
    with path.open("rb") as source:
        return source.read(MAX_CSV_BYTES + 1)


def main() -> None:
    parser = argparse.ArgumentParser(prog="cataloglink")
    stages = parser.add_subparsers(dest="command", required=True)
    audit_stage = stages.add_parser("audit", help="audit official archives without test scoring")
    audit_stage.add_argument("--pair", type=Path, required=True)
    audit_stage.add_argument("--multi", type=Path, required=True)
    audit_stage.add_argument("--retrieved-on", type=date.fromisoformat, required=True)
    audit_stage.add_argument("--output", type=Path, required=True)
    prepare = stages.add_parser("prepare", help="create a private validation replay manifest")
    prepare.add_argument("--pair", type=Path, required=True)
    prepare.add_argument("--absence", type=int, choices=(0, 20, 40), default=20)
    prepare.add_argument("--output", type=Path, required=True)
    validate = stages.add_parser(
        "evaluate-validation", help="run exact and sparse validation baselines"
    )
    validate.add_argument("--pair", type=Path, required=True)
    validate.add_argument("--output", type=Path, required=True)
    validate.add_argument("--private-errors", type=Path, required=True)
    freeze = stages.add_parser("freeze", help="compare validation challengers and freeze a study")
    freeze.add_argument("--pair", type=Path, required=True)
    freeze.add_argument("--weights", type=Path, required=True)
    freeze.add_argument("--train-manifest", type=Path, required=True)
    freeze.add_argument("--lockfile", type=Path, required=True)
    freeze.add_argument("--study-id", required=True)
    freeze.add_argument("--output", type=Path, required=True)
    test = stages.add_parser("evaluate-test", help="score the registered frozen study once")
    test.add_argument("--study-dir", type=Path, required=True)
    test.add_argument("--study-id", required=True)
    test.add_argument("--pair", type=Path, required=True)
    test.add_argument("--train-manifest", type=Path, required=True)
    test.add_argument("--weights", type=Path)
    load = stages.add_parser("benchmark", help="run the fictional 10,000-SKU load qualification")
    load.add_argument("--output", type=Path, required=True)
    load.add_argument("--bundle", type=Path, required=True)
    load.add_argument("--bundle-sha", required=True)
    load.add_argument("--weights", type=Path)
    _workspace_stages(stages)
    args = parser.parse_args()

    try:
        if args.command == "audit":
            report = audit(args.pair, args.multi, args.retrieved_on.isoformat())
            _write(args.output, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
            print("WDC structural audit passed")
        elif args.command == "prepare":
            _, offers = read_development(args.pair, "validation")
            replay = build_replay(offers, absence_percent=args.absence)
            _write(args.output, replay.manifest)
            print(f"validation replay SHA-256 {replay.sha256}")
        elif args.command == "evaluate-validation":
            if (
                args.output == args.private_errors
                or args.output.exists()
                or args.private_errors.exists()
            ):
                raise FileExistsError
            report, errors = validation_study(args.pair)
            _write(
                args.private_errors, (json.dumps(errors, indent=2, sort_keys=True) + "\n").encode()
            )
            _write(args.output, (json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
            print("WDC validation baseline completed")
        elif args.command == "freeze":
            archive_hash = sha256(args.pair)
            train_manifest = json.loads(args.train_manifest.read_bytes())
            if train_manifest["archives"]["pair"]["sha256"] != archive_hash:
                raise ValueError("archive differs from the structural audit")
            lock_hash = sha256(args.lockfile)
            revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            args.output.mkdir(parents=True, exist_ok=False)
            selected = run_challengers(args.pair, args.weights)
            report = (json.dumps(selected.report, indent=2, sort_keys=True) + "\n").encode()
            bundle_path = args.output / "bundle.json"
            version = write_bundle(
                bundle_path,
                selected.matcher,
                selected.policy,
                selected.mode,
                selected.pair_threshold,
                {
                    "study_id": args.study_id,
                    "git_revision": revision,
                    "seed": 42,
                    "archive_sha256": archive_hash,
                    "train_manifest_sha256": sha256(args.train_manifest),
                    "lock_sha256": lock_hash,
                    "validation_sha256": hashlib.sha256(report).hexdigest(),
                    "experiment": selected.report["selected"],
                },
            )
            _write(args.output / "validation.json", report)
            _write(args.output / "bundle.sha256", (version + "\n").encode())
            print(f"Frozen study {args.study_id} bundle SHA-256 {version}")
        elif args.command == "evaluate-test":
            report = evaluate_test(
                args.study_dir, args.pair, args.weights, args.study_id, args.train_manifest
            )
            print(json.dumps({"quality_gates": report["quality_gates"]}))
        elif args.command == "benchmark":
            result = benchmark(args.output, args.bundle, args.bundle_sha, args.weights)
            print(json.dumps(result, sort_keys=True))
        else:
            _workspace_command(args)
    except FileExistsError:
        parser.exit(1, "output already exists\n")
    except AuditError as exc:
        parser.exit(1, f"audit failed: {exc}\n")
    except InvalidFeed as exc:
        parser.exit(1, f"{exc}\n")
    except (Conflict, MissingRecord) as exc:
        parser.exit(1, f"{exc}\n")
    except (BadZipFile, OSError, ValueError) as exc:
        parser.exit(1, f"stage failed: {type(exc).__name__}\n")


if __name__ == "__main__":
    main()
