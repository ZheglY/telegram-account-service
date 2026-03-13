from datetime import datetime, timezone
from pathlib import Path

from telethon import TelegramClient

from app.core.config import api_id, api_hash, SESSIONS_DIR
from app.db.session import AsyncSessionLocal
from app.repositories.crud import get_available_account, mark_account_used


class TelegramAccountManager:
    """
    Holds the active Telethon client and the current account metadata.
    """

    def __init__(self):
        self.client = None
        self.account = None
        self.last_spambot_check_at: datetime | None = None
        self.last_spambot_limited: bool = False

    async def connect(self):
        """Pick an available account and connect a Telethon client."""
        async with AsyncSessionLocal() as session:
            account = await get_available_account(session)

        if not account:
            raise RuntimeError("No available Telegram accounts")

        self.account = account

        session_name = Path(account.session_name)
        if session_name.is_absolute() or session_name.parent != Path("."):
            session_path = session_name
        else:
            session_path = SESSIONS_DIR / session_name

        self.client = TelegramClient(str(session_path), api_id, api_hash)
        await self.client.start()

        async with AsyncSessionLocal() as session:
            await mark_account_used(account.id, session=session)

        return self.client

    async def disconnect(self):
        """Disconnect the client if connected."""
        if self.client:
            try:
                await self.client.disconnect()
            except Exception:
                pass
        self.client = None
        self.account = None
        self.last_spambot_check_at = None
        self.last_spambot_limited = False

    async def switch_account(self):
        """Disconnect the current client and connect the next available account."""
        await self.disconnect()
        return await self.connect()
