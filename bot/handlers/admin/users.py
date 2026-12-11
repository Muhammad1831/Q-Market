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
from bot.utils import fmt, parse_int

router = Router(name="admin_users")


async def _user_view(session: AsyncSession, user: User):
    orders_count = await session.scalar(select(func.count(Order.id)).where(Order.user_id == user.id)) or 0
    uname = f"@{user.username}" if user.username else "—"
    status = "مسدود 🚫" if user.is_banned else "فعال ✅"
    text = (
        f"👤 <b>{html.escape(user.full_name or '')}</b>\n"
        f"🆔 <code>{user.id}</code> | {uname}\n"
        f"وضعیت: {status}\n\n"
        f"💵 موجودی نقدی: <b>{fmt(user.cash_balance)}</b> تومان\n"
        f"🎁 موجودی هدیه: <b>{fmt(user.gift_balance)}</b> تومان\n"
        f"🧾 تعداد سفارشات: {orders_count}"
    )
    b = InlineKeyboardBuilder()
    b.button(text="💵 تغییر موجودی نقدی", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="cash"))
    b.button(text="🎁 تغییر موجودی هدیه", callback_data=AdmCb(s="usr", a="bal", id=user.id, extra="gift"))
    b.button(text="🔓 رفع مسدودیت" if user.is_banned else "🚫 مسدود کردن", callback_data=AdmCb(s="usr", a="ban", id=user.id))
    b.button(text="🔍 جستجوی کاربر دیگر", callback_data=AdmCb(s="usr", a="search"))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(2, 1, 1, 1)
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
    await state.set_state(AdminStates.user_balance)
    await state.update_data(uid=callback_data.id, w=callback_data.extra)
    label = "نقدی" if callback_data.extra == "cash" else "هدیه"
    await call.message.answer(f"💰 مبلغ تغییر موجودی <b>{label}</b> را به تومان وارد کنید (مثبت برای افزایش، منفی مثل `-50000` برای کاهش):")
    await call.answer()


@router.message(AdminStates.user_balance, F.text, ~F.text.in_(MENU_BUTTONS))
async def user_bal_save(message: Message, session: AsyncSession, state: FSMContext):
    amount = parse_int(message.text)
    if amount is None or amount == 0:
        return await message.answer("❗️ عدد غیرصفر (مثبت یا منفی) ارسال کنید:")
    data = await state.get_data()
    await state.clear()
    user = await session.get(User, data["uid"])
    if not user:
        return await message.answer("کاربر پیدا نشد.")
    try:
        await wallet.change(session, user, data["w"], amount, "admin", f"admin:{message.from_user.id}")
    except wallet.InsufficientFunds:
        return await message.answer("❌ موجودی کاربر کافی نیست (نمی‌تواند منفی شود).")
    text, kb = await _user_view(session, user)
    await message.answer("✅ موجودی به‌روزرسانی شد.\n\n" + text, reply_markup=kb)
