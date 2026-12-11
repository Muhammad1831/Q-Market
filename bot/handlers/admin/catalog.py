import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import FAQ, Category, Product
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.keyboards import MENU_BUTTONS
from bot.states import AdminStates
from bot.utils import fmt, parse_int

router = Router(name="admin_catalog")


# ================================================================ CATEGORIES
async def _cat_list_view(session: AsyncSession):
    cats = (await session.scalars(select(Category).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        icon = "✅" if c.is_active else "🚫"
        b.button(text=f"{icon} {c.title}", callback_data=AdmCb(s="cat", a="view", id=c.id))
    b.button(text="➕ افزودن دسته جدید", callback_data=AdmCb(s="cat", a="add"))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(1)
    return "📦 <b>مدیریت دسته‌بندی‌ها</b>", b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a == "list")))
async def cat_list(call: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _cat_list_view(session)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a == "add")))
async def cat_add(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.cat_add)
    await call.message.answer("📝 نام دسته‌بندی جدید را ارسال کنید:")
    await call.answer()


@router.message(AdminStates.cat_add, F.text, ~F.text.in_(MENU_BUTTONS))
async def cat_add_save(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    c = Category(title=message.text.strip())
    session.add(c)
    await session.flush()
    text, kb = await _cat_list_view(session)
    await message.answer(f"✅ دسته «{html.escape(c.title)}» اضافه شد.\n\n" + text, reply_markup=kb)


async def _cat_view(session: AsyncSession, cat_id: int):
    cat = await session.get(Category, cat_id)
    if not cat:
        return None, None
    prods = (await session.scalars(select(Product).where(Product.category_id == cat.id).order_by(Product.sort_order, Product.id))).all()
    b = InlineKeyboardBuilder()
    for p in prods:
        icon = "✅" if p.is_active else "🚫"
        b.button(text=f"{icon} {p.title} ({fmt(p.price)} ت)", callback_data=AdmCb(s="prod", a="view", id=p.id))
    b.button(text="➕ افزودن محصول", callback_data=AdmCb(s="prod", a="add", id=cat.id))
    b.button(text="❓ FAQ این دسته", callback_data=AdmCb(s="faq", a="cat", id=cat.id))
    b.button(text="✏️ تغییر نام", callback_data=AdmCb(s="cat", a="rename", id=cat.id))
    b.button(text="🔢 ترتیب نمایش", callback_data=AdmCb(s="cat", a="sort", id=cat.id))
    b.button(text="🚫 غیرفعال" if cat.is_active else "✅ فعال‌سازی", callback_data=AdmCb(s="cat", a="toggle", id=cat.id))
    b.button(text="🗑 حذف دسته", callback_data=AdmCb(s="cat", a="del", id=cat.id))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="cat", a="list"))
    b.adjust(1)
    status = "فعال ✅" if cat.is_active else "غیرفعال 🚫"
    text = f"📂 <b>{html.escape(cat.title)}</b>\nوضعیت: {status} | ترتیب: {cat.sort_order}\nتعداد محصولات: {len(prods)}"
    return text, b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a == "view")))
async def cat_view(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _cat_view(session, callback_data.id)
    if not text:
        return await call.answer("دسته پیدا نشد.", show_alert=True)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a == "toggle")))
async def cat_toggle(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    cat = await session.get(Category, callback_data.id)
    if not cat:
        return await call.answer()
    cat.is_active = not cat.is_active
    await session.flush()
    text, kb = await _cat_view(session, cat.id)
    await edit_or_send(call, text, kb)
    await call.answer("به‌روزرسانی شد.")


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a == "del")))
async def cat_del(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    cat = await session.get(Category, callback_data.id)
    if cat:
        await session.delete(cat)
        await session.flush()
    text, kb = await _cat_list_view(session)
    await edit_or_send(call, text, kb)
    await call.answer("حذف شد.")


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a.in_({"rename", "sort"}))))
async def cat_edit_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.cat_edit)
    await state.update_data(cat_id=callback_data.id, field=callback_data.a)
    prompt = "✏️ نام جدید دسته را ارسال کنید:" if callback_data.a == "rename" else "🔢 عدد ترتیب نمایش (کوچک‌تر = بالاتر) را ارسال کنید:"
    await call.message.answer(prompt)
    await call.answer()


@router.message(AdminStates.cat_edit, F.text, ~F.text.in_(MENU_BUTTONS))
async def cat_edit_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    cat = await session.get(Category, data["cat_id"])
    if not cat:
        return await message.answer("دسته پیدا نشد.")
    if data["field"] == "rename":
        cat.title = message.text.strip()
    else:
        n = parse_int(message.text)
        if n is None:
            return await message.answer("❗️ عدد نامعتبر است.")
        cat.sort_order = n
    await session.flush()
    text, kb = await _cat_view(session, cat.id)
    await message.answer("✅ ذخیره شد.\n\n" + text, reply_markup=kb)


