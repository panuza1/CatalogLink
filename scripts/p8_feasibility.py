"""Synthetic planning arithmetic only. No data, models, files or network access."""

from math import ceil, sqrt
from statistics import NormalDist

import numpy as np

REPS = 50_000
Z = NormalDist().inv_cdf(0.975)


def required(delta, discordance):
    return ceil((Z + NormalDist().inv_cdf(0.8)) ** 2 * discordance / delta**2)


def paired(rng, n, baseline, proposed, discordance):
    """Joint Bernoulli outcomes, independent across effective family blocks."""
    both = (baseline + proposed - discordance) / 2
    probabilities = [both, baseline - both, proposed - both, 1 - both - discordance]
    if min(probabilities) < -1e-12:
        raise ValueError("infeasible joint margins")
    same, before, after, _ = rng.multinomial(n, np.maximum(0, probabilities), REPS).T
    return (same + before) / n, (same + after) / n


def ranking(rng, n, delta, discordance):
    before, after = paired(rng, n, 0.60, 0.60 + delta, discordance)
    gain = after - before
    significant = gain > Z * sqrt(discordance / n)
    return significant, significant & (gain >= delta - 1e-12)


def f1(recall, hard, easy):
    return 2 * recall / (1 + recall + 2 * hard + 2 * easy)


def classification(rng, n, stress):
    # Two hard outcomes move together per family, likewise both easy negatives.
    # Choose margins to make the population F1 gain exactly 0.03.
    target = f1(0.84, 0.50, 0.01) + 0.03
    new_hard = (2 * 0.83 / target - 1 - 0.83 - 0.02) / 2
    a, b = paired(rng, n, 0.84, 0.83, 0.20 if stress else 0.10)
    h, k = paired(rng, n, 0.50, new_hard, 0.40 if stress else 0.20)
    e, f = paired(rng, n, 0.01, 0.01, 0.02 if stress else 0.01)
    gain = f1(b, k, f) - f1(a, h, e)
    # Planning approximation using the simulated sampling SD, not a holdout CI.
    significant = gain > Z * gain.std(ddof=1)
    return significant, significant & (gain >= 0.03) & (h - k >= 0.05) & (b - a >= -0.02)


def simulate():
    for stress in (False, True):
        d, design = (0.30, 1.5) if stress else (0.20, 1.0)
        for size, subset in [(4000, 500), (6000, 1000), (9000, 1500)]:
            rng = np.random.default_rng(42)
            n, m = int(size / design), int(subset / design)
            tests = [
                ranking(rng, n, 0.02, d),
                classification(rng, n, stress),
                ranking(rng, m, 0.05, d),
                ranking(rng, m, 0.05, d),
            ]
            # Independent endpoint streams give one sensitivity scenario only.
            detections, gates = np.asarray(tests).transpose(1, 0, 2)
            print("N, slice, discordance, design effect", size, subset, d, design)
            print("marginal", detections.mean(axis=1).round(4))
            print("fixed sequence", np.logical_and.accumulate(detections).mean(axis=1).round(4))
            print("joint subset of gates", round(gates.all(axis=0).mean(), 4))


def staffing(answerable, absent, loss, minutes, dispute):
    # Base decisions plus replaced families. Pair and full catalog checks are distinct.
    pair, query, adjudicate = minutes
    a, b = (ceil(x / (1 - loss)) for x in (answerable, absent))
    reviewer = (5 * a * pair + (a + b) * query) / 60
    third = (6 * a + b) * (dispute + 0.10 * (1 - dispute)) * adjudicate / 60
    return tuple(round(v, 1) for v in (reviewer, third, 2 * reviewer + third))


if __name__ == "__main__":
    for d in (0.20, 0.30):
        print("effective target", d, required(0.02, d), required(0.05, d))
    simulate()
    for a, b in [(4000, 1000), (6000, 1500), (9000, 2250)]:
        for timing in [(0.5, 3, 3), (1, 6, 6)]:
            print("hours", a, b, timing, staffing(a, b, 0.20, timing, 0.05))
