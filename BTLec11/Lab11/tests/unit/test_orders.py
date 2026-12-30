import tempfile
from pathlib import Path
import unittest

from pydantic import ValidationError

from app.errors import OrderConflict, OrderNotFound
from app.hateoas.links import order_links
from app.models.orders import Action, Status
from app.schemas.orders import EXAMPLE_ORDER, OrderInput
from app.services.orders import Orders


class ValidationTests(unittest.TestCase):
    def test_trims_customer_and_sku(self):
        order = OrderInput(customer=" Minh ", items=[{"sku": " A ", "quantity": 2, "unit_price_cents": 1}])
        self.assertEqual((order.customer, order.items[0].sku), ("Minh", "A"))

    def test_rejects_blank_customer_and_empty_items(self):
        for payload in ({**EXAMPLE_ORDER, "customer": " "}, {**EXAMPLE_ORDER, "items": []}):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                OrderInput.model_validate(payload)

    def test_rejects_negative_prices_and_noninteger_quantity(self):
        for field, value in (("quantity", True), ("quantity", 1.4), ("quantity", "2"), ("unit_price_cents", -1)):
            payload = {"customer": "Minh", "items": [{**EXAMPLE_ORDER["items"][0], field: value}]}
            with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                OrderInput.model_validate(payload)

    def test_rejects_invoked_status_in_input(self):
        with self.assertRaises(ValidationError):
            OrderInput.model_validate({**EXAMPLE_ORDER, "status": "PAID"})


class DomainTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.store = Orders(Path(folder) / "orders.db")
        self.store.initialize()
        self.payload = OrderInput.model_validate(EXAMPLE_ORDER)
        self.order = self.store.create(self.payload)

    def test_pay_then_ship_persists(self):
        oid = self.order.order_id
        self.assertEqual(self.store.transition(oid, Action.PAY).status, Status.PAID)
        self.assertEqual(self.store.transition(oid, Action.SHIP).status, Status.SHIPPED)
        self.assertEqual(self.store.get(oid).status, Status.SHIPPED)

    def test_cancel_is_terminal_and_can_be_deleted(self):
        oid = self.order.order_id
        self.assertEqual(self.store.transition(oid, Action.CANCEL).status, Status.CANCELLED)
        with self.assertRaises(OrderConflict):
            self.store.transition(oid, Action.PAY)
        self.store.delete(oid)
        with self.assertRaises(OrderNotFound):
            self.store.get(oid)

    def test_ship_pending_leaves_state_unchanged(self):
        with self.assertRaises(OrderConflict):
            self.store.transition(self.order.order_id, Action.SHIP)
        self.assertEqual(self.store.get(self.order.order_id), self.order)

    def test_paid_cannot_be_deleted_or_replaced(self):
        oid = self.order.order_id
        paid = self.store.transition(oid, Action.PAY)
        with self.assertRaisesRegex(OrderConflict, "Cannot delete paid order"):
            self.store.delete(oid)
        with self.assertRaises(OrderConflict):
            self.store.replace(oid, self.payload)
        self.assertEqual(self.store.get(oid), paid)

    def test_replace_pending_is_idempotent(self):
        oid = self.order.order_id
        payload = self.payload.model_copy(update={"customer": "Lan"})
        self.assertEqual(self.store.replace(oid, payload), self.store.replace(oid, payload))
        self.assertEqual(self.store.get(oid).payload, payload)

    def test_missing_cannot_transition(self):
        for action in Action:
            with self.subTest(action=action), self.assertRaises(OrderNotFound):
                self.store.transition(99, action)


class HypermediaTests(unittest.TestCase):
    def test_action_links_by_status(self):
        for status, actions in {Status.PENDING: {"pay", "cancel"}, Status.PAID: {"ship"},
                                Status.SHIPPED: set(), Status.CANCELLED: set()}.items():
            with self.subTest(status=status):
                links = order_links(102, status)
                self.assertEqual(set(links) - {"self", "collection"}, actions)
                self.assertEqual(links["self"].href, "/api/v1/orders/102")
                for action in actions:
                    self.assertEqual((links[action].method, links[action].href),
                                     ("POST", f"/api/v1/orders/102/{action}"))

