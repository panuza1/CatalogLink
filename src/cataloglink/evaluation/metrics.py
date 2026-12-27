import math
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import average_precision_score

from cataloglink.matching.model import Ranked
from cataloglink.matching.policy import Policy


@dataclass(frozen=True, slots=True)
class QueryResult:
    offer_id: str
    expected: str | None
    ranked: list[Ranked]
    missing_brand: bool
    title_length: int

    @property
    def position(self) -> int | None:
        return next(
            (index for index, row in enumerate(self.ranked, 1) if row.sku_id == self.expected), None
        )


def proportion(n: int, total: int) -> dict:
    if not total:
        return {"count": n, "total": total, "value": None, "wilson_95": None}
    value = n / total
    z = 1.959963984540054
    factor = 1 + z * z / total
    center = (value + z * z / (2 * total)) / factor
    half = z * math.sqrt(value * (1 - value) / total + z * z / (4 * total * total)) / factor
    return {
        "count": n,
        "total": total,
        "value": value,
        "wilson_95": [max(0.0, center - half), min(1.0, center + half)],
    }


def pair_metrics(labels: list[int], scores: np.ndarray, hard: list[bool], threshold: float) -> dict:
    truth = np.asarray(labels, dtype=bool)
    predictions = scores >= threshold
    tp = int(np.count_nonzero(predictions & truth))
    fp = int(np.count_nonzero(predictions & ~truth))
    fn = int(np.count_nonzero(~predictions & truth))
    tn = len(truth) - tp - fp - fn
    hard_negative = np.asarray(hard, dtype=bool) & ~truth
    return {
        "threshold": threshold,
        "precision": proportion(tp, tp + fp),
        "recall": proportion(tp, tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "average_precision": float(average_precision_score(truth, scores)) if truth.any() else None,
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "hard_negative_false_positives": proportion(
            int(np.count_nonzero(hard_negative & predictions)), int(hard_negative.sum())
        ),
    }


def binary_threshold(labels: list[int], scores: np.ndarray) -> float:
    truth = np.asarray(labels)
    order = np.argsort(-scores, kind="stable")
    sorted_scores = scores[order]
    hits = np.cumsum(truth[order])
    boundaries = np.r_[np.flatnonzero(sorted_scores[:-1] != sorted_scores[1:]), len(order) - 1]
    return float(
        sorted_scores[
            max(
                boundaries,
                key=lambda i: (
                    2 * hits[i] / (i + 1 + hits[-1]),
                    hits[i] / (i + 1),
                    sorted_scores[i],
                ),
            )
        ]
    )


def select_policy(results: list[QueryResult]) -> tuple[Policy, dict]:
    answerable = sum(row.expected is not None for row in results)
    absent = len(results) - answerable
    high, margin = None, 0.0
    best = (0, 0.0, 0.0, 0.0)
    feasible = 0
    eligible = []
    for row in results:
        if len(row.ranked) < 2:
            continue
        first, second = row.ranked[:2]
        gap = first.score - second.score
        if first.conflicts or not first.corroborated or gap <= 1e-9:
            continue
        eligible.append((first.score, gap, first.sku_id == row.expected, row.expected is None))

    for step in range(50, 100):
        for margin_step in range(0, 31, 5):
            floor, minimum_gap = step / 100, margin_step / 100
            selection = [
                row for row in eligible if row[0] >= floor and row[1] + 1e-9 >= minimum_gap
            ]
            if not selection:
                continue
            precision = sum(row[2] for row in selection) / len(selection)
            absent_errors = sum(row[3] for row in selection)
            if not absent or precision < 0.97 or absent_errors / absent > 0.02:
                continue
            feasible += 1
            key = len(selection), precision, floor, minimum_gap
            if key > best:
                best = key
                high, margin = floor, minimum_gap

    low = None
    for step in range(0, 100, 5):
        floor = step / 100
        if high is not None and floor >= high:
            break
        candidate = Policy(high, margin, floor)
        errors = sum(
            row.expected is not None and candidate.decide(row.ranked)[0] == "possible_new"
            for row in results
        )
        if answerable and errors / answerable <= 0.05:
            low = floor
    return Policy(high, margin, low), {
        "feasible_high_margin_combinations": feasible,
        "eligible_queries": len(eligible),
        "answerable": answerable,
        "absent": absent,
    }


def replay_metrics(results: list[QueryResult], policy: Policy) -> dict:
    answerable = [row for row in results if row.expected is not None]
    positions = [row.position for row in answerable]
    routes = [policy.decide(row.ranked)[0] for row in results]
    counts = Counter(routes)
    proposed = [row for row, route in zip(results, routes, strict=True) if route == "suggested"]
    absent = len(results) - len(answerable)
    slices = {}
    predicates = {
        "missing_brand": lambda row: row.missing_brand,
        "brand_present": lambda row: not row.missing_brand,
        "numeric_conflict": lambda row: bool(
            row.ranked and {"capacity", "pack"}.intersection(row.ranked[0].conflicts)
        ),
        "title_at_most_40_chars": lambda row: row.title_length <= 40,
        "title_over_40_chars": lambda row: row.title_length > 40,
    }
    for key, predicate in predicates.items():
        selected = [row for row in answerable if predicate(row)]
        slices[key] = proportion(sum(row.position == 1 for row in selected), len(selected))
    return {
        "candidate_recall": proportion(sum(rank is not None for rank in positions), len(positions)),
        "top1": proportion(positions.count(1), len(positions)),
        "top3": proportion(
            sum(rank is not None and rank <= 3 for rank in positions), len(positions)
        ),
        "mrr": sum(1 / rank for rank in positions if rank) / len(positions) if positions else None,
        "suggestion_precision": proportion(
            sum(row.position == 1 for row in proposed), len(proposed)
        ),
        "coverage": proportion(counts["suggested"], len(results)),
        "absent_false_suggestions": proportion(
            sum(row.expected is None for row in proposed), absent
        ),
        "answerable_possible_new": proportion(
            sum(
                row.expected is not None and route == "possible_new"
                for row, route in zip(results, routes, strict=True)
            ),
            len(answerable),
        ),
        "review": proportion(counts["review"], len(results)),
        "retrieval_misses": positions.count(None),
        "ranking_misses": sum(rank is not None and rank != 1 for rank in positions),
        "candidates_examined": sum(len(row.ranked) for row in results),
        "max_candidates": max((len(row.ranked) for row in results), default=0),
        "empty_hits": sum(not row.ranked for row in results),
        "routes": dict(counts),
        "top1_slices": slices,
    }
