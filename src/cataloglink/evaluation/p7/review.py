"""Draw a private, shuffled panel. Reveal strata only after first-pass annotations."""

import random
from collections import Counter, defaultdict
from dataclasses import asdict

from cataloglink.evaluation.replay import build_replay

from .seal import check, development, load, require, save


def draw():
    check()
    pairs, offers = development("validation")
    texts = {o.offer_id: o.text for o in offers}
    rng = random.Random(42)
    strata = defaultdict(list)
    cutoff = load("seal.json")["pair"]["threshold"]
    for i, (p, s) in enumerate(zip(pairs, load("scores.json"), strict=True)):
        if p.label and s < cutoff:
            label = "fn"
        elif not p.label and p.hard_negative and s >= cutoff:
            label = "fp"
        else:
            continue
        strata[label].append((i, [p.left.offer_id, p.right.offer_id]))
    truth = dict(build_replay(offers).truth)
    for q, hits in load("candidates.json")["20"].items():
        target = truth[q]
        if target is None:
            continue
        order = [h[0] for h in sorted(hits, key=lambda h: (-h[3], h[0]))]
        rank = order.index(target) + 1 if target in order else 0
        label = "miss" if not rank else "correct" if rank == 1 else "near" if rank <= 3 else "deep"
        strata[label].append((q, [q, target, next(k for k in order if k != target)]))
    panel = []
    for label, n in dict(fp=40, fn=20, near=20, deep=20, miss=1).items():
        panel.extend(
            (label, i, ids) for i, ids in rng.sample(strata[label], min(n, len(strata[label])))
        )
    controls = strata["correct"].copy()
    rng.shuffle(controls)
    for _, _, ids in rng.sample(panel[60:], 20):
        ref = texts[ids[0]]

        def distance(row):
            t = texts[row[0]]
            return bool(ref.brand) != bool(t.brand), abs(len(ref.title) - len(t.title))

        q, keys = min(controls, key=distance)
        controls.remove((q, keys))
        panel.append(("correct", q, keys))
    rng.shuffle(panel)
    blind = []
    for _, _, ids in panel:
        options = ids[1:]
        rng.shuffle(options)
        blind.append([asdict(texts[k]) for k in [ids[0], *options]])
    save("blind.json", blind)
    save("key.json", panel)
    print({k: len(v) for k, v in strata.items()})


def summarize():
    labels = load("annotations.json")
    panel = load("key.json")
    require(len(labels) == len(panel), "incomplete review")
    counts = defaultdict(Counter)
    sources = defaultdict(set)
    for tags, (group, _, ids) in zip(labels, panel, strict=True):
        counts[group].update(tags)
        if group != "correct":
            for tag in tags:
                sources[tag].add(tuple(sorted(ids[:2])))
    print(dict(counts), {k: len(v) for k, v in sources.items()})
    print("unique offers", len({k for _, _, ids in panel for k in ids}))


if __name__ == "__main__":
    draw()


def reveal():
    from cataloglink.matching.model import compare
    from cataloglink.matching.normalize import normalize_product

    from .seal import BUNDLE

    check()
    _, offers = development("validation")
    texts = {o.offer_id: normalize_product(o.text) for o in offers}
    hits = load("candidates.json")["20"]
    scores = load("scores.json")
    cutoff = load("seal.json")["pair"]["threshold"]
    import json

    bundle = json.loads(BUNDLE.read_bytes())
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer

    from .seal import ROOT

    encoder = np.load(ROOT / "validation.npy", allow_pickle=False)
    vectorizer = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), dtype=np.float32, vocabulary=bundle["vocabulary"]
    )
    vectorizer.idf_ = np.array(bundle["idf"], dtype=np.float32)
    sparse = vectorizer.transform([row.lexical for row in texts.values()])
    positions = {key: i for i, key in enumerate(texts)}
    results = []
    for tags, (group, key, ids) in zip(load("annotations.json"), load("key.json"), strict=True):
        left = ids[0]
        comparisons = []
        for right in ids[1:]:
            i, j = positions[left], positions[right]
            sim = float(sparse[i].multiply(sparse[j]).sum())
            values, conflicts, _ = compare(texts[left], texts[right], sim)
            features = (*values, float(encoder[i] @ encoder[j]))
            contributions = np.array(features) * bundle["weights"]
            score = float(1 / (1 + np.exp(-contributions.sum() - bundle["intercept"])))
            comparisons.append(dict(conflicts=conflicts, score=score, terms=contributions.tolist()))
        gap = (
            scores[key] - cutoff
            if len(ids) == 2
            else comparisons[0]["score"] - comparisons[1]["score"]
        )
        results.append(
            dict(
                group=group,
                tags=tags,
                field="title",
                comparisons=comparisons,
                gap=gap,
                retrieved=len(ids) == 2 or any(h[0] == ids[1] for h in hits[key]),
            )
        )
    save("review.json", results)
    summarize()
