import argparse
import asyncio
from getpass import getpass
from pathlib import Path

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError

from app.core.config import api_id, api_hash, SESSIONS_DIR
from app.db.session import AsyncSessionLocal
from app.repositories.crud import upsert_telegram_account


def _session_path(session_name: str) -> Path:
    session_path = Path(session_name)
    if session_path.is_absolute() or session_path.parent != Path("."):
        return session_path
    return SESSIONS_DIR / session_path


async def _run(session_name: str, phone: str):
    session_path = _session_path(session_name)
    client = TelegramClient(str(session_path), api_id, api_hash)
    await client.connect()

    try:
        await client.send_code_request(phone)
        code = input("Enter the code from Telegram (app/SMS): ").strip()
        try:
            await client.sign_in(phone=phone, code=code)
        except SessionPasswordNeededError:
            password = getpass("Two-step verification password: ")
            await client.sign_in(password=password)
    finally:
        await client.disconnect()

    async with AsyncSessionLocal() as session:
        await upsert_telegram_account(session, phone=phone, session_name=session_name)
        await session.commit()

    print(f"OK: session saved to {session_path} and account stored in DB.")


def main():
    parser = argparse.ArgumentParser(description="Login Telegram account and save session.")
    parser.add_argument("--session", dest="session_name", required=True, help="Session name")
    parser.add_argument("--phone", required=True, help="Phone in international format, e.g. +79991234567")
    args = parser.parse_args()

    asyncio.run(_run(args.session_name, args.phone))


if __name__ == "__main__":
    main()
