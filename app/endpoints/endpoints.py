import logging
from logging.config import dictConfig

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import LOGGING_CONFIG
from app.core.telegram_pool import manager
from app.dependencies.db import get_db
from app.repositories.crud import get_active_users
from app.schemas.schemas import MessageRequest, TelegramSessionInitRequest, TelegramSessionConfirmRequest, ListenRequest
from app.services.telegram_auth import send_login_code, confirm_login
from app.services.telegram_listener import start_listening, stop_listening, is_listening
from app.services.services import send_all_msgs


router = APIRouter()

dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)


@router.post("/send")
async def send_message(data: MessageRequest, db: AsyncSession = Depends(get_db)):
    users_list = await get_active_users(db, limit=100)
    result = await send_all_msgs(users_list, data.message)
    return {"status": "ok", "info": result}


@router.post("/listen")
async def listen_chats(data: ListenRequest):
    if data.start:
        started = await start_listening()
        return {"status": "ok", "listening": True, "started": started}
    stopped = await stop_listening()
    return {"status": "ok", "listening": False, "stopped": stopped}


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "telegram_connected": manager.client is not None,
        "telegram_account_id": getattr(manager.account, "id", None),
        "listener_running": is_listening(),
    }


@router.post("/telegram/session/send_code")
async def telegram_send_code(data: TelegramSessionInitRequest):
    try:
        return await send_login_code(data.session_name, data.phone, data.force_sms)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/telegram/session/confirm")
async def telegram_confirm(data: TelegramSessionConfirmRequest):
    try:
        return await confirm_login(data.session_name, data.phone, data.code, data.password)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# TODO:
# 1. Move account switching logic into a dedicated orchestrator.
# 2. Add tests for the sending pipeline.
# 3. Implement chat listening endpoint.
