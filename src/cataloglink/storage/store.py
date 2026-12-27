import csv
import hashlib
import io
import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from uuid import uuid4

from cataloglink.contracts import CatalogItem, Offer, ProductText
from cataloglink.matching.model import Ranked


class MissingRecord(LookupError):
    pass


class Conflict(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def safe_cell(value: str) -> str:
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            current = db.execute("PRAGMA user_version").fetchone()[0]
            if current == 0:
                schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
                db.executescript(
                    "BEGIN IMMEDIATE;\n" + schema + "\nPRAGMA user_version=1;\nCOMMIT;"
                )
            elif current != 1:
                raise ValueError("unsupported database schema version")

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        with closing(self.connect()) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            yield db

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self.lock, closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    def register_bundle(self, version: str, mode: str) -> None:
        with self.write() as db:
            db.execute("INSERT OR IGNORE INTO bundles VALUES (?, ?)", (version, mode))

    def publish_catalog(
        self, version: str, bundle: str, source_hash: str, items: list[CatalogItem]
    ) -> None:
        with self.write() as db:
            if not db.execute("SELECT 1 FROM catalogs WHERE version = ?", (version,)).fetchone():
                db.execute(
                    "INSERT INTO catalogs VALUES (?, ?, ?, ?)",
                    (version, bundle, source_hash, utc_now()),
                )
                db.executemany(
                    "INSERT INTO catalog_items VALUES (?, ?, ?, ?, ?)",
                    [
                        (version, row.sku_id, row.text.title, row.text.brand, row.text.description)
                        for row in items
                    ],
                )
            db.execute(
                "INSERT INTO active_catalog VALUES (1, ?) ON CONFLICT(singleton) "
                "DO UPDATE SET version=excluded.version",
                (version,),
            )

    def activate(self, version: str) -> None:
        with self.write() as db:
            if not db.execute("SELECT 1 FROM catalogs WHERE version = ?", (version,)).fetchone():
                raise MissingRecord("catalog version not found")
            db.execute(
                "INSERT INTO active_catalog VALUES (1, ?) ON CONFLICT(singleton) "
                "DO UPDATE SET version=excluded.version",
                (version,),
            )

    def active(self) -> dict | None:
        with self.read() as db:
            row = db.execute(
                "SELECT c.* FROM active_catalog a JOIN catalogs c ON a.version=c.version"
            ).fetchone()
            return dict(row) if row else None

    def catalog(self, version: str) -> dict:
        with self.read() as db:
            row = db.execute("SELECT * FROM catalogs WHERE version = ?", (version,)).fetchone()
            if row is None:
                raise MissingRecord("catalog version not found")
            return dict(row)

    def items(self, version: str) -> list[CatalogItem]:
        with self.read() as db:
            return [
                CatalogItem(
                    row["sku_id"], ProductText(row["title"], row["brand"], row["description"])
                )
                for row in db.execute(
                    "SELECT * FROM catalog_items WHERE catalog_version = ? ORDER BY sku_id",
                    (version,),
                )
            ]

    def existing_submission(self, key: str, payload_sha: str) -> str | None:
        with self.read() as db:
            return self._existing_submission(db, key, payload_sha)

    def _existing_submission(
        self, db: sqlite3.Connection, key: str, payload_sha: str
    ) -> str | None:
        existing = db.execute(
            "SELECT id,payload_sha FROM jobs WHERE idempotency_key = ?", (key,)
        ).fetchone()
        if existing is None:
            return None
        if existing["payload_sha"] != payload_sha:
            raise Conflict("idempotency key already used for a different file")
        return existing["id"]

    def submit(self, key: str, payload_sha: str, offers: list[Offer]) -> tuple[str, bool]:
        with self.write() as db:
            existing = self._existing_submission(db, key, payload_sha)
            if existing:
                return existing, False
            active = db.execute(
                "SELECT c.* FROM active_catalog a JOIN catalogs c ON a.version=c.version"
            ).fetchone()
            if active is None:
                raise Conflict("import a catalog before submitting offers")
            job_id, now = uuid4().hex, utc_now()
            db.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?, ?, 'pending', ?, ?, 0)",
                (job_id, key, payload_sha, active["version"], active["bundle_version"], now, now),
            )
            db.executemany(
                "INSERT INTO job_rows (job_id,row_number,source,offer_id,title,brand,description) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        job_id,
                        n,
                        row.source,
                        row.offer_id,
                        row.text.title,
                        row.text.brand,
                        row.text.description,
                    )
                    for n, row in enumerate(offers, 1)
                ],
            )
            return job_id, True

    def job(self, job_id: str) -> dict:
        with self.read() as db:
            job = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if job is None:
                raise MissingRecord("job not found")
            counts = db.execute(
                "SELECT count(*) AS rows, count(route) AS processed FROM job_rows WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            result = dict(job)
            result.pop("payload_sha")
            result.pop("idempotency_key")
            return {**result, **dict(counts)}

    def recent_jobs(self) -> list[dict]:
        with self.read() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT id,state,submitted_at FROM jobs ORDER BY submitted_at DESC LIMIT 20"
                )
            ]

    def audit_summary(self) -> dict:
        with self.read() as db:
            age = db.execute(
                "SELECT max((julianday('now')-julianday(submitted_at))*86400) "
                "FROM jobs WHERE state IN ('pending','running')"
            ).fetchone()[0]
            result = db.execute(
                "SELECT count(*) AS events, coalesce(sum(d.revision>1),0) AS corrections, "
                "coalesce(sum(d.action='confirm' AND (c.rank IS NULL OR c.rank<>1)),0) "
                "AS overrides "
                "FROM decision_events d LEFT JOIN candidates c "
                "ON c.job_id=d.job_id AND c.row_number=d.row_number AND c.sku_id=d.sku_id"
            ).fetchone()
            return {"queue_age_seconds": max(0.0, age or 0.0), **dict(result)}

    def next_job(self) -> str | None:
        with self.write() as db:
            row = db.execute(
                "SELECT id FROM jobs WHERE state IN ('pending','running') "
                "ORDER BY submitted_at,id LIMIT 1"
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE jobs SET state='running',updated_at=? WHERE id=?",
                    (utc_now(), row["id"]),
                )
                return row["id"]
            return None

    def pending_rows(self, job_id: str, limit: int = 32) -> list[dict]:
        with self.read() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM job_rows WHERE job_id=? AND route IS NULL "
                    "ORDER BY row_number LIMIT ?",
                    (job_id, limit),
                )
            ]

    def persist_scores(
        self, job_id: str, version: str, results: list[tuple[int, str, str, list[Ranked]]]
    ) -> None:
        with self.write() as db:
            for row, route, reason, candidates in results:
                changed = db.execute(
                    "UPDATE job_rows SET route=?,reason=? WHERE job_id=? AND row_number=? "
                    "AND route IS NULL",
                    (route, reason, job_id, row),
                )
                if changed.rowcount:
                    db.executemany(
                        "INSERT INTO candidates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [
                            (
                                job_id,
                                row,
                                version,
                                entry.sku_id,
                                rank,
                                entry.score,
                                entry.sparse,
                                entry.dense,
                                json.dumps(entry.conflicts),
                            )
                            for rank, entry in enumerate(candidates, 1)
                        ],
                    )
            db.execute("UPDATE jobs SET updated_at=? WHERE id=?", (utc_now(), job_id))

    def set_job_state(self, job_id: str, state: str) -> None:
        with self.write() as db:
            db.execute(
                "UPDATE jobs SET state=?,updated_at=? WHERE id=?", (state, utc_now(), job_id)
            )

    def retry(self, job_id: str) -> None:
        with self.write() as db:
            changed = db.execute(
                "UPDATE jobs SET state='pending',retry_count=retry_count+1,updated_at=? "
                "WHERE id=? AND state='failed'",
                (utc_now(), job_id),
            )
            if not changed.rowcount:
                raise Conflict("only failed jobs can be retried")

    def decision(
        self, job_id: str, row_number: int, expected: int, action: str, sku: str | None
    ) -> int:
        if action not in ("confirm", "reject_all", "defer") or (action == "confirm") != bool(sku):
            raise ValueError("invalid review action")
        with self.write() as db:
            row = db.execute(
                "SELECT r.revision,r.route,j.catalog_version FROM job_rows r "
                "JOIN jobs j ON j.id=r.job_id WHERE r.job_id=? AND r.row_number=?",
                (job_id, row_number),
            ).fetchone()
            if row is None:
                raise MissingRecord("offer row not found")
            if row["route"] is None:
                raise Conflict("offer has not finished scoring")
            if row["revision"] != expected:
                raise Conflict("stale review revision")
            if (
                sku
                and not db.execute(
                    "SELECT 1 FROM catalog_items WHERE catalog_version=? AND sku_id=?",
                    (row["catalog_version"], sku),
                ).fetchone()
            ):
                raise ValueError("selected SKU is absent from the pinned catalog")
            revision = expected + 1
            db.execute(
                "INSERT INTO decision_events VALUES (?, ?, ?, ?, ?, ?, ?)",
                (job_id, row_number, revision, action, row["catalog_version"], sku, utc_now()),
            )
            db.execute(
                "UPDATE job_rows SET revision=? WHERE job_id=? AND row_number=?",
                (revision, job_id, row_number),
            )
            return revision

    def review(self, job_id: str, row_number: int) -> dict:
        with self.read() as db:
            row = db.execute(
                "SELECT r.*,d.action,d.sku_id AS selected_sku FROM job_rows r "
                "LEFT JOIN decision_events d ON d.job_id=r.job_id AND d.row_number=r.row_number "
                "AND d.revision=r.revision WHERE r.job_id=? AND r.row_number=?",
                (job_id, row_number),
            ).fetchone()
            if row is None:
                raise MissingRecord("offer row not found")
            candidates = [
                dict(candidate)
                for candidate in db.execute(
                    "SELECT c.*,i.title,i.brand,i.description FROM candidates c "
                    "JOIN catalog_items i "
                    "ON c.catalog_version=i.catalog_version AND c.sku_id=i.sku_id "
                    "WHERE c.job_id=? AND c.row_number=? ORDER BY rank LIMIT 3",
                    (job_id, row_number),
                )
            ]
            for candidate in candidates:
                candidate["conflicts"] = json.loads(candidate["conflicts"])
            return {**dict(row), "candidates": candidates}

    def search(self, version: str, query: str) -> list[dict]:
        if not query.strip():
            return []
        with self.read() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT sku_id,title,brand FROM catalog_items WHERE catalog_version=? AND "
                    "(instr(lower(title),lower(?))>0 OR instr(lower(sku_id),lower(?))>0) "
                    "ORDER BY sku_id LIMIT 20",
                    (version, query, query),
                )
            ]

    def export(self, job_id: str) -> str:
        self.job(job_id)
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\r\n")
        writer.writerow(
            (
                "source",
                "offer_id",
                "sku_id",
                "catalog_version",
                "bundle_version",
                "decision_revision",
                "decided_at_utc",
            )
        )
        with self.read() as db:
            for row in db.execute(
                "SELECT r.source,r.offer_id,d.sku_id,j.catalog_version,j.bundle_version,"
                "d.revision,d.created_at FROM job_rows r JOIN decision_events d "
                "ON d.job_id=r.job_id AND d.row_number=r.row_number AND d.revision=r.revision "
                "JOIN jobs j ON r.job_id=j.id WHERE r.job_id=? AND d.action='confirm' "
                "ORDER BY r.row_number",
                (job_id,),
            ):
                writer.writerow([safe_cell(str(value)) for value in row])
        return output.getvalue()

    def backup(self, destination: Path) -> None:
        with (
            self.lock,
            closing(self.connect()) as source,
            closing(sqlite3.connect(destination)) as target,
        ):
            source.backup(target)
