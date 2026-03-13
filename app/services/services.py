import asyncio
import logging
import random
from dataclasses import dataclass
from datetime import datetime, timezone

from logging.config import dictConfig
from telethon.errors import (
    FloodWaitError,
    PeerFloodError,
    UserBlockedError,
    UserPrivacyRestrictedError,
    UsernameNotOccupiedError,
)

from app.core.logging_config import LOGGING_CONFIG
from app.core.telegram_pool import manager
from app.db.session import AsyncSessionLocal
from app.repositories.crud import (
    mark_account_banned,
    update_user_status_bulk,
)
from app.services.telegram_listener import is_listening, start_listening, stop_listening

dictConfig(LOGGING_CONFIG)
logger = logging.getLogger(__name__)

# Limit parallel sending inside a batch
SEMAPHORE = asyncio.Semaphore(3)


async def _switch_account_preserve_listener():
    if is_listening():
        logger.info("Listener is running; pausing before account switch")
        await stop_listening()
        logger.info("Listener paused; switching Telegram account")
        await manager.switch_account()
        logger.info("Account switched; resuming listener")
        await start_listening()
        logger.info("Listener resumed")
    else:
        logger.info("Listener is not running; switching Telegram account")
        await manager.switch_account()


@dataclass
class SendResult:
    user_id: int
    ok: bool
    account_banned: bool = False


async def send_message_by_user(user, message: str) -> SendResult:
    """
    Send a single message to a user via the current manager.client.
    """
    if manager.client is None:
        raise RuntimeError("Telegram manager is not connected (manager.client is None)")

    async with SEMAPHORE:
        try:
            user_id = user.telegram_id
            entity = None
            if getattr(user, "username", None):
                entity = user.username
            else:
                logger.warning(
                    "Skipping user %s: no public username available",
                    user_id,
                )
                return SendResult(user_id=user_id, ok=False)

            logger.info(f"Sending message to user {user_id}")
            await manager.client.send_message(entity, message)
            logger.info(f"Message sent to user {user_id}")
            return SendResult(user_id=user_id, ok=True)

        except FloodWaitError as exc:
            seconds = getattr(exc, "seconds", None) or getattr(exc, "wait", None) or 0
            logger.warning(
                f"FloodWait {seconds}s for account {getattr(manager.account, 'id', None)}"
            )
            if seconds and seconds >= 300:
                async with AsyncSessionLocal() as session:
                    await mark_account_banned(manager.account.id, seconds=seconds, session=session)
                return SendResult(user_id=user_id, ok=False, account_banned=True)

            await asyncio.sleep(seconds or 5)
            return SendResult(user_id=user_id, ok=False)

        except PeerFloodError:
            logger.error("PeerFloodError: account marked as banned for 24h")
            async with AsyncSessionLocal() as session:
                await mark_account_banned(manager.account.id, seconds=86400, session=session)
            return SendResult(user_id=user_id, ok=False, account_banned=True)

        except UserBlockedError:
            logger.warning(f"User {user_id} blocked the account")
            return SendResult(user_id=user_id, ok=False)

        except UserPrivacyRestrictedError:
            logger.warning(f"User {user_id} has privacy restrictions")
            return SendResult(user_id=user_id, ok=False)

        except UsernameNotOccupiedError:
            logger.warning(f"User {user_id} has invalid username; skipping")
            return SendResult(user_id=user_id, ok=False)

        except Exception as exc:
            logger.exception(f"Unexpected error sending to {user_id}: {exc}")
            return SendResult(user_id=user_id, ok=False)


async def send_all_msgs(
    users: list,
    message: str,
    batch_size: int = 1,
    delay_min: int = 120,
    delay_max: int = 120,
    check_every_batches: int = 10,
    spambot_cooldown: int = 600,
):
    """
    Orchestrate message sending with batch delays and periodic ban checks.
    """
    logger.info("---- START SENDING ----")

    total_sent = 0
    batch_index = 0

    for i in range(0, len(users), batch_size):
        batch = users[i : i + batch_size]

        tasks = [send_message_by_user(u, message) for u in batch]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        success_ids = [r.user_id for r in results if r.ok]
        if success_ids:
            async with AsyncSessionLocal() as session:
                updated = await update_user_status_bulk(success_ids, session=session)
                await session.commit()
            total_sent += updated

        logger.info(f"Batch #{batch_index} sent: {len(success_ids)}")

        if any(r.account_banned for r in results):
            logger.warning("Account is limited; switching account")
            await _switch_account_preserve_listener()

        if batch_index != 0 and (batch_index % check_every_batches == 0):
            banned = await check_account_ban(manager, cooldown_seconds=spambot_cooldown)
            if banned:
                logger.warning("Account is limited by SpamBot; switching account")
                async with AsyncSessionLocal() as session:
                    await mark_account_banned(manager.account.id, seconds=86400, session=session)
                await _switch_account_preserve_listener()

        if i + batch_size < len(users):
            delay = random.uniform(delay_min, delay_max)
            logger.info(f"Sleeping {delay:.2f}s before next batch")
            await asyncio.sleep(delay)

        batch_index += 1

    logger.info(f"SEND COMPLETE. Total sent: {total_sent}")
    return {"status": "ok", "total_sent": total_sent}


async def check_account_ban(manager_obj, cooldown_seconds: int = 600) -> bool:
    """Check account status via @SpamBot with a simple cooldown."""
    if manager_obj.client is None:
        raise RuntimeError("manager.client is None in check_account_ban")

    now = datetime.now(timezone.utc)
    if manager_obj.last_spambot_check_at:
        elapsed = (now - manager_obj.last_spambot_check_at).total_seconds()
        if elapsed < cooldown_seconds:
            return manager_obj.last_spambot_limited

    try:
        await manager_obj.client.send_message("@SpamBot", "/start")
        messages = await manager_obj.client.get_messages("@SpamBot", limit=1)
        limited = False
        if messages:
            text = (messages[0].message or "").lower()
            limited = (
                "limited" in text
                or "your account is limited" in text
                or "account is limited" in text
            )
        manager_obj.last_spambot_check_at = now
        manager_obj.last_spambot_limited = limited
        return limited
    except Exception as exc:
        logger.exception(f"check_account_ban error: {exc}")
        manager_obj.last_spambot_check_at = now
        manager_obj.last_spambot_limited = False
        return False
