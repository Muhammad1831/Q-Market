from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, OrderStatus, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.utils import fmt, fmt_cents

router = Router(name="admin_stats")


def _sum_by_currency(rows: list[Order]) -> tuple[int, int]:
    tmn = sum(o.payable for o in rows if (o.currency or "TMN") != "USD")
    usd = sum(o.payable for o in rows if o.currency == "USD")
    return tmn, usd


@router.callback_query(AdmCb.filter((F.s == "st") & (F.a == "view")))
async def view_stats(call: CallbackQuery, session: AsyncSession):
    now = datetime.utcnow()
    day_ago = now - timedelta(days=1)
    month_ago = now - timedelta(days=30)

    total_users = await session.scalar(select(func.count(User.id))) or 0
    en_users = await session.scalar(select(func.count(User.id)).where(User.lang == "en")) or 0
    new_today = await session.scalar(select(func.count(User.id)).where(User.created_at >= day_ago)) or 0
    paid_statuses = [OrderStatus.AWAITING_INFO, OrderStatus.AWAITING_DELIVERY, OrderStatus.DELIVERED]

    orders_today = (
        await session.scalars(select(Order).where(Order.status.in_(paid_statuses), Order.paid_at >= day_ago))
    ).all()
    orders_month = (
        await session.scalars(select(Order).where(Order.status.in_(paid_statuses), Order.paid_at >= month_ago))
    ).all()

    rev_today_tmn, rev_today_usd = _sum_by_currency(orders_today)
    rev_month_tmn, rev_month_usd = _sum_by_currency(orders_month)
    awaiting_app = await session.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.AWAITING_APPROVAL)) or 0
    awaiting_inf = await session.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.AWAITING_INFO)) or 0
    awaiting_del = await session.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.AWAITING_DELIVERY)) or 0

    text = (
        "📊 <b>آمار فروشگاه</b>\n\n"
        f"👥 کل کاربران: <b>{fmt(total_users)}</b> (🇬🇧 انگلیسی: {fmt(en_users)})\n"
        f"🆕 کاربران جدید (۲۴ ساعت): <b>{fmt(new_today)}</b>\n\n"
        f"🛒 سفارشات ۲۴ ساعت اخیر: <b>{len(orders_today)}</b>\n"
        f"   • تومانی: <b>{fmt(rev_today_tmn)}</b> تومان | دلاری: <b>{fmt_cents(rev_today_usd)}</b>\n"
        f"📅 سفارشات ۳۰ روز اخیر: <b>{len(orders_month)}</b>\n"
        f"   • تومانی: <b>{fmt(rev_month_tmn)}</b> تومان | دلاری: <b>{fmt_cents(rev_month_usd)}</b>\n\n"
        f"⏳ فیش در انتظار تایید: <b>{awaiting_app}</b>\n"
        f"📝 منتظر اطلاعات خریدار: <b>{awaiting_inf}</b>\n"
        f"📬 سفارش در انتظار تحویل: <b>{awaiting_del}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت", callback_data=AdmCb(s="home").pack())]])
    await edit_or_send(call, text, kb)
    await call.answer()
