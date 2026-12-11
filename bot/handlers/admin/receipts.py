import html

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AdminMessage, Order, OrderStatus, TopUp, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.keyboards import MENU_BUTTONS
from bot.services import notify, orders, topups
from bot.services.notify import ReviewCb
from bot.services.orders import OrderStateError
from bot.states import AdminStates
from bot.utils import fmt, fmt_remaining

router = Router(name="admin_receipts")


# ---------------------------------------------------------------- pending orders list
@router.callback_query(AdmCb.filter((F.s == "ord") & (F.a == "list")))
async def pending_orders(call: CallbackQuery, session: AsyncSession):
    rows = (
        await session.scalars(
            select(Order)
            .where(Order.status.in_([OrderStatus.AWAITING_APPROVAL, OrderStatus.AWAITING_DELIVERY]))
            .order_by(Order.id.desc())
            .limit(20)
        )
    ).all()
    topup_rows = (
        await session.scalars(select(TopUp).where(TopUp.status == "awaiting_approval").order_by(TopUp.id.desc()).limit(10))
    ).all()

    b = InlineKeyboardBuilder()
    lines = ["🧾 <b>سفارشات و فیش‌های در انتظار</b>", ""]
    if not rows and not topup_rows:
        lines.append("✅ موردی در انتظار نیست.")
    for o in rows:
        icon = "⏳" if o.status == OrderStatus.AWAITING_APPROVAL else "📬"
        lines.append(f"{icon} سفارش #{o.id} — {html.escape(o.product_title)} × {o.quantity}")
        b.button(text=f"{icon} ارسال مجدد سفارش #{o.id}", callback_data=AdmCb(s="ord", a="resend", id=o.id))
    for t in topup_rows:
        lines.append(f"💵 شارژ #{t.id} — {fmt(t.amount)} تومان")
        b.button(text=f"💵 ارسال مجدد شارژ #{t.id}", callback_data=AdmCb(s="ord", a="resend_t", id=t.id))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(1)
    await edit_or_send(call, "\n".join(lines), b.as_markup())
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "ord") & (F.a == "resend")))
async def resend_order(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, bot: Bot):
    o = await session.get(Order, callback_data.id)
    if not o:
        return await call.answer("پیدا نشد.", show_alert=True)
    user = await session.get(User, o.user_id)
    kb = notify.review_kb("order", o.id) if o.status == OrderStatus.AWAITING_APPROVAL else None
    text = notify.order_caption(o, user)
    if o.receipt_file_id:
        msg = await bot.send_photo(call.from_user.id, o.receipt_file_id, caption=text, reply_markup=kb)
    else:
        msg = await bot.send_message(call.from_user.id, text, reply_markup=kb)
    session.add(AdminMessage(chat_id=call.from_user.id, message_id=msg.message_id, kind="order", ref_id=o.id))
    await call.answer("ارسال شد.")


@router.callback_query(AdmCb.filter((F.s == "ord") & (F.a == "resend_t")))
async def resend_topup(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, bot: Bot):
    t = await session.get(TopUp, callback_data.id)
    if not t:
        return await call.answer("پیدا نشد.", show_alert=True)
    user = await session.get(User, t.user_id)
    kb = notify.review_kb("topup", t.id) if t.status == "awaiting_approval" else None
    text = notify.topup_caption(t, user)
    if t.receipt_file_id:
        msg = await bot.send_photo(call.from_user.id, t.receipt_file_id, caption=text, reply_markup=kb)
    else:
        msg = await bot.send_message(call.from_user.id, text, reply_markup=kb)
    session.add(AdminMessage(chat_id=call.from_user.id, message_id=msg.message_id, kind="topup", ref_id=t.id))
    await call.answer("ارسال شد.")


# ---------------------------------------------------------------- approve / reject callbacks
@router.callback_query(ReviewCb.filter(F.a == "ok"))
async def approve_cb(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, bot: Bot):
    if callback_data.kind == "order":
        order = await session.get(Order, callback_data.id)
        if not order:
            return await call.answer("سفارش پیدا نشد.", show_alert=True)
        try:
            await orders.approve(session, order)
        except OrderStateError:
            return await call.answer("این سفارش قبلاً بررسی شده است.", show_alert=True)
        user = await session.get(User, order.user_id)
        await notify.refresh_admin_messages(session, bot, "order", order.id, notify.order_caption(order, user))
        try:
            await bot.send_message(
                order.user_id,
                f"✅ فیش سفارش #{order.id} تایید شد!\n"
                "لطفاً منتظر بمانید تا ادمین اطلاعات اکانت را برایتان ارسال کند. 🙏",
            )
        except Exception:  # noqa: BLE001
            pass
        await call.answer("✅ تایید شد. برای تحویل روی پیام سفارش ریپلای بزنید.")
    else:
        t = await session.get(TopUp, callback_data.id)
        if not t:
            return await call.answer("درخواست شارژ پیدا نشد.", show_alert=True)
        try:
            await topups.approve(session, t)
        except OrderStateError:
            return await call.answer("این درخواست قبلاً بررسی شده است.", show_alert=True)
        user = await session.get(User, t.user_id)
        await notify.refresh_admin_messages(session, bot, "topup", t.id, notify.topup_caption(t, user))
        try:
            await bot.send_message(
                t.user_id,
                f"✅ فیش افزایش موجودی #{t.id} تایید شد!\n"
                f"مبلغ {fmt(t.amount)} تومان به کیف پول شما اضافه شد.\n"
                f"💵 موجودی نقدی فعلی: {fmt(user.cash_balance)} تومان",
            )
        except Exception:  # noqa: BLE001
            pass
        await call.answer("✅ شارژ انجام شد.")


