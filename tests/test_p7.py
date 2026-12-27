import pytest

from cataloglink.evaluation.p7.seal import development, retrieval_order
from cataloglink.matching.model import Ranked


@pytest.mark.parametrize("split", ["test", "100un_gs", "valid_large", "../validation"])
def test_reject_before_open(split, monkeypatch):
    def forbidden(*args):
        pytest.fail("opened archive")

    monkeypatch.setattr("cataloglink.evaluation.p7.seal.ZipFile", forbidden)
    with pytest.raises(ValueError, match="development members"):
        development(split)


def test_order_ignores_predictions():
    hits = [Ranked(key, score, 0.6, 0.7, (), True) for key, score in [("b", 1), ("a", 0)]]
    assert [h.sku_id for h in retrieval_order(hits)] == ["a", "b"]


def test_family_and_crossing_negatives():
    from cataloglink.contracts import ProductText
    from cataloglink.data.wdc import LabeledPair
    from cataloglink.evaluation.p7.folds import partition, split
    from cataloglink.evaluation.replay import LabeledOffer

    rows = [
        LabeledOffer(str(i), str(i), ProductText(title))
        for i, title in enumerate(
            ["Blue X407Z", "Green X407Z", "A very different bowl", "A very different bowl!"]
        )
    ]
    folds, _ = partition(rows)
    assert folds["0"] == folds["1"] != folds["2"] == folds["3"]
    assert split([LabeledPair(rows[0], rows[2], 0, True)], folds, folds["0"]) == ([], [])


@pytest.mark.parametrize(
    "left,right,index,expected",
    [
        ("X4", "X4 Pro", 4, True),
        ("X4 pro", "X4 PRO", 4, False),
        ("X4 lite", "X4 pro", 3, True),
        ("X4", "X4 pro", 3, False),
        ("T-001", "T-01", 1, True),
        ("T-001", "T001", 1, True),
        ("T-001", "t-001", 0, True),
        ("T-001", "unknown", 1, False),
        ("X4 A100", "X4 A100B", 2, True),
        ("8GB RAM 128GB", "8 GB RAM 256 GB", 9, True),
        ("8GB RAM 128GB", "8 GB RAM 128 GB", 9, False),
        ("8GB RAM", "128GB SSD", 9, False),
        ("case for X4 32GB", "X4 64GB", 9, False),
        ("case for X4 32GB", "case for X4 64GB", 9, True),
        ("1 cm", "10 mm", 9, False),
        ("1 cm", "11 mm", 9, True),
        ("pack of 2", "2-pack", 8, True),
        ("pack of 2", "3-pack", 9, True),
        ("16 GB", "unknown", 9, False),
    ],
)
def test_variant(left, right, index, expected):
    from cataloglink.evaluation.p7.features import extra

    assert extra(left, right) == extra(right, left)
    assert extra(left, right)[index] is expected


def test_replay_parity_and_ties():
    import numpy as np

    from cataloglink.contracts import ProductText
    from cataloglink.evaluation.p7.matrix import Index, vocabulary
    from cataloglink.evaluation.p7.sweep import positions
    from cataloglink.evaluation.replay import LabeledOffer

    items = [LabeledOffer(str(i), str(i // 2), ProductText("X4 32GB")) for i in range(6)]
    idx = Index(items, vocabulary(items), np.ones((6, 1)))
    groups, x, _, hits = idx.replay(rate=0)
    assert np.array_equal(idx.replay(rate=0, frozen=hits)[1], x)
    assert sorted(positions(groups, np.ones(len(x)))) == [1, 2, 3]
    assert positions([("q", "a", ["b", "a"], 0)], [1, 1]).tolist() == [1]


def test_weighted_bootstrap():
    import numpy as np

    from cataloglink.evaluation.p7.report import boot_f1

    w = np.array([[1, 2, 0], [2, 0, 1]])
    assert np.allclose(
        boot_f1(w, np.array([True, False, True]), np.array([True, True, False])), [0.5, 0.8]
    )


def test_pairwise_weights_and_misses():
    import numpy as np

    from cataloglink.evaluation.p7.challengers import differences

    groups = [
        ("a", "x", ["z", "y", "x", "w"], 0),
        ("b", "y", ["z", "y"], 4),
        ("c", None, ["z"], 6),
        ("d", "w", ["x"], 7),
        ("e", "w", ["w"], 8),
    ]
    x, y, w, stats = differences(groups, np.arange(9).reshape(-1, 1))
    assert x.ravel().tolist() == [2, -2, 1, -1, 1, -1]
    assert y.tolist() == [1, 0] * 3
    assert w.tolist() == [0.25] * 4 + [0.5] * 2
    assert stats == dict(absent=1, miss=1, no_rival=1, used=2, comparisons=3)


def test_endpoint_weights():
    from types import SimpleNamespace

    import numpy as np

    from cataloglink.evaluation.p7.report import weights

    a, b = [SimpleNamespace(cluster_id=i) for i in range(2)]
    w = weights(
        [SimpleNamespace(left=left, right=right) for left, right in [(a, a), (a, b), (b, b)]]
    )
    assert w.shape == (2000, 3)
    assert np.all(w[:, 0] + w[:, 2] == 2)
    assert np.all(w[:, 1] == w[:, 0] * w[:, 2])


def test_gate_before_rounding():
    from cataloglink.evaluation.p7.report import pair_pass

    assert not pair_pass(0.029129, 0.035, 68, 0.00344)
    assert not pair_pass(0.03, 0, 50, 0)
    assert pair_pass(0.03, 0, 50, 0.001)
