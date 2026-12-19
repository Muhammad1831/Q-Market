import html
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import BaseStorage, StorageKey
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import (
    FAQ,
    Category,
    CommentStatus,
    Order,
    OrderStatus,
    Product,
    ProductAlert,
    ProductComment,
    Subscription,
    User,
)
from bot.handlers.admin.panel import send_safe
from bot.i18n import t
from bot.keyboards import InfoCb, InvCb, MENU_BUTTONS, SHOP_BTNS, ShopCb, SubCb
from bot.services import discounts, notify, orders, rates, referral, settings, wallet
from bot.states import ShopStates
from bot.utils import fmt, fmt_cents, fmt_money, parse_int, render

router = Router(name="user_shop")

MAX_QTY = 20
_TAG_RE = re.compile(r"<[^>]+>")


async def safe_edit(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    if len(text) > 4096:
        await send_safe(call.message, text, kb)
        return
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as e:
        msg = str(e).lower()
        if "message is not modified" in msg:
            return
        if "can't parse entities" in msg:
            try:
                await call.message.edit_text(_TAG_RE.sub("", text), reply_markup=kb, parse_mode=None)
                return
            except Exception:  # noqa: BLE001
                pass
        await send_safe(call.message, text, kb)
    except Exception:  # noqa: BLE001
        await send_safe(call.message, text, kb)


def duration_text(days: int | None, lang: str = "fa") -> str:
    return t("duration_lifetime", lang) if not days else t("duration_days", lang, days=days)


def _format_product_price(p: Product, lang: str, usdt_rate: int) -> str:
    if lang == "en":
        cents = orders.resolve_product_unit_price(p, "USD", usdt_rate)
        return fmt_cents(cents) if cents is not None else "—"
    return fmt_money(p.price, "TMN", "fa")


# ---------------------------------------------------------------- categories / products
async def categories_view(session: AsyncSession, lang: str = "fa") -> tuple[str, InlineKeyboardMarkup]:
    cats = (await session.scalars(select(Category).where(Category.is_active).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        b.button(text=c.t_title(lang), callback_data=ShopCb(a="cat", id=c.id))
    b.adjust(2)
    text = await settings.get_localized(session, "shop_text", lang)
    if not cats:
        text += "\n\n" + t("shop_empty", lang)
    return text, b.as_markup()


@router.message(F.text.in_(SHOP_BTNS))
async def shop(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    text, kb = await categories_view(session, user.lang)
    await message.answer(text, reply_markup=kb)


@router.callback_query(ShopCb.filter(F.a == "cats"))
async def shop_cats(call: CallbackQuery, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    text, kb = await categories_view(session, user.lang)
    await safe_edit(call, text, kb)
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "cat"))
async def shop_cat(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User):
    lang = user.lang
    cat = await session.get(Category, callback_data.id)
    if not cat or not cat.is_active:
        return await call.answer(t("cat_unavailable", lang), show_alert=True)
    prods = (
        await session.scalars(
            select(Product).where(Product.category_id == cat.id).order_by(Product.sort_order, Product.id)
        )
    ).all()
    rate = await rates.get_rate(session) if lang == "en" else 0
    b = InlineKeyboardBuilder()
    for p in prods:
        if p.is_active:
            short_price = _format_product_price(p, lang, rate) if lang == "en" else f"{fmt(p.price)} ت"
            label = f"{p.t_title(lang)} — {short_price}"
        else:
            label = f"{p.t_title(lang)} ({t('out_of_stock_tag', lang)})"
        b.button(text=label, callback_data=ShopCb(a="prod", id=p.id))
    b.button(text=t("back_btn", lang), callback_data=ShopCb(a="cats"))
    b.adjust(1)
    text = t("cat_header", lang, title=html.escape(cat.t_title(lang)))
    if not prods:
        text += "\n\n" + t("cat_empty", lang)
    await safe_edit(call, text, b.as_markup())
    await call.answer()


def product_text(p: Product, lang: str, usdt_rate: int) -> str:
    lines = [
        f"🛒 <b>{html.escape(p.t_title(lang))}</b>",
        "",
        p.t_description(lang) or "",
        "",
        t("prod_price_line", lang, price=_format_product_price(p, lang, usdt_rate)),
        t("prod_duration_line", lang, duration=duration_text(p.duration_days, lang)),
    ]
    if not p.is_active:
        lines.append(t("prod_out_of_stock_line", lang))
    else:
        if p.gift_allowed:
            lines.append(t("prod_gift_allowed", lang))
        if (p.input_prompt or "").strip():
            lines.append(t("prod_requires_info", lang))
    return "\n".join(lines)


def product_kb(
    p: Product,
    lang: str,
    *,
    has_alert: bool = False,
    comments_count: int = 0,
) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    if p.is_active:
        b.button(text=t("order_btn", lang), callback_data=ShopCb(a="order", id=p.id))
    else:
        alert_key = "stock_alert_off_btn" if has_alert else "stock_alert_on_btn"
        b.button(text=t(alert_key, lang), callback_data=ShopCb(a="alrt", id=p.id))
    b.button(text=t("guide_btn", lang), callback_data=ShopCb(a="guide", id=p.id))
    b.button(text=t("pfaq_btn", lang), callback_data=ShopCb(a="pfaq", id=p.id))
    b.button(text=t("comments_btn", lang, count=comments_count), callback_data=ShopCb(a="cmts", id=p.id, n=0))
    b.button(text=t("back_btn", lang), callback_data=ShopCb(a="cat", id=p.category_id))
    b.adjust(1, 2, 1, 1)
    return b.as_markup()


async def _prod_card_meta(session: AsyncSession, prod_id: int, user_id: int) -> tuple[bool, int]:
    has_alert = bool(
        await session.scalar(
            select(ProductAlert.id).where(ProductAlert.product_id == prod_id, ProductAlert.user_id == user_id)
        )
    )
    comments_count = (
        await session.scalar(
            select(func.count(ProductComment.id)).where(
                ProductComment.product_id == prod_id,
                ProductComment.status == CommentStatus.APPROVED,
            )
        )
        or 0
    )
    return has_alert, comments_count


@router.callback_query(ShopCb.filter(F.a == "prod"))
async def shop_prod(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer(t("prod_not_found", lang), show_alert=True)
    cat = await session.get(Category, p.category_id)
    if cat and not cat.is_active:
        return await call.answer(t("cat_unavailable", lang), show_alert=True)
    rate = await rates.get_rate(session) if lang == "en" else 0
    has_alert, cmts_cnt = await _prod_card_meta(session, p.id, user.id)
    await safe_edit(
        call,
        product_text(p, lang, rate),
        product_kb(p, lang, has_alert=has_alert, comments_count=cmts_cnt),
    )
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "alrt"))
async def shop_stock_alert(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User):
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer(t("prod_not_found", lang), show_alert=True)
    rate = await rates.get_rate(session) if lang == "en" else 0
    if p.is_active:
        _, cmts_cnt = await _prod_card_meta(session, p.id, user.id)
        await safe_edit(call, product_text(p, lang, rate), product_kb(p, lang, has_alert=False, comments_count=cmts_cnt))
        return await call.answer(t("stock_alert_already_active", lang), show_alert=True)

    existing = await session.scalar(
        select(ProductAlert).where(ProductAlert.product_id == p.id, ProductAlert.user_id == user.id)
    )
    if existing:
        await session.delete(existing)
        await session.flush()
        has_alert = False
        toast = t("stock_alert_removed", lang)
        alert_modal = False
    else:
        session.add(ProductAlert(product_id=p.id, user_id=user.id))
        await session.flush()
        has_alert = True
        toast = t("stock_alert_added", lang)
        alert_modal = True

    _, cmts_cnt = await _prod_card_meta(session, p.id, user.id)
    await safe_edit(
        call,
        product_text(p, lang, rate),
        product_kb(p, lang, has_alert=has_alert, comments_count=cmts_cnt),
    )
    await call.answer(toast, show_alert=alert_modal)


@router.callback_query(ShopCb.filter(F.a == "guide"))
async def shop_guide(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User):
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("back_btn", lang), callback_data=ShopCb(a="prod", id=p.id).pack())]]
    )
    guide_body = p.t_guide(lang) or t("no_guide", lang)
    await safe_edit(call, t("prod_guide_header", lang, title=html.escape(p.t_title(lang)), guide=guide_body), kb)
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "pfaq"))
async def shop_pfaq(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User):
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    faqs = (await session.scalars(select(FAQ).where(FAQ.product_id == p.id).order_by(FAQ.id))).all()
    b = InlineKeyboardBuilder()
    for f in faqs:
        b.button(text=f.t_question(lang)[:60], callback_data=ShopCb(a="faqa", id=f.id))
    b.button(text=t("back_btn", lang), callback_data=ShopCb(a="prod", id=p.id))
    b.adjust(1)
    text = t("prod_faq_header", lang, title=html.escape(p.t_title(lang)))
    if not faqs:
        text += "\n\n" + t("no_faq", lang)
    await safe_edit(call, text, b.as_markup())
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "faqa"))
async def shop_faq_answer(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User):
    lang = user.lang
    f = await session.get(FAQ, callback_data.id)
    if not f:
        return await call.answer()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t("back_btn", lang), callback_data=ShopCb(a="pfaq", id=f.product_id or 0).pack())]]
    )
    await safe_edit(call, f"❓ <b>{html.escape(f.t_question(lang))}</b>\n\n{f.t_answer(lang)}", kb)
    await call.answer()


