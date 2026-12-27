import hashlib
import json
import shutil
from pathlib import Path

from cataloglink.matching.bundle import HEX_DIGEST, sha256
from cataloglink.matching.dense import MODEL_FILES
from cataloglink.storage.runtime import Workspace
from cataloglink.storage.store import Store

MANIFEST = "backup.json"


def _copy(source: Path, target: Path) -> None:
    if not source.is_file() or source.is_symlink():
        raise ValueError("backup source is not a regular file")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _snapshot(database: Path) -> dict:
    store = Store(database)
    with store.read() as db:
        if (
            db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("database integrity check failed")
        tables = (
            "catalogs",
            "catalog_items",
            "bundles",
            "jobs",
            "job_rows",
            "candidates",
            "decision_events",
        )
        counts = {
            table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables
        }
        return {
            "counts": counts,
            "catalogs": [row["version"] for row in db.execute("SELECT version FROM catalogs")],
            "bundles": [tuple(row) for row in db.execute("SELECT version,mode FROM bundles")],
            "feeds": [row[0] for row in db.execute("SELECT DISTINCT payload_sha FROM jobs")],
            "jobs": [row[0] for row in db.execute("SELECT id FROM jobs ORDER BY id")],
        }


def _exports(store: Store, jobs: list[str]) -> dict:
    return {job: hashlib.sha256(store.export(job).encode("utf-8")).hexdigest() for job in jobs}


def backup_workspace(workspace: Workspace, destination: Path) -> dict:
    destination.mkdir(parents=True, exist_ok=False)
    database = destination / "cataloglink.db"
    workspace.store.backup(database)
    snapshot = _snapshot(database)
    files = [database]
    for version, _ in snapshot["bundles"]:
        if not HEX_DIGEST.fullmatch(version):
            raise ValueError("invalid bundle version in database")
        name = Path("bundles") / version
        source = workspace.root / name
        if sha256(source) != version:
            raise ValueError("stored bundle checksum mismatch")
        _copy(source, destination / name)
        files.append(destination / name)
    for version in snapshot["catalogs"]:
        workspace.index(version, verify=True)
        base = Path("catalogs") / version
        names = ["manifest.json", "source.csv", "sparse.npz"]
        if (workspace.root / base / "dense.npy").is_file():
            names.append("dense.npy")
        for filename in names:
            _copy(workspace.root / base / filename, destination / base / filename)
            files.append(destination / base / filename)
    for digest in snapshot["feeds"]:
        if not HEX_DIGEST.fullmatch(digest):
            raise ValueError("invalid feed digest in database")
        name = Path("feeds") / digest
        source = workspace.root / name
        if sha256(source) != digest:
            raise ValueError("stored feed checksum mismatch")
        _copy(source, destination / name)
        files.append(destination / name)
    if any(mode == "union" for _, mode in snapshot["bundles"]):
        if workspace.weights is None:
            raise ValueError("dense backup requires local pinned weights")
        for filename in MODEL_FILES:
            _copy(workspace.weights / filename, destination / "weights" / filename)
            files.append(destination / "weights" / filename)

    report = {
        "schema": 1,
        "counts": snapshot["counts"],
        "exports": _exports(Store(database), snapshot["jobs"]),
        "files": {file.relative_to(destination).as_posix(): sha256(file) for file in files},
    }
    (destination / MANIFEST).write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report


def restore_workspace(backup: Path, destination: Path) -> dict:
    report = json.loads((backup / MANIFEST).read_bytes())
    if report.get("schema") != 1 or "cataloglink.db" not in report["files"]:
        raise ValueError("invalid backup manifest")
    backup = backup.resolve()
    for name, expected in report["files"].items():
        part = Path(name)
        source = backup / part
        if (
            part.is_absolute()
            or ".." in part.parts
            or source.resolve() != source
            or not HEX_DIGEST.fullmatch(expected)
            or sha256(source) != expected
        ):
            raise ValueError("backup path or checksum mismatch")
    destination.mkdir(parents=True, exist_ok=False)
    for name in report["files"]:
        _copy(backup / name, destination / name)
    new_snapshot = _snapshot(destination / "cataloglink.db")
    weights = destination / "weights"
    workspace = Workspace(destination, weights=weights if weights.is_dir() else None)
    if (
        new_snapshot["counts"] != report["counts"]
        or _exports(workspace.store, new_snapshot["jobs"]) != report["exports"]
    ):
        raise ValueError("restored rows or export checksum differs from backup")
    for version in new_snapshot["catalogs"]:
        workspace.index(version, verify=True)
    return {"counts": new_snapshot["counts"], "verified_exports": len(report["exports"])}
