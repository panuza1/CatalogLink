# Locked test error summary

The first locked run looked at the 80% corner-case WDC variant with fully unseen test entities. The E03 bundle and both route and pair thresholds were frozen beforehand. The [metrics](metrics.json) give exact counts, slices and confidence intervals.

All 400 answerable offers had their true SKU among the retrieved candidates. There were 142 ranking misses, of which 44 fell outside the top three. Top-1 was 95/138 with brand and 163/262 with missing brand. The numeric-conflict slice had no observations and is inconclusive. No label disagreement was independently adjudicated.

At the frozen pair threshold of 0.1882146513, 433 true positives and 1,237 false positives yielded 0.259 precision, 0.866 recall and 0.399 F1. The hard-negative subset accounted for 1,235 false positives out of 3,000 pairs. Thresholds and model choices remain as frozen. Further confirmatory claims would need a fresh holdout.

The locked run retained assignments and row-level misses in the ignored study directory. Only aggregate results are in the repository.
