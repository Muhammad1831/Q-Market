import html

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import FAQ, Category, Order, OrderStatus, Product, Subscription, User
from bot.keyboards import Btn, InvCb, MENU_BUTTONS, ShopCb, SubCb
from bot.services import discounts, notify, orders, settings
from bot.states import ShopStates
from bot.utils import fmt, parse_int, render

router = Router(name="user_shop")

MAX_QTY = 20


async def safe_edit(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)


def duration_text(days: int | None) -> str:
    return "دائمی" if not days else f"{days} روزه"


# ---------------------------------------------------------------- categories / products
async def categories_view(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    cats = (await session.scalars(select(Category).where(Category.is_active).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        b.button(text=c.title, callback_data=ShopCb(a="cat", id=c.id))
    b.adjust(2)
    text = await settings.get(session, "shop_text")
    if not cats:
        text += "\n\n(فعلاً محصولی موجود نیست)"
    return text, b.as_markup()


@router.message(F.text == Btn.SHOP)
async def shop(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await categories_view(session)
    await message.answer(text, reply_markup=kb)


@router.callback_query(ShopCb.filter(F.a == "cats"))
async def shop_cats(call: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await categories_view(session)
    await safe_edit(call, text, kb)
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "cat"))
async def shop_cat(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession):
    cat = await session.get(Category, callback_data.id)
    if not cat or not cat.is_active:
        return await call.answer("این دسته در دسترس نیست.", show_alert=True)
    prods = (
        await session.scalars(
            select(Product).where(Product.category_id == cat.id, Product.is_active).order_by(Product.sort_order, Product.id)
        )
    ).all()
    b = InlineKeyboardBuilder()
    for p in prods:
        b.button(text=f"{p.title} — {fmt(p.price)} ت", callback_data=ShopCb(a="prod", id=p.id))
    b.button(text="🔙 بازگشت", callback_data=ShopCb(a="cats"))
    b.adjust(1)
    text = f"📂 <b>{html.escape(cat.title)}</b>\nمحصول مورد نظر را انتخاب کنید:"
    if not prods:
        text += "\n\n(محصولی در این دسته موجود نیست)"
    await safe_edit(call, text, b.as_markup())
    await call.answer()


def product_text(p: Product) -> str:
    lines = [
        f"🛒 <b>{html.escape(p.title)}</b>",
        "",
        p.description or "",
        "",
        f"💰 قیمت: <b>{fmt(p.price)}</b> تومان",
        f"⏱ مدت: {duration_text(p.duration_days)}",
    ]
    if p.gift_allowed:
        lines.append("🎁 امکان پرداخت با موجودی هدیه")
    return "\n".join(lines)


def product_kb(p: Product) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🛒 ثبت سفارش", callback_data=ShopCb(a="order", id=p.id))
    b.button(text="📖 راهنما", callback_data=ShopCb(a="guide", id=p.id))
    b.button(text="❓ سوالات متداول", callback_data=ShopCb(a="pfaq", id=p.id))
    b.button(text="🔙 بازگشت", callback_data=ShopCb(a="cat", id=p.category_id))
    b.adjust(1, 2, 1)
    return b.as_markup()


@router.callback_query(ShopCb.filter(F.a == "prod"))
async def shop_prod(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    p = await session.get(Product, callback_data.id)
    if not p or not p.is_active:
        return await call.answer("این محصول در دسترس نیست.", show_alert=True)
    await safe_edit(call, product_text(p), product_kb(p))
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "guide"))
async def shop_guide(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession):
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت", callback_data=ShopCb(a="prod", id=p.id).pack())]])
    await safe_edit(call, f"📖 <b>راهنمای {html.escape(p.title)}</b>\n\n{p.guide or 'راهنمایی ثبت نشده است.'}", kb)
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "pfaq"))
async def shop_pfaq(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession):
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    faqs = (await session.scalars(select(FAQ).where(FAQ.product_id == p.id).order_by(FAQ.id))).all()
    b = InlineKeyboardBuilder()
    for f in faqs:
        b.button(text=f.question[:60], callback_data=ShopCb(a="faqa", id=f.id))
    b.button(text="🔙 بازگشت", callback_data=ShopCb(a="prod", id=p.id))
    b.adjust(1)
    text = f"❓ <b>سوالات متداول {html.escape(p.title)}</b>"
    if not faqs:
        text += "\n\nسوالی ثبت نشده است."
    await safe_edit(call, text, b.as_markup())
    await call.answer()