@router.callback_query(ReviewCb.filter(F.a == "no"))
async def reject_start(call: CallbackQuery, callback_data: ReviewCb, state: FSMContext):
    await state.set_state(AdminStates.reject_reason)
    await state.update_data(kind=callback_data.kind, ref_id=callback_data.id)
    await call.message.answer(f"❌ دلیل رد {'سفارش' if callback_data.kind == 'order' else 'شارژ'} #{callback_data.id} را ارسال کنید:")
    await call.answer()


@router.message(AdminStates.reject_reason, F.text, ~F.text.in_(MENU_BUTTONS))
async def reject_reason_text(message: Message, session: AsyncSession, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    kind, ref_id = data["kind"], data["ref_id"]
    reason = message.text.strip()

    if kind == "order":
        order = await session.get(Order, ref_id)
        if not order:
            return await message.answer("سفارش پیدا نشد.")
        try:
            await orders.reject(session, order, reason)
        except OrderStateError:
            return await message.answer("این سفارش قبلاً بررسی شده است.")
        user = await session.get(User, order.user_id)
        await notify.refresh_admin_messages(session, bot, "order", order.id, notify.order_caption(order, user))
        refunded = order.paid_cash + order.paid_gift
        extra = f"\n↩️ مبلغ {fmt(refunded)} تومان رزروشده به کیف پولتان برگشت." if refunded else ""
        try:
            await bot.send_message(
                order.user_id,
                f"❌ فیش سفارش #{order.id} رد شد.\nدلیل: {html.escape(reason)}{extra}",
            )
        except Exception:  # noqa: BLE001
            pass
        await message.answer(f"❌ سفارش #{order.id} رد شد و به کاربر اطلاع داده شد.")
    else:
        t = await session.get(TopUp, ref_id)
        if not t:
            return await message.answer("درخواست شارژ پیدا نشد.")
        try:
            await topups.reject(session, t, reason)
        except OrderStateError:
            return await message.answer("این درخواست قبلاً بررسی شده است.")
        user = await session.get(User, t.user_id)
        await notify.refresh_admin_messages(session, bot, "topup", t.id, notify.topup_caption(t, user))
        try:
            await bot.send_message(
                t.user_id,
                f"❌ فیش افزایش موجودی #{t.id} رد شد.\nدلیل: {html.escape(reason)}",
            )
        except Exception:  # noqa: BLE001
            pass
        await message.answer(f"❌ درخواست شارژ #{t.id} رد شد.")


# ---------------------------------------------------------------- delivery via reply
@router.message(F.reply_to_message)
async def deliver_by_reply(message: Message, session: AsyncSession, bot: Bot, state: FSMContext):
    if await state.get_state() is not None:
        return
    am = await session.scalar(
        select(AdminMessage).where(
            AdminMessage.chat_id == message.chat.id,
            AdminMessage.message_id == message.reply_to_message.message_id,
            AdminMessage.kind == "order",
        )
    )
    if not am:
        return
    order = await session.get(Order, am.ref_id)
    if not order:
        return
    if order.status != OrderStatus.AWAITING_DELIVERY:
        await message.reply(f"❗️ این سفارش در وضعیت «{notify.STATUS_FA.get(order.status, order.status)}» است و قابل تحویل نیست.")
        return

    subs = await orders.deliver(session, order)
    user = await session.get(User, order.user_id)
    await notify.refresh_admin_messages(session, bot, "order", order.id, notify.order_caption(order, user))

    try:
        header = f"🎉 <b>سفارش #{order.id} ({html.escape(order.product_title)}) تحویل داده شد!</b>"
        if subs:
            header += f"\n{fmt_remaining(subs[0].expires_at)}"
        await bot.send_message(order.user_id, header)
        await bot.copy_message(chat_id=order.user_id, from_chat_id=message.chat.id, message_id=message.message_id)
        await message.reply(f"✅ سفارش #{order.id} با موفقیت به کاربر ارسال شد و اشتراک ثبت گردید.")
    except Exception as e:  # noqa: BLE001
        await message.reply(f"⚠️ اشتراک ثبت شد اما ارسال پیام به کاربر خطا داد: {e}")
