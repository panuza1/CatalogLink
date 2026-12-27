import gzip
import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

from cataloglink.contracts import ProductText
from cataloglink.evaluation.replay import LabeledOffer

SOURCE_ROOT = "https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/wdc-products"
VARIANT = "80% corner cases / small development / 100% unseen test"
SPLITS = {
    "train": ("000un_train_small", 2500),
    "validation": ("000un_valid_small", 2500),
    "test": ("100un_gs", 4500),
}
OFFER_FIELDS = ("id", "cluster_id", "title", "brand", "description", "price", "priceCurrency")


class AuditError(ValueError):
    """A benchmark invariant failed."""


@dataclass(frozen=True, slots=True)
class LabeledPair:
    left: LabeledOffer
    right: LabeledOffer
    label: int
    hard_negative: bool


def _name(split: str, *, multi: bool = False) -> str:
    prefix = "wdcproductsmulti" if multi else "wdcproducts"
    return f"{prefix}80cc20rnd{SPLITS[split][0]}.json.gz"


def _records(blob: bytes) -> Iterator[dict]:
    for line in gzip.decompress(blob).split(b"\n"):
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict):
                raise AuditError("JSONL row must be an object")
            yield row


def _offer(row: dict, suffix: str = "") -> tuple:
    raw = tuple(row[field + suffix] for field in OFFER_FIELDS)
    offer_id, cluster_id, title, brand, description, price, currency = raw
    if (
        type(offer_id) is not int
        or type(cluster_id) is not int
        or not isinstance(title, str)
        or not title.strip()
        or any(value is not None and not isinstance(value, str)
               for value in (brand, description, price, currency))
    ):
        raise AuditError("invalid offer schema")
    return raw


def _labeled(raw: tuple) -> LabeledOffer:
    offer_id, cluster_id, title, brand, description, _, _ = raw
    text = ProductText(title, brand or "", description or "")
    return LabeledOffer(str(offer_id), str(cluster_id), text)


def _pair_fields(row: dict) -> tuple[tuple, tuple, int, bool]:
    left, right = _offer(row, "_left"), _offer(row, "_right")
    label = row["label"]
    hard_negative = row["is_hard_negative"]
    if type(label) is not int or label not in (0, 1) or type(hard_negative) is not bool:
        raise AuditError("invalid pair schema")
    if left[0] == right[0] or row["pair_id"] != f"{left[0]}#{right[0]}":
        raise AuditError("invalid pair identity")
    if label != int(left[1] == right[1]):
        raise AuditError("pair label disagrees with cluster equality")
    return left, right, label, hard_negative


def read_development(
    archive: Path, split: str
) -> tuple[list[LabeledPair], list[LabeledOffer]]:
    if split not in ("train", "validation"):
        raise ValueError("development access is limited to train and validation")
    with ZipFile(archive) as data:
        pairs, offers, _ = _read_pairs(data.read(_name(split)), SPLITS[split][1])
    return pairs, [_labeled(raw) for raw in offers.values()]


def _read_pairs(blob: bytes, count: int) -> tuple[list[LabeledPair], dict[int, tuple], dict]:
    pairs, offers, labels, pair_keys = [], {}, Counter(), set()
    schema: dict[str, Counter] = {}
    for row in _records(blob):
        _update_schema(schema, row)
        left, right, label, hard_negative = _pair_fields(row)
        key = tuple(sorted((left[0], right[0])))
        if key in pair_keys:
            raise AuditError("duplicate unordered pair")
        pair_keys.add(key)
        for raw in (left, right):
            if offers.setdefault(raw[0], raw) != raw:
                raise AuditError("offer text or metadata changes within a split")
        labels[label] += 1
        pairs.append(LabeledPair(_labeled(left), _labeled(right), label, hard_negative))
    if labels != {0: count - 500, 1: 500}:
        raise AuditError("pair or positive count disagrees with the approved variant")
    return pairs, offers, {"schema": _schema_report(schema), "positive_pairs": labels[1]}