# ================================================================ PRODUCTS
async def _prod_view(session: AsyncSession, prod_id: int):
    p = await session.get(Product, prod_id)
    if not p:
        return None, None
    dur = f"{p.duration_days} روز" if p.duration_days else "دائمی"
    gift = "بله 🎁" if p.gift_allowed else "خیر"
    active = "فعال ✅" if p.is_active else "غیرفعال 🚫"
    text = (
        f"🛒 <b>{html.escape(p.title)}</b>\n\n"
        f"💰 قیمت: <b>{fmt(p.price)}</b> تومان\n"
        f"⏱ مدت: {dur} | 🎁 هدیه: {gift}\n"
        f"وضعیت: {active} | ترتیب: {p.sort_order}\n\n"
        f"📄 توضیحات:\n{p.description or '—'}\n\n"
        f"📖 راهنما:\n{p.guide or '—'}"
    )
    b = InlineKeyboardBuilder()
    b.button(text="✏️ نام", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="title"))
    b.button(text="💰 قیمت", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="price"))
    b.button(text="📄 توضیحات", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="description"))
    b.button(text="📖 راهنما", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="guide"))
    b.button(text="⏱ مدت (روز)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="duration_days"))
    b.button(text="🔢 ترتیب", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="sort_order"))
    b.button(text="🎁 تغییر مجوز هدیه", callback_data=AdmCb(s="prod", a="tgift", id=p.id))
    b.button(text="🚫 غیرفعال" if p.is_active else "✅ فعال‌سازی", callback_data=AdmCb(s="prod", a="tact", id=p.id))
    b.button(text="❓ FAQ محصول", callback_data=AdmCb(s="faq", a="prod", id=p.id))
    b.button(text="🗑 حذف محصول", callback_data=AdmCb(s="prod", a="del", id=p.id))
    b.button(text="🔙 بازگشت به دسته", callback_data=AdmCb(s="cat", a="view", id=p.category_id))
    b.adjust(2, 2, 2, 2, 1, 1, 1)
    return text, b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "view")))
async def prod_view(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _prod_view(session, callback_data.id)
    if not text:
        return await call.answer("محصول پیدا نشد.", show_alert=True)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "add")))
async def prod_add_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.prod_add)
    await state.update_data(cat_id=callback_data.id, step="title", fields={})
    await call.message.answer("1️⃣ نام محصول جدید را ارسال کنید (مثلاً: ChatGPT Plus یک ماهه):")
    await call.answer()


@router.message(AdminStates.prod_add, F.text, ~F.text.in_(MENU_BUTTONS))
async def prod_add_step(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    step = data["step"]
    fields = data["fields"]
    val = message.text.strip()

    if step == "title":
        fields["title"] = val
        await state.update_data(step="price", fields=fields)
        await message.answer("2️⃣ قیمت محصول را به <b>تومان</b> (عدد) ارسال کنید:")
    elif step == "price":
        price = parse_int(val)
        if price is None or price < 0:
            return await message.answer("❗️ قیمت نامعتبر است. عدد به تومان ارسال کنید:")
        fields["price"] = price
        await state.update_data(step="duration", fields=fields)
        await message.answer("3️⃣ مدت اشتراک را به <b>روز</b> ارسال کنید (مثلاً 30 — برای محصول دائمی عدد 0 بفرستید):")
    elif step == "duration":
        days = parse_int(val)
        if days is None or days < 0:
            return await message.answer("❗️ عدد نامعتبر است (0 برای دائمی):")
        fields["duration_days"] = days if days > 0 else None
        await state.update_data(step="description", fields=fields)
        await message.answer("4️⃣ توضیحات محصول را ارسال کنید:")
    elif step == "description":
        fields["description"] = val
        await state.update_data(step="guide", fields=fields)
        await message.answer("5️⃣ راهنمای استفاده از محصول را ارسال کنید (برای خالی گذاشتن `-` بفرستید):")
    elif step == "guide":
        fields["guide"] = "" if val == "-" else val
        await state.update_data(step="gift", fields=fields)
        await message.answer("6️⃣ آیا موجودی هدیه روی این محصول قابل استفاده باشد؟ (`بله` یا `خیر`):")
    elif step == "gift":
        fields["gift_allowed"] = val in ("بله", "yes", "1", "آره", "اره")
        await state.clear()
        p = Product(category_id=data["cat_id"], **fields)
        session.add(p)
        await session.flush()
        text, kb = await _prod_view(session, p.id)
        await message.answer("✅ محصول ثبت شد!\n\n" + text, reply_markup=kb)


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "edit")))
async def prod_edit_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.prod_edit)
    await state.update_data(prod_id=callback_data.id, field=callback_data.extra)
    prompts = {
        "title": "✏️ نام جدید محصول:",
        "price": "💰 قیمت جدید به تومان (عدد):",
        "description": "📄 توضیحات جدید:",
        "guide": "📖 راهنمای جدید (برای خالی `-`):",
        "duration_days": "⏱ مدت جدید به روز (0 برای دائمی):",
        "sort_order": "🔢 عدد ترتیب نمایش:",
    }
    await call.message.answer(prompts.get(callback_data.extra, "مقدار جدید را ارسال کنید:"))
    await call.answer()


