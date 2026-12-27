"""Aggregate-only development tables on stdout."""

import argparse

import numpy as np

from cataloglink.evaluation.metrics import binary_threshold, pair_metrics, proportion
from cataloglink.evaluation.replay import build_replay

from .matrix import BASE, Q
from .seal import development, load, require
from .sweep import partition, positions, verify


def fmt(values):
    return "/".join(f"{v:.5f}" for v in values)


def interval(delta):
    return fmt([np.quantile(delta, 0.025), np.quantile(delta, 0.975)])


def rate(mask, group):
    p = proportion(int(np.count_nonzero(mask & group)), int(group.sum()))
    if not p["total"]:
        return "-"
    return f"{p['count']}/{p['total']} [" + fmt(p["wilson_95"]) + "]"


def weights(pairs):
    keys = sorted({o.cluster_id for p in pairs for o in (p.left, p.right)})
    ids = {k: i for i, k in enumerate(keys)}
    a, b = np.array([(ids[p.left.cluster_id], ids[p.right.cluster_id]) for p in pairs]).T
    draws = np.random.default_rng(42).multinomial(
        len(keys), np.full(len(keys), 1 / len(keys)), 2000
    )
    return draws[:, a] * np.where(a == b, 1, draws[:, b])


def boot_f1(w, y, pred):
    return 2 * (w @ (y & pred)) / (w @ y + w @ pred)


def table(headers, rows):
    print("| " + " | ".join(headers) + " |")
    print("|" + "---|" * len(headers))
    for r in rows:
        print("| " + " | ".join(map(str, r)) + " |")
    print()


def operating_points(y, s):
    return {
        "fixed": load("seal.json")["pair"]["threshold"],
        "best": binary_threshold(y, s),
        "R85": float(np.sort(s[y])[-int(np.ceil(0.85 * y.sum()))]),
    }


def pair_pass(gain, ap_delta, hard_fp_saved, lower):
    # Exactly 1,000 hard negatives. Compare counts before display rounding.
    return gain >= 0.03 and ap_delta >= 0 and hard_fp_saved >= 50 and lower > 0


def pairs_report(results, cohorts):
    _, _, pairs, idx = partition(5)
    y = np.asarray([p.label for p in pairs], bool)
    hard = np.asarray([p.hard_negative for p in pairs], bool) & ~y
    easy = ~y & ~hard
    w = weights(pairs)
    features = idx.pairs(pairs)
    rows = []
    for tag, start, end in [("M", BASE, Q), ("Q", Q, features.shape[1])]:
        flag = features[:, start + 1] > 0
        covered = features[:, end - 1] == 0
        rows.append([tag, rate(covered, y), rate(covered, ~y), rate(~y, flag), rate(flag, y)])
    print("## Pair evidence\n")
    table(
        ["Family", "Coverage +", "Coverage -", "Negative given disagreement", "False conflict +"],
        rows,
    )
    rows, quant, slices, changes = [], [], [], []
    boots = {}
    preds = {}
    best = {}
    matched = {}
    screens = []
    for k, v in results.items():
        s = np.asarray(v)
        quant.append([k, *[fmt(np.quantile(s[g], [0.1, 0.5, 0.9])) for g in [y, hard, easy]]])
        for point, t in operating_points(y, s).items():
            m = pair_metrics(y, s, hard, t)
            pred = s >= t
            r = pred[y].mean()
            h = pred[hard].mean()
            e = pred[easy].mean()
            mix = fmt([2 * r / (1 + r + n * h + 2 * e) for n in [2, 6]])
            rows.append(
                [
                    k,
                    point,
                    repr(float(t)),
                    "/".join(map(str, m["confusion"].values())),
                    fmt([m["f1"], m["average_precision"]]),
                    rate(y, pred),
                    rate(pred, y),
                    rate(pred, hard),
                    rate(pred, easy),
                    mix,
                ]
            )
            if point == "R85":
                matched[k] = int(sum(pred & hard))
                gain = best[k]["f1"] - best["E03"]["f1"]
                ap = m["average_precision"] - best["E03"]["average_precision"]
                saved = matched["E03"] - matched[k]
                low = np.quantile(boots[k] - boots["E03"], 0.025)
                screens.append(
                    [k, fmt([gain, ap]), saved, "pass" if pair_pass(gain, ap, saved, low) else "-"]
                )
            if point != "best":
                continue
            best[k] = m
            boots[k] = boot_f1(w, y, pred)
            preds[k] = pred
            for tag in ["model", "quantity", "unknown"]:
                g = np.array([tag in tags for tags in cohorts["pairs"]])
                slices.append([k, tag, rate(pred, g & y), rate(pred, g & ~y)])
            fixed = (pred == y) & (preds["E03"] != y)
            broken = (pred != y) & (preds["E03"] == y)
            changes.append(
                [
                    k,
                    interval(boots[k] - boots["E03"]),
                    interval(boots[k] - boots["Q"]) if k == "C" else "-",
                    *[f"{sum(fixed & g)}/{sum(broken & g)}" for g in [y, hard, easy]],
                    int(sum(pred & hard & (features[:, BASE + 1] > 0) & (features[:, Q] > 0))),
                ]
            )
    table(
        [
            "Head",
            "Cut",
            "Threshold",
            "TP/FP/FN/TN",
            "F1/AP",
            "Precision",
            "Recall",
            "Hard FPR",
            "Easy FPR",
            "Mix F1",
        ],
        rows,
    )
    table(["Head", "F1/AP gains", "Hard FP saved R85", "Pair vs E03"], screens)
    table(["Head", "Positive", "Hard", "Easy"], quant)
    table(
        ["Head", "F1 gain CI", "vs Q CI", "Positive +/-", "Hard +/-", "Easy +/-", "Mixed FP"],
        changes,
    )
    table(["Head", "Slice", "Recall", "FPR"], slices)


