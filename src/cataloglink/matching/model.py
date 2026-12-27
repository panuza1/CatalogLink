from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from rapidfuzz.fuzz import ratio
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from cataloglink.contracts import CatalogItem, ProductText
from cataloglink.matching.dense import DenseEncoder
from cataloglink.matching.normalize import Normalized, normalize_product

PREPROCESSING = "nfkc-units-v1"
FEATURES = (
    "sparse_cosine",
    "token_overlap",
    "character_ratio",
    "code_overlap",
    "brand_agreement",
    "brand_missing",
    "description_missing",
    "numeric_conflict",
    "accessory_conflict",
    "code_conflict",
    "exact_title",
)


def _overlap(left: frozenset[str], right: frozenset[str]) -> float:
    total = left | right
    return len(left & right) / len(total) if total else 0.0


def _disjoint(left: frozenset[str], right: frozenset[str]) -> bool:
    return bool(left and right) and left.isdisjoint(right)


def compare(left: Normalized, right: Normalized, sparse: float) -> tuple:
    capacity = _disjoint(left.capacities, right.capacities)
    pack = _disjoint(left.packs, right.packs)
    accessory = left.accessory != right.accessory
    code = _disjoint(left.codes, right.codes)
    same_brand = bool(left.brand and left.brand == right.brand)
    exact = left.title == right.title
    conflicts = tuple(
        name
        for name, present in (
            ("capacity", capacity),
            ("pack", pack),
            ("accessory", accessory),
            ("model_code", code),
        )
        if present
    )
    corroborated = bool(
        exact
        or same_brand
        or left.codes & right.codes
        or _overlap(left.tokens, right.tokens) >= 0.5
    )
    features = (
        sparse,
        _overlap(left.tokens, right.tokens),
        ratio(left.title, right.title) / 100,
        _overlap(left.codes, right.codes),
        float(same_brand),
        float(not left.brand or not right.brand),
        float(not left.description or not right.description),
        float(capacity or pack),
        float(accessory),
        float(code),
        float(exact),
    )
    return features, conflicts, corroborated


@dataclass(frozen=True, slots=True)
class Ranked:
    sku_id: str
    score: float
    sparse: float
    dense: float | None
    conflicts: tuple[str, ...]
    corroborated: bool


@dataclass(frozen=True, slots=True)
class TrainingPair:
    left: ProductText
    right: ProductText
    label: int


@dataclass(slots=True)
class Matcher:
    vectorizer: TfidfVectorizer
    scorer: LogisticRegression | None = None
    encoder: DenseEncoder | None = None

    @property
    def feature_names(self) -> tuple[str, ...]:
        return (*FEATURES, "dense_cosine") if self.encoder else FEATURES

    @classmethod
    def fit(
        cls, training: Sequence[TrainingPair], unique_train_text: Iterable[ProductText]
    ) -> "Matcher":
        vocabulary_input = sorted({normalize_product(text).lexical for text in unique_train_text})
        vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            dtype=np.float32,
            norm="l2",
            max_features=100_000,
        ).fit(vocabulary_input)
        matcher = cls(vectorizer)
        matcher.fit_scorer(training)
        return matcher

    def fit_scorer(self, training: Sequence[TrainingPair]) -> None:
        features = self.pair_features(training)
        self.scorer = LogisticRegression(random_state=42, max_iter=500).fit(
            features, [pair.label for pair in training]
        )

    def pair_features(self, pairs: Sequence[TrainingPair]) -> np.ndarray:
        left = [normalize_product(pair.left) for pair in pairs]
        right = [normalize_product(pair.right) for pair in pairs]
        sparse_left = self.vectorizer.transform([row.lexical for row in left])
        sparse_right = self.vectorizer.transform([row.lexical for row in right])
        similarities = np.asarray(sparse_left.multiply(sparse_right).sum(axis=1)).ravel()
        features = np.array(
            [
                compare(a, b, float(sim))[0]
                for a, b, sim in zip(left, right, similarities, strict=True)
            ]
        )
        if self.encoder is None:
            return features
        a = self.encoder.encode([row.semantic for row in left])
        b = self.encoder.encode([row.semantic for row in right])
        return np.column_stack((features, np.einsum("ij,ij->i", a, b)))

    def score_pairs(self, pairs: Sequence[TrainingPair], mode: str) -> np.ndarray:
        if mode == "exact":
            return np.array(
                [
                    float(normalize_product(pair.left).title == normalize_product(pair.right).title)
                    for pair in pairs
                ]
            )
        return self.scorer.predict_proba(self.pair_features(pairs))[:, 1]

    def index(
        self, items: Iterable[CatalogItem], *, encoder: DenseEncoder | None = None
    ) -> "CatalogIndex":
        return CatalogIndex(self, items, encoder=encoder or self.encoder)


