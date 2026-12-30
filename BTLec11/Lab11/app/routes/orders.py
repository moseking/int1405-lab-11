"""REST resources and named order transitions."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, Response

from app.auth.jwt_auth import require_bearer
from app.hateoas.links import ORDER_PATH, collection_link, order_href, represent
from app.models.orders import Action
from app.schemas.orders import DeletedOrder, ErrorBody, EXAMPLE_ORDER, Link, OrderCollection, OrderInput, OrderView
from app.services.orders import Orders

ERRORS = {
    400: {"model": ErrorBody, "description": "Invalid request body or order ID"},
    401: {"model": ErrorBody, "description": "Missing or invalid Bearer token",
          "headers": {"WWW-Authenticate": {"schema": {"type": "string"}, "example": "Bearer"}}},
    404: {"model": ErrorBody, "description": "Order not found"},
    409: {"model": ErrorBody, "description": "Operation conflicts with current order state"},
}
PENDING_EXAMPLE = {
    **EXAMPLE_ORDER, "order_id": 102, "status": "PENDING",
    "_links": {"self": {"href": order_href(102), "method": "GET"},
               "collection": {"href": ORDER_PATH, "method": "GET"},
               "pay": {"href": f"{order_href(102)}/pay", "method": "POST"},
               "cancel": {"href": f"{order_href(102)}/cancel", "method": "POST"}},
}
CREATED = {201: {"description": "Pending order created",
                 "headers": {"Location": {"schema": {"type": "string"}}},
                 "content": {"application/json": {"example": PENDING_EXAMPLE}}}}
router = APIRouter(prefix=ORDER_PATH, tags=["Orders"], dependencies=[Depends(require_bearer)])
OrderId = Annotated[int, Path(ge=1, le=2**63 - 1)]


def get_orders(request: Request):
    return request.app.state.orders


Store = Annotated[Orders, Depends(get_orders)]


def errors(*codes):
    return {code: ERRORS[code] for code in codes}


@router.get("", response_model=OrderCollection, responses=errors(401))
def list_orders(store: Store):
    return OrderCollection(items=[represent(order) for order in store.list()],
                           links={"self": collection_link(), "create": Link(href=ORDER_PATH, method="POST")})


@router.post("", status_code=201, response_model=OrderView, responses={**errors(400, 401), **CREATED})
def create_order(payload: OrderInput, response: Response, store: Store):
    order = store.create(payload)
    response.headers["Location"] = order_href(order.order_id)
    return represent(order)


@router.get("/{order_id}", response_model=OrderView,
            responses={**errors(400, 401, 404), 200: {"content": {"application/json": {"example": PENDING_EXAMPLE}}}})
def get_order(order_id: OrderId, store: Store):
    return represent(store.get(order_id))


@router.put("/{order_id}", response_model=OrderView, responses=errors(400, 401, 404, 409))
def replace_order(order_id: OrderId, payload: OrderInput, store: Store):
    """Fully replace customer and the entire items list on an existing PENDING order.

    Both fields are required. The order ID and status are managed by the server.
    """
    return represent(store.replace(order_id, payload))


@router.delete("/{order_id}", response_model=DeletedOrder, responses=errors(400, 401, 404, 409))
def delete_order(order_id: OrderId, store: Store):
    """Delete a PENDING or CANCELLED order."""
    store.delete(order_id)
    return DeletedOrder(order_id=order_id, deleted=True, links={"collection": collection_link()})


@router.post("/{order_id}/pay", response_model=OrderView, responses=errors(400, 401, 404, 409))
def pay_order(order_id: OrderId, store: Store):
    """Transition from PENDING to PAID."""
    return represent(store.transition(order_id, Action.PAY))


@router.post("/{order_id}/cancel", response_model=OrderView, responses=errors(400, 401, 404, 409))
def cancel_order(order_id: OrderId, store: Store):
    """Transition from PENDING to CANCELLED."""
    return represent(store.transition(order_id, Action.CANCEL))


@router.post("/{order_id}/ship", response_model=OrderView, responses=errors(400, 401, 404, 409))
def ship_order(order_id: OrderId, store: Store):
    """Transition from PAID to SHIPPED."""
    return represent(store.transition(order_id, Action.SHIP))

