from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.routes import control, demo, execution, paper, portfolio, risk, self_monitor, shadow, signals, simulation, system, traders
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db import imports  # noqa: F401
from app.db.base import Base
from app.db.session import engine
from app.ui import routes as ui


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.include_router(system.router)
    app.include_router(traders.router)
    app.include_router(signals.router)
    app.include_router(simulation.router)
    app.include_router(paper.paper_router)
    app.include_router(paper.approval_router)
    app.include_router(execution.router)
    app.include_router(portfolio.portfolio_router)
    app.include_router(portfolio.diagnostics_router)
    app.include_router(risk.router)
    app.include_router(control.router)
    app.include_router(demo.router)
    app.include_router(self_monitor.router)
    app.include_router(shadow.router)
    app.include_router(ui.router)
    app.mount("/static", StaticFiles(directory="static"), name="static")
    return app


app = create_app()
