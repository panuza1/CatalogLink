"""Train-only selection followed by exploratory evaluation. Never create a service bundle."""

from time import perf_counter, process_time

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from cataloglink.evaluation.load import PeakRSS
from cataloglink.evaluation.metrics import binary_threshold, pair_metrics

from .folds import split
from .matrix import Index, select, vocabulary
from .seal import ROOT, check, development, load, require, save, sha256

LOGISTIC = ("A", "M", "Q", "MQ")


def locked(name, data):
    if (ROOT / name).exists():
        require(data == load(name), name + " changed")
    else:
        save(name, data)


def verify():
    check()
    for name, digest in [
        ("candidates.json", "634065d1adebfa09cd0d299590a02e0fd1c5f9c3c140bf3eec5588ab7b503dde"),
        ("scores.json", "1e997baae05dea0f88d4710c6cdf95791efd2fd71b435a5aa7ba37f7c0f5eada"),
        ("folds.json", "f38278a60874f1c13c2396a9e4b8ea77045a7841d5c18d0630c12759927192c6"),
        ("slices.json", "d5d2b466c1d77d41f4bcb194b709b377e0be0b0d1b47708ac4cc9d729a2d705d"),
    ]:
        require(sha256(ROOT / name) == digest, "manifest drift")


def partition(i):
    pairs, offers = development("train")
    train = np.load(ROOT / "train.npy", allow_pickle=False)
    if i == 5:
        fit, items, u = pairs, offers, train
        held, queries = development("validation")
        v = np.load(ROOT / "validation.npy", allow_pickle=False)
    else:
        folds = load("folds.json")["folds"]
        fit, held = split(pairs, folds, i)
        mask = np.array([folds[o.cluster_id] == i for o in offers])
        items = [o for o, k in zip(offers, mask, strict=True) if not k]
        queries = [o for o, k in zip(offers, mask, strict=True) if k]
        u, v = train[~mask], train[mask]
    vec = vocabulary(items)
    return fit, Index(items, vec, u), held, Index(queries, vec, v)


def positions(groups, scores):
    ranks = []
    for _, target, skus, start in groups:
        if target is not None:
            order = sorted(range(len(skus)), key=lambda j: (-scores[start + j], skus[j]))
            ranks.append(order.index(skus.index(target)) + 1 if target in skus else 0)
    return np.array(ranks)


def evaluate(i, train_models):
    fit, index, held, other = partition(i)
    x = index.pairs(fit)
    y = [p.label for p in fit]
    test = other.pairs(held)
    labels = [p.label for p in held]
    hard = [p.hard_negative for p in held]
    models, metadata = train_models(x, y, index)
    result = {"metadata": metadata, "pair": {}, "replay": {}}
    for name, (family, model) in models.items():
        if name == "D":
            continue
        scores = model.predict_proba(select(test, family))[:, 1]
        if i == 5:
            result["pair"][name] = scores.tolist()
        else:
            cutoff = binary_threshold(labels, scores)
            counts = pair_metrics(labels, scores, hard, cutoff)
            result["pair"][name] = [counts["f1"], counts["average_precision"]]
    frozen = load("candidates.json") if i == 5 else {"20": None}
    for rate, hits in frozen.items():
        groups, rows, _, actual = other.replay(int(rate), hits)
        if i != 5:
            locked(f"held-{i}.json", actual)
        outputs = {}
        for name, (family, model) in models.items():
            inputs = select(rows, family)
            scores = (
                model.decision_function(inputs)
                if name == "D"
                else model.predict_proba(inputs)[:, 1]
            )
            ranks = positions(groups, scores)
            outputs[name] = scores.tolist() if i == 5 else float(np.mean(ranks == 1))
        result["replay"][rate] = outputs
    return result


def logistic(x, y, index):
    return {
        k: (k, LogisticRegression(random_state=42, max_iter=500).fit(select(x, k), y))
        for k in LOGISTIC
    }, {}


def size():
    return sum(p.stat().st_size for p in ROOT.rglob("*") if p.is_file())


def run(stage, train_models):
    start = process_time()
    wall = perf_counter()
    verify()
    ledger = "sweep-usage.json"
    history = load(ledger) if (ROOT / ledger).exists() else []
    previous = sum(item["cpu"] for item in history)
    with threadpool_limits(limits=1), PeakRSS() as memory:
        folds = []
        for i in range(6):
            require(
                size() < 5 * 1024**3
                and memory.peak < 12 * 1024**3
                and previous + process_time() - start < 14400,
                "budget",
            )
            result = evaluate(i, train_models)
            if i < 5:
                folds.append(result)
                print(i, result["pair"], result["replay"], flush=True)
                if i == 4:
                    locked(stage + "-folds.json", folds)
                    if stage == "logistic":
                        # Stable tie order prefers fewer families.
                        means = {
                            k: float(np.mean([r["pair"][k][0] for r in folds])) for k in LOGISTIC
                        }
                        locked("choice.json", dict(means=means, winner=max(means, key=means.get)))
                        print(load("choice.json"), flush=True)
            else:
                locked(stage + ".json", result)
    usage = dict(
        cpu=process_time() - start, wall=perf_counter() - wall, peak=memory.peak, cache=size()
    )
    print(usage)
    save(ledger, [*history, dict(stage=stage, **usage)])
    require(
        previous + usage["cpu"] <= 14400
        and usage["peak"] <= 12 * 1024**3
        and usage["cache"] <= 5 * 1024**3,
        "budget",
    )


if __name__ == "__main__":
    run("logistic", logistic)
