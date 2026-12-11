from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, OrderStatus, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.utils import fmt

router = Router(name="admin_stats")


@router.callback_query(AdmCb.filter((F.s == "st") & (F.a == "view")))
async def view_stats(call: CallbackQuery, session: AsyncSession):
    now = datetime.utcnow()
    day_ago = now - timedelta(days=1)
    month_ago = now - timedelta(days=30)

    total_users = await session.scalar(select(func.count(User.id))) or 0
    new_today = await session.scalar(select(func.count(User.id)).where(User.created_at >= day_ago)) or 0
    paid_statuses = [OrderStatus.AWAITING_DELIVERY, OrderStatus.DELIVERED]

    orders_today = (
        await session.scalars(select(Order).where(Order.status.in_(paid_statuses), Order.paid_at >= day_ago))
    ).all()
    orders_month = (
        await session.scalars(select(Order).where(Order.status.in_(paid_statuses), Order.paid_at >= month_ago))
    ).all()

    rev_today = sum(o.payable for o in orders_today)
    rev_month = sum(o.payable for o in orders_month)
    awaiting_app = await session.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.AWAITING_APPROVAL)) or 0
    awaiting_del = await session.scalar(select(func.count(Order.id)).where(Order.status == OrderStatus.AWAITING_DELIVERY)) or 0

    text = (
        "📊 <b>آمار فروشگاه</b>\n\n"
        f"👥 کل کاربران: <b>{fmt(total_users)}</b>\n"
        f"🆕 کاربران جدید (۲۴ ساعت): <b>{fmt(new_today)}</b>\n\n"
        f"🛒 سفارشات ۲۴ ساعت اخیر: <b>{len(orders_today)}</b> ({fmt(rev_today)} تومان)\n"
        f"📅 سفارشات ۳۰ روز اخیر: <b>{len(orders_month)}</b> ({fmt(rev_month)} تومان)\n\n"
        f"⏳ فیش در انتظار تایید: <b>{awaiting_app}</b>\n"
        f"📬 سفارش در انتظار تحویل: <b>{awaiting_del}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت", callback_data=AdmCb(s="home").pack())]])
    await edit_or_send(call, text, kb)
    await call.answer()
