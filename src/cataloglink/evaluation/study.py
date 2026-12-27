from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import psutil
from threadpoolctl import threadpool_limits

from cataloglink.data.wdc import LabeledPair, read_development
from cataloglink.evaluation.metrics import (
    QueryResult,
    binary_threshold,
    pair_metrics,
    replay_metrics,
    select_policy,
)
from cataloglink.evaluation.replay import Replay, build_replay
from cataloglink.matching.dense import DenseEncoder
from cataloglink.matching.model import Matcher, TrainingPair


def training_pairs(pairs: list[LabeledPair]) -> list[TrainingPair]:
    return [TrainingPair(pair.left.text, pair.right.text, pair.label) for pair in pairs]


def evaluate_replay(
    model: Matcher,
    replay: Replay,
    mode: str,
    budget: int = 20,
    *,
    encoder: DenseEncoder | None = None,
) -> tuple[list[QueryResult], dict]:
    started = perf_counter()
    index = model.index(replay.catalog, encoder=encoder)
    build_seconds = perf_counter() - started
    results = []
    latencies = []
    truth = dict(replay.truth)
    for query in replay.queries:
        started = perf_counter()
        ranking = index.rank(query.text, mode=mode, budget=budget)
        latencies.append((perf_counter() - started) * 1000)
        results.append(
            QueryResult(
                query.offer_id,
                truth[query.offer_id],
                ranking,
                not query.text.brand,
                len(query.text.title),
            )
        )
    latencies.sort()
    return results, {
        "index_seconds": build_seconds,
        "median_query_ms": latencies[len(latencies) // 2],
        "p95_query_ms": latencies[(len(latencies) * 95 + 99) // 100 - 1],
    }


def validation_study(archive: Path) -> tuple[dict, dict]:
    train, train_offers = read_development(archive, "train")
    val, val_offers = read_development(archive, "validation")
    eval_pairs = training_pairs(val)
    labels = [pair.label for pair in val]
    hard = [pair.hard_negative for pair in val]
    process = psutil.Process()
    started = perf_counter()
    evidence = {}
    with threadpool_limits(limits=1):
        model = Matcher.fit(training_pairs(train), [offer.text for offer in train_offers])
        fit_seconds = perf_counter() - started
        replays = {rate: build_replay(val_offers, absence_percent=rate) for rate in (0, 20, 40)}
        metrics = {}
        for experiment, mode in (("E00", "exact"), ("E01", "sparse")):
            scores = model.score_pairs(eval_pairs, mode)
            threshold = binary_threshold(labels, scores)
            results, timing = evaluate_replay(model, replays[20], mode)
            policy, sweep = select_policy(results)
            sensitivity = {}
            for rate in (0, 40):
                selected, _ = evaluate_replay(model, replays[rate], mode)
                sensitivity[rate] = replay_metrics(selected, policy)
            metrics[experiment] = {
                "retrieval_mode": mode,
                "candidate_budget": 20,
                "pair": pair_metrics(labels, scores, hard, threshold),
                "replay": replay_metrics(results, policy),
                "replay_absence_sensitivity": sensitivity,
                "policy": asdict(policy),
                "selection": sweep,
                "timing": timing,
            }
            misses = [
                {
                    "offer_id": row.offer_id,
                    "expected": row.expected,
                    "top_candidate": row.ranked[0].sku_id if row.ranked else None,
                    "stage": "retrieval" if row.position is None else "ranking",
                    "position": row.position,
                    "top_conflicts": row.ranked[0].conflicts if row.ranked else (),
                }
                for row in results
                if row.expected is not None and row.position != 1
            ]
            evidence[experiment] = misses[:20]
    return {
        "split": "validation",
        "seed": 42,
        "threads": 1,
        "fit_seconds": fit_seconds,
        "final_rss_mib": process.memory_info().rss / (1024**2),
        "replay_hashes": {rate: replay.sha256 for rate, replay in replays.items()},
        "experiments": metrics,
    }, evidence