# ---------------------------------------------------------------- quantity
@router.callback_query(ShopCb.filter(F.a == "order"))
async def shop_order(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p or not p.is_active:
        return await call.answer(t("prod_unavailable", lang), show_alert=True)
    if lang == "en":
        rate = await rates.get_rate(session)
        if orders.resolve_product_unit_price(p, "USD", rate) is None:
            return await call.answer(t("prod_price_unavailable", lang), show_alert=True)
    await state.set_state(ShopStates.qty)
    await state.update_data(product_id=p.id)
    b = InlineKeyboardBuilder()
    for n in range(1, 6):
        b.button(text=str(n), callback_data=ShopCb(a="qty", id=p.id, n=n))
    b.button(text=t("back_btn", lang), callback_data=ShopCb(a="prod", id=p.id))
    b.adjust(5, 1)
    await safe_edit(call, t("qty_prompt", lang, title=html.escape(p.t_title(lang)), max_qty=MAX_QTY), b.as_markup())
    await call.answer()


async def show_invoice(target: Message, session: AsyncSession, order: Order, user: User, edit: bool = False) -> None:
    lang = user.lang
    curr = order.currency or "TMN"
    product = await session.get(Product, order.product_id)
    gift_allowed = bool(product and product.gift_allowed)
    eligible, active_refs, min_req = await referral.gift_eligibility(session, user.id)
    cash_bal, gift_bal = wallet.user_balances(user, curr)
    split = orders.compute_split(order.payable, cash_bal, gift_bal, gift_allowed and eligible)

    lines = [
        t("inv_title", lang, id=order.id),
        "",
        t("inv_product", lang, title=html.escape(order.product_title)),
        t("inv_qty", lang, qty=order.quantity),
        t("inv_unit", lang, price=fmt_money(order.unit_price, curr, lang)),
        t("inv_subtotal", lang, amount=fmt_money(order.subtotal, curr, lang)),
    ]
    if order.discount_amount:
        disc_line = t("inv_discount", lang, amount=fmt_money(order.discount_amount, curr, lang))
        if order.discount_code:
            disc_line += f" (<code>{html.escape(order.discount_code)}</code>)"
        lines.append(disc_line)
    lines.append(t("inv_payable", lang, amount=fmt_money(order.payable, curr, lang)))
    lines.append("")
    if split.gift:
        lines.append(t("inv_from_gift", lang, amount=fmt_money(split.gift, curr, lang)))
    if split.cash:
        lines.append(t("inv_from_cash", lang, amount=fmt_money(split.cash, curr, lang)))
    if split.card:
        lines.append(t("inv_card_due", lang, amount=fmt_money(split.card, curr, lang)))
    if gift_bal:
        if not gift_allowed:
            lines.append(t("inv_gift_not_allowed", lang))
        elif not eligible:
            lines.append(t("inv_gift_locked_invites", lang, active=active_refs, min_req=min_req))

    b = InlineKeyboardBuilder()
    b.button(text=t("pay_btn", lang), callback_data=InvCb(a="pay", id=order.id))
    if order.discount_id:
        b.button(text=t("rm_disc_btn", lang), callback_data=InvCb(a="rmdisc", id=order.id))
    else:
        b.button(text=t("add_disc_btn", lang), callback_data=InvCb(a="disc", id=order.id))
    b.button(text=t("cancel_order_btn", lang), callback_data=InvCb(a="cancel", id=order.id))
    b.adjust(1)
    text = "\n".join(lines)
    if edit:
        try:
            await target.edit_text(text, reply_markup=b.as_markup())
            return
        except Exception:  # noqa: BLE001
            pass
    await target.answer(text, reply_markup=b.as_markup())


async def _create_and_show(target: Message, session: AsyncSession, user: User, state: FSMContext, product_id: int, qty: int, edit: bool) -> None:
    lang = user.lang
    p = await session.get(Product, product_id)
    if not p or not p.is_active:
        await target.answer(t("prod_unavailable", lang))
        return
    await state.clear()
    rate = await rates.get_rate(session) if lang == "en" else 0
    try:
        order = await orders.create_draft(session, user, p, qty, usdt_rate=rate)
    except orders.PriceUnavailableError:
        await target.answer(t("prod_price_unavailable", lang))
        return
    await show_invoice(target, session, order, user, edit=edit)


@router.callback_query(ShopCb.filter(F.a == "qty"))
async def shop_qty_button(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    await _create_and_show(call.message, session, user, state, callback_data.id, callback_data.n, edit=True)
    await call.answer()


@router.message(ShopStates.qty, F.text, ~F.text.in_(MENU_BUTTONS))
async def shop_qty_text(message: Message, session: AsyncSession, user: User, state: FSMContext):
    qty = parse_int(message.text)
    if qty is None or not 1 <= qty <= MAX_QTY:
        await message.answer(t("qty_invalid", user.lang, max_qty=MAX_QTY))
        return
    data = await state.get_data()
    await _create_and_show(message, session, user, state, data["product_id"], qty, edit=False)


# ---------------------------------------------------------------- invoice actions
async def _get_own_order(session: AsyncSession, user: User, order_id: int) -> Order | None:
    order = await session.get(Order, order_id)
    return order if order and order.user_id == user.id else None


@router.callback_query(InvCb.filter(F.a == "disc"))
async def inv_discount(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User, state: FSMContext):
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.DRAFT:
        return await call.answer(t("inv_invalid", user.lang), show_alert=True)
    await state.set_state(ShopStates.discount)
    await state.update_data(order_id=order.id)
    await call.message.answer(t("disc_prompt", user.lang))
    await call.answer()


@router.message(ShopStates.discount, F.text, ~F.text.in_(MENU_BUTTONS))
async def inv_discount_text(message: Message, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("order_id", 0))
    await state.clear()
    if not order or order.status != OrderStatus.DRAFT:
        await message.answer(t("inv_invalid", lang))
        return
    curr = order.currency or "TMN"
    d, amount, err = await discounts.validate(
        session, message.text, order.product_id, order.subtotal, currency=curr, lang=lang
    )
    if err:
        await message.answer(err)
    else:
        order.discount_id, order.discount_code, order.discount_amount = d.id, d.code, amount
        await session.flush()
        await message.answer(t("disc_applied", lang, amount=fmt_money(amount, curr, lang)))
    await show_invoice(message, session, order, user)


@router.callback_query(InvCb.filter(F.a == "rmdisc"))
async def inv_rm_discount(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User):
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.DRAFT:
        return await call.answer(t("inv_invalid", user.lang), show_alert=True)
    order.discount_id, order.discount_code, order.discount_amount = None, None, 0
    await session.flush()
    await show_invoice(call.message, session, order, user, edit=True)
    await call.answer()


@router.callback_query(InvCb.filter(F.a == "cancel"))
async def inv_cancel(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    lang = user.lang
    order = await _get_own_order(session, user, callback_data.id)
    if order and order.status in (OrderStatus.DRAFT, OrderStatus.AWAITING_RECEIPT):
        refunded = order.paid_cash + order.paid_gift
        curr = order.currency or "TMN"
        await orders.cancel(session, order)
        if refunded:
            await call.message.answer(t("refunded_notice", lang, amount=fmt_money(refunded, curr, lang)))
    elif order and order.status == OrderStatus.AWAITING_APPROVAL:
        return await call.answer(t("cannot_cancel_review", lang), show_alert=True)
    await call.answer(t("order_cancelled", lang))
    text, kb = await categories_view(session, lang)
    await safe_edit(call, text, kb)


@router.callback_query(InvCb.filter(F.a == "pay"))
async def inv_pay(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    lang = user.lang
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.DRAFT:
        return await call.answer(t("inv_invalid", lang), show_alert=True)
    product = await session.get(Product, order.product_id)
    if not product or not product.is_active:
        await orders.cancel(session, order)
        return await call.answer(t("prod_unavailable", lang), show_alert=True)

    curr = order.currency or "TMN"
    rate = await rates.get_rate(session) if curr == "USD" else 0
    expected_price = orders.resolve_product_unit_price(product, curr, rate)
    if expected_price is None:
        return await call.answer(t("prod_price_unavailable", lang), show_alert=True)

    if expected_price != order.unit_price:
        order.unit_price = expected_price
        if order.discount_id or order.discount_code:
            order.discount_id, order.discount_code, order.discount_amount = None, None, 0
        await session.flush()
        await call.answer(t("price_changed", lang), show_alert=True)
        return await show_invoice(call.message, session, order, user, edit=True)

    await orders.pay(session, user, order, product.gift_allowed)
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass

    if order.status == OrderStatus.AWAITING_INFO:
        await prompt_customer_input(
            bot,
            state.storage,
            order,
            prefix=t("paid_wallet_ok_prefix", lang, id=order.id),
            lang=lang,
        )
    elif order.status == OrderStatus.AWAITING_DELIVERY:
        await call.message.answer(t("paid_wallet_wait_delivery", lang, id=order.id))
        await notify.notify_order(session, bot, order, user)
    else:
        await state.set_state(ShopStates.receipt)
        await state.update_data(kind="order", ref_id=order.id)
        if curr == "USD":
            text = render(
                await settings.get(session, "usdt_payment_text_en"),
                amount=f"{order.card_due / 100:,.2f}",
                usdt_address=await settings.get(session, "usdt_address"),
                usdt_network=await settings.get(session, "usdt_network"),
            )
        else:
            text = render(
                await settings.get(session, "payment_text"),
                amount=fmt(order.card_due),
                card_number=await settings.get(session, "card_number"),
                card_holder=await settings.get(session, "card_holder"),
            )
        hours = await settings.get_int(session, "order_expire_hours")
        text += "\n\n" + t("receipt_deadline", lang, hours=hours)
        if order.paid_cash or order.paid_gift:
            reserved_str = fmt_money(order.paid_cash + order.paid_gift, curr, lang)
            text += "\n" + t("wallet_reserved", lang, amount=reserved_str)
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t("cancel_order_btn", lang), callback_data=InvCb(a="cancel", id=order.id).pack())]
            ]
        )
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


