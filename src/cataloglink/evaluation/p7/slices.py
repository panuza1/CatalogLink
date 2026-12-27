"""Fixed title-evidence cohorts independent of predicted scores."""

import re
from functools import lru_cache

from cataloglink.evaluation.replay import build_replay
from cataloglink.matching.normalize import normalize

from .seal import ROOT, check, development, load, require, save, sha256


@lru_cache(maxsize=3000)
def attributes(title):
    title = normalize(title)
    words = set(re.findall(r"[a-z]{4,}", title)) - {
        "with",
        "from",
        "black",
        "white",
        "inch",
        "series",
        "pack",
        "card",
        "drive",
        "hard",
        "memory",
        "wireless",
        "sata",
    }
    measurements = re.findall(
        r"\d+(?:[.,]\d+)?\s*(?:gb|tb|mb|mhz|ghz|oz|mm|inch|ml|cm|ch|va|mp|w|go|to|gddr|[\"'])",
        title,
    )
    models = re.findall(r"\b(?:[a-z]+[-.]?\d+[a-z0-9.-]*|\d+[a-z]+|\d{3,})\b", title)
    return words, bool(models), bool(measurements)


def cohort(a, b):
    left, m, q = attributes(a.title)
    right, n, r = attributes(b.title)
    if not left & right:
        return ["unknown"]
    tags = []
    if m and n:
        tags.append("model")
    if q and r:
        tags.append("quantity")
    return tags or ["unknown"]


def lock():
    check()
    pairs, offers = development("validation")
    texts = {o.offer_id: o.text for o in offers}
    truth = dict(build_replay(offers).truth)
    pair_tags = [cohort(p.left.text, p.right.text) for p in pairs]
    rivals = {}
    for q, hits in load("candidates.json")["20"].items():
        target = truth[q]
        if target is None:
            continue
        for sku, *_ in hits:
            if sku == target:
                continue
            for tag in cohort(texts[q], texts[sku]):
                rivals.setdefault(tag, {}).setdefault(q, sku)
    data = dict(pairs=pair_tags, rivals=rivals)
    if (ROOT / "slices.json").exists():
        require(load("slices.json") == data, "slice drift")
    else:
        save("slices.json", data)
    print(sha256(ROOT / "slices.json"))
    for tag, rows in rivals.items():
        print(
            tag,
            len(rows),
            [
                sum(
                    tag in tags and p.label == label
                    for tags, p in zip(pair_tags, pairs, strict=True)
                )
                for label in (1, 0)
            ],
        )


if __name__ == "__main__":
    lock()
