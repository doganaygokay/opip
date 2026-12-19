"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.api.v1 import router as v1_router
from app.auth.dependencies import limit_to_scope
from app.core.config import get_settings
from app.core.database import create_database_engine
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.core.logging import configure_logging
from app.core.middleware import log_requests, reject_cross_site
from app.services import access

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_database_engine(settings)
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    # Clusters outside the scope of a request are hidden from every query it makes.
    event.listen(app.state.session_factory, "do_orm_execute", limit_to_scope)
    app.state.login_throttle = access.LoginThrottle(
        settings.login_max_failures, settings.login_lock_minutes
    )
    logger.info("startup", extra={"version": __version__, "environment": settings.environment})
    try:
        yield
    finally:
        engine.dispose()
        logger.info("shutdown")


async def database_unavailable(_request: Request, error: Exception) -> JSONResponse:
    logger.error("database_unavailable", extra={"error_type": type(error).__name__})
    return JSONResponse({"detail": "Database is unavailable"}, status_code=503)


_STATUS_BY_ERROR: dict[type[Exception], int] = {
    NotFoundError: 404,
    ConflictError: 409,
    InvalidInputError: 422,
}


async def service_error(_request: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=_STATUS_BY_ERROR[type(error)])


def create_app() -> FastAPI:
    problem = get_settings().login_problem()
    if problem:
        raise RuntimeError(problem)
    app = FastAPI(
        title="OPIP API",
        summary="OpenShift Predictive Intelligence Platform",
        version=__version__,
        lifespan=lifespan,
    )
    app.middleware("http")(reject_cross_site)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=get_settings().allowed_hosts)
    app.middleware("http")(log_requests)  # added last, so it wraps and logs the others
    for error_type in _STATUS_BY_ERROR:
        app.add_exception_handler(error_type, service_error)
    app.add_exception_handler(OperationalError, database_unavailable)
    app.add_exception_handler(PoolTimeoutError, database_unavailable)
    app.include_router(v1_router)
    return app


app = create_app()