# ---------------------------------------------------------------- renew
@router.callback_query(SubCb.filter(F.a == "renew"))
async def renew(call: CallbackQuery, callback_data: SubCb, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    sub = await session.get(Subscription, callback_data.id)
    if not sub or sub.user_id != user.id or not sub.product_id:
        return await call.answer(t("renew_unavailable", lang), show_alert=True)
    p = await session.get(Product, sub.product_id)
    if not p:
        return await call.answer(t("renew_out_of_stock", lang), show_alert=True)
    await state.clear()
    rate = await rates.get_rate(session) if lang == "en" else 0
    if not p.is_active:
        has_alert, cmts_cnt = await _prod_card_meta(session, p.id, user.id)
        await call.message.answer(
            product_text(p, lang, rate),
            reply_markup=product_kb(p, lang, has_alert=has_alert, comments_count=cmts_cnt),
        )
        return await call.answer(t("prod_unavailable", lang), show_alert=True)
    try:
        order = await orders.create_draft(session, user, p, 1, renew_of=sub.id, usdt_rate=rate)
    except orders.PriceUnavailableError:
        return await call.answer(t("prod_price_unavailable", lang), show_alert=True)
    await show_invoice(call.message, session, order, user)
    await call.answer()


# ---------------------------------------------------------------- order receipt (photo or USDT TxID)
@router.message(ShopStates.receipt, F.photo)
async def order_receipt_photo(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("ref_id", 0))
    await state.clear()
    if not order or order.status != OrderStatus.AWAITING_RECEIPT:
        await message.answer(t("order_not_awaiting_receipt", user.lang))
        return
    file_id = message.photo[-1].file_id
    await orders.submit_receipt(session, order, file_id=file_id, receipt_text=message.caption)
    await message.answer(t("order_receipt_received", user.lang, id=order.id))
    await notify.notify_order(session, bot, order, user)


@router.message(ShopStates.receipt, F.text, ~F.text.in_(MENU_BUTTONS))
async def order_receipt_text(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("ref_id", 0))
    if not order or order.status != OrderStatus.AWAITING_RECEIPT:
        await state.clear()
        await message.answer(t("order_not_awaiting_receipt", user.lang))
        return
    txid = message.text.strip()
    if (order.currency or "TMN") == "USD" and len(txid) >= 4:
        await state.clear()
        await orders.submit_receipt(session, order, file_id=None, receipt_text=txid)
        await message.answer(t("order_receipt_received", user.lang, id=order.id))
        await notify.notify_order(session, bot, order, user)
        return
    await message.answer(t("send_photo_receipt", user.lang))


@router.message(ShopStates.receipt, ~F.text.in_(MENU_BUTTONS))
async def order_receipt_invalid(message: Message, user: User):
    await message.answer(t("send_photo_receipt", user.lang))


# ---------------------------------------------------------------- post-payment customer info
def customer_input_prompt_text(order: Order, prefix: str = "", lang: str = "fa") -> tuple[str, InlineKeyboardMarkup]:
    idx = len(order.inputs_list) + 1
    lines: list[str] = []
    if prefix:
        lines.append(prefix)
        lines.append("")
    if order.quantity > 1:
        lines.append(
            t(
                "info_prompt_multi",
                lang,
                idx=idx,
                qty=order.quantity,
                id=order.id,
                title=html.escape(order.product_title),
            )
        )
    else:
        lines.append(
            t("info_prompt_single", lang, id=order.id, title=html.escape(order.product_title))
        )
    lines.append("")
    lines.append(t("info_format_label", lang, prompt=html.escape(order.input_prompt)))
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t("info_fill_btn", lang, id=order.id),
                    callback_data=InfoCb(a="fill", id=order.id).pack(),
                )
            ]
        ]
    )
    return "\n".join(lines), kb


