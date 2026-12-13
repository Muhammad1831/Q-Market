import logging
import time

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import User
from bot.i18n import t
from bot.services import referral
from bot.utils import fmt_money

log = logging.getLogger(__name__)

_CACHE: dict[int, tuple[bool, float]] = {}
CACHE_TTL = 300  # seconds
MEMBER_STATUSES = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}


def invalidate(user_id: int) -> None:
    _CACHE.pop(user_id, None)


async def is_member(bot: Bot, user_id: int, use_cache: bool = True) -> bool:
    now = time.monotonic()
    if use_cache and user_id in _CACHE and now - _CACHE[user_id][1] < CACHE_TTL:
        return _CACHE[user_id][0]
    channel = get_settings().channel_username
    try:
        m = await bot.get_chat_member(channel, user_id)
        ok = m.status in MEMBER_STATUSES or (m.status == ChatMemberStatus.RESTRICTED and getattr(m, "is_member", False))
    except Exception as e:  # noqa: BLE001
        # Most likely the bot is not admin of the channel. Fail open so users are not locked out.
        log.error("membership check failed for %s in %s: %s", user_id, channel, e)
        return True
    _CACHE[user_id] = (ok, now)
    return ok


async def mark_verified(session: AsyncSession, bot: Bot, user: User) -> None:
    """First successful membership check -> referral reward for the inviter."""
    if user.member_verified:
        return
    user.member_verified = True
    result = await referral.on_verified(session, user)
    await session.flush()
    if result:
        inviter = await session.get(User, result.inviter_id)
        ilang = inviter.lang if inviter else "fa"
        try:
            await bot.send_message(
                result.inviter_id,
                t("ref_reward_notice", ilang, amount=fmt_money(result.amount, result.currency, ilang)),
            )
        except Exception:  # noqa: BLE001
            pass