@router.callback_query(ShopCb.filter(F.a == "faqa"))
async def shop_faq_answer(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession):
    f = await session.get(FAQ, callback_data.id)
    if not f:
        return await call.answer()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 بازگشت", callback_data=ShopCb(a="pfaq", id=f.product_id or 0).pack())]])
    await safe_edit(call, f"❓ <b>{html.escape(f.question)}</b>\n\n{f.answer}", kb)
    await call.answer()


# ---------------------------------------------------------------- quantity
@router.callback_query(ShopCb.filter(F.a == "order"))
async def shop_order(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, state: FSMContext):
    p = await session.get(Product, callback_data.id)
    if not p or not p.is_active:
        return await call.answer("این محصول در دسترس نیست.", show_alert=True)
    await state.set_state(ShopStates.qty)
    await state.update_data(product_id=p.id)
    b = InlineKeyboardBuilder()
    for n in range(1, 6):
        b.button(text=str(n), callback_data=ShopCb(a="qty", id=p.id, n=n))
    b.button(text="🔙 بازگشت", callback_data=ShopCb(a="prod", id=p.id))
    b.adjust(5, 1)
    await safe_edit(call, f"🔢 تعداد <b>{html.escape(p.title)}</b> را انتخاب کنید یا عدد آن را ارسال کنید (حداکثر {MAX_QTY}):", b.as_markup())
    await call.answer()


async def show_invoice(target: Message, session: AsyncSession, order: Order, user: User, edit: bool = False) -> None:
    product = await session.get(Product, order.product_id)
    gift_allowed = bool(product and product.gift_allowed)
    split = orders.compute_split(order.payable, user.cash_balance, user.gift_balance, gift_allowed)
    lines = [
        f"🧾 <b>فاکتور سفارش #{order.id}</b>",
        "",
        f"📦 محصول: {html.escape(order.product_title)}",
        f"🔢 تعداد: {order.quantity}",
        f"💵 قیمت واحد: {fmt(order.unit_price)} تومان",
        f"💰 جمع کل: {fmt(order.subtotal)} تومان",
    ]
    if order.discount_amount:
        lines.append(f"🏷 تخفیف: {fmt(order.discount_amount)}- تومان")
    lines.append(f"✅ قابل پرداخت: <b>{fmt(order.payable)}</b> تومان")
    lines.append("")
    if split.gift:
        lines.append(f"🎁 از موجودی هدیه: {fmt(split.gift)} تومان")
    if split.cash:
        lines.append(f"👛 از موجودی کیف پول: {fmt(split.cash)} تومان")
    if split.card:
        lines.append(f"💳 مبلغ کارت‌به‌کارت: <b>{fmt(split.card)}</b> تومان")
    if user.gift_balance and not gift_allowed:
        lines.append("ℹ️ موجودی هدیه برای این محصول قابل استفاده نیست.")

    b = InlineKeyboardBuilder()
    b.button(text="💳 پرداخت", callback_data=InvCb(a="pay", id=order.id))
    if order.discount_id:
        b.button(text="❌ حذف کد تخفیف", callback_data=InvCb(a="rmdisc", id=order.id))
    else:
        b.button(text="🏷 کد تخفیف", callback_data=InvCb(a="disc", id=order.id))
    b.button(text="🚫 لغو فرآیند خرید", callback_data=InvCb(a="cancel", id=order.id))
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
    p = await session.get(Product, product_id)
    if not p or not p.is_active:
        await target.answer("این محصول در دسترس نیست.")
        return
    await state.clear()
    order = await orders.create_draft(session, user, p, qty)
    await show_invoice(target, session, order, user, edit=edit)


