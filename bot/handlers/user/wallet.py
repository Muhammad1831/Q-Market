from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import TopUp, User
from bot.i18n import t
from bot.keyboards import MENU_BUTTONS, WALLET_BTNS, WalCb
from bot.services import notify, rates, referral, settings, topups
from bot.states import WalletStates
from bot.utils import fmt, fmt_cents, fmt_money, fmt_usd, parse_int, parse_usd_cents, render

router = Router(name="user_wallet")


@router.message(F.text.in_(WALLET_BTNS))
async def wallet_view(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    lang = user.lang
    header = await settings.get_localized(session, "wallet_text", lang)

    eligible, active_refs, min_req = await referral.gift_eligibility(session, user.id)
    if lang == "en":
        total_cents = user.usd_cash_cents + user.usd_gift_cents
        lines = [
            header,
            "",
            f"💵 Cash Balance: <b>{fmt_cents(user.usd_cash_cents)}</b>",
            f"🎁 Gift Balance: <b>{fmt_cents(user.usd_gift_cents)}</b>",
            f"💰 Total Balance: <b>{fmt_cents(total_cents)}</b>",
        ]
        if user.usd_gift_cents > 0 and not eligible:
            lines.extend(["", t("wallet_gift_locked", "en", active=active_refs, min_req=min_req)])
    else:
        rate = await rates.get_rate(session)
        updated_at = await settings.get(session, "usdt_rate_updated_at")
        total = user.cash_balance + user.gift_balance
        lines = [
            header,
            "",
            f"💵 موجودی نقدی: <b>{fmt(user.cash_balance)}</b> تومان ({fmt_usd(user.cash_balance, rate)})",
            f"🎁 موجودی هدیه: <b>{fmt(user.gift_balance)}</b> تومان ({fmt_usd(user.gift_balance, rate)})",
            f"💰 جمع کل: <b>{fmt(total)}</b> تومان ({fmt_usd(total, rate)})",
        ]
        if user.gift_balance > 0 and not eligible:
            lines.extend(["", t("wallet_gift_locked", "fa", active=active_refs, min_req=min_req)])
        if rate > 0:
            lines.append("")
            rate_line = f"📈 نرخ دلار (USDT): {fmt(rate)} تومان"
            if updated_at:
                rate_line += f" (به‌روزرسانی: {updated_at} UTC)"
            lines.append(rate_line)
        else:
            lines.append("\nℹ️ نرخ دلار هنوز به‌روزرسانی نشده است.")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("topup_btn", lang), callback_data=WalCb(a="topup").pack())]]
    )
    await message.answer("\n".join(lines), reply_markup=kb)


@router.callback_query(WalCb.filter(F.a == "topup"))
async def topup_start(call: CallbackQuery, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    if lang == "en":
        min_cents = await settings.get_usd_cents(session, "min_topup_usd")
        min_str = fmt_cents(min_cents)
    else:
        min_tmn = await settings.get_int(session, "min_topup")
        min_str = fmt_money(min_tmn, "TMN", "fa")
    await state.set_state(WalletStates.amount)
    await call.message.answer(t("topup_prompt_fa", lang, min_amount=min_str))
    await call.answer()


@router.message(WalletStates.amount, F.text, ~F.text.in_(MENU_BUTTONS))
async def topup_amount(message: Message, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    if lang == "en":
        cents = parse_usd_cents(message.text)
        min_cents = await settings.get_usd_cents(session, "min_topup_usd")
        if cents is None or cents < min_cents:
            await message.answer(t("topup_min_err", "en", min_amount=fmt_cents(min_cents)))
            return
        if cents > 1_000_000:
            await message.answer(t("topup_max_err", "en"))
            return
        t_row = await topups.create(session, user, cents, currency="USD")
        text = render(
            await settings.get(session, "usdt_payment_text_en"),
            amount=f"{t_row.amount / 100:,.2f}",
            usdt_address=await settings.get(session, "usdt_address"),
            usdt_network=await settings.get(session, "usdt_network"),
        )
    else:
        amount = parse_int(message.text)
        min_topup = await settings.get_int(session, "min_topup")
        if amount is None or amount < min_topup:
            await message.answer(t("topup_min_err", "fa", min_amount=fmt_money(min_topup, "TMN", "fa")))
            return
        if amount > 100_000_000:
            await message.answer(t("topup_max_err", "fa"))
            return
        t_row = await topups.create(session, user, amount, currency="TMN")
        text = render(
            await settings.get(session, "payment_text"),
            amount=fmt(t_row.amount),
            card_number=await settings.get(session, "card_number"),
            card_holder=await settings.get(session, "card_holder"),
        )

    await state.set_state(WalletStates.receipt)
    await state.update_data(topup_id=t_row.id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("cancel_btn", lang), callback_data=WalCb(a="cancel", id=t_row.id).pack())]]
    )
    await message.answer(text, reply_markup=kb)


@router.callback_query(WalCb.filter(F.a == "cancel"))
async def topup_cancel(call: CallbackQuery, callback_data: WalCb, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    t_row = await session.get(TopUp, callback_data.id)
    if t_row and t_row.user_id == user.id and t_row.status == "awaiting_receipt":
        t_row.status = "cancelled"
        await session.flush()
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass
    await call.message.answer(t("topup_cancelled", user.lang))
    await call.answer()


@router.message(WalletStates.receipt, F.photo)
async def topup_receipt_photo(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    t_row = await session.get(TopUp, data.get("topup_id", 0))
    await state.clear()
    if not t_row or t_row.user_id != user.id or t_row.status != "awaiting_receipt":
        await message.answer(t("topup_invalid", user.lang))
        return
    file_id = message.photo[-1].file_id
    await topups.submit_receipt(session, t_row, file_id=file_id, receipt_text=message.caption)
    curr = t_row.currency or "TMN"
    await message.answer(
        t("topup_receipt_received", user.lang, id=t_row.id, amount=fmt_money(t_row.amount, curr, user.lang))
    )
    await notify.notify_topup(session, bot, t_row, user)


@router.message(WalletStates.receipt, F.text, ~F.text.in_(MENU_BUTTONS))
async def topup_receipt_text(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    t_row = await session.get(TopUp, data.get("topup_id", 0))
    if not t_row or t_row.user_id != user.id or t_row.status != "awaiting_receipt":
        await state.clear()
        await message.answer(t("topup_invalid", user.lang))
        return
    txid = message.text.strip()
    if (t_row.currency or "TMN") == "USD" and len(txid) >= 4:
        await state.clear()
        await topups.submit_receipt(session, t_row, file_id=None, receipt_text=txid)
        await message.answer(
            t("topup_receipt_received", user.lang, id=t_row.id, amount=fmt_money(t_row.amount, "USD", user.lang))
        )
        await notify.notify_topup(session, bot, t_row, user)
        return
    await message.answer(t("send_photo_receipt", user.lang))


@router.message(WalletStates.receipt, ~F.text.in_(MENU_BUTTONS))
async def topup_receipt_invalid(message: Message, user: User):
    await message.answer(t("send_photo_receipt", user.lang))
