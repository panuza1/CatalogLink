"""P7.4 residual comparisons, offline only."""

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from .matrix import select
from .seal import ROOT, load, require, sha256
from .sweep import run


def differences(groups, x):
    diff = []
    weights = []
    seen = set()
    stats = dict(absent=0, miss=0, no_rival=0, used=0, comparisons=0)
    # Replay has exactly one catalog SKU per cluster and one query per cluster.
    for q, target, skus, start in groups:
        if target is None:
            stats["absent"] += 1
            continue
        if target not in skus:
            stats["miss"] += 1
            continue
        rivals = []
        for j, sku in enumerate(skus):
            key = (q, target, sku)
            if sku != target and key not in seen:
                seen.add(key)
                rivals.append(j)
                if len(rivals) == 2:
                    break
        if not rivals:
            stats["no_rival"] += 1
            continue
        stats["used"] += 1
        for j in rivals:
            delta = x[start + skus.index(target)] - x[start + j]
            diff.extend((delta, -delta))
            weights.extend([0.5 / len(rivals)] * 2)
            stats["comparisons"] += 1
    require(diff, "no ranking examples")
    return np.asarray(diff), np.tile([1, 0], len(diff) // 2), np.array(weights), stats


def challengers(x, y, index):
    require(
        sha256(ROOT / "choice.json")
        == "6c1f9d95220bb8f4580bb17dd46a984201e689ff29ce929ce37f4eb95ac31c97",
        "selection drift",
    )
    family = load("choice.json")["winner"]
    require(family == "MQ", "revisit fold selection")
    booster = HistGradientBoostingClassifier(
        max_leaf_nodes=7,
        max_iter=60,
        min_samples_leaf=20,
        learning_rate=0.05,
        random_state=42,
        early_stopping=False,
    ).fit(select(x, family), y)
    groups, rows, _, _ = index.replay()
    dx, dy, w, stats = differences(groups, select(rows, family))
    ranker = LogisticRegression(fit_intercept=False, random_state=42, max_iter=500)
    ranker.fit(dx, dy, sample_weight=w)
    return {"C": (family, booster), "D": (family, ranker)}, stats


if __name__ == "__main__":
    run("challengers", challengers)
