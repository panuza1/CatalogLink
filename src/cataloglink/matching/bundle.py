import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from cataloglink.matching.dense import MODEL_FILES, MODEL_ID, MODEL_REVISION, DenseEncoder
from cataloglink.matching.model import FEATURES, PREPROCESSING, Matcher
from cataloglink.matching.policy import Policy

HEX_DIGEST = re.compile(r"[a-f0-9]{64}\Z")


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


@dataclass(slots=True)
class Bundle:
    matcher: Matcher
    policy: Policy
    mode: str
    pair_threshold: float
    version: str
    metadata: dict


def write_bundle(
    path: Path, matcher: Matcher, policy: Policy, mode: str, pair_threshold: float, metadata: dict
) -> str:
    if matcher.scorer is None:
        raise ValueError("scorer must be fitted before freeze")
    manifest = {
        "format": 1,
        "preprocessing": PREPROCESSING,
        "features": matcher.feature_names,
        "policy": asdict(policy),
        "mode": mode,
        "pair_threshold": pair_threshold,
        "metadata": metadata,
        "encoder": {
            "id": MODEL_ID,
            "revision": MODEL_REVISION,
            "files": matcher.encoder.hashes,
        }
        if matcher.encoder
        else None,
        "vocabulary": {key: int(index) for key, index in matcher.vectorizer.vocabulary_.items()},
        "idf": matcher.vectorizer.idf_.tolist(),
        "weights": matcher.scorer.coef_[0].tolist(),
        "intercept": float(matcher.scorer.intercept_[0]),
    }
    contents = (json.dumps(manifest, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    with path.open("xb") as destination:
        destination.write(contents)
    return hashlib.sha256(contents).hexdigest()


def read_bundle(path: Path, expected: str, *, weights: Path | None = None) -> Bundle:
    if not HEX_DIGEST.fullmatch(expected):
        raise ValueError("bundle SHA-256 must be a lowercase hexadecimal digest")
    contents = path.read_bytes()
    if hashlib.sha256(contents).hexdigest() != expected:
        raise ValueError("bundle checksum mismatch")
    manifest = json.loads(contents)
    mode = manifest["mode"]
    frozen_encoder = manifest["encoder"]
    encoder = None
    if frozen_encoder:
        if weights is None or (frozen_encoder["id"], frozen_encoder["revision"]) != (
            MODEL_ID,
            MODEL_REVISION,
        ):
            raise ValueError("pinned dense weights required")
        for name, digest in frozen_encoder["files"].items():
            if name not in MODEL_FILES or sha256(weights / name) != digest:
                raise ValueError("encoder checksum mismatch")
        encoder = DenseEncoder(weights)
        if encoder.hashes != frozen_encoder["files"]:
            raise ValueError("encoder manifest mismatch")
    names = (*FEATURES, "dense_cosine") if encoder else FEATURES
    if (
        manifest["format"] != 1
        or manifest["preprocessing"] != PREPROCESSING
        or tuple(manifest["features"]) != names
        or mode not in ("sparse", "union")
        or (mode == "union") != (encoder is not None)
    ):
        raise ValueError("incompatible model bundle")
    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        dtype=np.float32,
        norm="l2",
        max_features=100_000,
        vocabulary=manifest["vocabulary"],
    )
    vectorizer.idf_ = np.asarray(manifest["idf"], dtype=np.float32)
    scorer = LogisticRegression()
    scorer.classes_ = np.array([0, 1])
    scorer.coef_ = np.asarray([manifest["weights"]])
    scorer.intercept_ = np.asarray([manifest["intercept"]])
    scorer.n_features_in_ = len(names)
    if scorer.coef_.shape != (1, len(names)) or not np.isfinite(scorer.coef_).all():
        raise ValueError("invalid model weights")
    return Bundle(
        Matcher(vectorizer, scorer, encoder),
        Policy(**manifest["policy"]),
        mode,
        manifest["pair_threshold"],
        expected,
        manifest["metadata"],
    )
