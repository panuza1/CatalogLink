import numpy as np
import pytest

from cataloglink.contracts import CatalogItem, ProductText
from cataloglink.evaluation.metrics import (
    QueryResult,
    binary_threshold,
    pair_metrics,
    replay_metrics,
)
from cataloglink.matching.bundle import read_bundle, write_bundle
from cataloglink.matching.model import Matcher, Ranked, TrainingPair, compare
from cataloglink.matching.normalize import normalize, normalize_product
from cataloglink.matching.policy import Policy


def test_normalization_preserves_variants_and_accessory_context():
    text = "  Aster Ｘ4-Pro 002 2.5L 256GB 2-pack "
    assert normalize(text) == "aster x4-pro 002 2.5 l 256 gb 2-pack"
    assert normalize(normalize(text)) == normalize(text)
    a = normalize_product(ProductText("Aster X4 256GB"))
    b = normalize_product(ProductText("Aster X4 128GB"))
    assert compare(a, b, 0.5) == compare(b, a, 0.5)
    assert compare(a, b, 0.5)[1] == ("capacity",)
    case = normalize_product(ProductText("Case for Aster X4 128GB"))
    assert compare(a, case, 0.5)[1] == ("accessory",)


def row(sku, score, conflicts=(), evidence=True):
    return Ranked(sku, score, 0.5, None, conflicts, evidence)


def test_policy_boundaries():
    policy = Policy(0.9, 0.05, 0.3)
    assert policy.decide([row("A", 0.9), row("B", 0.85)])[0] == "suggested"
    assert policy.decide([row("A", 0.9), row("B", 0.86)])[0] == "review"
    assert policy.decide([row("A", 0.29), row("B", 0.20)])[0] == "possible_new"
    assert policy.decide([row("A", 0.3), row("B", 0.20)])[0] == "review"
    assert policy.decide([row("A", 0.99, ("capacity",)), row("B", 0.1)])[0] == "review"
    assert policy.decide([row("A", 0.99, evidence=False), row("B", 0.1)])[0] == "review"
    assert policy.decide([row("A", 0.99)])[0] == "review"
    assert Policy(0.9, 0.0, 0.3).decide([row("A", 0.95), row("B", 0.95)])[0] == "review"


def test_metrics_against_hand_counts():
    scores = np.array([0.9, 0.85, 0.6, 0.1])
    labels = [1, 0, 1, 0]
    assert binary_threshold(labels, scores) == 0.6
    report = pair_metrics(labels, scores, [False, True, False, True], 0.6)
    assert report["confusion"] == {"tp": 2, "fp": 1, "fn": 0, "tn": 1}
    assert report["f1"] == 0.8
    assert report["hard_negative_false_positives"]["value"] == 0.5

    results = [
        QueryResult("q1", "A", [row("A", 0.95), row("B", 0.6)], True, 10),
        QueryResult("q2", "A", [row("B", 0.85), row("A", 0.80)], False, 12),
        QueryResult("q3", "A", [], False, 12),
        QueryResult("q4", None, [row("A", 0.92), row("B", 0.30)], False, 12),
    ]
    report = replay_metrics(results, Policy(0.9, 0.1, 0.2))
    assert report["candidate_recall"]["value"] == pytest.approx(2 / 3)
    assert report["top1"]["value"] == pytest.approx(1 / 3)
    assert report["top3"]["value"] == pytest.approx(2 / 3)
    assert report["mrr"] == 0.5
    assert report["suggestion_precision"]["value"] == 0.5
    assert report["coverage"]["value"] == 0.5
    assert report["absent_false_suggestions"]["value"] == 1.0
    assert report["answerable_possible_new"]["value"] == pytest.approx(1 / 3)
    assert report["retrieval_misses"] == report["ranking_misses"] == 1


def test_retrieval_has_stable_ties_and_no_empty_false_hits():
    a = ProductText("Aster X4 256GB", "Aster")
    b = ProductText("Orion bowl", "Orion")
    matcher = Matcher.fit(
        [TrainingPair(a, a, 1), TrainingPair(a, b, 0)],
        [a, b],
    )
    index = matcher.index([CatalogItem("2", a), CatalogItem("1", a), CatalogItem("3", b)])
    assert [r.sku_id for r in index.rank(a, mode="exact")] == ["1", "2"]
    assert [r.sku_id for r in index.rank(a)][:2] == ["1", "2"]
    assert index.rank(ProductText("🪐")) == []


def test_bundle_roundtrip_preserves_scores_and_checks_digest(tmp_path):
    a = ProductText("Aster X4 256GB", "Aster")
    b = ProductText("Orion bowl", "Orion")
    pairs = [TrainingPair(a, a, 1), TrainingPair(a, b, 0)]
    matcher = Matcher.fit(pairs, [a, b])
    path = tmp_path / "bundle.json"
    policy = Policy(None, 0.0, 0.2)
    checksum = write_bundle(path, matcher, policy, "sparse", 0.5, {"study_id": "fictional"})
    loaded = read_bundle(path, checksum)
    assert loaded.policy == policy
    assert loaded.matcher.score_pairs(pairs, "sparse") == pytest.approx(
        matcher.score_pairs(pairs, "sparse"), abs=1e-7
    )
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="checksum mismatch"):
        read_bundle(path, checksum)
