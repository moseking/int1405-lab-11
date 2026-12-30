"""Application assembly, uniform errors and the OpenAPI contract."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from swagger_ui_bundle import swagger_ui_path
import yaml

from app.config import Settings
from app.errors import OrderConflict, OrderNotFound
from app.routes.orders import router
from app.services.orders import Orders

OPENAPI_VERSION = "3.0.3"
CONTRACT_DESCRIPTION = (
    "Local order API. PENDING orders may be replaced, deleted, paid or cancelled. "
    "A PAID order may be shipped. CANCELLED orders may be deleted. "
    "All order operations require an HS256 Bearer token."
)


def contract(api):
    result = get_openapi(title=api.title, version=api.version, openapi_version=OPENAPI_VERSION,
                         description=CONTRACT_DESCRIPTION, routes=api.routes)
    for path in result["paths"].values():
        for operation in path.values():
            operation["responses"].pop("422", None)
    schemas = result["components"]["schemas"]
    for unused in ("HTTPValidationError", "ValidationError"):
        schemas.pop(unused, None)
    return result


def error(status, code, message, headers=None):
    return JSONResponse(status_code=status, content={"code": code, "message": message}, headers=headers)


def create_app(settings=None):
    @asynccontextmanager
    async def lifespan(api):
        api.state.settings = settings or Settings.from_env()
        api.state.orders = Orders(api.state.settings.database)
        api.state.orders.initialize()
        yield

    api = FastAPI(title="Lab 11 Order Management", version="1.0.0", docs_url=None, redoc_url=None,
                  lifespan=lifespan)
    api.mount("/docs-assets", StaticFiles(directory=Path(swagger_ui_path)), name="docs-assets")
    api.include_router(router)

    @api.exception_handler(OrderNotFound)
    async def not_found(_request, exc):
        return error(404, "order_not_found", str(exc))

    @api.exception_handler(OrderConflict)
    async def conflict(_request, exc):
        return error(409, "order_conflict", str(exc))

    @api.exception_handler(RequestValidationError)
    async def bad_input(_request, _exc):
        return error(400, "invalid_request", "Invalid order ID or request body")

    @api.exception_handler(HTTPException)
    async def http_error(_request, exc):
        codes = {401: "invalid_token", 404: "not_found", 405: "method_not_allowed"}
        return error(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail), exc.headers)

    def openapi():
        if api.openapi_schema is None:
            api.openapi_schema = contract(api)
        return api.openapi_schema

    api.openapi = openapi

    @api.get("/openapi.yaml", include_in_schema=False)
    def yaml_contract():
        return Response(yaml.safe_dump(api.openapi(), sort_keys=False), media_type="application/yaml")

    @api.get("/docs", include_in_schema=False)
    async def swagger_ui(request: Request):
        root = request.scope.get("root_path", "").rstrip("/")
        return get_swagger_ui_html(openapi_url=f"{root}/openapi.json", title="Lab 11 API – Swagger UI",
                                   swagger_js_url=f"{root}/docs-assets/swagger-ui-bundle.js",
                                   swagger_css_url=f"{root}/docs-assets/swagger-ui.css",
                                   swagger_favicon_url=f"{root}/docs-assets/favicon-32x32.png",
                                   swagger_ui_parameters={"validatorUrl": None})

    return api


app = create_app()

