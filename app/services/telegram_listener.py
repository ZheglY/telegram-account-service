import logging
from logging.config import dictConfig

from telethon import events

from app.core.logging_config import LOGGING_CONFIG
from app.core.telegram_pool import manager
from app.db.session import AsyncSessionLocal
from app.repositories.crud import upsert_user_from_sender


dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)

_listener_running = False
_listener_handler = None


def is_listening() -> bool:
    return _listener_running


async def start_listening() -> bool:
    global _listener_running, _listener_handler

    if _listener_running:
        logger.info("Telegram listener already running")
        return False

    if manager.client is None:
        logger.info("Telegram client not connected; connecting before listener start")
        await manager.connect()

    client = manager.client

    async def _handler(event: events.NewMessage.Event):
        if not event.sender_id:
            return
        if event.out:
            return

        sender = await event.get_sender()
        if sender is None:
            return
        if getattr(sender, "bot", False):
            return

        if not getattr(sender, "username", None):
            logger.info("Incoming user %s has no public username", event.sender_id)

        async with AsyncSessionLocal() as session:
            user = await upsert_user_from_sender(session, sender)
            await session.commit()

        logger.info(
            "Captured incoming message from user_id=%s username=%s",
            user.telegram_id,
            user.username,
        )

    _listener_handler = _handler
    client.add_event_handler(_listener_handler, events.NewMessage(incoming=True))
    _listener_running = True
    logger.info("Telegram listener started")
    return True


async def stop_listening() -> bool:
    global _listener_running, _listener_handler

    if not _listener_running:
        logger.info("Telegram listener is not running")
        return False

    if manager.client and _listener_handler:
        manager.client.remove_event_handler(_listener_handler, events.NewMessage)

    _listener_handler = None
    _listener_running = False
    logger.info("Telegram listener stopped")
    return True
