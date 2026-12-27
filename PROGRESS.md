# CatalogLink | Progress

[PLAN.md](PLAN.md) · [PROGRESS.md](PROGRESS.md) · [HANDOFF.md](HANDOFF.md)

Updated 2026-12-27 · Plan revision 4 · Stage — v1 research portfolio complete

## Current state

**V1 is finalized for local demonstration.** Start with the [README](README.md), [case study](reports/case-study.md) and [fictional review walkthrough](reports/demo.md). P8 remains NO-GO before annotation. Earlier checkpoint next steps describe the state at the time.

The repository copies of the three planning files are canonical. P0 through P6 are complete for the human-reviewed research demo. The locked benchmark missed the ranking and strong-route gates. The release retains mandatory human confirmation and has strong suggestions disabled.

P7.0 through P7.4 are complete offline. See [decisions](reports/p7.md). P7.5 is blocked pending genuinely independent evidence. [P8](PLAN.md#12-p8-independent-evaluation-and-data-quality) defines the confirmation protocol. No source or new result is approved.

## Checkpoint ledger

| Phase | State | Evidence required to close | Next action |
|---|---|---|---|
| Design | Complete | PLAN sections 1–10 and GPT Sol handoff | Preserve revision 1 |
| P0 | Passed | [Environment](reports/environment.md), [WDC audit](reports/data-audit.md), private manifest | Complete |
| P1 | Passed | Ruff, 14 synthetic tests, two byte-identical validation replays and [hosted CI](https://github.com/panuza1/CatalogLink/actions/runs/52080159431) | Complete |
| P2 | Passed | [Validation baseline](reports/p2-validation.md), reproducible aggregate JSON, private error slices | Complete |
| P3 | Passed for research | [Ablations and policy freeze](reports/p3-ablation.md) | Complete |
| P4 | Passed | [Service walkthrough, parity and restart](reports/p4-service.md) | Complete |
| P5 | Completed for research | [Locked results and operational disposition](reports/wdc80-small-unseen-v1/release.md) | Complete |
| P6 | Passed for research | [Offline reproduction and restore](reports/p6-reproduction.md), [runbook](reports/runbook.md), [model card](reports/model-card.md), [demo](reports/demo.md) | Complete |
| P7.0 reproduce E03 and seal candidates | Recorded | See checkpoint entry below | Next run P7.1 blinded review. |
| P7.1 blind review and lock development slices | Recorded | See checkpoint entry below | Next establish five train-only folds. |
| P7.2 isolate training families | Recorded | See checkpoint entry below | Next P7.3, freeze feature selection on train folds. |
| P7.3 compare logistic control and title evidence | Recorded | See checkpoint entry below | Next P7.4, test interactions and remaining ranking errors on the preselected MQ inputs against E03, MQ and simpler Q. |
| P7.4 evaluate shallow boosting and pairwise ranking offline | Recorded | See checkpoint entry below | Stop at P7.5 pending an independently screened and adjudicated holdout under PLAN section 11.4. No WDC resplit qualifies. |
| P8.0 | Assessed, blocked | [Source and ground truth review](reports/p8-feasibility.md) | Obtain signed scope and independently authored source evidence |
| P8.1 | Assessed, blocked | Protected historical coverage unverified | Require existing custodian evidence without reopening v1 |
| P8.2 | Assessed, NO-GO | [Power and labor sensitivity](reports/p8-feasibility.md) | No powered, staffed frame approved |
| P8.3 | Stopped | Dual review and signed reference labels | No annotation |
| P8.4–5 | Blocked | Frozen Q parity, fictional rehearsal and external consumption registry | No holdout access |
| v1 portfolio | Complete | Native CPU demo, review screenshot, architecture, case study and synthetic checks | Maintain the closed research boundary |
| Supplier pilot | Outside v1 | Permission, sampling plan and adjudicated results | Keep export human-confirmed |

## Evidence register

- Confirmed by literature — WDC variants, published split sizes and sampled annotation noise. Primary links are in PLAN sections 2 and 4.
- Confirmed by model card — 384-dimensional MiniLM output and Apache-2.0 checkpoint license.
- Verified locally — archive access, exact filenames, groups, CPU, RAM, storage, NVIDIA driver and CPU smoke test. GPU execution and pilot impact remain unmeasured.
- All numerical acceptance targets are provisional design decisions. See P5 for the closed study measurements.

## Decision history

| ID | Decision | Reason to revisit |
|---|---|---|
| D01 | English supplier-to-SKU matching with mandatory review | Real feed requirements or independently validated automation |
| D02 | WDC 80% difficult, small, fully unseen test | Use restrictions or inconsistent split audit |
| D03 | Sparse baseline plus optional frozen MiniLM | Paired validation evidence and measured memory |
| D04 | Local single process, SQLite and exact search | Measured scale, latency or concurrent operator demand |
| D05 | Keep official pair evaluation separate from derived replay | Replace replay assumptions when representative feed labels exist |

## Maintenance

After each work session append an entry with date, phase, author, commit or document revision, changes, exact commands, environment, dataset and bundle hashes, result paths, failed checks, blockers and the next executable step. Update the ledger and HANDOFF current state together. Preserve earlier results when a decision changes. Amend PLAN first for scope or gate changes, including rationale and whether test results were already seen.

### Session 001 · 2026-12-27

Planning only. Compared shopping relevance, generic linkage and exact product matching. Chose CatalogLink. Defined evaluation and delivery checkpoints. No experimental evidence yet. Next authorized implementation session starts at P0.

### Session 002 · 2026-12-27 · Phase 0 started and blocked

Development is authorized on `main` in [panuza1/CatalogLink](https://github.com/panuza1/CatalogLink). The GitHub connection confirmed the repository is public and empty, with no initial commit. The Windows process runner failed before executing Git in both the default shell and cmd.exe. The file writer also failed to create the project directory. All three approved source documents were retrieved and checked for balanced code fences and valid relative cross-links for the repository import. The import is pending.

The official WDC table lists the 80% corner-case pairwise and multi-class archives at 21.5 MB and 2.4 MB respectively. Download and archive validation remain pending. The publisher makes the benchmark available for research download. A benchmark-specific redistribution grant was not located. Keep source data and derived artifacts out of the public repository. Common Crawl terms flag third-party rights in crawled material. [Official WDC downloads](https://webdatacommons.org/largescaleproductcorpus/wdc-products/index.html#downloads) · [Common Crawl terms](https://commoncrawl.org/terms-of-use)

**Checkpoint status** — P0 open. No commit, push, local Python test, archive checksum, split audit or hardware probe. The ledger above records the original planning baseline. Next action is to clone on the restored Windows runner, import the Markdown, and complete the local P0 checks before the first push.

### Session 003 · 2026-12-27 · P0 and P1

Cloned the public repository on unborn `main` in a dedicated directory below the Windows user profile. Creating the directory under Documents still failed. Verified the Markdown import against the three source documents, preserving Markdown structure and replacing private Drive links with relative repository links.

Both official WDC downloads ultimately returned HTTP 200. The structural audit passed without scoring the test split. The CPU probe's initial three-example fit predicted a single class with default regularization. The corrected probe exercises both classes and passed with the pinned environment. See the reports linked in the ledger.

Implemented validated catalog and offer CSVs, separate text input, WDC adapters and reproducible validation replay. `uv run --locked --no-sync ruff check .` and `uv run --locked --no-sync pytest -q` passed. Running `python -m cataloglink.cli prepare --pair var/downloads/80pair.zip --output PATH` twice produced byte-identical manifests with SHA-256 `d1b5e5cd1ee8b20991d221ff7bbbe893d1b06348a7540a32743188fef1545362`. Each had 400 answerable and 100 absent queries. Commit `877ed1c` passed hosted CI.

### Session 004 · 2026-12-27 · P2

Implemented and measured E00 exact title and E01 sparse logistic on validation. Ruff and 18 tests passed. A clean uv environment reproduced the aggregate results and private samples. The [baseline report](reports/p2-validation.md) has the exact command, timings and metrics. The sparse scorer reached 0.5599 pair F1, 99% candidate recall and 53.5% top-1. One correct strong suggestion is insufficient for the proposed release gates. Next run the P3 challengers before freezing a policy.

### Session 005 · 2026-12-27 · P3

Evaluated E02 through E05 on validation with the pinned CPU MiniLM checkpoint. After checking the additional gain from each component and resolving the lockfile attribution for the freeze, selected unmined E03 with both retrieval channels and disabled strong suggestions. Final bundle `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af` was frozen for `wdc80-small-unseen-v1`. The [ablation report](reports/p3-ablation.md) records the run and paired intervals. Ruff and 19 local tests passed. Windows denied access to pytest's default temp directory, so the passing run used a fresh `--basetemp var/pytest-…`. Next finish P4 and verify the CLI/service vertical slice before the locked study is opened.

### Session 006 · 2026-12-27 · P4

Verified the fictional local service and real frozen matching bundle before test scoring. CLI and service agreed on all five routes and 15 candidate positions. Scores differed by at most 0.000000196 across processes. The review and restart checks are in the [service report](reports/p4-service.md). Ruff and 23 local tests passed, including idempotent submission, stale revisions, resumable scoring and export corrections. Next run the single registered test and synthetic operational qualification.

### Session 007 · 2026-12-27 · P5

Ran `python -m cataloglink.cli evaluate-test --study-dir var/studies/wdc80-small-unseen-v1-locked --study-id wdc80-small-unseen-v1 --pair var/downloads/80pair.zip --weights var/models/all-MiniLM-L6-v2 --train-manifest var/manifests/wdc.json` once with Python 3.11.9 and Torch 2.16.0+cpu. Test pair F1 was 0.399, candidate recall was 400/400, and top-1 was 258/400. Strong suggestions stayed disabled. The frozen bundle SHA-256 is `40bdd27d636bd7bd32421a0d7759a2cfe27540b0570b72e0ab2b7772f89a67af`.

Ran the `benchmark` stage against that hash using 10,000 fictional SKUs and 1,000 supplier rows, with run output at `var/acceptance/p5-load`. All four operational gates passed. Ruff and 25 tests passed, including read-only and concurrent-review checks. Missing dense weights prevented startup as intended. The CPU build could not exercise CUDA ranking parity. [Qualification disposition](reports/wdc80-small-unseen-v1/release.md)

### Session 008 · 2026-12-27 · P6 · Codex

Shipped the application and research disposition in `b3ee7f3`. Hosted CI passed. Verified the fictional workflow in a new locked native environment and a network-disabled CPU container. Verified backup, restore and rollback for the fictional workflow and verified a separate restore using the frozen E03 model. The first offline image run completed, but the installed CLI differed from the committed source. Rebuilt and checked installed hashes against the checkout before exporting the final local image archive. Exact commands, image digest, archive checksum and row counts are in the [reproduction report](reports/p6-reproduction.md). The [demo](reports/demo.md) and [runbook](reports/runbook.md) use fictional fixtures. The locked study is closed.

### 2026-12-27 · Codex · P7.0 reproduce E03 and seal candidates

Baseline 82dd3d5, Python 3.11 CPU with the existing dense environment. Ran `python -m cataloglink.evaluation.p7.seal` offline with one thread. Verified audited member hashes before decoding. E03 matched all P1 assignments, 399/231/336 retrieved/first/top-three and TP/FP/FN/TN 436/537/64/1463. Private `var/p7/seal.json` records lock, encoder, bundle and cache hashes. Candidate SHA-256 `634065d1adebfa09cd0d299590a02e0fd1c5f9c3c140bf3eec5588ab7b503dde` covers 0/20/40% absence, ordered by maximum channel similarity then SKU. Five synthetic checks passed.

Next run P7.1 blinded review.

### 2026-12-27 · Codex · P7.1 blind review and lock development slices

From b5b9fe0 ran `python -m cataloglink.evaluation.p7.review`, tagged shuffled title panels privately before revealing scores and targets, then ran `review.reveal()` and `python -m cataloglink.evaluation.p7.slices`. Seed 42 drew 40/531 hard FP, 20/64 FN, 20/105 ranks 2-3, 20/63 deeper, 1/1 missing and 20/231 controls matched by brand availability and title length. 121 panels shared 256 offers and 116 unique anchor/reference pairs. Model/suffix tags appeared in 22/9/9/7/0/13 respectively (45 distinct errors), size/spec in 10/1/4/4/0/5 (19). Select model and quantity families. Among 40 ranking misses the code flag fired on 13 targets vs 5 winners, capacity on 4 vs 0. Same reviewer revisited eight dispute flags with brand and description evidence, four suspect positives including one repeated pair, two unresolved and two plausible negatives. All labels retained. Private var/p7 contains annotations, second pass, terms and gaps. Slices SHA-256 d5d2b466c1d77d41f4bcb194b709b377e0be0b0d1b47708ac4cc9d729a2d705d. Shared title terms plus explicit attributes approximate families, with 315/560 model and 152/285 quantity positive/negative pairs and 306/164 retrieval-nearest rivals. These overlapping slices are exploratory proxies.

Next establish five train-only folds.

### 2026-12-27 · Codex · P7.2 isolate training families

Five folds, 422 linked components. Each fit/held has 400/100 positives. Fit hard/easy, held hard/easy, excluded crossing negatives in fold order: 659/645 47/53 596, 654/637 61/34 614, 650/659 67/40 584, 655/629 62/40 614, 679/646 60/49 566. Zero entity or defined duplicate overlap. Six P7 tests pass. Run python -m cataloglink.evaluation.p7.folds. Manifest f38278a60874f1c13c2396a9e4b8ea77045a7841d5c18d0630c12759927192c6.

Next P7.3, freeze feature selection on train folds.

### 2026-12-27 - Codex - P7.3 compare logistic control and title evidence

Ruff and 52 tests passed. Two complete runs of python -m cataloglink.evaluation.p7.sweep produced identical scores. The initial partial run stopped at 1.19e-6 sparse drift on fold 3. Matching the index accumulation order restored parity at 1e-6. First full run used 4.64 CPU seconds, 4.93 elapsed, peak tree 187437056 bytes. See [tables](reports/p7-metrics.md). MQ selected by train mean best F1 (0.82263 vs Q 0.82249). MQ gained 0.03214 validation F1 but CI crossed zero and matched hard FPR fell only 4.2 points. Its top-1 gain CI touched zero and 20 hard false positives combined code disagreement with matching quantity evidence. Correction at P7.4: Q gained 0.029129 F1, below 0.03. Q cleared first-rank and quantity screens but lost too much model recall. Q remains a secondary comparison on reused validation.

Next P7.4, test interactions and remaining ranking errors on the preselected MQ inputs against E03, MQ and simpler Q.

### 2026-12-27 - Codex - P7.4 evaluate shallow boosting and pairwise ranking offline

On main after 6b28f12, Python 3.11.9 CPU. [Decisions and reproduction](reports/p7.md) and [aggregate measurements](reports/p7-metrics.md). All six configurations reproduced saved scores. Ruff and 55 tests passed. C cleared the validation pair screen vs E03 (F1 0.63520, gain CI 0.01426 to 0.07298), but its advantage over Q remains uncertain and top-three fell to 327/400. D placed 221/400 first. Correction to the earlier P7.3 assessment: Q gained 0.029129 F1, below 0.03. Q is the exploratory ranking lead at 242/400, gain CI 0.005 to 0.0525. Quantity passed, model discrimination failed. Q fictional load passed at 42.76 ms p95, 28.21 s batch and 0.538 GiB peak tree RSS. No promotion. E03 remains unchanged. Reprint private-run aggregates with python -m cataloglink.evaluation.p7.report --all.

Stop at P7.5 pending an independently screened and adjudicated holdout under PLAN section 11.4. No WDC resplit qualifies.

### 2026-12-27 · P8 planning audit

Reviewed main at 8aa868d, P7 reports, the scoring and policy paths, replay assumptions and the directory-local qualification guard. Checked the [USDA terms](https://fdc.nal.usda.gov/api-guide/) and [ABO registry](https://registry.opendata.aws/amazon-berkeley-objects/). Both are catalog leads. Neither establishes independent query provenance or adjudicated truth. A protected historical overlap check and an independently verifiable Q scorer are outstanding. All P8 sample sizes and gates are prospective. No data collected, models run, tests executed or locked split opened for this revision.

Next decision is P8.0 source feasibility with the rights owner and independent custodian. Keep the existing human-reviewed demo unchanged.

### 2026-12-27 · P8.0–2 feasibility disposition

Pushed the reviewed plan as 74b2943 after baseline 8aa868d. [Feasibility evidence](reports/p8-feasibility.md) records six public source groups and an authorized pilot path. No qualified independent data, historical exclusion attestation or verified Q parameter file was established. Verified E03, encoder files, P7 cache and prediction hashes read-only. No locked split access, data acquisition, training, annotation or holdout scoring.

Two identical runs of `python scripts/p8_feasibility.py` simulated 50,000 invented studies per scenario. Moderate 4,000/500 power was 80.48% for top-1 and 70.63%/70.51% for quantity/model rival wins. These are planning sensitivities only. At the floor, two reviewers and an adjudicator would need an estimated 1,268–2,537 person-hours under the stated assumptions. No staffing or preregistration is approved.

**NO-GO for P8.3.** Next step is an owner and custodian feasibility decision on rights and historical coverage, with no collection or model changes.

### 2026-12-27 · v1 portfolio documentation

Reviewed the checkout at `1779843` against the published aggregate reports, code and fixtures. Documented the architecture, locked E03 quality shortfall, exploratory P7 comparisons and P8 stop decision. The screenshot uses only fictional data. No dataset acquisition, research model fitting, locked split access or new qualification took place. The original E03 bundle digest remained unchanged.

A fresh Python 3.11.9 environment synced from the local uv 0.14.0 cache with the lockfile. The scripted loopback demo scored five offers, recorded four decision events, exported only `0004` → `B250` and verified rollback and restore. A separate fictional UI workspace passed health, readiness, browser rendering, backup and restore checks. Ruff passed. All 55 tests passed with a dedicated temp directory after Windows denied access to pytest's default location. The [quick start](README.md#verify-the-checkout) documents the workaround. Existing Docker and E03 load results remain historical.

No follow-on execution is scheduled. Preserve mandatory confirmation, disabled strong suggestions and the P8 NO-GO.