class CatalogIndex:
    def __init__(
        self,
        matcher: Matcher,
        items: Iterable[CatalogItem],
        *,
        encoder: DenseEncoder | None = None,
        sparse_matrix: csr_matrix | None = None,
        dense_matrix: np.ndarray | None = None,
    ) -> None:
        self.matcher = matcher
        self.items = tuple(sorted(items, key=lambda item: item.sku_id))
        self.normalized = [normalize_product(item.text) for item in self.items]
        self.encoder = encoder
        self.dense_matrix = dense_matrix
        if dense_matrix is None and encoder:
            self.dense_matrix = encoder.encode([item.semantic for item in self.normalized])
        self.matrix = sparse_matrix
        if sparse_matrix is None and self.items:
            self.matrix = matcher.vectorizer.transform([item.lexical for item in self.normalized])
        self.exact: dict[str, list[int]] = defaultdict(list)
        for index, item in enumerate(self.normalized):
            self.exact[item.title].append(index)

    def _sparse(self, query: Normalized) -> dict[int, float]:
        if self.matrix is None:
            return {}
        row = self.matcher.vectorizer.transform([query.lexical])
        sims = (row @ self.matrix.T).tocsr()
        return dict(zip(sims.indices.tolist(), sims.data.tolist(), strict=True))

    def rank(self, text: ProductText, *, mode: str = "sparse", budget: int = 20) -> list[Ranked]:
        query = normalize_product(text)
        similarities = self._sparse(query) if mode != "exact" else {}
        dense = None
        if mode in ("dense", "union") or self.matcher.encoder is not None:
            if self.encoder is None or self.dense_matrix is None:
                raise ValueError("dense mode requires the pinned encoder")
            dense = self.dense_matrix @ self.encoder.encode([query.semantic])[0]
        if mode == "exact":
            candidates = self.exact.get(query.title, [])[:budget]
        elif mode in ("sparse", "dense", "union"):
            candidates = []
            if mode != "dense":
                candidates = sorted(
                    (i for i, value in similarities.items() if value > 0),
                    key=lambda i: (-similarities[i], i),
                )[:budget]
            if mode != "sparse":
                dense_ids = np.argsort(-dense, kind="stable")[:budget].tolist()
                candidates = list(dict.fromkeys((*candidates, *dense_ids)))
        else:
            raise ValueError("unknown retrieval mode")
        if not candidates:
            return []
        feature_rows, conflicts, evidence = zip(
            *(compare(query, self.normalized[i], similarities.get(i, 0.0)) for i in candidates),
            strict=True,
        )
        feature_array = np.asarray(feature_rows)
        if self.matcher.encoder is not None:
            feature_array = np.column_stack((feature_array, dense[candidates]))
        scores = (
            np.ones(len(candidates))
            if mode == "exact"
            else self.matcher.scorer.predict_proba(feature_array)[:, 1]
        )
        ranked = [
            Ranked(
                self.items[i].sku_id,
                float(score),
                similarities.get(i, 0.0),
                float(dense[i]) if dense is not None else None,
                conflict,
                known,
            )
            for i, score, conflict, known in zip(
                candidates, scores, conflicts, evidence, strict=True
            )
        ]
        return sorted(ranked, key=lambda row: (-row.score, row.sku_id))
