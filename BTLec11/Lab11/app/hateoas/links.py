"""State-dependent hypermedia derived from the same transition table as the service."""

from app.models.orders import Status, TRANSITIONS
from app.schemas.orders import Link, OrderView

ORDER_PATH = "/api/v1/orders"


def order_href(order_id):
    return f"{ORDER_PATH}/{order_id}"


def collection_link():
    return Link(href=ORDER_PATH, method="GET")


def order_links(order_id: int, status: Status):
    href = order_href(order_id)
    links = {"self": Link(href=href, method="GET"), "collection": collection_link()}
    for action in TRANSITIONS[status]:
        links[action.value] = Link(href=f"{href}/{action.value}", method="POST")
    return links


def represent(order):
    return OrderView(order_id=order.order_id, status=order.status,
                     links=order_links(order.order_id, order.status), **order.payload.model_dump())

