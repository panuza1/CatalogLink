# WDC Products structural audit

The audit passed on 2026-12-27 for the 80% corner-case benchmark, small development splits and fully unseen test. The publishers distribute these files specifically for benchmarking. Use them for local research evaluation under the approved plan. A benchmark-specific redistribution grant was not verified. Common Crawl identifies potential rights and terms from the original sources. Keep archives, offer text, assignments, learned artifacts and row-level outputs private. [Official WDC benchmark and downloads](https://webdatacommons.org/largescaleproductcorpus/wdc-products/index.html#downloads) · [Common Crawl terms](https://commoncrawl.org/terms-of-use)

| Source archive | Bytes | SHA-256 |
| --- | ---: | --- |
| [80pair.zip](https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/wdc-products/80pair.zip) | 21,985,075 | `b2044939cee5ea6f12148a2f3551508de3cb77660dfc91767c44daaf9d8a9c4a` |
| [80multi.zip](https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/wdc-products/80multi.zip) | 2,448,480 | `5385e2491e82c7f6c208d8eac7ec777a4a44180769f3a339c99803ff2b068981` |

| Split | Member suffix after `80cc20rnd` | Pairs | Positive pairs | Offers | Two-offer groups | Missing brand | Missing description |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | `000un_train_small.json.gz` | 2,500 | 500 | 1,000 | 500 | 638 | 249 |
| Validation | `000un_valid_small.json.gz` | 2,500 | 500 | 1,000 | 500 | 646 | 235 |
| Test | `100un_gs.json.gz` | 4,500 | 500 | 1,000 | 500 | 673 | 239 |

Pairwise files use the `wdcproducts` prefix and `_left` and `_right` fields. Multi-class files use the `wdcproductsmulti` prefix. Every split had identical membership and matching field values in the two representations. No offer ID crosses splits. Train and validation share 500 clusters, and test shares zero with development. All pair labels match cluster equality and all multi-class labels match cluster membership. No split contains duplicate text triples across IDs. The audit found descriptions longer than 4,096 characters in 6 train, 6 validation and 9 test offers. The adapter preserves benchmark text. Supplier CSV intake enforces its separate length limits.

The ignored manifest `var/manifests/wdc.json` records member names and hashes, field types, missingness and grouping checks. Its SHA-256 is `aad57ff71d7d4cd0674fb140ad62198ee27adbcdd2096f2937ef1f9d37212eab`. Test access for this checkpoint covered structural checks only.

```powershell
uv run --no-sync python -m cataloglink.cli audit --pair var/downloads/80pair.zip --multi var/downloads/80multi.zip --retrieved-on 2026-12-27 --output var/manifests/wdc.json
```
