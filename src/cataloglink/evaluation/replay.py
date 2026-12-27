import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from cataloglink.contracts import CatalogItem, Offer, ProductText


@dataclass(frozen=True, slots=True)
class LabeledOffer:
    offer_id: str
    cluster_id: str
    text: ProductText


@dataclass(frozen=True, slots=True)
class Replay:
    catalog: tuple[CatalogItem, ...]
    queries: tuple[Offer, ...]
    truth: tuple[tuple[str, str | None], ...]
    manifest: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.manifest).hexdigest()


def _order(seed: int, value: str) -> tuple[bytes, str]:
    return hashlib.sha256(f"{seed}:{value}".encode()).digest(), value


def build_replay(
    offers: Iterable[LabeledOffer],
    *,
    absence_percent: int = 20,
    seed: int = 42,
    expected_clusters: int = 500,
) -> Replay:
    if not 0 <= absence_percent <= 100 or expected_clusters < 1:
        raise ValueError("invalid replay configuration")
    groups: dict[str, list[LabeledOffer]] = defaultdict(list)
    seen: set[str] = set()
    for offer in offers:
        if offer.offer_id in seen:
            raise ValueError("duplicate offer ID")
        seen.add(offer.offer_id)
        groups[offer.cluster_id].append(offer)
    group_sizes = Counter(len(group) for group in groups.values())
    if group_sizes != {2: expected_clusters}:
        observed = dict(sorted(group_sizes.items()))
        raise ValueError(
            f"expected {expected_clusters} two-offer groups, found {observed}"
        )

    ordered_clusters = sorted(groups, key=lambda cluster: _order(seed, cluster))
    absent = set(ordered_clusters[: len(groups) * absence_percent // 100])
    catalog = []
    queries = []
    truth = []
    assignments = []
    for cluster, group in sorted(groups.items()):
        item, query = sorted(group, key=lambda offer: _order(seed, offer.offer_id))
        sku = None if cluster in absent else item.offer_id
        if sku is not None:
            catalog.append(CatalogItem(sku, item.text))
        queries.append(Offer("replay", query.offer_id, query.text))
        truth.append((query.offer_id, sku))
        assignments.append([cluster, item.offer_id, query.offer_id, sku])

    manifest = json.dumps(
        {"seed": seed, "absence_percent": absence_percent, "assignments": assignments},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return Replay(tuple(catalog), tuple(queries), tuple(truth), manifest)
