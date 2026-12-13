import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.keyboards import MENU_BUTTONS
from bot.services import wallet
from bot.states import AdminStates
from bot.utils import fmt, fmt_cents, parse_int, parse_usd_cents

router = Router(name="admin_users")


async def _user_view(session: AsyncSession, user: User):
    orders_count = await session.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    uname = f"@{user.username}" if user.username else "—"
    status = "مسدود 🚫" if user.is_banned else "فعال ✅"
    lang_str = "English 🇬🇧" if user.lang == "en" else "فارسی 🇮🇷"
    text = (
        f"👤 <b>{html.escape(user.full_name or '')}</b>\n"
        f"🆔 <code>{user.id}</code> | {uname}\n"
        f"وضعیت: {status} | 🌐 زبان: {lang_str}\n\n"
        f"🇮🇷 موجودی نقدی (تومان): <b>{fmt(user.cash_balance)}</b> تومان\n"
        f"🎁 موجودی هدیه (تومان): <b>{fmt(user.gift_balance)}</b> تومان\n"
        f"💵 موجودی نقدی (USD): <b>{fmt_cents(user.usd_cash_cents)}</b>\n"
        f"🎁 موجودی هدیه (USD): <b>{fmt_cents(user.usd_gift_cents)}</b>\n"
        f"🧾 تعداد سفارشات: {orders_count}"
    )
    b = InlineKeyboardBuilder()
    b.button(text="💵 نقدی (تومان)", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="cash"))
    b.button(text="🎁 هدیه (تومان)", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="gift"))
    b.button(text="💵 نقدی ($)", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="usd_cash"))
    b.button(text="🎁 هدیه ($)", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="usd_gift"))
    b.button(text="🔓 رفع مسدودیت" if user.is_banned else "🚫 مسدود کردن", callback_data=AdmCb(s="usr", a="ban", id=user.id))
    b.button(text="🔍 جستجوی کاربر دیگر", callback_data=AdmCb(s="usr", a="search"))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(2, 2, 1, 1, 1)
    return text, b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "usr") & (F.a == "search")))
async def user_search_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.user_search)
    await call.message.answer("🔍 آیدی عددی یا یوزرنیم کاربر (مثلاً `@username` یا `12345678`) را ارسال کنید:")
    await call.answer()


@router.message(AdminStates.user_search, F.text, ~F.text.in_(MENU_BUTTONS))
async def user_search_run(message: Message, session: AsyncSession, state: FSMContext):
    q = message.text.strip()
    user = None
    uid = parse_int(q)
    if uid is not None:
        user = await session.get(User, uid)
    else:
        uname = q.lstrip("@").lower()
        user = await session.scalar(select(User).where(func.lower(User.username) == uname))
    if not user:
        return await message.answer("❌ کاربری پیدا نشد. دوباره ارسال کنید:")
    await state.clear()
    text, kb = await _user_view(session, user)
    await message.answer(text, reply_markup=kb)


@router.callback_query(AdmCb.filter((F.s == "usr") & (F.a == "ban")))
async def user_ban(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    user = await session.get(User, callback_data.id)
    if not user:
        return await call.answer("کاربر پیدا نشد.", show_alert=True)
    user.is_banned = not user.is_banned
    await session.flush()
    text, kb = await _user_view(session, user)
    await edit_or_send(call, text, kb)
    await call.answer("انجام شد.")


@router.callback_query(AdmCb.filter((F.s == "usr") & (F.a == "bal")))
async def user_bal_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    w = callback_data.extra
    await state.set_state(AdminStates.user_balance)
    await state.update_data(uid=callback_data.id, w=w)
    labels = {
        "cash": "نقدی (تومان) — مثلاً `50000` یا `-50000`",
        "gift": "هدیه (تومان) — مثلاً `30000` یا `-30000`",
        "usd_cash": "نقدی دلاری ($) — مثلاً `5.50` یا `-2.00`",
        "usd_gift": "هدیه دلاری ($) — مثلاً `0.30` یا `-0.30`",
    }
    await call.message.answer(f"💰 مبلغ تغییر موجودی <b>{labels.get(w, w)}</b> را وارد کنید:")
    await call.answer()


@router.message(AdminStates.user_balance, F.text, ~F.text.in_(MENU_BUTTONS))
async def user_bal_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    w = data["w"]
    if w.startswith("usd_"):
        amount = parse_usd_cents(message.text, allow_negative=True)
    else:
        amount = parse_int(message.text)
    if amount is None or amount == 0:
        return await message.answer("❗️ عدد غیرصفر (مثبت یا منفی) ارسال کنید:")
    await state.clear()
    user = await session.get(User, data["uid"])
    if not user:
        return await message.answer("کاربر پیدا نشد.")
    try:
        await wallet.change(session, user, w, amount, "admin", f"admin:{message.from_user.id}")
    except wallet.InsufficientFunds:
        return await message.answer("❌ موجودی کاربر کافی نیست (نمی‌تواند منفی شود).")
    text, kb = await _user_view(session, user)
    await message.answer("✅ موجودی به‌روزرسانی شد.\n\n" + text, reply_markup=kb)
