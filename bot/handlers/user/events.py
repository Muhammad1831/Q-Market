"""Handles bot block (my_chat_member) and channel leave/kick (chat_member) for referral clawback."""

import logging

from aiogram import Bot, Router
from aiogram.enums import ChatMemberStatus
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import User
from bot.services import membership, referral
from bot.utils import fmt

log = logging.getLogger(__name__)
router = Router(name="membership_events")

LEFT_STATUSES = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}


async def _handle_leave(session: AsyncSession, bot: Bot, user_id: int, reason: str) -> None:
    membership.invalidate(user_id)
    res = await referral.revoke(session, user_id)
    if res and res.amount > 0:
        try:
            await bot.send_message(
                res.inviter_id,
                f"⚠️ یکی از دوستان دعوت‌شده شما {reason} و مبلغ {fmt(res.amount)} تومان از موجودی هدیه شما کسر شد.",
            )
        except Exception:  # noqa: BLE001
            pass


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, session: AsyncSession, bot: Bot):
    if event.chat.type != "private":
        return
    uid = event.from_user.id
    user = await session.get(User, uid)
    if event.new_chat_member.status in LEFT_STATUSES:
        if user:
            user.blocked_bot = True
        await _handle_leave(session, bot, uid, "ربات را بلاک کرد")
    elif user and user.blocked_bot:
        user.blocked_bot = False


@router.chat_member()
async def on_channel_member(event: ChatMemberUpdated, session: AsyncSession, bot: Bot):
    channel = get_settings().channel_username.lstrip("@").lower()
    chat_uname = (event.chat.username or "").lstrip("@").lower()
    if chat_uname != channel:
        return
    uid = event.new_chat_member.user.id
    if event.new_chat_member.status in LEFT_STATUSES:
        await _handle_leave(session, bot, uid, "از کانال خارج شد")
    else:
        membership.invalidate(uid)