async def prompt_customer_input(
    bot: Bot,
    storage: BaseStorage,
    order: Order,
    prefix: str = "",
    lang: str = "fa",
) -> None:
    user_state = FSMContext(
        storage=storage,
        key=StorageKey(bot_id=bot.id, chat_id=order.user_id, user_id=order.user_id),
    )
    await user_state.set_state(ShopStates.customer_info)
    await user_state.update_data(order_id=order.id)
    text, kb = customer_input_prompt_text(order, prefix=prefix, lang=lang)
    await bot.send_message(order.user_id, text, reply_markup=kb)


@router.callback_query(InfoCb.filter(F.a == "fill"))
async def customer_info_resume(call: CallbackQuery, callback_data: InfoCb, session: AsyncSession, user: User, state: FSMContext):
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.AWAITING_INFO:
        return await call.answer(t("info_not_pending", user.lang), show_alert=True)
    await state.set_state(ShopStates.customer_info)
    await state.update_data(order_id=order.id)
    text, kb = customer_input_prompt_text(order, lang=user.lang)
    await call.message.answer(text, reply_markup=kb)
    await call.answer()


@router.message(ShopStates.customer_info, F.text, ~F.text.in_(MENU_BUTTONS))
async def customer_info_receive(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    lang = user.lang
    val = message.text.strip()
    if not val:
        await message.answer(t("info_empty_err", lang))
        return
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("order_id", 0))
    if not order or order.status != OrderStatus.AWAITING_INFO:
        await state.clear()
        await message.answer(t("info_not_pending", lang))
        return

    current_idx = len(order.inputs_list) + 1
    completed = await orders.add_customer_input(session, order, val)
    if completed:
        await state.clear()
        await message.answer(t("info_all_saved", lang, id=order.id))
        await notify.notify_order(session, bot, order, user)
    else:
        text, kb = customer_input_prompt_text(
            order,
            prefix=t("info_item_saved", lang, idx=current_idx, qty=order.quantity),
            lang=lang,
        )
        await message.answer(text, reply_markup=kb)


