from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import User
from bot.i18n import t
from bot.keyboards import REFERRAL_BTNS
from bot.services import referral, settings
from bot.utils import fmt, fmt_cents, render

router = Router(name="user_referral")


@router.message(F.text.in_(REFERRAL_BTNS))
async def referral_view(message: Message, session: AsyncSession, user: User, bot: Bot, state: FSMContext):
    await state.clear()
    lang = user.lang
    me = await bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{user.id}"
    cap = await settings.get_int(session, "referral_cap")
    min_req = await settings.get_int(session, "referral_min_invites")
    st = await referral.stats(session, user.id)
    used_slots = await referral.counted_successes(session, user.id)

    if lang == "en":
        reward_cents = await settings.get_usd_cents(session, "referral_reward_usd")
        reward_str = fmt_cents(reward_cents)
        earned_str = fmt_cents(st.earned_usd_cents)
        gift_str = fmt_cents(user.usd_gift_cents)
    else:
        reward_tmn = await settings.get_int(session, "referral_reward")
        reward_str = fmt(reward_tmn)
        earned_str = f"{fmt(st.earned)} تومان"
        gift_str = f"{fmt(user.gift_balance)} تومان"

    desc = render(
        await settings.get_localized(session, "referral_text", lang),
        reward=reward_str,
        cap=cap,
        min_invites=min_req,
    )
    lines = [
        desc,
        "",
        t("ref_invited", lang, n=st.invited),
        t("ref_success", lang, ok=st.successful, used=used_slots, cap=cap),
        t("ref_earned", lang, amount=earned_str),
        t("ref_current_gift", lang, amount=gift_str),
    ]
    if min_req > 0:
        if st.successful >= min_req:
            lines.append(t("ref_unlocked", lang))
        else:
            lines.append(t("ref_unlock_progress", lang, active=st.successful, min_req=min_req))
    lines.extend(
        [
            "",
            t("ref_link_label", lang),
            f"<code>{link}</code>",
        ]
    )
    await message.answer("\n".join(lines))
