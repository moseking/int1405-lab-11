"""Domain failures shared by the service and HTTP adapter."""


class OrderNotFound(Exception):
    pass


class OrderConflict(Exception):
    pass

