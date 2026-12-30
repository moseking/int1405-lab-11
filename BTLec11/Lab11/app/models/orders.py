"""Order states and allowed operations."""

from enum import StrEnum


class Status(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"
    CANCELLED = "CANCELLED"
    SHIPPED = "SHIPPED"


class Action(StrEnum):
    PAY = "pay"
    CANCEL = "cancel"
    SHIP = "ship"


TRANSITIONS = {
    Status.PENDING: {Action.PAY: Status.PAID, Action.CANCEL: Status.CANCELLED},
    Status.PAID: {Action.SHIP: Status.SHIPPED},
    Status.CANCELLED: {},
    Status.SHIPPED: {},
}
DELETABLE = frozenset({Status.PENDING, Status.CANCELLED})

