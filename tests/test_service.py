import csv
import io
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from cataloglink.contracts import ProductText
from cataloglink.demo import fictional_bundle
from cataloglink.storage.runtime import Workspace
from cataloglink.storage.store import Conflict
from cataloglink.web.app import create_app

FIXTURES = Path(__file__).parent / "fixtures"
CATALOG = (FIXTURES / "catalog.csv").read_bytes()
OFFERS = (FIXTURES / "offers.csv").read_bytes()


@pytest.fixture
def workspace(tmp_path):
    path = tmp_path / "demo.json"
    checksum = fictional_bundle(path)
    workspace = Workspace(tmp_path / "workspace")
    workspace.add_bundle(path, checksum)
    return workspace, checksum


def csrf(client):
    html = client.get("/").text
    return re.search(r'name="cataloglink-csrf" content="([^"]+)"', html).group(1)


def wait_job(client, job_id):
    started = monotonic()
    while monotonic() - started < 10:
        job = client.get(f"/jobs/{job_id}").json()
        if job["state"] in ("complete", "failed"):
            return job
        sleep(0.02)
    raise AssertionError("job did not reach a terminal state")


def test_web_confirmation_correction_and_immutable_pin(workspace):
    service, checksum = workspace
    app = create_app(service, checksum)
    with TestClient(app, base_url="http://localhost") as client:
        token = csrf(client)
        headers = {"x-cataloglink-csrf": token}
        assert client.get("/ready").status_code == 503
        assert client.post("/catalogs", content=CATALOG).status_code == 403
        assert (
            client.post(
                "/catalogs", content=CATALOG, headers={**headers, "origin": "http://example.test"}
            ).status_code
            == 403
        )
        assert client.get("/health", headers={"host": "example.test"}).status_code == 400
        assert (
            client.post(
                "/catalogs", content=b"x", headers={**headers, "content-length": "30000000"}
            ).status_code
            == 413
        )
        assert (
            client.post("/catalogs", content=b"sku_id,title\nA,\n", headers=headers).status_code
            == 422
        )
        created = client.post("/catalogs", content=CATALOG, headers=headers)
        assert created.status_code == 201, created.text
        catalog = created.json()["catalog_version"]
        assert client.get("/ready").json()["catalog"] == catalog
        job_headers = {**headers, "idempotency-key": "fictional-job"}
        submitted = client.post("/jobs", content=OFFERS, headers=job_headers)
        assert submitted.status_code == 202
        job = submitted.json()["job_id"]
        assert client.post("/jobs", content=OFFERS, headers=job_headers).json()["job_id"] == job
        assert client.post("/jobs", content=OFFERS + b"\n", headers=job_headers).status_code == 409
        finished = wait_job(client, job)
        assert finished["state"] == "complete" and finished["processed"] == 5
        new_catalog = b"sku_id,title\nNEW,New replacement catalog\n"
        assert client.post("/catalogs", content=new_catalog, headers=headers).status_code == 201
        assert client.get(f"/jobs/{job}").json()["catalog_version"] == catalog
        review = client.get(f"/jobs/{job}/review?row=1&q=A256")
        assert review.status_code == 200
        assert "Aster X4 256GB graphite" in review.text and "A256" in review.text
        assert "NEW,New replacement" not in review.text
        endpoint = f"/jobs/{job}/decisions"
        params = {"row_number": 1, "revision": 0, "action": "confirm", "sku_id": "A256"}
        assert client.post(endpoint, json=params, headers=headers).json() == {"revision": 1}
        assert client.post(endpoint, json=params, headers=headers).status_code == 409
        export = list(csv.DictReader(io.StringIO(client.get(f"/jobs/{job}/export").text)))
        assert [row["sku_id"] for row in export] == ["A256"]
        assert export[0]["offer_id"] == "0001"
        assert client.post(
            endpoint,
            json={"row_number": 1, "revision": 1, "action": "reject_all"},
            headers=headers,
        ).json() == {"revision": 2}
        assert list(csv.DictReader(io.StringIO(client.get(f"/jobs/{job}/export").text))) == []
        assert client.get("/summary").json()["events"] == 2


