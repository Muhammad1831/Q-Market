"""Messages sent to admins about orders/top-ups, and keeping them in sync."""

import html
import logging

from aiogram import Bot
from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import AdminMessage, Order, OrderStatus, TopUp, User
from bot.utils import fmt

log = logging.getLogger(__name__)


class ReviewCb(CallbackData, prefix="rv"):
    kind: str  # order | topup
    a: str  # ok | no
    id: int


STATUS_FA = {
    OrderStatus.AWAITING_APPROVAL: "⏳ در انتظار تایید فیش",
    OrderStatus.AWAITING_DELIVERY: "📬 پرداخت شده — برای تحویل روی همین پیام ریپلای بزنید",
    OrderStatus.DELIVERED: "✅ تحویل داده شد",
    OrderStatus.REJECTED: "❌ رد شد",
    OrderStatus.CANCELLED: "🚫 لغو شد",
    OrderStatus.EXPIRED: "⌛️ منقضی شد",
}

TOPUP_STATUS_FA = {
    "awaiting_approval": "⏳ در انتظار تایید",
    "approved": "✅ تایید شد",
    "rejected": "❌ رد شد",
}


def user_line(user: User) -> str:
    uname = f"@{user.username}" if user.username else "—"
    return f"👤 {html.escape(user.full_name or '')} | {uname} | <code>{user.id}</code>"


def order_caption(order: Order, user: User) -> str:
    lines = [
        f"🧾 <b>سفارش #{order.id}</b>",
        user_line(user),
        f"📦 {html.escape(order.product_title)} × {order.quantity}",
        f"💰 مبلغ کل: {fmt(order.subtotal)} تومان",
    ]
    if order.discount_amount:
        lines.append(f"🏷 تخفیف: {fmt(order.discount_amount)} تومان")
    if order.paid_gift or order.paid_cash:
        lines.append(f"👛 از کیف پول: {fmt(order.paid_cash)} نقدی + {fmt(order.paid_gift)} هدیه")
    if order.card_due:
        lines.append(f"💳 کارت‌به‌کارت: <b>{fmt(order.card_due)}</b> تومان")
    if order.renew_of:
        lines.append(f"🔁 تمدید اشتراک #{order.renew_of}")
    lines.append("")
    lines.append(f"وضعیت: {STATUS_FA.get(order.status, order.status)}")
    if order.status == OrderStatus.REJECTED and order.reject_reason:
        lines.append(f"دلیل: {html.escape(order.reject_reason)}")
    return "\n".join(lines)


def topup_caption(topup: TopUp, user: User) -> str:
    lines = [
        f"💵 <b>افزایش موجودی #{topup.id}</b>",
        user_line(user),
        f"💰 مبلغ: <b>{fmt(topup.amount)}</b> تومان",
        "",
        f"وضعیت: {TOPUP_STATUS_FA.get(topup.status, topup.status)}",
    ]
    if topup.status == "rejected" and topup.reject_reason:
        lines.append(f"دلیل: {html.escape(topup.reject_reason)}")
    return "\n".join(lines)


def review_kb(kind: str, ref_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ تایید", callback_data=ReviewCb(kind=kind, a="ok", id=ref_id).pack()),
                InlineKeyboardButton(text="❌ رد", callback_data=ReviewCb(kind=kind, a="no", id=ref_id).pack()),
            ]
        ]
    )


async def get_admin_chat_ids(session: AsyncSession) -> list[int]:
    cfg = get_settings()
    ids = set(cfg.admin_ids)
    if cfg.admin_usernames:
        found = (
            await session.scalars(select(User.id).where(func.lower(User.username).in_(cfg.admin_usernames)))
        ).all()
        ids.update(found)
    return list(ids)


async def send_to_admins(session: AsyncSession, bot: Bot, kind: str, ref_id: int, text: str, photo: str | None, kb: InlineKeyboardMarkup | None) -> None:
    for admin_id in await get_admin_chat_ids(session):
        try:
            if photo:
                msg = await bot.send_photo(admin_id, photo, caption=text, reply_markup=kb)
            else:
                msg = await bot.send_message(admin_id, text, reply_markup=kb)
            session.add(AdminMessage(chat_id=admin_id, message_id=msg.message_id, kind=kind, ref_id=ref_id))
        except Exception as e:  # noqa: BLE001
            log.warning("cannot notify admin %s: %s", admin_id, e)
    await session.flush()


async def notify_order(session: AsyncSession, bot: Bot, order: Order, user: User) -> None:
    kb = review_kb("order", order.id) if order.status == OrderStatus.AWAITING_APPROVAL else None
    await send_to_admins(session, bot, "order", order.id, order_caption(order, user), order.receipt_file_id, kb)


async def notify_topup(session: AsyncSession, bot: Bot, topup: TopUp, user: User) -> None:
    await send_to_admins(session, bot, "topup", topup.id, topup_caption(topup, user), topup.receipt_file_id, review_kb("topup", topup.id))


async def refresh_admin_messages(session: AsyncSession, bot: Bot, kind: str, ref_id: int, text: str) -> None:
    """Edit every admin copy of an order/topup message to show the new status (and drop buttons)."""
    msgs = (await session.scalars(select(AdminMessage).where(AdminMessage.kind == kind, AdminMessage.ref_id == ref_id))).all()
    for m in msgs:
        try:
            await bot.edit_message_caption(chat_id=m.chat_id, message_id=m.message_id, caption=text, reply_markup=None)
        except Exception:  # noqa: BLE001
            try:
                await bot.edit_message_text(chat_id=m.chat_id, message_id=m.message_id, text=text, reply_markup=None)
            except Exception as e:  # noqa: BLE001
                log.debug("cannot edit admin message %s: %s", m.id, e)
