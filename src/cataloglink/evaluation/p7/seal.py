import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from threadpoolctl import threadpool_limits

from cataloglink.data.wdc import _labeled, _name, _read_pairs
from cataloglink.evaluation.metrics import pair_metrics
from cataloglink.evaluation.replay import build_replay
from cataloglink.evaluation.study import training_pairs
from cataloglink.matching.bundle import read_bundle, sha256
from cataloglink.matching.dense import MODEL_REVISION
from cataloglink.matching.normalize import normalize_product

ROOT = Path("var/p7")
WEIGHTS = Path("var/models/all-MiniLM-L6-v2")
BUNDLE = Path("var/studies/wdc80-small-unseen-v1-locked/bundle.json")
VERSION = "40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af"
MEMBERS = {
    "train": "1915a92de76ddbf63a6c4d7ff3162df98f505033a8ad12ee7072b78b083d77c6",
    "validation": "892e8d39cc8230dce5039a4bded16be1237d5c5c37b94a37404226d349ef3df8",
}
ASSIGNMENT = "d1b5e5cd1ee8b20991d221ff7bbbe893d1b06348a7540a32743188fef1545362"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def development(split):
    require(split in MEMBERS, "development members only")
    with ZipFile("var/downloads/80pair.zip") as archive:
        blob = archive.read(_name(split))
    require(hashlib.sha256(blob).hexdigest() == MEMBERS[split], "unaudited member")
    pairs, raw, _ = _read_pairs(blob, 2500)
    return pairs, [_labeled(row) for row in raw.values()]


def save(name, data):
    path = ROOT / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def load(name):
    return json.loads((ROOT / name).read_bytes())


def retrieval_order(hits):
    return sorted(hits, key=lambda h: (-max(h.sparse, h.dense), h.sku_id))


def freeze():
    ROOT.mkdir(parents=True, exist_ok=True)
    require(not (ROOT / "seal.json").exists(), "already frozen")
    pairs, offers = development("validation")
    _, train = development("train")
    bundle = read_bundle(BUNDLE, VERSION, weights=WEIGHTS)
    model = bundle.matcher
    counts = [0, 0, 0]
    frozen = {}
    for rate in (20, 0, 40):
        replay = build_replay(offers, absence_percent=rate)
        if rate == 20:
            require(replay.sha256 == ASSIGNMENT, "assignment drift")
        index = model.index(replay.catalog)
        answers = dict(replay.truth)
        rows = {}
        for q in replay.queries:
            hits = index.rank(q.text, mode="union")
            rows[q.offer_id] = [
                [h.sku_id, h.sparse, h.dense, h.score] for h in retrieval_order(hits)
            ]
            if rate == 20:
                for i, k in enumerate((40, 1, 3)):
                    counts[i] += int(answers[q.offer_id] in [h.sku_id for h in hits[:k]])
        frozen[str(rate)] = rows
    scores = model.score_pairs(training_pairs(pairs), "union")
    metrics = pair_metrics(
        [p.label for p in pairs], scores, [p.hard_negative for p in pairs], bundle.pair_threshold
    )
    print(counts, metrics["confusion"], flush=True)
    require(
        counts == [399, 231, 336] and metrics["confusion"] == dict(tp=436, fp=537, fn=64, tn=1463),
        "E03 drift",
    )
    for name, items in [("validation", offers), ("train", train)]:
        vectors = model.encoder.encode([normalize_product(o.text).semantic for o in items])
        np.save(ROOT / f"{name}.npy", vectors, allow_pickle=False)
    save("candidates.json", frozen)
    save("scores.json", scores.tolist())
    record = dict(
        code=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        script=sha256(Path(__file__)),
        lock=sha256(Path("uv.lock")),
        members=MEMBERS,
        features=model.feature_names,
        encoder=MODEL_REVISION,
        seed=42,
        assignment=ASSIGNMENT,
        counts=counts,
        pair=metrics,
        bundle=VERSION,
        files={
            name: sha256(ROOT / name)
            for name in ("candidates.json", "scores.json", "validation.npy", "train.npy")
        },
    )
    save("seal.json", record)
    print(record["files"])


def check():
    seal = load("seal.json")
    require(
        seal["bundle"] == VERSION and sha256(BUNDLE) == VERSION and seal["members"] == MEMBERS,
        "source drift",
    )
    for name in ("candidates.json", "scores.json", "validation.npy", "train.npy"):
        require(sha256(ROOT / name) == seal["files"][name], "private cache drift")


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        freeze()
