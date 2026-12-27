import json
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile

from threadpoolctl import threadpool_limits

from cataloglink.data.wdc import SPLITS, _name, _read_pairs
from cataloglink.evaluation.metrics import pair_metrics, replay_metrics
from cataloglink.evaluation.replay import build_replay
from cataloglink.evaluation.study import evaluate_replay, training_pairs
from cataloglink.matching.bundle import read_bundle, sha256


def _gate(value: float | None, target: float, *, maximum: bool = False) -> str:
    if value is None:
        return "inconclusive"
    meets = value <= target if maximum else value >= target
    return "pass" if meets else "fail"


def _gate_summary(pair: dict, replay: dict) -> dict:
    gates = {
        "pair_f1": _gate(pair["f1"], 0.75),
        "candidate_recall": _gate(replay["candidate_recall"]["value"], 0.95),
        "candidate_cap": _gate(replay["max_candidates"], 40, maximum=True),
        "top1": _gate(replay["top1"]["value"], 0.85),
        "strong_suggestion_precision": _gate(replay["suggestion_precision"]["value"], 0.97),
        "strong_suggestion_sample": _gate(replay["suggestion_precision"]["total"], 100),
        "coverage": _gate(replay["coverage"]["value"], 0.30),
        "absent_false_suggestions": _gate(
            replay["absent_false_suggestions"]["value"], 0.02, maximum=True
        ),
        "answerable_possible_new": _gate(
            replay["answerable_possible_new"]["value"], 0.05, maximum=True
        ),
    }
    return gates


def _write_json(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


def evaluate_test(
    study_dir: Path, archive: Path, weights: Path | None, study_id: str, train_manifest: Path
) -> dict:
    signature = (study_dir / "bundle.sha256").read_text(encoding="utf-8").strip()
    bundle = read_bundle(study_dir / "bundle.json", signature, weights=weights)
    meta = bundle.metadata
    if (
        meta.get("study_id") != study_id
        or meta.get("archive_sha256") != sha256(archive)
        or meta.get("validation_sha256") != sha256(study_dir / "validation.json")
        or meta.get("train_manifest_sha256") != sha256(train_manifest)
    ):
        raise ValueError("frozen study, audit or archive mismatch")
    result_path = study_dir / "test"
    result_path.mkdir(exist_ok=False)
    _write_json(result_path / "opened.json", {"study_id": study_id, "bundle_sha256": signature})
    with ZipFile(archive) as data:
        pairs, raw_offers, _ = _read_pairs(data.read(_name("test")), SPLITS["test"][1])
    offers = {offer.offer_id: offer for pair in pairs for offer in (pair.left, pair.right)}
    if len(offers) != len(raw_offers):
        raise ValueError("test offer cardinality mismatch")
    replay = build_replay(offers.values(), seed=meta["seed"])
    with threadpool_limits(limits=1):
        scores = bundle.matcher.score_pairs(training_pairs(pairs), bundle.mode)
        pair = pair_metrics(
            [row.label for row in pairs],
            scores,
            [row.hard_negative for row in pairs],
            bundle.pair_threshold,
        )
        results, timing = evaluate_replay(bundle.matcher, replay, bundle.mode)
    ranking = replay_metrics(results, bundle.policy)
    gates = _gate_summary(pair, ranking)
    report = {
        "study_id": study_id,
        "bundle_sha256": signature,
        "split": "locked test",
        "variant": "80% corner cases / small development / 100% unseen test",
        "experiment": meta["experiment"],
        "pair": pair,
        "replay": ranking,
        "timing": timing,
        "replay_sha256": replay.sha256,
        "policy": asdict(bundle.policy),
        "quality_gates": gates,
        "quality_disposition": (
            "gates passed" if set(gates.values()) == {"pass"} else "research demo only"
        ),
    }
    _write_json(result_path / "metrics.json", report)
    failures = [
        {
            "offer_id": row.offer_id,
            "expected": row.expected,
            "first_sku": row.ranked[0].sku_id if row.ranked else None,
            "rank": row.position,
            "conflicts": row.ranked[0].conflicts if row.ranked else (),
        }
        for row in results
        if row.expected is not None and row.position != 1
    ]
    _write_json(result_path / "errors.json", {"misses": failures})
    (result_path / "assignments.json").write_bytes(replay.manifest)
    return report
