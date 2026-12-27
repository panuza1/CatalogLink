# CatalogLink E03 model card

**Frozen research reference.** This card describes E03. The [public walkthrough](demo.md) uses a separate sparse scorer built from fictional examples. Its scores cannot reproduce E03 quality metrics.

## Intended use

CatalogLink supports a local reviewer onboarding English supplier offers to a versioned catalog. The research model ranks up to 40 candidates and displays three. Reviewers can search the pinned catalog, reject all candidates or defer. Every exported mapping requires a current confirmation.

## Training and model

The character word-boundary TF-IDF vocabulary was fitted on the 1,000 unique training offers from the WDC Products small 80% corner-case development split. The logistic scorer used 2,500 official training pairs. Model inputs are title, brand and description. The frozen MiniLM encoder uses 128 tokens, 384-dimensional unit-normalized embeddings and the Apache-2.0 publisher checkpoint revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Candidate retrieval unions up to 20 sparse and 20 dense hits. Scores are used for ranking and thresholds. [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)

## Evaluation

Validation selected the E03 union without mined negatives. On the locked fully unseen split, candidate recall was 100%, top-1 was 64.5%, top-three recall was 89%, and direct-pair F1 was 0.399. The strong route is disabled. The possible-new cutoff is 0.30 and the separately frozen binary pair threshold is 0.1882146513. [Validation ablation](p3-ablation.md) · [Locked results and disposition](wdc80-small-unseen-v1/release.md)

## Follow-up evidence

[P7](p7.md) compared six configurations on development data. Quantity features improved ranking and shallow boosting improved pair F1 on validation. Neither superseded E03. [P8](p8-feasibility.md) stopped before independent annotation. The original test remains closed.

## Limitations

The replay has 400 answerable and 100 intentionally absent queries, with a single representative per retained cluster. WDC product clusters and descriptions come from public web offers and can contain ambiguous labels. Short titles, variants, accessories and missing attributes can confuse the ranker. The test contains no representative measure of a future supplier's precision, review time or prevalence. A score of 0.9 has no calibrated probability interpretation. Real supplier pilot work, automated links and network hosting are outside this release.

WDC records, assignments, models fitted on WDC and private error samples stay local. The runnable offline demo uses a separately generated fictional bundle. [Data audit and rights disposition](data-audit.md)
