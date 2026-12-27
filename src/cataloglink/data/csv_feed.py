import csv
import io
from dataclasses import dataclass
from typing import TypeVar

from cataloglink.contracts import (
    MAX_CATALOG_ROWS,
    MAX_CSV_BYTES,
    MAX_OFFER_ROWS,
    CatalogItem,
    Offer,
    ProductText,
)


@dataclass(frozen=True, slots=True)
class RowError:
    row: int
    reason: str


class InvalidFeed(ValueError):
    def __init__(self, errors: list[RowError]) -> None:
        self.errors = tuple(errors)
        super().__init__("\n".join(f"row {error.row}: {error.reason}" for error in errors))


class FeedTooLarge(InvalidFeed):
    """The byte limit was exceeded before parsing."""


def read_catalog_csv(payload: bytes) -> list[CatalogItem]:
    return _read_csv(payload, ("sku_id",), MAX_CATALOG_ROWS, CatalogItem)


def read_offers_csv(payload: bytes) -> list[Offer]:
    return _read_csv(payload, ("source", "offer_id"), MAX_OFFER_ROWS, Offer)


Record = TypeVar("Record", CatalogItem, Offer)


def _read_csv(
    payload: bytes, key_columns: tuple[str, ...], row_limit: int, record_type: type[Record]
) -> list[Record]:
    if len(payload) > MAX_CSV_BYTES:
        raise FeedTooLarge([RowError(1, "file exceeds 25 MiB")])
    try:
        csv_text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        row = payload.count(b"\n", 0, exc.start) + 1
        raise InvalidFeed([RowError(row, "file must be UTF-8")]) from exc

    reader = csv.reader(io.StringIO(csv_text, newline=""), strict=True)
    records = []
    errors = []
    seen = set()
    try:
        header = next(reader, [])
        if len(header) != len(set(header)):
            raise InvalidFeed([RowError(1, "duplicate columns")])
        missing = sorted(set((*key_columns, "title")) - set(header))
        if missing:
            raise InvalidFeed([RowError(1, f"missing columns: {', '.join(missing)}")])

        for index in range(row_limit + 1):
            row = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if index == row_limit:
                errors.append(RowError(row, f"file exceeds {row_limit} data rows"))
                break
            if len(values) != len(header):
                errors.append(RowError(row, "column count does not match header"))
                continue
            fields = dict(zip(header, values, strict=True))
            key = tuple(fields[column] for column in key_columns)
            try:
                if len(fields["title"]) > 512:
                    raise ValueError("title exceeds 512 characters")
                if len(fields.get("description", "")) > 4096:
                    raise ValueError("description exceeds 4096 characters")
                record = record_type(
                    *key,
                    ProductText(
                        fields["title"], fields.get("brand", ""), fields.get("description", "")
                    ),
                )
                if key in seen:
                    raise ValueError("duplicate key")
                if any("\0" in value for value in values):
                    raise ValueError("NUL character in CSV")
            except ValueError as exc:
                errors.append(RowError(row, str(exc)))
            else:
                seen.add(key)
                records.append(record)
    except csv.Error:
        errors.append(RowError(max(reader.line_num, 1), "malformed CSV record"))
    if errors:
        raise InvalidFeed(errors)
    if not records:
        raise InvalidFeed([RowError(2, "file contains no data rows")])
    return records
