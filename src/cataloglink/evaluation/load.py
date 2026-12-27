import csv
import io
import json
import platform
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

import numpy as np
import psutil
from threadpoolctl import threadpool_limits

from cataloglink.contracts import ProductText
from cataloglink.storage.runtime import Workspace
from cataloglink.storage.store import digest


def _catalog() -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("sku_id", "title", "brand", "description"))
    brands = ("Aster", "Beryl", "Cumulus", "Dawn", "Ember")
    for i in range(10_000):
        brand = brands[i % len(brands)]
        sku = f"S{i:05d}"
        writer.writerow(
            (
                sku,
                f"{brand} X{i:04d} {(128, 256, 512)[i % 3]} GB",
                brand,
                f"Fictional device model X{i:04d}, graphite edition",
            )
        )
    return buffer.getvalue().encode()


def _text(index: int, phase: str) -> ProductText:
    model = (index * 37 + 57) % 10_000
    brand = ("Aster", "Beryl", "Cumulus", "Dawn", "Ember")[model % 5]
    return ProductText(
        f"{brand} X{model:04d} {(128, 256, 512)[model % 3]}GB {phase}",
        brand,
        "Fictional graphite edition with accessory compatibility notes",
    )


def _offers() -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("source", "offer_id", "title", "brand", "description"))
    for number in range(1000):
        text = _text(number, "supplier")
        writer.writerow(("fictional", f"{number:04d}", text.title, text.brand, text.description))
    return buffer.getvalue().encode()


class PeakRSS:
    def __init__(self) -> None:
        self.process = psutil.Process()
        self.stop = Event()
        self.peak = 0
        self.sampler = Thread(target=self._sample, daemon=True)

    def measure(self) -> None:
        total = 0
        for process in [self.process, *self.process.children(recursive=True)]:
            try:
                total += process.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        self.peak = max(total, self.peak)

    def _sample(self) -> None:
        while not self.stop.is_set():
            self.measure()
            self.stop.wait(0.15)

    def __enter__(self):
        self.measure()
        self.sampler.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.sampler.join()
        self.measure()


def benchmark(root: Path, bundle_path: Path, checksum: str, weights: Path | None) -> dict:
    root.mkdir(parents=True, exist_ok=False)
    with PeakRSS() as memory:
        started = perf_counter()
        workspace = Workspace(root, weights=weights)
        bundle = workspace.add_bundle(bundle_path, checksum)
        cold_load = perf_counter() - started
        started = perf_counter()
        catalog, count = workspace.import_catalog(_catalog(), checksum)
        build = perf_counter() - started
        started = perf_counter()
        index = workspace.index(catalog)
        reload = perf_counter() - started
        with threadpool_limits(limits=1):
            for row in range(50):
                index.rank(_text(row, "warmup"), mode=bundle.mode)
            timings = []
            for row in range(500):
                tick = perf_counter()
                index.rank(_text(row, "measurement"), mode=bundle.mode)
                timings.append((perf_counter() - tick) * 1000)
        source = _offers()
        started = perf_counter()
        job, _ = workspace.submit("benchmark-1000", source)
        workspace.store.next_job()
        workspace.process(job)
        batch_seconds = perf_counter() - started
        batch = workspace.store.job(job)
        if batch["state"] != "complete" or batch["processed"] != 1000:
            raise RuntimeError("benchmark batch did not complete")
        initial_export = workspace.store.export(job)
        workspace.store.decision(job, 1, 0, "confirm", "S00057")
        workspace.store.decision(job, 2, 0, "confirm", "S00094")
        workspace.store.decision(job, 1, 1, "reject_all", None)
        export = workspace.store.export(job)
        mappings = list(csv.DictReader(io.StringIO(export)))
        integrity = not list(csv.DictReader(io.StringIO(initial_export))) and [
            (row["offer_id"], row["sku_id"]) for row in mappings
        ] == [("0001", "S00094")]
    peak = memory.peak / 1024**3
    p50, p95 = np.quantile(timings, (0.50, 0.95))
    result = {
        "bundle_sha256": bundle.version,
        "scope": "fictional data performance and export only",
        "platform": platform.platform(),
        "cpu": platform.processor(),
        "threads": 1,
        "catalog_rows": count,
        "warmups": 50,
        "sequential_queries": len(timings),
        "batch_rows": batch["processed"],
        "cold_model_seconds": cold_load,
        "index_build_seconds": build,
        "pinned_index_load_seconds": reload,
        "warm_p50_ms": float(p50),
        "warm_p95_ms": float(p95),
        "batch_seconds": batch_seconds,
        "peak_process_tree_gib": peak,
        "memory_sampling_seconds": 0.15,
        "export_sha256": digest(export.encode()),
        "gates": {
            "warm_scoring_p95": "pass" if p95 <= 500 else "fail",
            "batch_time": "pass" if batch_seconds <= 600 else "fail",
            "process_tree_ram": "pass" if peak <= 12 else "fail",
            "export_integrity": "pass" if integrity else "fail",
        },
    }
    path = root / "load.json"
    path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return result
