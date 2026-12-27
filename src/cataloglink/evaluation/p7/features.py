"""Offline title comparisons. No change to retrieval text or live conflicts."""

import re
from collections import defaultdict
from decimal import Decimal
from functools import lru_cache

from cataloglink.matching.normalize import ACCESSORY, PACK, TOKEN, normalize

VALUE = re.compile(
    r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*[- ]?\s*"
    r"(tb|gb|mb|go|to|mhz|ghz|mm|cm|inch(?:es)?|in|ml|oz|mp|mah|va|w)\b"
    r'|(?<![\w.])(\d+(?:[.,]\d+)?)\s*"'
)
MOD = re.compile(r"\b(pro|max|plus|ultra|mini|lite|xl|premium)\b")
MODEL_WIDTH = 8


@lru_cache(maxsize=4096)
def parse(title):
    title = normalize(title)
    values = defaultdict(set)
    accessory = bool(ACCESSORY.search(title))
    for a, b in PACK.findall(title):
        values["pack"].add(int(a or b))
    for m in VALUE.finditer(title):
        number, unit, inches = m.groups()
        v = Decimal((number or inches).replace(",", "."))
        if unit in {"gb", "tb", "mb", "go", "to"}:
            tail = title[m.end() :]
            prefix = title[: m.start()]
            role = "capacity"
            if re.match(r"\s*(?:ram|ddr\d*)\b", tail) or re.search(
                r"(?:^|\s)(?<!gb )(?<!mb )(?<!tb )ram\s*[:=]?\s*$", prefix
            ):
                role = "ram"
            elif re.match(r"\s*(?:ssd|hdd|rom|storage)\b", tail):
                role = "storage"
            if accessory:
                role = "compatible-" + role
            # Do not assume a binary/decimal capacity convention.
            key = role + "-" + {"go": "gb", "to": "tb"}.get(unit, unit)
        elif unit in {"mm", "cm"}:
            key = "length"
            if unit == "cm":
                v *= 10
        elif unit in {"mhz", "ghz"}:
            key = "mhz"
            if unit == "ghz":
                v *= 1000
        elif unit in {None, "inch", "inches", "in"}:
            key = "inch"
        else:
            key = unit
        values[key].add(v)
    clean = PACK.sub(" ", VALUE.sub(" ", title))
    codes = set()
    for word in TOKEN.findall(clean):
        if re.search(r"\d", word) and (re.search("[a-z]", word) or len(word) >= 3):
            codes.add(word)
    return codes, set(MOD.findall(title)), dict(values), accessory


def extra(a, b):
    x, mods, left, acc = parse(a)
    y, other, right, accessory = parse(b)
    common = x & y
    related = [
        (i, j)
        for i in x
        for j in y
        if i != j and re.match(r"\D*\d+", i)[0] == re.match(r"\D*\d+", j)[0]
    ]
    conflict = bool(x and y and not common and acc == accessory)
    model = (
        bool(common),
        conflict,
        bool(related) and acc == accessory,
        bool(common and mods and other and mods != other),
        bool(common and mods != other),
        bool(common and x == y),
        bool(common and any(len(w) >= 6 for w in common)),
        not (x and y),
    )
    keys = left.keys() & right.keys()
    disagree = {k for k in keys if left[k].isdisjoint(right[k])}
    quantity = (
        bool(keys - disagree),
        bool(disagree),
        bool(keys and not disagree),
        bool(keys and any(left[k] != right[k] for k in keys)),
        "pack" in disagree,
        any(k.startswith(("ram-", "storage-", "capacity-")) for k in disagree),
        not keys,
    )
    return (*model, *quantity)