def test_recovery_from_committed_chunk_and_shared_cli_scores(workspace):
    service, checksum = workspace
    catalog, _ = service.import_catalog(CATALOG, checksum)
    batch = b"source,offer_id,title,brand\n" + b"".join(
        f"fiction,{row:03d},Aster X4 256GB graphite,Aster\n".encode() for row in range(35)
    )
    job, _ = service.submit("resume-job", batch)
    assert service.store.next_job() == job
    indexed = service.index(catalog)
    bundle = service.bundle(checksum)
    expected_rank = indexed.rank(ProductText("Aster X4 256GB graphite", "Aster"))
    route, reason = bundle.policy.decide(expected_rank)
    first = [(i, route, reason, expected_rank) for i in range(1, 33)]
    service.store.persist_scores(job, catalog, first)
    service.store.persist_scores(job, catalog, first)
    assert service.store.job(job)["processed"] == 32

    reopened = Workspace(service.root)
    with TestClient(create_app(reopened, checksum), base_url="http://localhost") as client:
        finished = wait_job(client, job)
        assert finished["rows"] == finished["processed"] == 35
        assert finished["state"] == "complete"
        assert "Aster X4 256GB graphite" in client.get(f"/jobs/{job}/review?row=35").text
    for number in (1, 32, 33, 35):
        row = reopened.store.review(job, number)
        assert row["route"] == route
        assert [(record["sku_id"], record["score"]) for record in row["candidates"]] == [
            (entry.sku_id, entry.score) for entry in expected_rank[:3]
        ]


def test_export_escapes_spreadsheet_formulas(workspace):
    service, checksum = workspace
    service.import_catalog(b"sku_id,title\n=A,Item\n", checksum)
    job, _ = service.submit("spreadsheet", b"source,offer_id,title\n+supplier,@1,Item\n")
    service.process(job)
    service.store.decision(job, 1, 0, "confirm", "=A")
    row = next(csv.DictReader(io.StringIO(service.store.export(job))))
    assert (row["source"], row["offer_id"], row["sku_id"]) == ("'+supplier", "'@1", "'=A")


def test_catalog_index_checksum_failure_and_ready_status(workspace):
    service, checksum = workspace
    catalog, _ = service.import_catalog(CATALOG, checksum)
    index_path = service.root / "catalogs" / catalog / "sparse.npz"
    index_path.write_bytes(index_path.read_bytes() + b" ")
    with TestClient(create_app(service, checksum), base_url="http://localhost") as client:
        assert client.get("/ready").status_code == 503


def test_read_only_database_never_acknowledges_submission(workspace, monkeypatch):
    service, checksum = workspace
    service.import_catalog(CATALOG, checksum)
    connect = service.store.connect

    def read_only():
        database = connect()
        database.execute("PRAGMA query_only=ON")
        return database

    with monkeypatch.context() as replacement:
        replacement.setattr(service.store, "connect", read_only)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            service.submit("disk-read-only", OFFERS)
    assert service.store.recent_jobs() == []
    job, created = service.submit("disk-read-only", OFFERS)
    assert created and service.store.job(job)["state"] == "pending"


def test_concurrent_review_has_one_winner(workspace):
    service, checksum = workspace
    service.import_catalog(CATALOG, checksum)
    job, _ = service.submit("review-race", OFFERS)
    service.process(job)

    def confirm(sku):
        try:
            return service.store.decision(job, 1, 0, "confirm", sku)
        except Conflict:
            return 0

    with ThreadPoolExecutor(2) as reviewers:
        assert sorted(reviewers.map(confirm, ("A128", "A256"))) == [0, 1]
    assert service.store.audit_summary()["events"] == 1
