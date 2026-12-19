"""Messages sent to admins about orders/top-ups, and keeping them in sync."""

import html
import logging

from aiogram import Bot
from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import AdminMessage, Discount, Order, OrderStatus, TopUp, User
from bot.utils import fmt_money

log = logging.getLogger(__name__)


class ReviewCb(CallbackData, prefix="rv"):
    kind: str  # order | topup
    a: str  # ok | no | rev | proc | done | fail
    id: int


STATUS_FA = {
    OrderStatus.AWAITING_APPROVAL: "⏳ در انتظار تایید فیش",
    OrderStatus.AWAITING_INFO: "📝 فیش تایید شد — منتظر ارسال اطلاعات توسط کاربر",
    OrderStatus.AWAITING_DELIVERY: "📥 آماده پردازش — ابتدا دکمه «⚙️ انتقال به در حال پردازش» را بزنید",
    OrderStatus.PROCESSING: "⚙️ در حال پردازش — پس از انجام کار، دکمه «✅ اتمام پردازش» را بزنید",
    OrderStatus.READY_TO_DELIVER: "📬 اتمام پردازش — اکنون برای تحویل، پیام اکانت را روی همین پیام ریپلای بزنید",
    OrderStatus.DELIVERED: "✅ تحویل داده شد",
    OrderStatus.REJECTED: "❌ رد شد",
    OrderStatus.CANCELLED: "🚫 لغو شد (عودت به کیف پول)",
    OrderStatus.EXPIRED: "⌛️ منقضی شد",
}

TOPUP_STATUS_FA = {
    "awaiting_approval": "⏳ در انتظار تایید",
    "approved": "✅ تایید شد",
    "rejected": "❌ رد شد",
}


def user_line(user: User | None) -> str:
    if not user:
        return "👤 —"
    uname = f"@{user.username}" if user.username else "—"
    lang_badge = "🇬🇧 EN" if user.lang == "en" else "🇮🇷 FA"
    return f"👤 {html.escape(user.full_name or '')} | {uname} | <code>{user.id}</code> | {lang_badge}"


async def resolve_discount_code(session: AsyncSession, order: Order) -> str | None:
    if order.discount_code:
        return order.discount_code
    if order.discount_id:
        d = await session.get(Discount, order.discount_id)
        if d:
            return d.code
    return None


def order_caption(order: Order, user: User | None, discount_code: str | None = None) -> str:
    curr = order.currency or "TMN"
    curr_badge = "💵 USDT (دلار)" if curr == "USD" else "🇮🇷 تومان"
    code = discount_code or order.discount_code
    lines = [
        f"🧾 <b>سفارش #{order.id}</b> ({curr_badge})",
        user_line(user),
        f"📦 {html.escape(order.product_title)} × {order.quantity}",
        f"💰 مبلغ کل: {fmt_money(order.subtotal, curr)}",
    ]
    if order.discount_amount or code:
        code_part = f" (کد: <code>{html.escape(code)}</code>)" if code else ""
        lines.append(f"🏷 تخفیف: {fmt_money(order.discount_amount, curr)}{code_part}")
    if order.paid_gift or order.paid_cash:
        lines.append(
            f"👛 از کیف پول: {fmt_money(order.paid_cash, curr)} نقدی + {fmt_money(order.paid_gift, curr)} هدیه"
        )
    if order.card_due:
        pay_label = "واریزی USDT" if curr == "USD" else "کارت‌به‌کارت"
        lines.append(f"💳 {pay_label}: <b>{fmt_money(order.card_due, curr)}</b>")
    if order.receipt_text:
        lines.append(f"🔗 TxID / رسید متنی:\n<code>{html.escape(order.receipt_text)}</code>")
    if order.renew_of:
        lines.append(f"🔁 تمدید اشتراک #{order.renew_of}")
    items = order.inputs_list
    if items:
        lines.append("")
        lines.append("📝 <b>اطلاعات ارسالی خریدار:</b>")
        for idx, item in enumerate(items, start=1):
            lines.append(f"{idx}. <code>{html.escape(item)}</code>")
    elif order.requires_input and order.status == OrderStatus.AWAITING_INFO:
        lines.append(f"📝 اطلاعات خریدار: {len(items)}/{order.quantity} ثبت شده")
    lines.append("")
    lines.append(f"وضعیت: {STATUS_FA.get(order.status, order.status)}")
    if order.status in (OrderStatus.REJECTED, OrderStatus.CANCELLED) and order.reject_reason:
        lines.append(f"دلیل: {html.escape(order.reject_reason)}")
    return "\n".join(lines)