@router.message(AdminStates.prod_edit, F.text, ~F.text.in_(MENU_BUTTONS))
async def prod_edit_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    p = await session.get(Product, data["prod_id"])
    if not p:
        return await message.answer("محصول پیدا نشد.")
    field = data["field"]
    val = message.text.strip()
    if field in ("price", "duration_days", "sort_order"):
        n = parse_int(val)
        if n is None or (field != "sort_order" and n < 0):
            return await message.answer("❗️ عدد نامعتبر است.")
        setattr(p, field, (n if n > 0 else None) if field == "duration_days" else n)
    elif field == "guide":
        p.guide = "" if val == "-" else val
    else:
        setattr(p, field, val)
    await session.flush()
    text, kb = await _prod_view(session, p.id)
    await message.answer("✅ ذخیره شد.\n\n" + text, reply_markup=kb)


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a.in_({"tgift", "tact"}))))
async def prod_toggle(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    if callback_data.a == "tgift":
        p.gift_allowed = not p.gift_allowed
    else:
        p.is_active = not p.is_active
    await session.flush()
    text, kb = await _prod_view(session, p.id)
    await edit_or_send(call, text, kb)
    await call.answer("به‌روزرسانی شد.")


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "del")))
async def prod_del(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    p = await session.get(Product, callback_data.id)
    cat_id = p.category_id if p else 0
    if p:
        await session.delete(p)
        await session.flush()
    text, kb = await _cat_view(session, cat_id)
    if text:
        await edit_or_send(call, text, kb)
    await call.answer("حذف شد.")


# ================================================================ FAQs
async def _faq_list_view(session: AsyncSession, scope: str, target_id: int):
    cond = (FAQ.category_id == target_id) if scope == "cat" else (FAQ.product_id == target_id)
    faqs = (await session.scalars(select(FAQ).where(cond).order_by(FAQ.id))).all()
    b = InlineKeyboardBuilder()
    for f in faqs:
        b.button(text=f"🗑 {f.question[:50]}", callback_data=AdmCb(s="faq", a="del", id=f.id, extra=f"{scope}_{target_id}"))
    b.button(text="➕ افزودن سوال جدید", callback_data=AdmCb(s="faq", a="add", id=target_id, extra=scope))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s=scope, a="view", id=target_id))
    b.adjust(1)
    lines = ["❓ <b>مدیریت سوالات متداول</b>", "(برای حذف، روی سوال بزنید)", ""]
    if not faqs:
        lines.append("سوالی ثبت نشده است.")
    return "\n".join(lines), b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "faq") & (F.a.in_({"cat", "prod"}))))
async def faq_list(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _faq_list_view(session, callback_data.a, callback_data.id)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "faq") & (F.a == "add")))
async def faq_add_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.faq_add)
    await state.update_data(scope=callback_data.extra, target_id=callback_data.id, step="q")
    await call.message.answer("❓ متن سوال را ارسال کنید:")
    await call.answer()


@router.message(AdminStates.faq_add, F.text, ~F.text.in_(MENU_BUTTONS))
async def faq_add_step(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    if data["step"] == "q":
        await state.update_data(step="a", question=message.text.strip())
        await message.answer("💬 متن پاسخ را ارسال کنید:")
    else:
        await state.clear()
        f = FAQ(
            category_id=data["target_id"] if data["scope"] == "cat" else None,
            product_id=data["target_id"] if data["scope"] == "prod" else None,
            question=data["question"],
            answer=message.text.strip(),
        )
        session.add(f)
        await session.flush()
        text, kb = await _faq_list_view(session, data["scope"], data["target_id"])
        await message.answer("✅ سوال اضافه شد.\n\n" + text, reply_markup=kb)


@router.callback_query(AdmCb.filter((F.s == "faq") & (F.a == "del")))
async def faq_del(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    f = await session.get(FAQ, callback_data.id)
    if f:
        await session.delete(f)
        await session.flush()
    scope, tid = callback_data.extra.split("_")
    text, kb = await _faq_list_view(session, scope, int(tid))
    await edit_or_send(call, text, kb)
    await call.answer("حذف شد.")
