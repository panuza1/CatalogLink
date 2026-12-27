import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
from threadpoolctl import threadpool_limits

from cataloglink.contracts import CatalogItem
from cataloglink.data.wdc import read_development
from cataloglink.evaluation.metrics import (
    QueryResult,
    binary_threshold,
    pair_metrics,
    replay_metrics,
    select_policy,
)
from cataloglink.evaluation.replay import LabeledOffer, build_replay
from cataloglink.evaluation.study import evaluate_replay, training_pairs
from cataloglink.matching.dense import MODEL_ID, MODEL_REVISION, DenseEncoder
from cataloglink.matching.model import Matcher, TrainingPair
from cataloglink.matching.policy import Policy


@dataclass(slots=True)
class Selection:
    report: dict
    matcher: Matcher
    policy: Policy
    mode: str
    pair_threshold: float


def mine_negatives(
    model: Matcher, offers: list[LabeledOffer], existing: set[tuple[str, str]], mode: str
) -> tuple[list[TrainingPair], dict]:
    by_id = {offer.offer_id: offer for offer in offers}
    catalog = model.index(CatalogItem(offer.offer_id, offer.text) for offer in offers)
    found, suspect = [], 0
    seen = set(existing)
    for anchor in sorted(offers, key=lambda offer: offer.offer_id):
        added = 0
        for hit in catalog.rank(anchor.text, mode=mode):
            other = by_id[hit.sku_id]
            key = tuple(sorted((anchor.offer_id, other.offer_id)))
            if key in seen or anchor.cluster_id == other.cluster_id:
                continue
            seen.add(key)
            suspect += int(hit.score >= 0.8 and not hit.conflicts)
            found.append(TrainingPair(anchor.text, other.text, 0))
            added += 1
            if added == 2:
                break
    return found, {"new_pairs": len(found), "suspected_variants": suspect}


def _paired(
    reference: list[QueryResult],
    challenger: list[QueryResult],
    reference_policy: Policy,
    challenger_policy: Policy,
) -> dict:
    if [row.offer_id for row in reference] != [row.offer_id for row in challenger]:
        raise ValueError("bootstrap requires identical ordered replay questions")
    rng = np.random.default_rng(42)
    paired = list(zip(reference, challenger, strict=True))
    ranking = np.array(
        [
            int(after.position == 1) - int(before.position == 1)
            for before, after in paired
            if before.expected is not None
        ]
    )
    coverage = np.array(
        [
            int(challenger_policy.decide(after.ranked)[0] == "suggested")
            - int(reference_policy.decide(before.ranked)[0] == "suggested")
            for before, after in paired
        ]
    )

    def interval(values: np.ndarray) -> dict:
        draws = rng.integers(0, len(values), size=(2000, len(values)))
        boot = values[draws].mean(axis=1)
        return {
            "delta": float(values.mean()),
            "bootstrap_95": np.quantile(boot, [0.025, 0.975]).tolist(),
        }

    return {"top1": interval(ranking), "coverage": interval(coverage), "replicates": 2000}