def replay_report(stages, cohorts):
    _, offers = development("validation")
    rows, slices = [], []
    for pct, hits in load("candidates.json").items():
        replay = build_replay(offers, absence_percent=int(pct))
        groups = []
        original = []
        for q, target in replay.truth:
            groups.append((q, target, [r[0] for r in hits[q]], len(original)))
            original.extend(r[3] for r in hits[q])
        scores = {"E03": original}
        for stage in stages:
            scores.update(stage["replay"][pct])
        top = {}
        absent = {}
        for k in sorted(
            scores, key=lambda name: ["E03", "A", "M", "Q", "MQ", "C", "D"].index(name)
        ):
            v = scores[k]
            require(len(v) == len(original), "candidate count")
            ranks = positions(groups, v)
            all_rows = ranks >= 0
            top[k] = (ranks == 1).astype(float)
            draws = np.random.default_rng(42).integers(len(ranks), size=(2000, len(ranks)))

            def gain(ref):
                return interval((top[k] - top[ref])[draws].mean(axis=1))

            absent[k] = np.array(
                [
                    min(skus, key=lambda a: (-v[start + skus.index(a)], a))
                    for q, target, skus, start in groups
                    if target is None
                ]
            )
            if pct == "20":
                require(sum(ranks > 0) == 399, "retrieval drift")
                if k == "E03":
                    require(
                        sum(ranks == 1) == 231 and sum((ranks > 0) & (ranks <= 3)) == 336,
                        "E03 drift",
                    )
                for tag, rivals in cohorts["rivals"].items():
                    wins = []
                    for q, target, skus, start in groups:
                        if q in rivals:
                            a = v[start + skus.index(target)] if target in skus else -np.inf
                            b = v[start + skus.index(rivals[q])]
                            wins.append(float(a > b) + 0.5 * (a == b))
                    slices.append(
                        [
                            k,
                            tag,
                            len(wins),
                            wins.count(1),
                            wins.count(0.5),
                            fmt([np.mean(wins)]),
                            rate(np.array(wins) == 1, np.ones(len(wins), bool)),
                        ]
                    )
            rr = np.divide(1.0, ranks, out=np.zeros(len(ranks)), where=ranks > 0)
            rows.append(
                [
                    pct,
                    k,
                    rate(ranks > 0, all_rows),
                    rate(ranks == 1, all_rows),
                    rate((ranks > 0) & (ranks <= 3), all_rows),
                    fmt([rr.mean()]),
                    gain("E03"),
                    gain("MQ") if k in ("C", "D") else "-",
                    gain("Q") if k in ("MQ", "C", "D") else "-",
                    rate(absent[k] != absent["E03"], np.ones(len(absent[k]), bool)),
                ]
            )
    print("## Fixed retrieval replay\n")
    table(
        [
            "Absent %",
            "Head",
            "Hit",
            "First",
            "Top 3",
            "MRR",
            "First gain CI",
            "vs MQ CI",
            "vs Q CI",
            "Absent first changed",
        ],
        rows,
    )
    table(["Head", "Rival", "N", "Won", "Tied", "Win rate", "Strict wins"], slices)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    verify()
    stages = []
    scores = {"E03": load("scores.json")}
    rows = []
    print("# P7 exploratory measurements\n")
    print(
        "See the [protocol and decisions](p7.md) for definitions. "
        "Intervals in brackets are Wilson 95% bounds. Gain columns show paired "
        "bootstrap 95% bounds. All results use development data.\n"
    )
    for name in ["logistic"] + (["challengers"] if args.all else []):
        stage = load(name + ".json")
        stages.append(stage)
        scores.update(stage["pair"])
        folds = load(name + "-folds.json")
        for k in folds[0]["replay"]["20"]:
            vals = [[r["replay"]["20"][k] for r in folds]]
            if k != "D":
                vals += [[r["pair"][k][i] for r in folds] for i in (0, 1)]
            rows.append(
                [
                    k,
                    *[fmt([np.mean(x), np.std(x, ddof=1)]) for x in vals],
                    *(["-", "-"] if k == "D" else []),
                ]
            )
    table(["Head", "Fold first mean/SD", "Fold best F1 mean/SD", "Fold AP mean/SD"], rows)
    cohorts = load("slices.json")
    pairs_report(scores, cohorts)
    replay_report(stages, cohorts)


if __name__ == "__main__":
    main()
