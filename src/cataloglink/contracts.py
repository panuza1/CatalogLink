from dataclasses import dataclass

MAX_CATALOG_ROWS = 10_000
MAX_OFFER_ROWS = 1_000
MAX_CSV_BYTES = 25 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class ProductText:
    title: str
    brand: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("title is blank")


@dataclass(frozen=True, slots=True)
class CatalogItem:
    sku_id: str
    text: ProductText

    def __post_init__(self) -> None:
        if not self.sku_id.strip():
            raise ValueError("sku_id is blank")


@dataclass(frozen=True, slots=True)
class Offer:
    source: str
    offer_id: str
    text: ProductText

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("source is blank")
        if not self.offer_id.strip():
            raise ValueError("offer_id is blank")

    @property
    def key(self) -> tuple[str, str]:
        return self.source, self.offer_id