def _read_multi(blob: bytes, *, test: bool) -> tuple[dict[int, tuple], dict]:
    offers = {}
    schema: dict[str, Counter] = {}
    for row in _records(blob):
        _update_schema(schema, row)
        raw = _offer(row)
        if raw[0] in offers:
            raise AuditError("duplicate multi-class offer")
        if type(row["label"]) is not int or row["label"] != raw[1] or row["unseen"] is not test:
            raise AuditError("invalid multi-class label or unseen flag")
        offers[raw[0]] = raw
    return offers, _schema_report(schema)


def _update_schema(schema: dict[str, Counter], row: dict) -> None:
    for key, value in row.items():
        schema.setdefault(key, Counter())[type(value).__name__] += 1


def _schema_report(schema: dict[str, Counter]) -> dict:
    return {key: dict(counts) for key, counts in schema.items()}


def _archive(path: Path, official_name: str) -> dict:
    with path.open("rb") as source:
        return {
            "url": f"{SOURCE_ROOT}/{official_name}",
            "bytes": path.stat().st_size,
            "sha256": hashlib.file_digest(source, "sha256").hexdigest(),
        }


def _member(name: str, blob: bytes) -> dict:
    return {"name": name, "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)}


def _profile(offers: dict[int, tuple]) -> tuple[set[int], dict]:
    clusters = Counter(raw[1] for raw in offers.values())
    distribution = Counter(clusters.values())
    if distribution != {2: 500}:
        raise AuditError(f"expected 500 two-offer groups, found {dict(distribution)}")
    text_counts = Counter(raw[2:5] for raw in offers.values())
    missing = {
        key: sum(raw[index] is None or not raw[index].strip() for raw in offers.values())
        for index, key in enumerate(OFFER_FIELDS[2:], 2)
    }
    return set(clusters), {
        "offers": len(offers),
        "group_sizes": dict(distribution),
        "missing": missing,
        "identical_text_groups": sum(count > 1 for count in text_counts.values()),
        "description_over_csv_limit": sum(len(raw[4] or "") > 4096 for raw in offers.values()),
    }


def audit(pair_archive: Path, multi_archive: Path, retrieved_on: str) -> dict:
    result = {
        "variant": VARIANT,
        "retrieved_on": retrieved_on,
        "rights": "Local research benchmark only. Keep archives and derivatives private.",
        "archives": {
            "pair": _archive(pair_archive, "80pair.zip"),
            "multi": _archive(multi_archive, "80multi.zip"),
        },
        "splits": {},
    }
    ids, clusters = {}, {}
    with ZipFile(pair_archive) as pair_zip, ZipFile(multi_archive) as multi_zip:
        for split, (_, count) in SPLITS.items():
            try:
                pair_name, multi_name = _name(split), _name(split, multi=True)
                pair_blob, multi_blob = pair_zip.read(pair_name), multi_zip.read(multi_name)
                _, pair_offers, pair_stats = _read_pairs(pair_blob, count)
                multi_offers, multi_schema = _read_multi(multi_blob, test=split == "test")
                if pair_offers != multi_offers:
                    raise AuditError("pairwise and multi-class offers differ")
                ids[split] = set(pair_offers)
                clusters[split], profile = _profile(pair_offers)
            except (AuditError, KeyError, ValueError) as exc:
                reason = str(exc) if isinstance(exc, AuditError) else type(exc).__name__
                raise AuditError(f"{split}: {reason}") from None
            result["splits"][split] = {
                "pair": {**_member(pair_name, pair_blob), "rows": count, **pair_stats},
                "multi": {**_member(multi_name, multi_blob), "schema": multi_schema},
                **profile,
            }
    if ids["train"] & ids["validation"] or ids["test"] & (ids["train"] | ids["validation"]):
        raise AuditError("offer ID crosses splits")
    if clusters["test"] & (clusters["train"] | clusters["validation"]):
        raise AuditError("test cluster appears in development")
    result["train_validation_cluster_reuse"] = len(clusters["train"] & clusters["validation"])
    result["cross_split_offer_ids"] = 0
    result["test_cluster_overlap"] = 0
    return result
