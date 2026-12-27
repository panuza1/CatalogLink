import argparse
import csv
import io
import json
import re
import socket
import time
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen

import uvicorn

from cataloglink.demo import fictional_bundle
from cataloglink.storage.backup import backup_workspace, restore_workspace
from cataloglink.storage.runtime import Workspace
from cataloglink.storage.store import digest
from cataloglink.web.app import create_app

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def run_demo(output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    primary = output / "demo.json"
    signature = fictional_bundle(primary)
    workspace = Workspace(output / "workspace")
    workspace.add_bundle(primary, signature)

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(workspace, signature),
                log_level="warning",
                access_log=False,
                proxy_headers=False,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()

        def read(url: str, payload: bytes | None = None, **headers) -> bytes:
            request = Request(origin + url, data=payload, headers=headers)
            with urlopen(request, timeout=5) as response:
                return response.read()

        def post(url: str, payload: bytes, **headers) -> dict:
            return json.loads(read(url, payload, **header, **headers))

        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            home = read("/").decode()
            csrf = re.search(r'name="cataloglink-csrf" content="([^"]+)"', home)
            require(csrf is not None, "demo site did not provide a session token")
            header = {"x-cataloglink-csrf": csrf[1], "origin": origin}
            active = post("/catalogs", (FIXTURES / "catalog.csv").read_bytes())["catalog_version"]
            job = post(
                "/jobs", (FIXTURES / "offers.csv").read_bytes(), **{"idempotency-key": "demo"}
            )["job_id"]
            for _ in range(100):
                state = json.loads(read(f"/jobs/{job}"))
                if state["state"] in ("complete", "failed"):
                    break
                time.sleep(0.05)
            require(
                state["state"] == "complete" and state["processed"] == 5,
                "demo did not score five rows",
            )

            def decide(row: int, revision: int, action: str, sku: str | None = None) -> dict:
                return post(
                    f"/jobs/{job}/decisions",
                    json.dumps(
                        {"row_number": row, "revision": revision, "action": action, "sku_id": sku}
                    ).encode(),
                    **{"content-type": "application/json"},
                )

            url = f"/jobs/{job}/export"
            review = read(f"/jobs/{job}/review?row=1").decode()
            require("Aster X4 256GB graphite" in review, "offer review did not render")
            first = decide(1, 0, "confirm", "A256")
            require(
                first["revision"] == 1 and b"0001,A256" in read(url), "initial confirmation missing"
            )
            near = read(f"/jobs/{job}/review?row=2").decode()
            require("Aster X4 case" in near, "accessory case did not render")
            absent = read(f"/jobs/{job}/review?row=3").decode()
            require("Aster X9 512 GB" in absent, "absent offer did not render")
            decide(3, 0, "reject_all")
            decide(4, 0, "confirm", "B250")
            corrected = decide(1, 1, "reject_all")
            export = read(url)
            rows = list(csv.DictReader(io.StringIO(export.decode())))
            require(corrected["revision"] == 2, "correction did not advance revision")
            require(
                [(row["offer_id"], row["sku_id"]) for row in rows] == [("0004", "B250")],
                "export does not equal latest confirmations",
            )
            (output / "confirmed.csv").write_bytes(export)
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            require(not thread.is_alive(), "demo server did not stop")

    copied = backup_workspace(workspace, output / "backup")
    alternate = output / "alternate.json"
    second_hash = fictional_bundle(alternate, study_id="fictional-rollback")
    workspace.add_bundle(alternate, second_hash)
    next_version, _ = workspace.import_catalog(
        b"sku_id,title\nDEMO,Replacement catalog\n", second_hash
    )
    require(next_version != active, "alternate version did not differ")
    require(workspace.store.active()["bundle_version"] == second_hash, "new bundle is not active")
    workspace.index(active, verify=True)
    workspace.store.activate(active)
    require(workspace.store.active()["bundle_version"] == signature, "bundle rollback failed")
    require(workspace.store.export(job).encode() == export, "catalog rollback changed audit export")
    restored = restore_workspace(output / "backup", output / "restored")
    restored_workspace = Workspace(output / "restored")
    require(restored_workspace.store.export(job).encode() == export, "restored export differs")
    report = {
        "fictional_rows": 5,
        "confirmation_then_correction": True,
        "latest_confirmed_export_rows": len(rows),
        "export_sha256": digest(export),
        "catalog_and_bundle_rollback": True,
        "backed_up_rows": copied["counts"],
        "verified_restored_exports": restored["verified_exports"],
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    print(json.dumps(run_demo(parser.parse_args().output), indent=2))