@router.callback_query(ShopCb.filter(F.a == "qty"))
async def shop_qty_button(call: CallbackQuery, callback_data: ShopCb, session: AsyncSession, user: User, state: FSMContext):
    await _create_and_show(call.message, session, user, state, callback_data.id, callback_data.n, edit=True)
    await call.answer()


@router.message(ShopStates.qty, F.text, ~F.text.in_(MENU_BUTTONS))
async def shop_qty_text(message: Message, session: AsyncSession, user: User, state: FSMContext):
    qty = parse_int(message.text)
    if qty is None or not 1 <= qty <= MAX_QTY:
        await message.answer(f"❗️ لطفاً یک عدد بین 1 تا {MAX_QTY} ارسال کنید.")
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
        return await call.answer("این فاکتور دیگر معتبر نیست.", show_alert=True)
    await state.set_state(ShopStates.discount)
    await state.update_data(order_id=order.id)
    await call.message.answer("🏷 کد تخفیف را ارسال کنید:")
    await call.answer()


@router.message(ShopStates.discount, F.text, ~F.text.in_(MENU_BUTTONS))
async def inv_discount_text(message: Message, session: AsyncSession, user: User, state: FSMContext):
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("order_id", 0))
    await state.clear()
    if not order or order.status != OrderStatus.DRAFT:
        await message.answer("این فاکتور دیگر معتبر نیست.")
        return
    d, amount, err = await discounts.validate(session, message.text, order.product_id, order.subtotal)
    if err:
        await message.answer(err)
    else:
        order.discount_id, order.discount_amount = d.id, amount
        await session.flush()
        await message.answer(f"✅ کد تخفیف اعمال شد ({fmt(amount)} تومان).")
    await show_invoice(message, session, order, user)


@router.callback_query(InvCb.filter(F.a == "rmdisc"))
async def inv_rm_discount(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User):
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.DRAFT:
        return await call.answer("این فاکتور دیگر معتبر نیست.", show_alert=True)
    order.discount_id, order.discount_amount = None, 0
    await session.flush()
    await show_invoice(call.message, session, order, user, edit=True)
    await call.answer()


