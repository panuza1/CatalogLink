# P4 local application checkpoint

The service and CLI independently imported the five-item fictional catalog and completed the five-row supplier batch with frozen E03. All five routes and their reason codes, all 15 top-three candidate positions and all conflict sets agreed. The maximum absolute score delta was 0.000000196 across the two processes, within the 0.000001 verification tolerance. An initial exact float comparison exposed that drift. The acceptance check compares ordering and routes exactly and scores within tolerance.

The service rendered all five review pages, confirmed offer 0001 to A256 from the pinned catalog and returned it in the export. Earlier integration tests also confirmed a correction removes the prior mapping while preserving both decision events. A stale revision and a changed payload under an existing idempotency key returned 409. A restart after the first 32 rows of a 35-row job scored the last three without adding duplicates. Catalog replacement left the original job tied to its prior catalog. Readiness rejected an index with a changed checksum.

The local test suite passed 23 tests with no model downloads. The private parity result is `var/acceptance/p4-parity.json`. The fixture test client used localhost and the release bind is 127.0.0.1.
