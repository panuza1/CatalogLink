import re
import unicodedata
from dataclasses import dataclass

from cataloglink.contracts import ProductText

UNIT = re.compile(r"(?<=\d)\s*(tb|gb|mb|mah|mm|cm|kg|ml|oz|hz|w|l)\b")
CAPACITY = re.compile(r"(?<![\w.])(\d+(?:\.\d+)? (?:tb|gb|mb))\b")
PACK = re.compile(r"\b(?:(\d+)\s*(?:-\s*)?(?:pack|pk)\b|pack of (\d+)\b)")
ACCESSORY = re.compile(r"\b(?:case|cover|sleeve|protector|skin|holster)\b")
TOKEN = re.compile(r"[^\W_]+(?:[.-][^\W_]+)*", re.UNICODE)
CODE = re.compile(r"(?=\S*\d)(?=\S*[a-z])[a-z0-9]+(?:[.-][a-z0-9]+)*\Z")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(UNIT.sub(r" \1", text).split())


@dataclass(frozen=True, slots=True)
class Normalized:
    brand: str
    title: str
    description: str
    tokens: frozenset[str]
    codes: frozenset[str]
    capacities: frozenset[str]
    packs: frozenset[str]
    accessory: bool

    @property
    def lexical(self) -> str:
        return f"{self.brand} {self.title}".strip()

    @property
    def semantic(self) -> str:
        return f"brand: {self.brand}\ntitle: {self.title}\ndescription: {self.description}"


def normalize_product(value: ProductText) -> Normalized:
    title = normalize(value.title)
    tokens = frozenset(TOKEN.findall(title))
    accessory = bool(ACCESSORY.search(title))
    return Normalized(
        normalize(value.brand),
        title,
        normalize(value.description),
        tokens,
        frozenset(token for token in tokens if CODE.fullmatch(token)),
        frozenset() if accessory else frozenset(CAPACITY.findall(title)),
        frozenset(left or right for left, right in PACK.findall(title)),
        accessory,
    )
