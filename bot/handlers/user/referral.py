from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import User
from bot.keyboards import Btn
from bot.services import referral, settings
from bot.utils import fmt, render

router = Router(name="user_referral")


@router.message(F.text == Btn.REFERRAL)
async def referral_view(message: Message, session: AsyncSession, user: User, bot: Bot, state: FSMContext):
    await state.clear()
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{user.id}"
    reward = await settings.get_int(session, "referral_reward")
    cap = await settings.get_int(session, "referral_cap")
    st = await referral.stats(session, user.id)
    used_slots = await referral.counted_successes(session, user.id)

    desc = render(await settings.get(session, "referral_text"), reward=fmt(reward), cap=cap)
    lines = [
        desc,
        "",
        f"👥 کل دعوت‌شده‌ها: <b>{st.invited}</b> نفر",
        f"✅ دعوت‌های موفق: <b>{st.successful}</b> (ظرفیت مصرف‌شده: {used_slots} از {cap})",
        f"💰 موجودی جمع‌شده از دعوت‌ها: <b>{fmt(st.earned)}</b> تومان",
        f"🎁 موجودی هدیه فعلی شما: <b>{fmt(user.gift_balance)}</b> تومان",
        "",
        "🔗 لینک اختصاصی شما (برای کپی لمس کنید):",
        f"<code>{link}</code>",
    ]
    await message.answer("\n".join(lines))
