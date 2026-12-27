"""Fictional benchmark only. Discard the temporary database and all synthetic jobs."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time
from unittest.mock import patch

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from cataloglink.evaluation import load
from cataloglink.matching.normalize import normalize_product
from cataloglink.matching.policy import Policy

from .matrix import row, select
from .seal import BUNDLE, ROOT, VERSION, WEIGHTS, require, save
from .sweep import partition, verify


class OfflineIndex:
    def __init__(self, index, model):
        self.index = index
        self.model = model
        self.items = {item.sku_id: n for item, n in zip(index.items, index.normalized, strict=True)}

    def rank(self, text, *, mode):
        query = normalize_product(text)
        hits = self.index.rank(text, mode=mode)
        x = np.asarray([row(query, self.items[h.sku_id], h.sparse, h.dense) for h in hits])
        scores = self.model.predict_proba(select(x, "Q"))[:, 1]
        ranked = [replace(h, score=float(s)) for h, s in zip(hits, scores, strict=True)]
        return sorted(ranked, key=lambda h: (-h.score, h.sku_id))


def measure():
    verify()
    cpu = process_time()
    start = perf_counter()
    fit, index, _, _ = partition(5)
    model = LogisticRegression(random_state=42, max_iter=500).fit(
        select(index.pairs(fit), "Q"), [p.label for p in fit]
    )
    refit = perf_counter() - start

    class Synthetic(load.Workspace):
        def index(self, version, *, verify=False):
            return OfflineIndex(super().index(version, verify=verify), model)

        def bundle(self, version):
            return replace(super().bundle(version), policy=Policy(None, 0.0, None))

    with TemporaryDirectory(dir=ROOT) as tmp, patch.object(load, "Workspace", Synthetic):
        result = load.benchmark(Path(tmp) / "fictional", BUNDLE, VERSION, WEIGHTS)
    result.update(
        scope="E03 retrieval and scoring plus offline Q rerank, review only",
        refit_seconds=refit,
        cpu_seconds=process_time() - cpu,
    )
    save("timing.json", result)
    print(result)
    require(set(result["gates"].values()) == {"pass"}, "benchmark gate")


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        measure()
