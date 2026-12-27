import argparse
import json
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from cataloglink.data.wdc import AuditError, audit, read_development
from cataloglink.evaluation.replay import build_replay
from cataloglink.evaluation.study import validation_study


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
        else:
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
    except FileExistsError:
        parser.exit(1, "output already exists\n")
    except AuditError as exc:
        parser.exit(1, f"audit failed: {exc}\n")
    except (BadZipFile, OSError, ValueError) as exc:
        parser.exit(1, f"stage failed: {type(exc).__name__}\n")


if __name__ == "__main__":
    main()
