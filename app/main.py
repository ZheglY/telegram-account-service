from contextlib import asynccontextmanager
from logging.config import dictConfig
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.endpoints.endpoints import router
from app.core.telegram_pool import manager
from app.core.logging_config import LOGGING_CONFIG

dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    try:
        await manager.connect()
        logger.info("Telegram manager connected")
    except Exception as exc:
        logger.warning(f"Failed to connect Telegram manager: {exc}")

    yield

    # Shutdown
    try:
        await manager.disconnect()
        logger.info("Telegram manager disconnected")
    except Exception as exc:
        logger.warning(f"Failed to disconnect Telegram manager: {exc}")


app = FastAPI(lifespan=lifespan)

app.include_router(
    router,
    prefix="/api",
    tags=["Users"],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# uvicorn app.main:app --reload