@router.message(ShopStates.customer_info, ~F.text.in_(MENU_BUTTONS))
async def customer_info_invalid(message: Message, user: User):
    await message.answer(t("info_text_only", user.lang))


# ---------------------------------------------------------------- product comments (verified buyers)
COMMENTS_PER_PAGE = 5


def _safe_author_name(user: User) -> str:
    raw = re.sub(r"@\S+", "", (user.full_name or "")).strip()
    if not raw:
        return "خریدار" if user.lang != "en" else "Verified Buyer"
    first = raw.split()[0][:32].strip()
    return first or ("خریدار" if user.lang != "en" else "Verified Buyer")


async def _buyer_comment_state(
    session: AsyncSession,
    product_id: int,
    user_id: int,
) -> tuple[bool, ProductComment | None]:
    has_delivered = bool(
        await session.scalar(
            select(Order.id)
            .where(
                Order.user_id == user_id,
                Order.product_id == product_id,
                Order.status == OrderStatus.DELIVERED,
            )
            .limit(1)
        )
    )
    existing = await session.scalar(
        select(ProductComment)
        .where(ProductComment.product_id == product_id, ProductComment.user_id == user_id)
        .limit(1)
    )
    return has_delivered, existing


@router.callback_query(ShopCb.filter(F.a == "cmts"))
async def shop_comments(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer(t("prod_not_found", lang), show_alert=True)

    page = max(callback_data.n, 0)
    total = (
        await session.scalar(
            select(func.count(ProductComment.id)).where(
                ProductComment.product_id == p.id,
                ProductComment.status == CommentStatus.APPROVED,
            )
        )
        or 0
    )
    rows = (
        await session.scalars(
            select(ProductComment)
            .where(ProductComment.product_id == p.id, ProductComment.status == CommentStatus.APPROVED)
            .order_by(ProductComment.id.desc())
            .offset(page * COMMENTS_PER_PAGE)
            .limit(COMMENTS_PER_PAGE)
        )
    ).all()

    has_delivered, existing = await _buyer_comment_state(session, p.id, user.id)
    lines = [t("comments_header", lang, title=html.escape(p.t_title(lang))), ""]
    if not rows:
        lines.append(t("comments_empty", lang))
    for c in rows:
        dt_str = c.created_at.strftime("%Y-%m-%d") if c.created_at else ""
        lines.append(f"👤 <b>{html.escape(c.author_name)}</b>  <i>({dt_str})</i>\n{html.escape(c.text)}")
        lines.append("")
    if existing and existing.status == CommentStatus.PENDING:
        lines.append(t("comment_pending_note", lang))

    kb_rows: list[list[InlineKeyboardButton]] = []
    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text=t("prev_page_btn", lang), callback_data=ShopCb(a="cmts", id=p.id, n=page - 1).pack())
        )
    if (page + 1) * COMMENTS_PER_PAGE < total:
        nav_row.append(
            InlineKeyboardButton(text=t("next_page_btn", lang), callback_data=ShopCb(a="cmts", id=p.id, n=page + 1).pack())
        )
    if nav_row:
        kb_rows.append(nav_row)
    if has_delivered and existing is None:
        kb_rows.append(
            [InlineKeyboardButton(text=t("comment_write_btn", lang), callback_data=ShopCb(a="cadd", id=p.id).pack())]
        )
    kb_rows.append([InlineKeyboardButton(text=t("back_btn", lang), callback_data=ShopCb(a="prod", id=p.id).pack())])

    await safe_edit(call, "\n".join(lines).strip(), InlineKeyboardMarkup(inline_keyboard=kb_rows))
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "cadd"))
async def shop_comment_start(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    lang = user.lang
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer(t("prod_not_found", lang), show_alert=True)
    has_delivered, existing = await _buyer_comment_state(session, p.id, user.id)
    if not has_delivered:
        return await call.answer(t("comment_only_buyers", lang), show_alert=True)
    if existing is not None:
        return await call.answer(t("comment_already_exists", lang), show_alert=True)

    await state.set_state(ShopStates.comment)
    await state.update_data(product_id=p.id)
    await call.message.answer(t("comment_prompt", lang, title=html.escape(p.t_title(lang))))
    await call.answer()


@router.message(ShopStates.comment, F.text, ~F.text.in_(MENU_BUTTONS))
async def shop_comment_save(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    from bot.handlers.admin import AdmCb

    lang = user.lang
    val = message.text.strip()
    if not val:
        return await message.answer(t("info_empty_err", lang))
    if len(val) > 1000:
        return await message.answer(t("comment_too_long", lang))

    data = await state.get_data()
    p = await session.get(Product, data.get("product_id", 0))
    await state.clear()
    if not p:
        return await message.answer(t("prod_not_found", lang))

    has_delivered, existing = await _buyer_comment_state(session, p.id, user.id)
    if not has_delivered:
        return await message.answer(t("comment_only_buyers", lang))
    if existing is not None:
        return await message.answer(t("comment_already_exists", lang))

    cmt = ProductComment(
        product_id=p.id,
        user_id=user.id,
        author_name=_safe_author_name(user),
        text=val,
        status=CommentStatus.PENDING,
    )
    session.add(cmt)
    await session.flush()

    await message.answer(t("comment_submitted", lang))

    admin_text = (
        f"💬 <b>نظر جدید در انتظار تایید #{cmt.id}</b>\n"
        f"{notify.user_line(user)}\n"
        f"🛒 محصول: <b>{html.escape(p.title)}</b>\n"
        f"نام نمایشی عمومی: <b>{html.escape(cmt.author_name)}</b>\n\n"
        f"📝 متن نظر:\n{html.escape(cmt.text)}"
    )
    admin_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ تایید و انتشار",
                    callback_data=AdmCb(s="cmt", a="ok", id=cmt.id, extra="notif").pack(),
                ),
                InlineKeyboardButton(
                    text="🗑 حذف نظر",
                    callback_data=AdmCb(s="cmt", a="del", id=cmt.id, extra="notif").pack(),
                ),
            ]
        ]
    )
    for aid in await notify.get_admin_chat_ids(session):
        try:
            await bot.send_message(aid, admin_text, reply_markup=admin_kb)
        except Exception:  # noqa: BLE001
            pass