def challengers(archive: Path, weights: Path) -> Selection:
    started = perf_counter()
    train_pairs, train_offers = read_development(archive, "train")
    val_pairs, val_offers = read_development(archive, "validation")
    training = training_pairs(train_pairs)
    validation = training_pairs(val_pairs)
    labels = [row.label for row in val_pairs]
    hard = [row.hard_negative for row in val_pairs]
    replay = build_replay(val_offers)
    base = Matcher.fit(training, [row.text for row in train_offers])
    encoder = DenseEncoder(weights)
    enriched = Matcher(base.vectorizer, encoder=encoder)
    enriched.fit_scorer(training)
    existing = {tuple(sorted((row.left.offer_id, row.right.offer_id))) for row in train_pairs}
    union_mined, union_mining = mine_negatives(enriched, train_offers, existing, "union")
    sparse_mined, sparse_mining = mine_negatives(base, train_offers, existing, "sparse")
    dense_mined = Matcher(base.vectorizer, encoder=encoder)
    dense_mined.fit_scorer([*training, *union_mined])
    simple_mined = Matcher(base.vectorizer)
    simple_mined.fit_scorer([*training, *sparse_mined])

    settings = {
        "E01": (base, "sparse", None, None),
        "E02": (base, "dense", encoder, None),
        "E03": (enriched, "union", encoder, None),
        "E04": (dense_mined, "union", encoder, union_mining),
        "E05": (simple_mined, "sparse", None, sparse_mining),
    }
    evidence, runs, policies = {}, {}, {}
    for name, (model, mode, retrieval_encoder, mining) in settings.items():
        if retrieval_encoder:
            retrieval_encoder.clear()
        runs[name], timing = evaluate_replay(model, replay, mode, encoder=retrieval_encoder)
        policy, sweep = select_policy(runs[name])
        policies[name] = policy
        scores = model.score_pairs(validation, mode)
        threshold = binary_threshold(labels, scores)
        equal_budget = 10 if mode == "union" else 20
        same_size, _ = evaluate_replay(
            model, replay, mode, budget=equal_budget, encoder=retrieval_encoder
        )
        evidence[name] = {
            "mode": mode,
            "pair": pair_metrics(labels, scores, hard, threshold),
            "replay": replay_metrics(runs[name], policy),
            "equal_candidate_budget": replay_metrics(same_size, policy),
            "policy": asdict(policy),
            "scan": sweep,
            "mining": mining,
            "timing": timing,
        }
    for name in settings:
        if name != "E01":
            evidence[name]["paired_against_E01"] = _paired(
                runs["E01"], runs[name], policies["E01"], policies[name]
            )

    def score(name: str) -> float:
        return evidence[name]["replay"]["top1"]["value"]

    def coverage(name: str) -> float:
        return evidence[name]["replay"]["coverage"]["value"]

    def improvement(reference: str, name: str) -> bool:
        delta = _paired(runs[reference], runs[name], policies[reference], policies[name])
        return any(
            delta[metric]["delta"] >= minimum and delta[metric]["bootstrap_95"][0] > 0
            for metric, minimum in (("top1", 0.02), ("coverage", 0.05))
        )

    simple = "E05" if improvement("E01", "E05") else "E01"
    eligible = [simple]
    if evidence["E03"]["timing"]["p95_query_ms"] <= 500 and improvement(simple, "E03"):
        eligible.append("E03")
    dense_reference = eligible[-1]
    if evidence["E04"]["timing"]["p95_query_ms"] <= 500 and improvement(dense_reference, "E04"):
        eligible.append("E04")
    evidence["E04"]["paired_against_unmined_union"] = _paired(
        runs["E03"], runs["E04"], policies["E03"], policies["E04"]
    )
    for name in settings:
        evidence[name]["paired_against_simple"] = _paired(
            runs[simple], runs[name], policies[simple], policies[name]
        )

    def qualifies(name: str) -> bool:
        metrics = evidence[name]["replay"]
        return (
            score(name) >= 0.85
            and coverage(name) >= 0.30
            and metrics["candidate_recall"]["value"] >= 0.95
            and (metrics["suggestion_precision"]["value"] or 0) >= 0.97
            and metrics["suggestion_precision"]["total"] >= 100
            and metrics["absent_false_suggestions"]["value"] <= 0.02
            and metrics["answerable_possible_new"]["value"] <= 0.05
        )

    qualifying = [name for name in eligible if qualifies(name)]
    selected = qualifying[0] if qualifying else max(eligible, key=score)
    model, mode, _, _ = settings[selected]
    calibrated = policies[selected]
    frozen = calibrated if qualifying else Policy(None, 0.0, calibrated.low)
    released = replay_metrics(runs[selected], frozen)

    return Selection(
        {
            "split": "validation",
            "seed": 42,
            "threads": 1,
            "replay_sha256": replay.sha256,
            "encoder": {
                "model": MODEL_ID,
                "revision": MODEL_REVISION,
                "file_hashes": encoder.hashes,
                "token_cap": 128,
                "torch": encoder.runtime,
                "device": encoder.device,
            },
            "experiments": evidence,
            "simpler_reference": simple,
            "selected": selected,
            "eligible": eligible,
            "qualified": qualifying,
            "frozen_policy": asdict(frozen),
            "selected_policy_metrics": released,
            "elapsed_seconds": perf_counter() - started,
            "final_rss_mib": psutil.Process().memory_info().rss / (1024**2),
            "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        },
        model,
        frozen,
        mode,
        evidence[selected]["pair"]["threshold"],
    )


def run_challengers(archive: Path, weights: Path) -> Selection:
    with threadpool_limits(limits=1):
        return challengers(archive, weights)
