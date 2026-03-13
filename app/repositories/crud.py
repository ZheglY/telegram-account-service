import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import LOGGING_CONFIG
from app.db.models import User, TelegramAccount

from logging.config import dictConfig


dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)


async def get_active_users(session: AsyncSession, limit: int = 50):
    """Return a list of active User rows."""
    result = await session.execute(
        select(User)
        .where(
            User.status_code == 0,
            User.is_blocked == False,
            User.username.isnot(None),
        )
        .limit(limit)
    )
    logger.info("Loaded active users for sending")
    return result.scalars().all()


async def change_user_status(user_id: int, session: AsyncSession):
    """Increment status_code for a single user and update last_sent_at."""
    now = datetime.utcnow()
    try:
        await session.execute(
            update(User)
            .where(User.telegram_id == user_id)
            .values(
                status_code=User.status_code + 1,
                last_sent_at=now,
            )
        )
    except Exception as exc:
        logger.error(f"Failed to update user status for {user_id}: {exc}")


async def update_user_status_bulk(user_ids: list[int], session: AsyncSession) -> int:
    """Bulk status update for successfully messaged users."""
    if not user_ids:
        return 0
    now = datetime.utcnow()
    await session.execute(
        update(User)
        .where(User.telegram_id.in_(user_ids))
        .values(
            status_code=User.status_code + 1,
            last_sent_at=now,
        )
    )
    return len(user_ids)


async def get_available_account(session: AsyncSession):
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(TelegramAccount)
        .where(
            TelegramAccount.is_active == True,
            (
                (TelegramAccount.banned_until == None)
                | (TelegramAccount.banned_until < now)
            ),
        )
        .order_by(TelegramAccount.last_used_at)
        .limit(1)
    )
    return result.scalars().first()


async def get_account_by_session_name(session: AsyncSession, session_name: str):
    result = await session.execute(
        select(TelegramAccount).where(TelegramAccount.session_name == session_name)
    )
    return result.scalars().first()


async def mark_account_used(account_id: int, session: AsyncSession):
    now = datetime.now(timezone.utc)
    await session.execute(
        update(TelegramAccount)
        .where(TelegramAccount.id == account_id)
        .values(last_used_at=now)
    )
    await session.commit()


async def mark_account_banned(account_id: int, seconds: int, session: AsyncSession):
    """Persist ban time for the account."""
    banned_until = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    await session.execute(
        update(TelegramAccount)
        .where(TelegramAccount.id == account_id)
        .values(banned_until=banned_until)
    )
    await session.commit()


async def upsert_telegram_account(session: AsyncSession, phone: str, session_name: str):
    """
    Создает или обновляет аккаунт
    """
    result = await session.execute(
        select(TelegramAccount).where(TelegramAccount.phone == phone)
    )
    account = result.scalars().first()

    if account:
        account.session_name = session_name
        account.is_active = True
        return account

    account = TelegramAccount(
        phone=phone,
        session_name=session_name,
        is_active=True,
    )
    session.add(account)
    return account


async def upsert_user_from_sender(session: AsyncSession, sender) -> User:
    """
    Update + Insert | Ели пользователь уже есть обновляем данные
    Если нет - создаем пользователя
    """
    telegram_id = getattr(sender, "id", None)
    if telegram_id is None:
        raise ValueError("Sender has no id")

    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalars().first()

    username = getattr(sender, "username", None)
    first_name = getattr(sender, "first_name", None)
    last_name = getattr(sender, "last_name", None)
    phone = getattr(sender, "phone", None)

    if user:
        if username is not None:
            user.username = username
        if first_name is not None:
            user.first_name = first_name
        if last_name is not None:
            user.last_name = last_name
        if phone is not None:
            user.phone = phone
        return user

    user = User(
        telegram_id=telegram_id,
        username=username,
        first_name=first_name,
        last_name=last_name,
        phone=phone,
        is_blocked=False,
        status="pending",
        status_code=0,
        created_at=datetime.now(timezone.utc),
    )
    session.add(user)
    return user
