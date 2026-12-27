CREATE TABLE IF NOT EXISTS bundles (
    version TEXT PRIMARY KEY,
    mode TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS catalogs (
    version TEXT PRIMARY KEY,
    bundle_version TEXT NOT NULL REFERENCES bundles(version),
    source_sha TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS active_catalog (
    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
    version TEXT NOT NULL REFERENCES catalogs(version)
);
CREATE TABLE IF NOT EXISTS catalog_items (
    catalog_version TEXT NOT NULL REFERENCES catalogs(version),
    sku_id TEXT NOT NULL,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    description TEXT NOT NULL,
    PRIMARY KEY (catalog_version, sku_id)
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload_sha TEXT NOT NULL,
    catalog_version TEXT NOT NULL REFERENCES catalogs(version),
    bundle_version TEXT NOT NULL REFERENCES bundles(version),
    state TEXT NOT NULL CHECK(state IN ('pending', 'running', 'failed', 'complete')),
    submitted_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS job_rows (
    job_id TEXT NOT NULL REFERENCES jobs(id),
    row_number INTEGER NOT NULL,
    source TEXT NOT NULL,
    offer_id TEXT NOT NULL,
    title TEXT NOT NULL,
    brand TEXT NOT NULL,
    description TEXT NOT NULL,
    route TEXT,
    reason TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_id, row_number),
    UNIQUE (job_id, source, offer_id)
);
CREATE TABLE IF NOT EXISTS candidates (
    job_id TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    catalog_version TEXT NOT NULL,
    sku_id TEXT NOT NULL,
    rank INTEGER NOT NULL,
    score REAL NOT NULL,
    sparse REAL NOT NULL,
    dense REAL,
    conflicts TEXT NOT NULL,
    PRIMARY KEY (job_id, row_number, sku_id),
    UNIQUE (job_id, row_number, rank),
    FOREIGN KEY (job_id, row_number) REFERENCES job_rows(job_id, row_number),
    FOREIGN KEY (catalog_version, sku_id) REFERENCES catalog_items(catalog_version, sku_id)
);
CREATE TABLE IF NOT EXISTS decision_events (
    job_id TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('confirm', 'reject_all', 'defer')),
    catalog_version TEXT NOT NULL,
    sku_id TEXT,
    created_at TEXT NOT NULL,
    PRIMARY KEY (job_id, row_number, revision),
    FOREIGN KEY (job_id, row_number) REFERENCES job_rows(job_id, row_number),
    FOREIGN KEY (catalog_version, sku_id) REFERENCES catalog_items(catalog_version, sku_id),
    CHECK ((action = 'confirm' AND sku_id IS NOT NULL) OR (action <> 'confirm' AND sku_id IS NULL))
);
CREATE INDEX IF NOT EXISTS pending_jobs ON jobs(state, submitted_at);
CREATE INDEX IF NOT EXISTS pending_rows ON job_rows(job_id, route, row_number);
