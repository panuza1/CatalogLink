# Three-minute CatalogLink demo

Use the [runbook](runbook.md) to open the fictional demo. The script in `scripts/demo.py` performs the same workflow through the loopback API and writes an export, backup and verification report under its output directory.

| Time | Action |
| --- | --- |
| 0:00–0:30 | Import the five catalog SKUs and the supplier batch. Open the completed job. |
| 0:30–1:05 | Open offer 0001 for the Aster X4 256 GB. Compare the candidate titles, model codes and capacities. Use catalog search for A256 if needed. Confirm A256 and open the resulting CSV. |
| 1:05–1:35 | Review the Aster X4 case. Compare the accessory to the phone variants before taking a decision. |
| 1:35–2:00 | Open offer 0003, the absent Aster X9. Search the catalog and reject all candidates. |
| 2:00–2:25 | Confirm B250 for offer 0004. Return to offer 0001 and correct the decision to Reject all. Download the export again. It now contains only the B250 mapping. |
| 2:25–3:00 | Show the [test results](wdc80-small-unseen-v1/release.md), [baseline comparison](p3-ablation.md) and [restore and rollback procedure](runbook.md). Mention the difference between candidate retrieval and the final rank, and the always-reviewed release scope. |
