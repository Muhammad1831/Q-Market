import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, OrderStatus, Subscription, User
from bot.i18n import t
from bot.keyboards import InfoCb, SUBS_BTNS, SubCb
from bot.utils import fmt_remaining

router = Router(name="user_subscriptions")


@router.message(F.text.in_(SUBS_BTNS))
async def my_subscriptions(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    lang = user.lang
    pending_info = (
        await session.scalars(
            select(Order)
            .where(Order.user_id == user.id, Order.status == OrderStatus.AWAITING_INFO)
            .order_by(Order.id.desc())
        )
    ).all()
    in_progress = (
        await session.scalars(
            select(Order)
            .where(
                Order.user_id == user.id,
                Order.status.in_(
                    [
                        OrderStatus.AWAITING_DELIVERY,
                        OrderStatus.PROCESSING,
                        OrderStatus.READY_TO_DELIVER,
                    ]
                ),
            )
            .order_by(Order.id.desc())
        )
    ).all()
    subs = (
        await session.scalars(
            select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.id.desc()).limit(20)
        )
    ).all()
    if not subs and not pending_info and not in_progress:
        await message.answer(t("no_subs", lang))
        return

    lines: list[str] = []
    b = InlineKeyboardBuilder()
    if pending_info:
        lines.append(t("pending_info_header", lang))
        for o in pending_info:
            done = len(o.inputs_list)
            lines.append(
                t(
                    "pending_info_line",
                    lang,
                    id=o.id,
                    title=html.escape(o.product_title),
                    done=done,
                    qty=o.quantity,
                )
            )
            b.button(
                text=t("pending_info_btn", lang, id=o.id),
                callback_data=InfoCb(a="fill", id=o.id),
            )
        lines.append("")

    if in_progress:
        lines.append(t("active_orders_header", lang))
        key_map = {
            OrderStatus.AWAITING_DELIVERY: "active_order_waiting_line",
            OrderStatus.PROCESSING: "active_order_processing_line",
            OrderStatus.READY_TO_DELIVER: "active_order_ready_line",
        }
        for o in in_progress:
            lines.append(t(key_map[o.status], lang, id=o.id, title=html.escape(o.product_title)))
        lines.append("")

    if subs:
        lines.append(t("subs_header", lang))
        lines.append("")
        for s in subs:
            lines.append(f"🔹 <b>#{s.id} — {html.escape(s.title)}</b>")
            lines.append(f"   {fmt_remaining(s.expires_at, lang=lang)}")
            if s.product_id and s.expires_at is not None:
                b.button(
                    text=t("renew_btn", lang, id=s.id, title=s.title[:22]),
                    callback_data=SubCb(a="renew", id=s.id),
                )
    b.adjust(1)
    await message.answer("\n".join(lines), reply_markup=b.as_markup() if b.buttons else None)
