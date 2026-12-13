"""Handles bot block (my_chat_member) and channel leave/kick (chat_member) for referral clawback."""

import logging

from aiogram import Bot, Router
from aiogram.enums import ChatMemberStatus
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import User
from bot.i18n import t
from bot.services import membership, referral
from bot.utils import fmt_money

log = logging.getLogger(__name__)
router = Router(name="membership_events")

LEFT_STATUSES = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}


async def _handle_leave(session: AsyncSession, bot: Bot, user_id: int, reason_key: str) -> None:
    membership.invalidate(user_id)
    res = await referral.revoke(session, user_id)
    if res and res.amount > 0:
        inviter = await session.get(User, res.inviter_id)
        ilang = inviter.lang if inviter else "fa"
        try:
            await bot.send_message(
                res.inviter_id,
                t(reason_key, ilang, amount=fmt_money(res.amount, res.currency, ilang)),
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
        await _handle_leave(session, bot, uid, "ref_revoke_blocked")
    elif user and user.blocked_bot:
        user.blocked_bot = False


@router.chat_member()
async def on_channel_member(event: ChatMemberUpdated, session: AsyncSession, bot: Bot):
    target = get_settings().channel_username.strip()
    if target.lstrip("-").isdigit():
        if str(event.chat.id) != target:
            return
    else:
        chat_uname = (event.chat.username or "").lstrip("@").lower()
        if chat_uname != target.lstrip("@").lower():
            return
    uid = event.new_chat_member.user.id
    if event.new_chat_member.status in LEFT_STATUSES:
        await _handle_leave(session, bot, uid, "ref_revoke_left")
    else:
        membership.invalidate(uid)
