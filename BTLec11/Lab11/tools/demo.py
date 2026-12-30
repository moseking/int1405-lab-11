"""Capture the three slide-39 requests against a real local API process."""

import argparse
import json
from pathlib import Path
import secrets
import tempfile

import httpx

from app.auth.jwt_auth import issue_token
from app.schemas.orders import EXAMPLE_ORDER, OrderInput
from app.services.orders import Orders
from tools.live import LiveServer


def run_demo(log_dir):
    log_dir.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_hex(32)
    trace = []
    with tempfile.TemporaryDirectory(prefix="lab11-demo-") as folder:
        db = Path(folder) / "demo.sqlite3"
        store = Orders(db)
        store.initialize()
        store.create(OrderInput.model_validate(EXAMPLE_ORDER), fixture_id=102)
        token = issue_token(secret, "demo-user")
        with LiveServer(db, secret, log_dir / "demo-server.log") as server:
            trace.append(f"Lab 11 | Live HTTP demo | Uvicorn PID {server.pid} | {server.url}")
            route = "/api/v1/orders/102"
            with httpx.Client(base_url=server.url, timeout=5, trust_env=False) as client:
                unauthorized = client.get(route)
                assert unauthorized.status_code == 401 and unauthorized.json()["code"] == "invalid_token"
                trace.append(f"GET {route} without Bearer -> {unauthorized.status_code} {unauthorized.reason_phrase}")
                trace.append(json.dumps(unauthorized.json(), sort_keys=True))
                headers = {"Authorization": f"Bearer {token}"}
                cases = [("GET", route, 200), ("POST", f"{route}/pay", 200), ("DELETE", route, 409)]
                for method, path, code in cases:
                    response = client.request(method, path, headers=headers)
                    assert response.status_code == code, response.text
                    body = response.json()
                    if method == "GET":
                        assert body["status"] == "PENDING" and {"pay", "cancel"} <= body["_links"].keys()
                        detail = "Payload + HATEOAS _links returned."
                    elif method == "POST":
                        assert body["status"] == "PAID" and "ship" in body["_links"] and "pay" not in body["_links"]
                        detail = "JWT Validated | State Updated to PAID."
                    else:
                        assert body == {"code": "order_conflict", "message": "Cannot delete paid order"}
                        detail = body["message"] + "."
                    trace.append(f"{method} {path} -> {response.status_code} {response.reason_phrase} | {detail}")
                    trace.append(json.dumps(body, ensure_ascii=True, sort_keys=True))
                saved = client.get(route, headers=headers)
                assert saved.status_code == 200 and saved.json()["status"] == "PAID"
                trace.append(f"GET {route} after conflict -> {saved.status_code} {saved.json()['status']}")
                created = client.post("/api/v1/orders", headers=headers, json=EXAMPLE_ORDER)
                assert created.status_code == 201, created.text
                location = created.headers["Location"]
                assert created.json()["status"] == "PENDING"
                assert created.json()["_links"]["self"]["href"] == location
                trace.append(f"POST /api/v1/orders -> {created.status_code} {created.reason_phrase} | Location {location}")
                trace.append(json.dumps(created.json(), ensure_ascii=True, sort_keys=True))
    (log_dir / "demo.log").write_text("\n".join(trace) + "\n", encoding="utf-8")
    print("\n".join(trace))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=Path("logs"))
    run_demo(parser.parse_args().logs)

