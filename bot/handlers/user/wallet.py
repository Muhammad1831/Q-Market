from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import TopUp, User
from bot.keyboards import Btn, MENU_BUTTONS, WalCb
from bot.services import notify, rates, settings, topups
from bot.states import WalletStates
from bot.utils import fmt, fmt_usd, parse_int, render

router = Router(name="user_wallet")


@router.message(F.text == Btn.WALLET)
async def wallet_view(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    rate = await rates.get_rate(session)
    updated_at = await settings.get(session, "usdt_rate_updated_at")
    header = await settings.get(session, "wallet_text")
    total = user.cash_balance + user.gift_balance

    lines = [
        header,
        "",
        f"💵 موجودی نقدی: <b>{fmt(user.cash_balance)}</b> تومان ({fmt_usd(user.cash_balance, rate)})",
        f"🎁 موجودی هدیه: <b>{fmt(user.gift_balance)}</b> تومان ({fmt_usd(user.gift_balance, rate)})",
        f"💰 جمع کل: <b>{fmt(total)}</b> تومان ({fmt_usd(total, rate)})",
    ]
    if rate > 0:
        lines.append("")
        rate_line = f"📈 نرخ دلار (USDT): {fmt(rate)} تومان"
        if updated_at:
            rate_line += f" (به‌روزرسانی: {updated_at} UTC)"
        lines.append(rate_line)
    else:
        lines.append("\nℹ️ نرخ دلار هنوز به‌روزرسانی نشده است.")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="➕ افزایش موجودی", callback_data=WalCb(a="topup").pack())]]
    )
    await message.answer("\n".join(lines), reply_markup=kb)


@router.callback_query(WalCb.filter(F.a == "topup"))
async def topup_start(call: CallbackQuery, session: AsyncSession, state: FSMContext):
    min_topup = await settings.get_int(session, "min_topup")
    await state.set_state(WalletStates.amount)
    await call.message.answer(
        f"💵 مبلغ افزایش موجودی را به <b>تومان</b> وارد کنید (حداقل {fmt(min_topup)} تومان):"
    )
    await call.answer()


@router.message(WalletStates.amount, F.text, ~F.text.in_(MENU_BUTTONS))
async def topup_amount(message: Message, session: AsyncSession, user: User, state: FSMContext):
    amount = parse_int(message.text)
    min_topup = await settings.get_int(session, "min_topup")
    if amount is None or amount < min_topup:
        await message.answer(f"❗️ لطفاً مبلغی حداقل برابر {fmt(min_topup)} تومان (به عدد) وارد کنید.")
        return
    if amount > 100_000_000:
        await message.answer("❗️ حداکثر مبلغ هر شارژ ۱۰۰,۰۰۰,۰۰۰ تومان است.")
        return

    t = await topups.create(session, user, amount)
    await state.set_state(WalletStates.receipt)
    await state.update_data(topup_id=t.id)

    text = render(
        await settings.get(session, "payment_text"),
        amount=fmt(t.amount),
        card_number=await settings.get(session, "card_number"),
        card_holder=await settings.get(session, "card_holder"),
    )
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🚫 لغو", callback_data=WalCb(a="cancel", id=t.id).pack())]]
    )
    await message.answer(text, reply_markup=kb)


@router.callback_query(WalCb.filter(F.a == "cancel"))
async def topup_cancel(call: CallbackQuery, callback_data: WalCb, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    t = await session.get(TopUp, callback_data.id)
    if t and t.user_id == user.id and t.status == "awaiting_receipt":
        t.status = "cancelled"
        await session.flush()
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await call.message.answer("🚫 فرآیند افزایش موجودی لغو شد.")
    await call.answer()


@router.message(WalletStates.receipt, F.photo)
async def topup_receipt_photo(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    t = await session.get(TopUp, data.get("topup_id", 0))
    await state.clear()
    if not t or t.user_id != user.id or t.status != "awaiting_receipt":
        await message.answer("❌ این درخواست شارژ دیگر معتبر نیست.")
        return
    file_id = message.photo[-1].file_id
    await topups.submit_receipt(session, t, file_id)
    await message.answer(
        f"✅ فیش افزایش موجودی #{t.id} به مبلغ {fmt(t.amount)} تومان دریافت شد.\n"
        "پس از تایید ادمین، موجودی شما شارژ خواهد شد. 🙏"
    )
    await notify.notify_topup(session, bot, t, user)


@router.message(WalletStates.receipt, ~F.text.in_(MENU_BUTTONS))
async def topup_receipt_invalid(message: Message):
    await message.answer("❗️ لطفاً <b>عکس فیش واریزی</b> را به صورت تصویر (Photo) ارسال کنید یا روی «لغو» بزنید.")