def topup_caption(topup: TopUp, user: User) -> str:
    curr = topup.currency or "TMN"
    curr_badge = "💵 USDT (دلار)" if curr == "USD" else "🇮🇷 تومان"
    lines = [
        f"💵 <b>افزایش موجودی #{topup.id}</b> ({curr_badge})",
        user_line(user),
        f"💰 مبلغ: <b>{fmt_money(topup.amount, curr)}</b>",
    ]
    if topup.receipt_text:
        lines.append(f"🔗 TxID / رسید متنی:\n<code>{html.escape(topup.receipt_text)}</code>")
    lines.extend(["", f"وضعیت: {TOPUP_STATUS_FA.get(topup.status, topup.status)}"])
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


def delivery_kb(order: Order) -> InlineKeyboardMarkup | None:
    rows: list[list[InlineKeyboardButton]] = []
    if order.status == OrderStatus.AWAITING_DELIVERY:
        rows.append(
            [
                InlineKeyboardButton(
                    text="⚙️ انتقال به در حال پردازش",
                    callback_data=ReviewCb(kind="order", a="proc", id=order.id).pack(),
                )
            ]
        )
    elif order.status == OrderStatus.PROCESSING:
        rows.append(
            [
                InlineKeyboardButton(
                    text="✅ اتمام پردازش (فعال‌سازی ریپلای تحویل)",
                    callback_data=ReviewCb(kind="order", a="done", id=order.id).pack(),
                )
            ]
        )

    if order.status in (
        OrderStatus.AWAITING_DELIVERY,
        OrderStatus.PROCESSING,
        OrderStatus.READY_TO_DELIVER,
    ):
        if order.requires_input:
            rows.append(
                [
                    InlineKeyboardButton(
                        text="🔄 درخواست اصلاح اطلاعات از خریدار",
                        callback_data=ReviewCb(kind="order", a="rev", id=order.id).pack(),
                    )
                ]
            )
        rows.append(
            [
                InlineKeyboardButton(
                    text="❌ لغو سفارش و عودت به کیف پول",
                    callback_data=ReviewCb(kind="order", a="fail", id=order.id).pack(),
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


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
    if order.status == OrderStatus.AWAITING_APPROVAL:
        kb = review_kb("order", order.id)
        photo = order.receipt_file_id
    else:
        kb = delivery_kb(order)
        photo = None
    dcode = await resolve_discount_code(session, order)
    await send_to_admins(session, bot, "order", order.id, order_caption(order, user, discount_code=dcode), photo, kb)


async def notify_topup(session: AsyncSession, bot: Bot, topup: TopUp, user: User) -> None:
    await send_to_admins(session, bot, "topup", topup.id, topup_caption(topup, user), topup.receipt_file_id, review_kb("topup", topup.id))


async def refresh_admin_messages(
    session: AsyncSession,
    bot: Bot,
    kind: str,
    ref_id: int,
    text: str,
    kb: InlineKeyboardMarkup | None = None,
) -> None:
    """Edit every admin copy of an order/topup message to show the new status."""
    msgs = (await session.scalars(select(AdminMessage).where(AdminMessage.kind == kind, AdminMessage.ref_id == ref_id))).all()
    for m in msgs:
        try:
            await bot.edit_message_caption(chat_id=m.chat_id, message_id=m.message_id, caption=text, reply_markup=kb)
        except Exception:  # noqa: BLE001
            try:
                await bot.edit_message_text(chat_id=m.chat_id, message_id=m.message_id, text=text, reply_markup=kb)
            except Exception as e:  # noqa: BLE001
                log.debug("cannot edit admin message %s: %s", m.id, e)
