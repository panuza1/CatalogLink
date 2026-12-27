"""Local vectorizer per fitting partition and fixed, score-independent replay."""

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from cataloglink.evaluation.replay import build_replay
from cataloglink.matching.model import FEATURES, compare
from cataloglink.matching.normalize import normalize_product

from .features import MODEL_WIDTH, extra
from .seal import require

BASE = len(FEATURES) + 1
Q = BASE + MODEL_WIDTH


def select(x, name):
    if name == "A":
        return x[:, :BASE]
    if name == "M":
        return x[:, :Q]
    if name == "Q":
        return np.column_stack([x[:, :BASE], x[:, Q:]])
    require(name == "MQ", "unknown family")
    return x


def vocabulary(offers):
    return TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), dtype=np.float32, norm="l2", max_features=100000
    ).fit(sorted({normalize_product(o.text).lexical for o in offers}))


def row(a, b, s, d):
    return (*compare(a, b, float(s))[0], d, *extra(a.title, b.title))


class Index:
    def __init__(self, offers, vectorizer, vectors):
        self.offers = offers
        self.ids = {o.offer_id: i for i, o in enumerate(offers)}
        self.norm = [normalize_product(o.text) for o in offers]
        self.sparse = vectorizer.transform([o.lexical for o in self.norm])
        self.dense = vectors

    def direct(self, links):
        a, b = np.array([(self.ids[i], self.ids[j]) for i, j in links]).T
        # Match the index's sequential float32 accumulation, including term order.
        products = self.sparse[a].multiply(self.sparse[b])
        s = products @ np.ones(products.shape[1], dtype=np.float32)
        d = np.einsum("ij,ij->i", self.dense[a], self.dense[b])
        return np.array(
            [row(self.norm[i], self.norm[j], v, w) for i, j, v, w in zip(a, b, s, d, strict=True)],
            dtype=float,
        )

    def pairs(self, pairs):
        return self.direct([(p.left.offer_id, p.right.offer_id) for p in pairs])

    def candidates(self, replay):
        keys = sorted(item.sku_id for item in replay.catalog)
        c = [self.ids[k] for k in keys]
        q = [self.ids[k] for k, _ in replay.truth]
        sparse = (self.sparse[q] @ self.sparse[c].T).toarray()
        dense = self.dense[q] @ self.dense[c].T
        result = {}
        for (key, _), s, d in zip(replay.truth, sparse, dense, strict=True):
            ids = {i for i in np.argsort(-s, kind="stable")[:20] if s[i] > 0}
            ids.update(np.argsort(-d, kind="stable")[:20])
            order = sorted(ids, key=lambda i: (-max(s[i], d[i]), keys[i]))
            result[key] = [[keys[i], float(s[i]), float(d[i])] for i in order]
        return result

    def replay(self, rate=20, frozen=None):
        r = build_replay(self.offers, absence_percent=rate, expected_clusters=len(self.offers) // 2)
        hits = self.candidates(r) if frozen is None else frozen
        require(hits.keys() == dict(r.truth).keys(), "query mismatch")
        links = []
        features = []
        groups = []
        original = []
        for q, target in r.truth:
            start = len(links)
            for sku, s, d, *score in hits[q]:
                links.append((q, sku))
                features.append(row(self.norm[self.ids[q]], self.norm[self.ids[sku]], s, d))
                original.extend(score)
            skus = [h[0] for h in hits[q]]
            require(len(skus) == len(set(skus)), "duplicate candidates")
            groups.append((q, target, skus, start))
        matrix = np.asarray(features, dtype=float)
        for start in range(0, len(links), 1000):
            diff = self.direct(links[start : start + 1000]) - matrix[start : start + 1000]
            require(np.abs(diff).max() <= 1e-6, "index parity drift " + str(np.abs(diff).max()))
        return groups, matrix, original, hits
