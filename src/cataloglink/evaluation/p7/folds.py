import random
import re
from collections import Counter, defaultdict
from itertools import combinations

from rapidfuzz.fuzz import ratio

from cataloglink.matching.normalize import normalize_product

from .seal import ROOT, check, development, load, require, save, sha256


def partition(offers):
    families = defaultdict(set)
    titles = []
    parent = {o.cluster_id: o.cluster_id for o in offers}

    def root(key):
        while parent[key] != key:
            key = parent[key]
        return key

    def merge(a, b):
        lo, hi = sorted((root(a), root(b)))
        parent[hi] = lo

    for o in offers:
        t = normalize_product(o.text)
        titles.append((re.sub(r"[\W_]", "", t.title), o.cluster_id))
        for code in t.codes:
            stem = re.sub(r"[^a-z0-9]", "", code)
            if len(stem) >= 5 and len(re.findall(r"\d", stem)) >= 2:
                families[stem].add(o.cluster_id)
    edges = []
    for (a, x), (b, y) in combinations(titles, 2):
        if x != y and ratio(a, b, score_cutoff=90) >= 90:
            merge(x, y)
            edges.append((x, y))
    for group in families.values():
        if 2 <= len(group) <= 10:
            for a, b in combinations(sorted(group), 2):
                merge(a, b)
                edges.append((a, b))
    components = defaultdict(list)
    for key in sorted(parent):
        components[root(key)].append(key)
    groups = list(components.values())
    random.Random(42).shuffle(groups)
    sizes = [0] * 5
    folds = {}
    for group in sorted(groups, key=len, reverse=True):
        i = sizes.index(min(sizes))
        sizes[i] += len(group)
        folds.update(dict.fromkeys(group, i))
    require(max(sizes) - min(sizes) <= 5, "imbalanced components")
    require(all(folds[a] == folds[b] for a, b in edges), "duplicate leakage")
    return folds, len(groups)


def split(pairs, folds, i):
    train, valid = [], []
    for p in pairs:
        left = folds[p.left.cluster_id] == i
        right = folds[p.right.cluster_id] == i
        if left == right:
            (valid if left else train).append(p)
    return train, valid


def profile(pairs):
    counts = Counter(
        "positive" if p.label else "hard" if p.hard_negative else "easy" for p in pairs
    )
    require(min(counts[k] for k in ("positive", "hard", "easy")) > 0, "missing class")
    return dict(counts)


def main():
    check()
    pairs, offers = development("train")
    folds, n = partition(offers)
    stats = []
    for i in range(5):
        train, valid = split(pairs, folds, i)

        def members(rows):
            return {o.cluster_id for p in rows for o in (p.left, p.right)}

        require(members(train).isdisjoint(members(valid)), "entity overlap")
        require(sum(p.label for p in train + valid) == 500, "crossing positive")
        stats.append(
            dict(
                fit=profile(train),
                held=profile(valid),
                excluded=len(pairs) - len(train) - len(valid),
            )
        )
    record = dict(folds=folds, components=n, stats=stats)
    if (ROOT / "folds.json").exists():
        require(record == load("folds.json"), "fold drift")
    else:
        save("folds.json", record)
    print(n, stats, sha256(ROOT / "folds.json"))


if __name__ == "__main__":
    main()
