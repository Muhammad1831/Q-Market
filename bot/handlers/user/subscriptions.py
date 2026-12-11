import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Subscription, User
from bot.keyboards import Btn, SubCb
from bot.utils import fmt_remaining

router = Router(name="user_subscriptions")


@router.message(F.text == Btn.SUBS)
async def my_subscriptions(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    subs = (
        await session.scalars(
            select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.id.desc()).limit(20)
        )
    ).all()
    if not subs:
        await message.answer("📦 شما هنوز اشتراکی خریداری نکرده‌اید.")
        return

    lines = ["📦 <b>اشتراک‌های من</b>", ""]
    b = InlineKeyboardBuilder()
    for s in subs:
        lines.append(f"🔹 <b>#{s.id} — {html.escape(s.title)}</b>")
        lines.append(f"   {fmt_remaining(s.expires_at)}")
        if s.product_id and s.expires_at is not None:
            b.button(text=f"🔁 تمدید #{s.id} ({s.title[:22]})", callback_data=SubCb(a="renew", id=s.id))
    b.adjust(1)
    await message.answer("\n".join(lines), reply_markup=b.as_markup() if b.buttons else None)
