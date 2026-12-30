"""Input and output representations for the HTTP API."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, WithJsonSchema

from app.models.orders import Status

Customer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Sku = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]

EXAMPLE_ORDER = {
    "customer": "Minh",
    "items": [{"sku": "BOOK-11", "quantity": 2, "unit_price_cents": 1250}],
}


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sku: Sku
    quantity: Annotated[int, Field(strict=True, ge=1, le=1000)]
    unit_price_cents: Annotated[int, Field(strict=True, ge=1, le=100_000_000)]


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": EXAMPLE_ORDER})

    customer: Customer
    items: Annotated[list[LineItem], Field(min_length=1, max_length=50)]


class Link(BaseModel):
    href: str
    method: Literal["GET", "POST"]


class OrderView(OrderInput):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, json_schema_extra={})

    order_id: int
    status: Status
    links: dict[str, Link] = Field(
        alias="_links",
        description="HATEOAS relations map to href and method. Every order has self and collection. "
                    "PENDING adds pay and cancel, PAID adds ship. SHIPPED and CANCELLED have no transitions.",
    )


class OrderCollection(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    items: list[OrderView]
    links: dict[str, Link] = Field(alias="_links")


class DeletedOrder(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    order_id: int
    deleted: Annotated[Literal[True], WithJsonSchema({"type": "boolean", "enum": [True]})]
    links: dict[str, Link] = Field(alias="_links")


class ErrorBody(BaseModel):
    code: str
    message: str


