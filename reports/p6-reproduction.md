# P6 reproduction and restore

Verified on 2026-12-27 from code commit `b3ee7f3`. The clean Windows install used CPython 3.11.9, uv 0.14.0 and a fresh noneditable environment populated from the existing uv cache with offline mode enabled. The CPU container used an isolated Docker Engine 29.1.3 instance under WSL, CPython 3.11.18 and the pinned Debian Bookworm base. Five installed source-file hashes matched the checkout.

| Check | Result |
| --- | --- |
| Locked install and native loopback demo | Pass |
| CPU image and demo with `--network none` | Pass |
| Fictional confirmation, later correction and confirmed-only export | Pass |
| SQLite backup, restore and historical export integrity | Pass |
| Revert catalog and its pinned bundle to the previous version | Pass |
| Restore of a private E03 workspace with copied pinned weights | Pass |
| Hosted Ruff and synthetic tests | [Pass on the application commit](https://github.com/panuza1/CatalogLink/actions/runs/52083483253) |

Both native and container demos scored five offers, preserved four decision events, exported one current confirmation and verified the restored export checksum. The native replay's export SHA-256 was `443691ac4d3059c9fcda8d35fefb98261bae3263a8798efe2e1ea11a7cce9690`. The container replay's export SHA-256 was `16cddc96797742988befd58b1c5dce80dffba02bad972cbfa6d64311c9447f2d`. Export checksums are compared within each restore drill because decisions have UTC timestamps.

A private frozen E03 workspace restored one catalog, five SKU rows, one completed job, five scored rows, 25 candidate rows, one decision event and one matching export checksum. Model files and database copies stay in the ignored workspace.

The verified CPU image `cataloglink:cpu-local` has image ID `sha256:c48e9fe90af30ff2564671cead07e8269ebc4cd69f1bff529420b3be593ce65d`. The local archive `var/release/cataloglink-cpu.tar` is 368,951,296 bytes with SHA-256 `352150ebea469293b0f7a40827dfd5c5802c326537bdf3ac45a70e8f716d9a00`. Its saved manifest and non-root configuration were verified. The image contains the source package and fictional demo fixtures. It uses the default CPU installation profile.

The following commands require the original private image archive. For a fresh checkout, [build the image from source](runbook.md#optional-docker-demo) instead.

```sh
docker load -i var/release/cataloglink-cpu.tar
docker run --rm --network none --entrypoint python cataloglink:cpu-local scripts/demo.py --output /demo/run
```

See the [runbook](runbook.md), [three-minute walkthrough](demo.md), [model card](model-card.md) and [research release disposition](wdc80-small-unseen-v1/release.md).
