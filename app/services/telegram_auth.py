import logging
from logging.config import dictConfig
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from app.core.config import api_id, api_hash, SESSIONS_DIR
from app.core.logging_config import LOGGING_CONFIG
from app.db.session import AsyncSessionLocal
from app.repositories.crud import upsert_telegram_account, get_account_by_session_name

"""
В этом файле реализуется:
1. Отправка кода send_login_code
- 
2. Подтверждение кода confirm_login
3. Сохранение аккаунта в БД
"""



dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)

# Временное хранилише кодов подтверждения 
_PENDING_CODES: dict[tuple[str, str], str] = {}


def _session_path(session_name: str) -> Path:
    """
    Функция определения путь к файлу .session
    """
    session_path = Path(session_name)
    if session_path.is_absolute() or session_path.parent != Path("."):
        return session_path
    return SESSIONS_DIR / session_path


def _type_name(value) -> str | None:
    """
    Функция возвращает имя типа объекта
    """
    if value is None:
        return None
    return type(value).__name__


async def send_login_code(session_name: str, phone: str, force_sms: bool = False) -> dict:
    """
    Функция отправляет код авторизации Telegram
    """
    session_path = _session_path(session_name) #получаем путь сессии
    client = TelegramClient(str(session_path), api_id, api_hash) # создаем клиента
    await client.connect()
    try:
        result = await client.send_code_request(phone, force_sms=force_sms) # отправляет код подтверждения
        _PENDING_CODES[(phone, session_name)] = result.phone_code_hash
        return {
            "status": "ok",
            "delivery": _type_name(result.type),
            "next_type": _type_name(getattr(result, "next_type", None)),
            "timeout": getattr(result, "timeout", None),
            "force_sms": force_sms,
        }
    finally:
        await client.disconnect()


async def confirm_login(session_name: str, phone: str, code: str, password: str | None) -> dict:
    """
    Функция подтверждает код и авториует аккаунт
    """
    async with AsyncSessionLocal() as session:
        if await get_account_by_session_name(session, session_name):
            raise RuntimeError("session_name is already used in the database")

    key = (phone, session_name)
    phone_code_hash = _PENDING_CODES.get(key)
    if not phone_code_hash:
        raise RuntimeError("No pending code for this phone/session_name. Call send_code first.")

    session_path = _session_path(session_name)
    client = TelegramClient(str(session_path), api_id, api_hash)
    await client.connect()
    try:
        try:
            await client.sign_in(phone=phone, code=code, phone_code_hash=phone_code_hash)
        except SessionPasswordNeededError:
            if not password:
                raise RuntimeError("Two-step verification enabled. Provide password.")
            await client.sign_in(password=password)
    finally:
        await client.disconnect()

    async with AsyncSessionLocal() as session:
        await upsert_telegram_account(session, phone=phone, session_name=session_name)
        await session.commit()

    _PENDING_CODES.pop(key, None)
    logger.info(f"Telegram account saved: {phone} ({session_name})")
    return {"status": "ok"}