@router.callback_query(InvCb.filter(F.a == "cancel"))
async def inv_cancel(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    await state.clear()
    order = await _get_own_order(session, user, callback_data.id)
    if order and order.status in (OrderStatus.DRAFT, OrderStatus.AWAITING_RECEIPT):
        refunded = order.paid_cash + order.paid_gift
        await orders.cancel(session, order)
        if refunded:
            await call.message.answer(f"↩️ مبلغ {fmt(refunded)} تومان به کیف پول شما برگشت داده شد.")
    elif order and order.status == OrderStatus.AWAITING_APPROVAL:
        return await call.answer("فیش شما در حال بررسی است و امکان لغو وجود ندارد.", show_alert=True)
    await call.answer("فرآیند خرید لغو شد.")
    from bot.handlers.user.shop import categories_view  # local to avoid cycles in tooling

    text, kb = await categories_view(session)
    await safe_edit(call, text, kb)


@router.callback_query(InvCb.filter(F.a == "pay"))
async def inv_pay(call: CallbackQuery, callback_data: InvCb, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    order = await _get_own_order(session, user, callback_data.id)
    if not order or order.status != OrderStatus.DRAFT:
        return await call.answer("این فاکتور دیگر معتبر نیست.", show_alert=True)
    product = await session.get(Product, order.product_id)
    if not product or not product.is_active:
        await orders.cancel(session, order)
        return await call.answer("این محصول دیگر در دسترس نیست.", show_alert=True)
    # price may have changed since the invoice was created
    if product.price != order.unit_price:
        order.unit_price = product.price
        if order.discount_id:
            order.discount_id, order.discount_amount = None, 0
        await session.flush()
        await call.answer("قیمت محصول تغییر کرده است. فاکتور به‌روزرسانی شد.", show_alert=True)
        return await show_invoice(call.message, session, order, user, edit=True)

    await orders.pay(session, user, order, product.gift_allowed)
    try:
        await call.message.edit_reply_markup(reply_markup=None)
    except Exception:  # noqa: BLE001
        pass

    if order.status == OrderStatus.AWAITING_DELIVERY:
        await call.message.answer(
            f"✅ پرداخت سفارش #{order.id} از کیف پول انجام شد.\n"
            "سفارش شما ثبت شد؛ لطفاً منتظر بمانید تا ادمین اطلاعات اکانت را برایتان ارسال کند. 🙏"
        )
        await notify.notify_order(session, bot, order, user)
    else:
        await state.set_state(ShopStates.receipt)
        await state.update_data(kind="order", ref_id=order.id)
        text = render(
            await settings.get(session, "payment_text"),
            amount=fmt(order.card_due),
            card_number=await settings.get(session, "card_number"),
            card_holder=await settings.get(session, "card_holder"),
        )
        hours = await settings.get_int(session, "order_expire_hours")
        text += f"\n\n⏰ مهلت ارسال فیش: {hours} ساعت"
        if order.paid_cash or order.paid_gift:
            text += f"\n👛 مبلغ {fmt(order.paid_cash + order.paid_gift)} تومان از کیف پول شما رزرو شد."
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🚫 لغو فرآیند خرید", callback_data=InvCb(a="cancel", id=order.id).pack())]])
        await call.message.answer(text, reply_markup=kb)
    await call.answer()


# ---------------------------------------------------------------- renew
@router.callback_query(SubCb.filter(F.a == "renew"))
async def renew(call: CallbackQuery, callback_data: SubCb, session: AsyncSession, user: User, state: FSMContext):
    sub = await session.get(Subscription, callback_data.id)
    if not sub or sub.user_id != user.id or not sub.product_id:
        return await call.answer("امکان تمدید این اشتراک وجود ندارد.", show_alert=True)
    p = await session.get(Product, sub.product_id)
    if not p or not p.is_active:
        return await call.answer("این محصول در حال حاضر موجود نیست. با پشتیبانی تماس بگیرید.", show_alert=True)
    await state.clear()
    order = await orders.create_draft(session, user, p, 1, renew_of=sub.id)
    await show_invoice(call.message, session, order, user)
    await call.answer()


# ---------------------------------------------------------------- order receipt
@router.message(ShopStates.receipt, F.photo)
async def order_receipt_photo(message: Message, session: AsyncSession, user: User, state: FSMContext, bot: Bot):
    data = await state.get_data()
    order = await _get_own_order(session, user, data.get("ref_id", 0))
    await state.clear()
    if not order or order.status != OrderStatus.AWAITING_RECEIPT:
        await message.answer("❌ این سفارش دیگر در انتظار فیش نیست.")
        return
    file_id = message.photo[-1].file_id
    await orders.submit_receipt(session, order, file_id)
    await message.answer(
        f"✅ فیش سفارش #{order.id} دریافت شد و برای ادمین ارسال گردید.\n"
        "لطفاً منتظر تایید ادمین و ارسال اطلاعات اکانت بمانید. 🙏"
    )
    await notify.notify_order(session, bot, order, user)


@router.message(ShopStates.receipt, ~F.text.in_(MENU_BUTTONS))
async def order_receipt_invalid(message: Message):
    await message.answer("❗️ لطفاً <b>عکس فیش واریزی</b> را به صورت تصویر (Photo) ارسال کنید، یا روی دکمه لغو فرآیند خرید بزنید.")
