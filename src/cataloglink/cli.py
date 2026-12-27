import argparse
import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from cataloglink.data.wdc import AuditError, audit, read_development
from cataloglink.evaluation.challengers import run_challengers
from cataloglink.evaluation.replay import build_replay
from cataloglink.evaluation.study import validation_study
from cataloglink.matching.bundle import sha256, write_bundle


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as destination:
        destination.write(content)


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
        else:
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
    except FileExistsError:
        parser.exit(1, "output already exists\n")
    except AuditError as exc:
        parser.exit(1, f"audit failed: {exc}\n")
    except (BadZipFile, OSError, ValueError) as exc:
        parser.exit(1, f"stage failed: {type(exc).__name__}\n")


if __name__ == "__main__":
    main()
