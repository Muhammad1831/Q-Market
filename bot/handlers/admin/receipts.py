import html

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AdminMessage, Order, OrderStatus, TopUp, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.handlers.user.shop import prompt_customer_input
from bot.i18n import t
from bot.keyboards import MENU_BUTTONS, ShopCb
from bot.services import notify, orders, topups, wallet
from bot.services.notify import ReviewCb
from bot.services.orders import OrderStateError
from bot.states import AdminStates
from bot.utils import fmt_money, fmt_remaining

router = Router(name="admin_receipts")


# ---------------------------------------------------------------- pending orders list
@router.callback_query(AdmCb.filter((F.s == "ord") & (F.a == "list")))
async def pending_orders(call: CallbackQuery, session: AsyncSession):
    rows = (
        await session.scalars(
            select(Order)
            .where(
                Order.status.in_(
                    [
                        OrderStatus.AWAITING_APPROVAL,
                        OrderStatus.AWAITING_INFO,
                        OrderStatus.AWAITING_DELIVERY,
                        OrderStatus.PROCESSING,
                        OrderStatus.READY_TO_DELIVER,
                    ]
                )
            )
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
    icons = {
        OrderStatus.AWAITING_APPROVAL: "⏳",
        OrderStatus.AWAITING_INFO: "📝",
        OrderStatus.AWAITING_DELIVERY: "📥",
        OrderStatus.PROCESSING: "⚙️",
        OrderStatus.READY_TO_DELIVER: "📬",
    }
    for o in rows:
        icon = icons.get(o.status, "🧾")
        c_tag = " [USDT]" if o.currency == "USD" else ""
        lines.append(f"{icon} سفارش #{o.id}{c_tag} — {html.escape(o.product_title)} × {o.quantity}")
        b.button(text=f"{icon} ارسال مجدد سفارش #{o.id}", callback_data=AdmCb(s="ord", a="resend", id=o.id))
    for t_row in topup_rows:
        curr = t_row.currency or "TMN"
        lines.append(f"💵 شارژ #{t_row.id} — {fmt_money(t_row.amount, curr)}")
        b.button(text=f"💵 ارسال مجدد شارژ #{t_row.id}", callback_data=AdmCb(s="ord", a="resend_t", id=t_row.id))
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
    dcode = await notify.resolve_discount_code(session, o)
    text = notify.order_caption(o, user, discount_code=dcode)
    if o.status == OrderStatus.AWAITING_APPROVAL and o.receipt_file_id:
        msg = await bot.send_photo(call.from_user.id, o.receipt_file_id, caption=text, reply_markup=notify.review_kb("order", o.id))
    else:
        kb = notify.review_kb("order", o.id) if o.status == OrderStatus.AWAITING_APPROVAL else notify.delivery_kb(o)
        msg = await bot.send_message(call.from_user.id, text, reply_markup=kb)
    session.add(AdminMessage(chat_id=call.from_user.id, message_id=msg.message_id, kind="order", ref_id=o.id))
    await call.answer("ارسال شد.")


@router.callback_query(AdmCb.filter((F.s == "ord") & (F.a == "resend_t")))
async def resend_topup(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, bot: Bot):
    t_row = await session.get(TopUp, callback_data.id)
    if not t_row:
        return await call.answer("پیدا نشد.", show_alert=True)
    user = await session.get(User, t_row.user_id)
    kb = notify.review_kb("topup", t_row.id) if t_row.status == "awaiting_approval" else None
    text = notify.topup_caption(t_row, user)
    if t_row.receipt_file_id:
        msg = await bot.send_photo(call.from_user.id, t_row.receipt_file_id, caption=text, reply_markup=kb)
    else:
        msg = await bot.send_message(call.from_user.id, text, reply_markup=kb)
    session.add(AdminMessage(chat_id=call.from_user.id, message_id=msg.message_id, kind="topup", ref_id=t_row.id))
    await call.answer("ارسال شد.")


# ---------------------------------------------------------------- approve / reject callbacks
@router.callback_query(ReviewCb.filter(F.a == "ok"))
async def approve_cb(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, bot: Bot, state: FSMContext):
    if callback_data.kind == "order":
        order = await session.get(Order, callback_data.id)
        if not order:
            return await call.answer("سفارش پیدا نشد.", show_alert=True)
        try:
            await orders.approve(session, order)
        except OrderStateError:
            return await call.answer("این سفارش قبلاً بررسی شده است.", show_alert=True)
        user = await session.get(User, order.user_id)
        ulang = user.lang if user else "fa"
        dcode = await notify.resolve_discount_code(session, order)
        await notify.refresh_admin_messages(
            session,
            bot,
            "order",
            order.id,
            notify.order_caption(order, user, discount_code=dcode),
            kb=notify.delivery_kb(order),
        )
        if order.status == OrderStatus.AWAITING_INFO:
            try:
                await prompt_customer_input(
                    bot,
                    state.storage,
                    order,
                    prefix=t("order_approved_prefix", ulang, id=order.id),
                    lang=ulang,
                )
            except Exception:  # noqa: BLE001
                pass
            await call.answer("✅ تایید شد. منتظر ارسال اطلاعات توسط کاربر هستیم.")
        else:
            try:
                await bot.send_message(order.user_id, t("order_approved_wait", ulang, id=order.id))
            except Exception:  # noqa: BLE001
                pass
            await call.answer("✅ تایید شد. برای ادامه روی «⚙️ انتقال به در حال پردازش» بزنید.")
    else:
        t_row = await session.get(TopUp, callback_data.id)
        if not t_row:
            return await call.answer("درخواست شارژ پیدا نشد.", show_alert=True)
        try:
            await topups.approve(session, t_row)
        except OrderStateError:
            return await call.answer("این درخواست قبلاً بررسی شده است.", show_alert=True)
        user = await session.get(User, t_row.user_id)
        ulang = user.lang if user else "fa"
        curr = t_row.currency or "TMN"
        cash_bal, _ = wallet.user_balances(user, curr)
        await notify.refresh_admin_messages(session, bot, "topup", t_row.id, notify.topup_caption(t_row, user))
        try:
            await bot.send_message(
                t_row.user_id,
                t(
                    "topup_approved_user",
                    ulang,
                    id=t_row.id,
                    amount=fmt_money(t_row.amount, curr, ulang),
                    balance=fmt_money(cash_bal, curr, ulang),
                ),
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
        ulang = user.lang if user else "fa"
        curr = order.currency or "TMN"
        dcode = await notify.resolve_discount_code(session, order)
        await notify.refresh_admin_messages(
            session,
            bot,
            "order",
            order.id,
            notify.order_caption(order, user, discount_code=dcode),
        )
        refunded = order.paid_cash + order.paid_gift
        extra = (
            t("order_rejected_refund_extra", ulang, amount=fmt_money(refunded, curr, ulang))
            if refunded
            else ""
        )
        try:
            await bot.send_message(
                order.user_id,
                t("order_rejected_user", ulang, id=order.id, reason=html.escape(reason), extra=extra),
            )
        except Exception:  # noqa: BLE001
            pass
        await message.answer(f"❌ سفارش #{order.id} رد شد و به کاربر اطلاع داده شد.")
    else:
        t_row = await session.get(TopUp, ref_id)
        if not t_row:
            return await message.answer("درخواست شارژ پیدا نشد.")
        try:
            await topups.reject(session, t_row, reason)
        except OrderStateError:
            return await message.answer("این درخواست قبلاً بررسی شده است.")
        user = await session.get(User, t_row.user_id)
        ulang = user.lang if user else "fa"
        await notify.refresh_admin_messages(session, bot, "topup", t_row.id, notify.topup_caption(t_row, user))
        try:
            await bot.send_message(
                t_row.user_id,
                t("topup_rejected_user", ulang, id=t_row.id, reason=html.escape(reason)),
            )
        except Exception:  # noqa: BLE001
            pass
        await message.answer(f"❌ درخواست شارژ #{t_row.id} رد شد.")


# ---------------------------------------------------------------- 3-step order processing & failure refund
@router.callback_query(ReviewCb.filter((F.kind == "order") & (F.a == "proc")))
async def start_processing_cb(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, bot: Bot):
    order = await session.get(Order, callback_data.id)
    if not order:
        return await call.answer("سفارش پیدا نشد.", show_alert=True)
    try:
        await orders.start_processing(session, order)
    except OrderStateError:
        return await call.answer("این سفارش در وضعیت شروع پردازش نیست.", show_alert=True)

    user = await session.get(User, order.user_id)
    ulang = user.lang if user else "fa"
    dcode = await notify.resolve_discount_code(session, order)
    await notify.refresh_admin_messages(
        session,
        bot,
        "order",
        order.id,
        notify.order_caption(order, user, discount_code=dcode),
        kb=notify.delivery_kb(order),
    )
    try:
        await bot.send_message(
            order.user_id,
            t("order_processing_user", ulang, id=order.id, title=html.escape(order.product_title)),
        )
    except Exception:  # noqa: BLE001
        pass
    await call.answer("⚙️ سفارش به «در حال پردازش» منتقل شد و به خریدار اطلاع داده شد.")


@router.callback_query(ReviewCb.filter((F.kind == "order") & (F.a == "done")))
async def finish_processing_cb(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, bot: Bot):
    order = await session.get(Order, callback_data.id)
    if not order:
        return await call.answer("سفارش پیدا نشد.", show_alert=True)
    try:
        await orders.finish_processing(session, order)
    except OrderStateError:
        return await call.answer("ابتدا باید سفارش در وضعیت «در حال پردازش» باشد.", show_alert=True)

    user = await session.get(User, order.user_id)
    dcode = await notify.resolve_discount_code(session, order)
    await notify.refresh_admin_messages(
        session,
        bot,
        "order",
        order.id,
        notify.order_caption(order, user, discount_code=dcode),
        kb=notify.delivery_kb(order),
    )
    await call.answer("✅ اتمام پردازش ثبت شد. اکنون با ریپلای روی همین پیام، سفارش را تحویل دهید.")


@router.callback_query(ReviewCb.filter((F.kind == "order") & (F.a == "fail")))
async def fail_order_start(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, state: FSMContext):
    order = await session.get(Order, callback_data.id)
    if not order or order.status not in (
        OrderStatus.AWAITING_INFO,
        OrderStatus.AWAITING_DELIVERY,
        OrderStatus.PROCESSING,
        OrderStatus.READY_TO_DELIVER,
    ):
        return await call.answer("این سفارش قابل لغو نیست.", show_alert=True)
    await state.set_state(AdminStates.fail_reason)
    await state.update_data(order_id=order.id)
    await call.message.answer(
        f"❌ دلیل عدم موفقیت / لغو سفارش #{order.id} را بنویسید\n"
        "(کل مبلغ پرداختی به کیف پول کاربر در ربات برگردانده می‌شود):"
    )
    await call.answer()


@router.message(AdminStates.fail_reason, F.text, ~F.text.in_(MENU_BUTTONS))
async def fail_order_save(message: Message, session: AsyncSession, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    order = await session.get(Order, data["order_id"])
    if not order:
        return await message.answer("سفارش پیدا نشد.")
    reason = message.text.strip()
    try:
        refunded = await orders.fail_and_refund_to_wallet(session, order, reason)
    except OrderStateError:
        return await message.answer("وضعیت سفارش تغییر کرده و امکان لغو نیست.")

    user = await session.get(User, order.user_id)
    ulang = user.lang if user else "fa"
    curr = order.currency or "TMN"
    dcode = await notify.resolve_discount_code(session, order)
    await notify.refresh_admin_messages(
        session,
        bot,
        "order",
        order.id,
        notify.order_caption(order, user, discount_code=dcode),
        kb=None,
    )
    try:
        await bot.send_message(
            order.user_id,
            t(
                "order_failed_refund_user",
                ulang,
                id=order.id,
                title=html.escape(order.product_title),
                reason=html.escape(reason),
                amount=fmt_money(refunded, curr, ulang),
            ),
        )
    except Exception:  # noqa: BLE001
        pass
    await message.answer(
        f"❌ سفارش #{order.id} لغو شد و مبلغ {fmt_money(refunded, curr)} به کیف پول خریدار برگشت داده شد."
    )


# ---------------------------------------------------------------- request customer info revision
@router.callback_query(ReviewCb.filter((F.kind == "order") & (F.a == "rev")))
async def revision_start(call: CallbackQuery, callback_data: ReviewCb, session: AsyncSession, state: FSMContext):
    order = await session.get(Order, callback_data.id)
    if (
        not order
        or order.status not in (OrderStatus.AWAITING_DELIVERY, OrderStatus.PROCESSING, OrderStatus.READY_TO_DELIVER)
        or not order.requires_input
    ):
        return await call.answer("این سفارش در وضعیت درخواست اصلاح نیست.", show_alert=True)
    await state.set_state(AdminStates.revision_reason)
    await state.update_data(order_id=order.id)
    await call.message.answer(
        f"🔄 توضیح مربوط به اصلاح اطلاعات سفارش #{order.id} را بنویسید\n"
        "(اگر کاربر انگلیسی‌زبان است، توضیح را به انگلیسی بنویسید):"
    )
    await call.answer()


@router.message(AdminStates.revision_reason, F.text, ~F.text.in_(MENU_BUTTONS))
async def revision_reason_text(message: Message, session: AsyncSession, state: FSMContext, bot: Bot):
    data = await state.get_data()
    storage = state.storage
    await state.clear()
    order = await session.get(Order, data["order_id"])
    if not order:
        return await message.answer("سفارش پیدا نشد.")
    try:
        await orders.request_input_revision(session, order)
    except OrderStateError:
        return await message.answer("وضعیت سفارش تغییر کرده و امکان درخواست اصلاح نیست.")

    reason = message.text.strip()
    user = await session.get(User, order.user_id)
    ulang = user.lang if user else "fa"
    dcode = await notify.resolve_discount_code(session, order)
    await notify.refresh_admin_messages(
        session,
        bot,
        "order",
        order.id,
        notify.order_caption(order, user, discount_code=dcode),
        kb=None,
    )
    try:
        await prompt_customer_input(
            bot,
            storage,
            order,
            prefix=t("revision_prefix", ulang, id=order.id, reason=html.escape(reason)),
            lang=ulang,
        )
    except Exception:  # noqa: BLE001
        pass
    await message.answer(f"🔄 درخواست اصلاح اطلاعات برای سفارش #{order.id} به خریدار ارسال شد.")


# ---------------------------------------------------------------- delivery via reply
@router.message(StateFilter(None), F.reply_to_message, ~F.text.in_(MENU_BUTTONS))
async def deliver_by_reply(message: Message, session: AsyncSession, bot: Bot):
    am = await session.scalar(
        select(AdminMessage).where(
            AdminMessage.chat_id == message.chat.id,
            AdminMessage.message_id == message.reply_to_message.message_id,
            AdminMessage.kind == "order",
        )
    )
    if not am:
        raise SkipHandler()
    order = await session.get(Order, am.ref_id)
    if not order:
        raise SkipHandler()
    if order.status == OrderStatus.AWAITING_DELIVERY:
        await message.reply(
            "❗️ ابتدا روی دکمه «⚙️ انتقال به در حال پردازش» و پس از انجام کار روی «✅ اتمام پردازش» بزنید، سپس برای تحویل ریپلای کنید."
        )
        return
    if order.status == OrderStatus.PROCESSING:
        await message.reply(
            "❗️ سفارش در وضعیت «در حال پردازش» است؛ ابتدا روی دکمه «✅ اتمام پردازش» بزنید و سپس برای تحویل ریپلای کنید."
        )
        return
    if order.status != OrderStatus.READY_TO_DELIVER:
        await message.reply(f"❗️ این سفارش در وضعیت «{notify.STATUS_FA.get(order.status, order.status)}» است و قابل تحویل نیست.")
        return

    subs = await orders.deliver(session, order)
    user = await session.get(User, order.user_id)
    ulang = user.lang if user else "fa"
    dcode = await notify.resolve_discount_code(session, order)
    await notify.refresh_admin_messages(
        session,
        bot,
        "order",
        order.id,
        notify.order_caption(order, user, discount_code=dcode),
        kb=None,
    )

    try:
        header = t("order_delivered_header", ulang, id=order.id, title=html.escape(order.product_title))
        if subs:
            header += f"\n{fmt_remaining(subs[0].expires_at, lang=ulang)}"
        review_markup = (
            InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text=t("comment_Write_after_delivery_btn", ulang),
                            callback_data=ShopCb(a="cadd", id=order.product_id).pack(),
                        )
                    ]
                ]
            )
            if order.product_id
            else None
        )
        await bot.send_message(order.user_id, header)
        await bot.copy_message(
            chat_id=order.user_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            reply_markup=review_markup,
        )
        await message.reply(f"✅ سفارش #{order.id} با موفقیت به کاربر ارسال شد و اشتراک ثبت گردید.")
    except Exception as e:  # noqa: BLE001
        await message.reply(f"⚠️ اشتراک ثبت شد اما ارسال پیام به کاربر خطا داد: {e}")
