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
