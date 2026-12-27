import json
import logging
import os
import shutil
import sqlite3
from collections import Counter, deque
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from time import perf_counter

import numpy as np
from scipy.sparse import load_npz, save_npz
from threadpoolctl import threadpool_limits

from cataloglink.contracts import CatalogItem, ProductText
from cataloglink.data.csv_feed import read_catalog_csv, read_offers_csv
from cataloglink.matching.bundle import HEX_DIGEST, Bundle, read_bundle, sha256
from cataloglink.matching.model import CatalogIndex
from cataloglink.storage.store import Store, digest

LOGGER = logging.getLogger("cataloglink")


def event(name: str, **values: object) -> None:
    LOGGER.info("%s", json.dumps({"stage": name, **values}, sort_keys=True))


class Workspace:
    def __init__(self, root: Path, *, weights: Path | None = None) -> None:
        self.root = root.resolve()
        self.weights = weights
        self.store = Store(self.root / "cataloglink.db")
        self._artifact_lock = Lock()
        self._index_cache: tuple[str, CatalogIndex] | None = None
        self._bundle_cache: tuple[str, Bundle] | None = None
        self._samples: deque[tuple[float, str, bool, bool, bool]] = deque(maxlen=1000)
        self._samples_lock = Lock()
        self._route_reference: dict[str, float] | None = None
        for name in ("bundles", "catalogs", "feeds"):
            (self.root / name).mkdir(exist_ok=True)

    def _artifact(self, kind: str, version: str) -> Path:
        if not HEX_DIGEST.fullmatch(version):
            raise ValueError("invalid artifact version")
        parent = self.root / kind
        path = parent / version
        if path.resolve() != path:
            raise ValueError("artifact path points outside its expected location")
        return path

    def add_bundle(self, bundle_path: Path, checksum: str) -> Bundle:
        model = read_bundle(bundle_path, checksum, weights=self.weights)
        managed = self._artifact("bundles", checksum)
        with self._artifact_lock:
            if not managed.exists():
                with TemporaryDirectory(dir=managed.parent) as stage:
                    source = Path(stage) / "bundle.json"
                    shutil.copyfile(bundle_path, source)
                    if sha256(source) != checksum:
                        raise ValueError("bundle changed while importing")
                    os.replace(source, managed)
            if sha256(managed) != checksum:
                raise ValueError("stored bundle checksum mismatch")
            self.store.register_bundle(checksum, model.mode)
            self._bundle_cache = checksum, model
        return model

    def bundle(self, version: str) -> Bundle:
        path = self._artifact("bundles", version)
        if self._bundle_cache and self._bundle_cache[0] == version:
            return self._bundle_cache[1]
        parsed = read_bundle(path, version, weights=self.weights)
        self._bundle_cache = version, parsed
        return parsed

    def import_catalog(self, payload: bytes, bundle_version: str) -> tuple[str, int]:
        started = perf_counter()
        items = read_catalog_csv(payload)
        content_hash = digest(payload)
        version = digest(f"{bundle_version}:{content_hash}".encode())
        destination = self._artifact("catalogs", version)
        bundle = self.bundle(bundle_version)
        with self._artifact_lock:
            if not destination.exists():
                with TemporaryDirectory(dir=destination.parent) as temporary:
                    stage = Path(temporary) / "index"
                    stage.mkdir()
                    with threadpool_limits(limits=1):
                        index = bundle.matcher.index(items)
                    save_npz(stage / "sparse.npz", index.matrix)
                    files = {"sparse.npz": sha256(stage / "sparse.npz")}
                    if index.dense_matrix is not None:
                        np.save(stage / "dense.npy", index.dense_matrix, allow_pickle=False)
                        files["dense.npy"] = sha256(stage / "dense.npy")
                    (stage / "source.csv").write_bytes(payload)
                    files["source.csv"] = content_hash
                    manifest = {
                        "version": version,
                        "bundle": bundle_version,
                        "source": content_hash,
                        "sku_order": digest(
                            json.dumps([row.sku_id for row in index.items]).encode()
                        ),
                        "files": files,
                    }
                    (stage / "manifest.json").write_text(
                        json.dumps(manifest, sort_keys=True), encoding="utf-8"
                    )
                    os.replace(stage, destination)
            self._verify_index(destination, version, bundle, items, content_hash)
            self.store.publish_catalog(version, bundle_version, content_hash, items)
        event("catalog_import", version=version, rows=len(items), elapsed=perf_counter() - started)
        return version, len(items)

    def _verify_index(
        self, path: Path, version: str, bundle: Bundle, items: list[CatalogItem], source: str
    ) -> dict:
        with (path / "manifest.json").open(encoding="utf-8") as source_file:
            manifest = json.load(source_file)
        expected_order = digest(json.dumps(sorted(item.sku_id for item in items)).encode())
        files = {"sparse.npz", "source.csv"}
        if bundle.matcher.encoder:
            files.add("dense.npy")
        if (
            manifest["version"] != version
            or manifest["bundle"] != bundle.version
            or manifest["source"] != source
            or manifest["sku_order"] != expected_order
            or set(manifest["files"]) != files
            or manifest["files"]["source.csv"] != source
        ):
            raise ValueError("catalog index is incompatible with the pinned inputs")
        for name, checksum in manifest["files"].items():
            member = path / name
            if member.resolve() != member or sha256(member) != checksum:
                raise ValueError("catalog index checksum mismatch")
        return manifest

    def index(self, version: str, *, verify: bool = False) -> CatalogIndex:
        if not verify and self._index_cache and self._index_cache[0] == version:
            return self._index_cache[1]
        catalog = self.store.catalog(version)
        bundle = self.bundle(catalog["bundle_version"])
        if verify and sha256(self._artifact("bundles", bundle.version)) != bundle.version:
            raise ValueError("stored bundle checksum mismatch")
        items = self.store.items(version)
        directory = self._artifact("catalogs", version)
        manifest = self._verify_index(directory, version, bundle, items, catalog["source_sha"])
        sparse = load_npz(directory / "sparse.npz").tocsr()
        dense = (
            np.load(directory / "dense.npy", allow_pickle=False)
            if "dense.npy" in manifest["files"]
            else None
        )
        if sparse.shape != (len(items), len(bundle.matcher.vectorizer.vocabulary_)) or (
            dense is not None and dense.shape != (len(items), 384)
        ):
            raise ValueError("incompatible catalog index dimensions")
        index = CatalogIndex(
            bundle.matcher,
            items,
            encoder=bundle.matcher.encoder,
            sparse_matrix=sparse,
            dense_matrix=dense,
        )
        self._index_cache = version, index
        return index

    def submit(self, key: str, payload: bytes) -> tuple[str, bool]:
        if not key.strip() or len(key) > 128:
            raise ValueError("provide an idempotency key of at most 128 characters")
        checksum = digest(payload)
        existing = self.store.existing_submission(key, checksum)
        if existing:
            return existing, False
        offers = read_offers_csv(payload)
        target = self._artifact("feeds", checksum)
        with self._artifact_lock:
            if not target.exists():
                with TemporaryDirectory(dir=target.parent) as stage:
                    source = Path(stage) / "offers.csv"
                    source.write_bytes(payload)
                    os.replace(source, target)
            if sha256(target) != checksum:
                raise ValueError("stored offer feed checksum mismatch")
            return self.store.submit(key, checksum, offers)

    def process(self, job_id: str, stop: Event | None = None) -> None:
        job = self.store.job(job_id)
        bundle = self.bundle(job["bundle_version"])
        index = self.index(job["catalog_version"])
        event("job_start", job=job_id, version=bundle.version, retries=job["retry_count"])
        with threadpool_limits(limits=1):
            while stop is None or not stop.is_set():
                pending = self.store.pending_rows(job_id)
                if not pending:
                    self.store.set_job_state(job_id, "complete")
                    event("job_complete", job=job_id, version=bundle.version, rows=job["rows"])
                    return
                started = perf_counter()
                results, samples = [], []
                for row in pending:
                    tick = perf_counter()
                    text = ProductText(row["title"], row["brand"], row["description"])
                    ranked = index.rank(text, mode=bundle.mode)
                    route, reason = bundle.policy.decide(ranked)
                    results.append((row["row_number"], route, reason, ranked))
                    samples.append(
                        (
                            perf_counter() - tick,
                            route,
                            not ranked,
                            not bool(text.brand),
                            bool(ranked and ranked[0].conflicts),
                        )
                    )
                self.store.persist_scores(job_id, job["catalog_version"], results)
                with self._samples_lock:
                    self._samples.extend(samples)
                event(
                    "job_chunk",
                    job=job_id,
                    rows=len(results),
                    elapsed=perf_counter() - started,
                    buckets=Counter(row[1] for row in results),
                )

    def summary(self) -> dict:
        with self._samples_lock:
            samples = list(self._samples)
        times = sorted(sample[0] * 1000 for sample in samples)
        drift = []
        if self._route_reference is not None and len(samples) >= 400:
            windows = [
                Counter(row[1] for row in samples[start:end])
                for start, end in ((-400, -200), (-200, len(samples)))
            ]
            for route, baseline in self._route_reference.items():
                changes = [window[route] / 200 - baseline for window in windows]
                if min(changes) > 0.10 or max(changes) < -0.10:
                    drift.append(route)
        return {
            "rows": len(samples),
            "p50_ms": times[len(times) // 2] if times else None,
            "p95_ms": times[(len(times) * 95 + 99) // 100 - 1] if times else None,
            "route_mix": dict(Counter(row[1] for row in samples)),
            "empty_hits": sum(row[2] for row in samples),
            "missing_brand": sum(row[3] for row in samples),
            "top_candidate_conflicts": sum(row[4] for row in samples),
            "route_drift_alerts": drift,
            "route_drift_reference_loaded": self._route_reference is not None,
        }

    def monitor_reference(self, report: Path, version: str) -> None:
        bundle = self.bundle(version)
        if bundle.metadata.get("validation_sha256") != sha256(report):
            raise ValueError("monitoring report does not match frozen validation evidence")
        results = json.loads(report.read_bytes())["selected_policy_metrics"]["routes"]
        total = sum(results.values())
        self._route_reference = {
            name: results.get(name, 0) / total for name in ("review", "possible_new", "suggested")
        }


class JobWorker:
    def __init__(self, workspace: Workspace) -> None:
        self.workspace = workspace
        self.wakeup = Event()
        self.stop = Event()
        self.thread = Thread(target=self._loop, name="cataloglink-scorer", daemon=True)

    def __enter__(self) -> "JobWorker":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop.set()
        self.wakeup.set()
        self.thread.join()

    def _loop(self) -> None:
        while not self.stop.is_set():
            try:
                job_id = self.workspace.store.next_job()
            except sqlite3.Error as exc:
                event("queue_unavailable", error=type(exc).__name__)
                self.stop.wait(1)
                continue
            if job_id is None:
                self.wakeup.wait(1)
                self.wakeup.clear()
                continue
            try:
                self.workspace.process(job_id, self.stop)
            except (OSError, ValueError, RuntimeError, KeyError, sqlite3.Error) as exc:
                event("job_failed", job=job_id, error=type(exc).__name__)
                try:
                    self.workspace.store.set_job_state(job_id, "failed")
                except sqlite3.Error:
                    self.stop.wait(1)
