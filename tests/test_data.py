from dataclasses import fields
from pathlib import Path

import pytest

from cataloglink.contracts import ProductText
from cataloglink.data.csv_feed import FeedTooLarge, InvalidFeed, read_catalog_csv, read_offers_csv
from cataloglink.data.wdc import AuditError, _pair_fields, read_development
from cataloglink.evaluation.replay import LabeledOffer, build_replay

FIXTURES = Path(__file__).parent / "fixtures"


def test_fictional_feeds_and_text_input_boundary():
    catalog = read_catalog_csv((FIXTURES / "catalog.csv").read_bytes())
    offers = read_offers_csv((FIXTURES / "offers.csv").read_bytes())
    assert [item.sku_id for item in catalog[:3]] == ["A128", "A256", "CASE"]
    assert offers[0].offer_id == "0001"
    assert offers[2].text.brand == ""
    assert offers[4].text.title.startswith("=")
    assert [field.name for field in fields(offers[0].text)] == ["title", "brand", "description"]
    record = read_offers_csv(b"source,offer_id,title,id,label,cluster_id\ns,1,Item,123,1,6\n")[0]
    assert record.text == ProductText("Item")


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"source,offer_id\ns,1\n", "missing columns"),
        (b"source,offer_id,title,title\ns,1,x,y\n", "duplicate columns"),
        (b"source,offer_id,title\ns,1,Alpha\ns,1,Beta\n", "duplicate key"),
        (b"source,offer_id,title\ns,1,  \n", "title is blank"),
        (b"source,offer_id,title\ns,1," + b"z" * 513, "title exceeds"),
        (b"source,offer_id,title\ns,1,\xff\n", "UTF-8"),
        (b'source,offer_id,title\ns,1,"unclosed\n', "malformed CSV"),
        (b"source,offer_id,title\ns,1,x,extra\n", "column count"),
    ],
)
def test_invalid_feeds_report_row_without_payload(data, reason):
    with pytest.raises(InvalidFeed, match=reason) as captured:
        read_offers_csv(data)
    assert captured.value.errors[0].row >= 1


def test_csv_distinguishes_same_id_across_sources_and_preserves_multiline():
    data = b'\xef\xbb\xbfsource,offer_id,title\ns,01,"Line one\nLine two"\nt,01,Other\n'
    offers = read_offers_csv(data)
    assert [offer.key for offer in offers] == [("s", "01"), ("t", "01")]
    assert offers[0].text.title == "Line one\nLine two"


def test_csv_caps_bytes_rows_and_description():
    with pytest.raises(FeedTooLarge):
        read_catalog_csv(b"x" * (25 * 1024 * 1024 + 1))
    data = "source,offer_id,title\n" + "".join(f"s,{index},Item\n" for index in range(1001))
    with pytest.raises(InvalidFeed, match="row 1002"):
        read_offers_csv(data.encode())
    header = b"sku_id,title,description\nS,Item,"
    with pytest.raises(InvalidFeed, match="description exceeds"):
        read_catalog_csv(header + b"x" * 4097)
    assert len(read_catalog_csv(header + b"x" * 4096)[0].text.description) == 4096


def test_replay_hash_and_absence_are_stable():
    offers = [
        LabeledOffer(f"{group}-{side}", str(group), ProductText(f"Fictional item {group}"))
        for group in range(5)
        for side in ("a", "b")
    ]
    replay = build_replay(offers, expected_clusters=5)
    assert replay.sha256 == build_replay(reversed(offers), expected_clusters=5).sha256
    assert len(replay.catalog) == 4
    assert len(replay.queries) == 5
    assert sum(sku is None for _, sku in replay.truth) == 1
    assert not {row.sku_id for row in replay.catalog} & {row.offer_id for row in replay.queries}
    with pytest.raises(ValueError, match="two-offer groups"):
        build_replay(offers[:-1], expected_clusters=5)
    with pytest.raises(ValueError, match="duplicate offer ID"):
        build_replay([*offers, offers[0]], expected_clusters=5)


def test_development_loader_refuses_test_without_touching_archive():
    with pytest.raises(ValueError, match="development access"):
        read_development(Path("nonexistent"), "test")


def test_wdc_pair_extracts_text_and_rejects_conflicting_label():
    record = {"label": 1, "pair_id": "1#2", "is_hard_negative": False}
    for suffix, offer_id in (("_left", 1), ("_right", 2)):
        for key, value in {
            "id": offer_id, "cluster_id": 99, "title": "Fictional gear",
            "brand": None, "description": "x" * 5000, "price": "1", "priceCurrency": "USD",
        }.items():
            record[key + suffix] = value
    assert _pair_fields(record)[2:] == (1, False)
    record["label"] = 0
    with pytest.raises(AuditError, match="cluster equality"):
        _pair_fields(record)
