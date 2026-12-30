from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import secrets
import tempfile
import unittest

import httpx
import jwt
from openapi_spec_validator import validate
import yaml

from app.auth.jwt_auth import issue_token
from app.config import ISSUER, AUDIENCE
from app.schemas.orders import EXAMPLE_ORDER
from tools.live import LiveServer

ORDERS = "/api/v1/orders"
ROOT = Path(__file__).resolve().parents[3]


class LiveApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.secret = secrets.token_hex(32)
        cls.server = cls.enterClassContext(LiveServer(cls.folder / "orders.db", cls.secret, cls.folder / "server.log"))
        bearer = issue_token(cls.secret, "integration")
        cls.client = cls.enterClassContext(httpx.Client(base_url=cls.server.url, timeout=6, trust_env=False,
                                                        headers={"Authorization": f"Bearer {bearer}"}))

    def new_order(self):
        response = self.client.post(ORDERS, json=EXAMPLE_ORDER)
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["status"], "PENDING")
        self.assertEqual(body["customer"], EXAMPLE_ORDER["customer"])
        self.assertEqual(body["items"], EXAMPLE_ORDER["items"])
        self.assertEqual(response.headers["Location"], body["_links"]["self"]["href"])
        return body

    def check_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(set(body), {"code", "message"})
        self.assertEqual(body["code"], code)
        return body

    def actions(self, order):
        return {name for name, link in order["_links"].items() if link["method"] == "POST"}

    def test_create_order_body_and_location(self):
        order = self.new_order()
        self.assertGreater(order["order_id"], 0)
        self.assertEqual(self.actions(order), {"pay", "cancel"})

    def test_list_order_and_collection_links(self):
        order = self.new_order()
        reply = self.client.get(ORDERS)
        self.assertEqual(reply.status_code, 200)
        listing = reply.json()
        self.assertIn(order, listing["items"])
        self.assertEqual(listing["_links"]["create"], {"href": ORDERS, "method": "POST"})

    def test_get_pending_order_and_links(self):
        order = self.new_order()
        response = self.client.get(order["_links"]["self"]["href"])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), order)
        self.assertEqual(order["_links"]["pay"], {"href": f"{ORDERS}/{order['order_id']}/pay", "method": "POST"})

    def test_put_updates_payload_and_repeat_keeps_state(self):
        path = self.new_order()["_links"]["self"]["href"]
        new = {**EXAMPLE_ORDER, "customer": "New buyer"}
        response = self.client.put(path, json=new)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body["customer"], body["status"]), ("New buyer", "PENDING"))
        self.assertEqual(self.client.put(path, json=new).json(), body)
        self.assertEqual(self.client.get(path).json(), body)

    def test_pay_and_ship_links_change_and_persist(self):
        order = self.new_order()
        pay = self.client.post(order["_links"]["pay"]["href"])
        self.assertEqual(pay.status_code, 200)
        paid = pay.json()
        self.assertEqual(paid["status"], "PAID")
        self.assertEqual(self.actions(paid), {"ship"})
        ship = self.client.post(paid["_links"]["ship"]["href"])
        self.assertEqual(ship.status_code, 200)
        shipped = ship.json()
        self.assertEqual(shipped["status"], "SHIPPED")
        self.assertEqual(self.actions(shipped), set())
        self.assertEqual(self.client.get(order["_links"]["self"]["href"]).json(), shipped)

    def test_cancel_removes_transition_links(self):
        order = self.new_order()
        cancel = self.client.post(order["_links"]["cancel"]["href"])
        self.assertEqual(cancel.status_code, 200)
        cancelled = cancel.json()
        self.assertEqual(cancelled["status"], "CANCELLED")
        self.assertEqual(self.actions(cancelled), set())
        self.assertEqual(self.client.get(order["_links"]["self"]["href"]).json(), cancelled)

    def test_delete_pending_and_then_missing(self):
        order = self.new_order()
        path = order["_links"]["self"]["href"]
        deleted = self.client.delete(path)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json(), {"order_id": order["order_id"], "deleted": True,
                                          "_links": {"collection": {"href": ORDERS, "method": "GET"}}})
        self.check_error(self.client.get(path), 404, "order_not_found")
        self.check_error(self.client.delete(path), 404, "order_not_found")

    def test_paid_delete_conflict_keeps_paid_body(self):
        order = self.new_order()
        paid = self.client.post(order["_links"]["pay"]["href"]).json()
        path = order["_links"]["self"]["href"]
        body = self.check_error(self.client.delete(path), 409, "order_conflict")
        self.assertEqual(body["message"], "Cannot delete paid order")
        self.assertEqual(self.client.get(path).json(), paid)

    def test_auth_required_for_every_operation(self):
        order = self.new_order()
        item = order["_links"]["self"]["href"]
        paths = [("GET", ORDERS), ("POST", ORDERS), ("GET", item), ("PUT", item),
                 ("DELETE", item), ("POST", item + "/pay"),
                 ("POST", item + "/cancel"), ("POST", item + "/ship")]
        with httpx.Client(base_url=self.server.url, timeout=6, trust_env=False) as client:
            for method, path in paths:
                with self.subTest(method=method, path=path):
                    args = {"json": EXAMPLE_ORDER} if (method, path) in {("POST", ORDERS), ("PUT", item)} else {}
                    failed = client.request(method, path, **args)
                    self.check_error(failed, 401, "invalid_token")
                    self.assertEqual(failed.headers["WWW-Authenticate"], "Bearer")
        self.assertEqual(self.client.get(item).json(), order)

    def test_wrong_signature_expired_and_malformed_tokens(self):
        expired = jwt.encode({"sub": "integration", "iss": ISSUER, "aud": AUDIENCE, "iat": 0, "exp": 1},
                             self.secret, algorithm="HS256")
        malformed_claim = jwt.encode({"sub": "integration", "iss": ISSUER, "aud": AUDIENCE,
                                      "iat": [], "exp": 2**31}, self.secret, algorithm="HS256")
        for token in (issue_token(secrets.token_hex(32), "other"), expired, "not-a-jwt", malformed_claim):
            with self.subTest(category=len(token)):
                response = self.client.get(ORDERS, headers={"Authorization": f"Bearer {token}"})
                self.check_error(response, 401, "invalid_token")

    def test_unknown_order_and_actions_return_404(self):
        path = f"{ORDERS}/9000000"
        self.check_error(self.client.get(path), 404, "order_not_found")
        for action in ("pay", "ship", "cancel"):
            with self.subTest(action=action):
                self.check_error(self.client.post(f"{path}/{action}"), 404, "order_not_found")

    def test_invalid_request_and_malformed_json_return_400(self):
        self.check_error(self.client.post(ORDERS, json={**EXAMPLE_ORDER, "status": "PAID"}), 400, "invalid_request")
        self.check_error(self.client.post(ORDERS, content="{", headers={"Content-Type": "application/json"}),
                         400, "invalid_request")
        self.check_error(self.client.get(f"{ORDERS}/0"), 400, "invalid_request")

    def test_invalid_transition_does_not_modify_order(self):
        order = self.new_order()
        path = order["_links"]["self"]["href"]
        self.check_error(self.client.post(f"{path}/ship"), 409, "order_conflict")
        self.assertEqual(self.client.get(path).json(), order)

    def test_concurrent_transitions_have_one_winner(self):
        order = self.new_order()
        path = order["_links"]["self"]["href"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            winner_and_loser = list(pool.map(self.client.post, (path + "/pay", path + "/cancel")))
        self.assertEqual(sorted(r.status_code for r in winner_and_loser), [200, 409])
        winner = next(r.json() for r in winner_and_loser if r.status_code == 200)
        self.assertEqual(self.client.get(path).json(), winner)

    def test_bad_authorization_scheme_and_multiple_headers(self):
        valid = ("Authorization", "Bearer " + issue_token(self.secret, "tester"))
        with httpx.Client(base_url=self.server.url, trust_env=False, timeout=6) as client:
            for headers in ([("Authorization", "Basic abc")], [("Authorization", "Bearer")],
                            [valid, valid], [valid, ("Authorization", "Bearer invalid")]):
                response = client.get(ORDERS, headers=headers)
                self.check_error(response, 401, "invalid_token")
                self.assertEqual(response.headers["WWW-Authenticate"], "Bearer")

    def test_put_requires_full_body_and_replaces_items(self):
        original = self.new_order()
        path = original["_links"]["self"]["href"]
        for partial in ({"customer": "Lan"}, {"items": EXAMPLE_ORDER["items"]}):
            self.check_error(self.client.put(path, json=partial), 400, "invalid_request")
            self.assertEqual(self.client.get(path).json(), original)
        updated = {"customer": "Lan", "items": [{"sku": "OTHER", "quantity": 1, "unit_price_cents": 50}]}
        response = self.client.put(path, json=updated)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(path).json(), {**original, **updated})

    def test_direct_actions_on_paid_and_terminal_states(self):
        for steps in (("pay",), ("pay", "ship"), ("cancel",)):
            order = self.new_order()
            path = order["_links"]["self"]["href"]
            for action in steps:
                order = self.client.post(order["_links"][action]["href"]).json()
            blocked = {"pay", "cancel", "ship"} - ({"ship"} if steps == ("pay",) else set())
            for action in blocked:
                self.check_error(self.client.post(f"{path}/{action}"), 409, "order_conflict")
            self.check_error(self.client.put(path, json=EXAMPLE_ORDER), 409, "order_conflict")
            self.assertEqual(self.client.get(path).json(), order)
            if steps == ("cancel",):
                self.assertEqual(self.client.delete(path).status_code, 200)
                self.check_error(self.client.get(path), 404, "order_not_found")
            else:
                self.check_error(self.client.delete(path), 409, "order_conflict")

    def test_contract_bodies_and_errors(self):
        contract = self.client.get("/openapi.json").json()
        schemas = contract["components"]["schemas"]
        self.assertEqual(set(schemas["OrderInput"]["required"]), {"customer", "items"})
        self.assertIn("HATEOAS", schemas["OrderView"]["properties"]["_links"]["description"])
        for path, operations in contract["paths"].items():
            for verb, operation in operations.items():
                if verb == "put" or (verb == "post" and path == ORDERS):
                    self.assertTrue(operation["requestBody"]["required"])
                    self.assertEqual(operation["requestBody"]["content"]["application/json"]["schema"]["$ref"],
                                     "#/components/schemas/OrderInput")
                for status, response in operation["responses"].items():
                    ref = response["content"]["application/json"]["schema"]["$ref"]
                    if int(status) >= 400:
                        self.assertEqual(ref, "#/components/schemas/ErrorBody")

    def test_contract_matches_export_and_docs_assets_load(self):
        schema = self.client.get("/openapi.json")
        self.assertEqual(schema.status_code, 200)
        self.assertEqual(schema.json()["openapi"], "3.0.3")
        validate(schema.json())
        local = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
        self.assertEqual(local, schema.json())
        exported = self.client.get("/openapi.yaml")
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(yaml.safe_load(exported.text), local)
        expected = {ORDERS: {"get", "post"}, ORDERS + "/{order_id}": {"get", "put", "delete"}}
        for action in ("pay", "cancel", "ship"):
            expected[f"{ORDERS}/{{order_id}}/{action}"] = {"post"}
        self.assertEqual({p: set(m) for p, m in local["paths"].items()}, expected)
        for operations in local["paths"].values():
            for op in operations.values():
                self.assertIn({"BearerJWT": []}, op["security"])
                self.assertIn("401", op["responses"])
                self.assertNotIn("422", op["responses"])
        docs = self.client.get("/docs")
        self.assertEqual(docs.status_code, 200)
        self.assertIn("/docs-assets/swagger-ui-bundle.js", docs.text)
        asset = self.client.get("/docs-assets/swagger-ui-bundle.js")
        self.assertEqual(asset.status_code, 200)
        self.assertIn("SwaggerUIBundle", asset.text[:20000])

