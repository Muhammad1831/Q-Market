import asyncio
import html
import re

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import FAQ, Category, CommentStatus, Product, ProductAlert, ProductComment, User
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send, send_safe
from bot.i18n import t
from bot.keyboards import MENU_BUTTONS, ShopCb
from bot.states import AdminStates
from bot.utils import fmt, fmt_cents, parse_int, parse_usd_cents

router = Router(name="admin_catalog")

_RICH_ENTITY_TYPES = {
    "bold",
    "italic",
    "underline",
    "strikethrough",
    "spoiler",
    "code",
    "pre",
    "text_link",
    "text_mention",
    "blockquote",
    "expandable_blockquote",
    "custom_emoji",
}
_HTML_TAG_RE = re.compile(r"</?(?:b|strong|i|em|u|ins|s|strike|del|code|pre|blockquote|tg-spoiler|a)\b[^>]*>", re.I)
_ANY_TAG_RE = re.compile(r"<[^>]+>")


def _plain_text(message: Message) -> str:
    return (message.text or message.caption or "").strip()


def _rich_text(message: Message) -> str:
    raw = _plain_text(message)
    if not raw or raw == "-":
        return raw
    entities = message.entities or message.caption_entities or []
    if any(getattr(e, "type", None) in _RICH_ENTITY_TYPES for e in entities):
        return message.html_text.strip()
    if _HTML_TAG_RE.search(raw):
        return raw
    return html.escape(raw, quote=False)


def _preview_snippet(val: str | None, limit: int = 900) -> str:
    if not val:
        return "—"
    if len(val) <= limit:
        return val
    plain = html.unescape(_ANY_TAG_RE.sub("", val))
    clipped = html.escape(plain[:limit], quote=False)
    return f"{clipped}…\n<i>(متن کامل {len(plain)} کاراکتر ذخیره شده و برای کاربران نمایش داده می‌شود)</i>"


# ================================================================ CATEGORIES
async def _cat_list_view(session: AsyncSession):
    cats = (await session.scalars(select(Category).order_by(Category.sort_order, Category.id))).all()
    b = InlineKeyboardBuilder()
    for c in cats:
        icon = "✅" if c.is_active else "🚫"
        en = f" ({c.title_en})" if c.title_en else ""
        b.button(text=f"{icon} {c.title}{en}", callback_data=AdmCb(s="cat", a="view", id=c.id))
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
    await call.message.answer("📝 نام دسته‌بندی جدید (فارسی) را ارسال کنید:")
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
        usd_tag = f" | {fmt_cents(p.price_usd_cents)}" if p.price_usd_cents else ""
        b.button(text=f"{icon} {p.title} ({fmt(p.price)} ت{usd_tag})", callback_data=AdmCb(s="prod", a="view", id=p.id))
    b.button(text="➕ افزودن محصول", callback_data=AdmCb(s="prod", a="add", id=cat.id))
    b.button(text="❓ FAQ این دسته", callback_data=AdmCb(s="faq", a="cat", id=cat.id))
    b.button(text="✏️ نام فارسی", callback_data=AdmCb(s="cat", a="rename", id=cat.id))
    b.button(text="🌐 نام انگلیسی", callback_data=AdmCb(s="cat", a="rename_en", id=cat.id))
    b.button(text="🔢 ترتیب نمایش", callback_data=AdmCb(s="cat", a="sort", id=cat.id))
    b.button(text="🚫 غیرفعال" if cat.is_active else "✅ فعال‌سازی", callback_data=AdmCb(s="cat", a="toggle", id=cat.id))
    b.button(text="🗑 حذف دسته", callback_data=AdmCb(s="cat", a="del", id=cat.id))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="cat", a="list"))
    sizes = [1] * len(prods) + [1, 1, 2, 2, 1, 1]
    b.adjust(*sizes)
    status = "فعال ✅" if cat.is_active else "غیرفعال 🚫"
    en_title = html.escape(cat.title_en) if cat.title_en else "— (Fallback به فارسی)"
    text = (
        f"📂 <b>{html.escape(cat.title)}</b>\n"
        f"🌐 انگلیسی: <b>{en_title}</b>\n"
        f"وضعیت: {status} | ترتیب: {cat.sort_order}\n"
        f"تعداد محصولات: {len(prods)}"
    )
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


@router.callback_query(AdmCb.filter((F.s == "cat") & (F.a.in_({"rename", "rename_en", "sort"}))))
async def cat_edit_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.cat_edit)
    await state.update_data(cat_id=callback_data.id, field=callback_data.a)
    prompts = {
        "rename": "✏️ نام جدید فارسی دسته را ارسال کنید:",
        "rename_en": "🌐 نام انگلیسی دسته را ارسال کنید (برای پاک کردن `-` بفرستید):",
        "sort": "🔢 عدد ترتیب نمایش (کوچک‌تر = بالاتر) را ارسال کنید:",
    }
    await call.message.answer(prompts[callback_data.a])
    await call.answer()


@router.message(AdminStates.cat_edit, F.text, ~F.text.in_(MENU_BUTTONS))
async def cat_edit_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    cat = await session.get(Category, data["cat_id"])
    if not cat:
        return await message.answer("دسته پیدا نشد.")
    val = message.text.strip()
    if data["field"] == "rename":
        cat.title = val
    elif data["field"] == "rename_en":
        cat.title_en = "" if val == "-" else val
    else:
        n = parse_int(val)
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
    active = "فعال ✅" if p.is_active else "غیرفعال (ناموجود) 🚫"
    req_info = html.escape(p.input_prompt) if (p.input_prompt or "").strip() else "ندارد"
    usd_info = f"{fmt_cents(p.price_usd_cents)} (دستی)" if p.price_usd_cents else "خودکار از نرخ تتر"
    has_en = any((getattr(p, k) or "").strip() for k in ("title_en", "description_en", "guide_en", "input_prompt_en"))
    waiting_count = (
        await session.scalar(select(func.count(ProductAlert.id)).where(ProductAlert.product_id == p.id)) or 0
    )
    approved_cmts = (
        await session.scalar(
            select(func.count(ProductComment.id)).where(
                ProductComment.product_id == p.id, ProductComment.status == CommentStatus.APPROVED
            )
        )
        or 0
    )
    pending_cmts = (
        await session.scalar(
            select(func.count(ProductComment.id)).where(
                ProductComment.product_id == p.id, ProductComment.status == CommentStatus.PENDING
            )
        )
        or 0
    )
    cmt_summary = f"{approved_cmts} منتشرشده" + (f" ({pending_cmts} در انتظار تایید)" if pending_cmts else "")
    text = (
        f"🛒 <b>{html.escape(p.title)}</b>\n\n"
        f"💰 قیمت تومانی: <b>{fmt(p.price)}</b> تومان\n"
        f"💵 قیمت دلاری (EN): <b>{usd_info}</b>\n"
        f"🌐 ترجمه انگلیسی: {'ثبت شده ✅' if has_en else 'ندارد (Fallback به فارسی)'}\n"
        f"⏱ مدت: {dur} | 🎁 هدیه: {gift}\n"
        f"وضعیت: {active} | ترتیب: {p.sort_order}\n"
        f"🔔 منتظران موجود شدن: <b>{waiting_count}</b> نفر | 💬 نظرات: <b>{cmt_summary}</b>\n"
        f"📝 اطلاعات درخواستی از خریدار: <b>{req_info}</b>\n\n"
        f"📄 توضیحات:\n{_preview_snippet(p.description)}\n\n"
        f"📖 راهنما:\n{_preview_snippet(p.guide)}"
    )
    b = InlineKeyboardBuilder()
    top_rows: list[int] = []
    if p.is_active and waiting_count > 0:
        b.button(
            text=f"📣 اطلاع‌رسانی موجود شدن ({waiting_count} نفر)",
            callback_data=AdmCb(s="prod", a="notify", id=p.id),
        )
        top_rows.append(1)
    b.button(text="✏️ نام", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="title"))
    b.button(text="💰 قیمت (تومان)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="price"))
    b.button(text="💵 قیمت دلاری ($)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="price_usd"))
    b.button(text="🌐 ترجمه انگلیسی", callback_data=AdmCb(s="prod", a="en", id=p.id))
    b.button(text="📄 توضیحات", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="description"))
    b.button(text="📖 راهنما", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="guide"))
    b.button(text="⏱ مدت (روز)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="duration_days"))
    b.button(text="🔢 ترتیب", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="sort_order"))
    b.button(text="📝 اطلاعات خریدار", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="input_prompt"))
    b.button(text="🎁 تغییر مجوز هدیه", callback_data=AdmCb(s="prod", a="tgift", id=p.id))
    b.button(text="🚫 غیرفعال (ناموجود)" if p.is_active else "✅ فعال‌سازی (موجود)", callback_data=AdmCb(s="prod", a="tact", id=p.id))
    b.button(text="❓ FAQ محصول", callback_data=AdmCb(s="faq", a="prod", id=p.id))
    b.button(
        text=f"💬 نظرات محصول ({approved_cmts + pending_cmts})",
        callback_data=AdmCb(s="cmt", a="prod", id=p.id, extra="0"),
    )
    b.button(text="🗑 حذف محصول", callback_data=AdmCb(s="prod", a="del", id=p.id))
    b.button(text="🔙 بازگشت به دسته", callback_data=AdmCb(s="cat", a="view", id=p.category_id))
    b.adjust(*top_rows, 2, 2, 2, 2, 1, 2, 2, 1, 1)
    return text, b.as_markup()


async def _prod_en_view(session: AsyncSession, prod_id: int):
    p = await session.get(Product, prod_id)
    if not p:
        return None, None
    text = (
        f"🌐 <b>ترجمه انگلیسی محصول: {html.escape(p.title)}</b>\n"
        "(هر موردی که خالی باشد، متن فارسی آن نمایش داده می‌شود)\n\n"
        f"🏷 Title EN: <b>{html.escape(p.title_en) if p.title_en else '—'}</b>\n"
        f"📝 Input Prompt EN: <b>{html.escape(p.input_prompt_en) if p.input_prompt_en else '—'}</b>\n\n"
        f"📄 Description EN:\n{_preview_snippet(p.description_en)}\n\n"
        f"📖 Guide EN:\n{_preview_snippet(p.guide_en)}"
    )
    b = InlineKeyboardBuilder()
    b.button(text="✏️ Title (نام انگلیسی)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="title_en"))
    b.button(text="📄 Description (توضیحات)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="description_en"))
    b.button(text="📖 Guide (راهنما)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="guide_en"))
    b.button(text="📝 Input Prompt (فرمت خریدار)", callback_data=AdmCb(s="prod", a="edit", id=p.id, extra="input_prompt_en"))
    b.button(text="🔙 بازگشت به محصول", callback_data=AdmCb(s="prod", a="view", id=p.id))
    b.adjust(1)
    return text, b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "view")))
async def prod_view(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _prod_view(session, callback_data.id)
    if not text:
        return await call.answer("محصول پیدا نشد.", show_alert=True)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "en")))
async def prod_en(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _prod_en_view(session, callback_data.id)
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


@router.message(AdminStates.prod_add, F.text | F.caption, ~F.text.in_(MENU_BUTTONS))
async def prod_add_step(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    step = data["step"]
    fields = data["fields"]
    val = _plain_text(message)
    if not val:
        return await message.answer("❗️ لطفاً متن معتبر ارسال کنید:")

    if step == "title":
        fields["title"] = val
        await state.update_data(step="price", fields=fields)
        await message.answer("2️⃣ قیمت محصول را به <b>تومان</b> (عدد) ارسال کنید:")
    elif step == "price":
        price = parse_int(val)
        if price is None or price < 0:
            return await message.answer("❗️ قیمت نامعتبر است. عدد به تومان ارسال کنید:")
        fields["price"] = price
        await state.update_data(step="price_usd", fields=fields)
        await message.answer("3️⃣ قیمت دلاری اختیاری برای زبان انگلیسی (مثلاً `4.99` — برای محاسبه خودکار از نرخ تتر `0` یا `-` بفرستید):")
    elif step == "price_usd":
        if val in ("-", "0"):
            fields["price_usd_cents"] = None
        else:
            cents = parse_usd_cents(val)
            if cents is None:
                return await message.answer("❗️ قیمت دلاری نامعتبر است (مثلاً `4.99` یا `0` برای خودکار):")
            fields["price_usd_cents"] = cents if cents > 0 else None
        await state.update_data(step="duration", fields=fields)
        await message.answer("4️⃣ مدت اشتراک را به <b>روز</b> ارسال کنید (مثلاً 30 — برای محصول دائمی عدد 0 بفرستید):")
    elif step == "duration":
        days = parse_int(val)
        if days is None or days < 0:
            return await message.answer("❗️ عدد نامعتبر است (0 برای دائمی):")
        fields["duration_days"] = days if days > 0 else None
        await state.update_data(step="description", fields=fields)
        await message.answer("5️⃣ توضیحات محصول را ارسال کنید:")
    elif step == "description":
        fields["description"] = _rich_text(message)
        await state.update_data(step="guide", fields=fields)
        await message.answer("6️⃣ راهنمای استفاده از محصول را ارسال کنید (برای خالی گذاشتن `-` بفرستید):")
    elif step == "guide":
        fields["guide"] = "" if val == "-" else _rich_text(message)
        await state.update_data(step="gift", fields=fields)
        await message.answer("7️⃣ آیا موجودی هدیه روی این محصول قابل استفاده باشد؟ (`بله` یا `خیر`):")
    elif step == "gift":
        fields["gift_allowed"] = val in ("بله", "yes", "1", "آره", "اره")
        await state.update_data(step="input_prompt", fields=fields)
        await message.answer(
            "8️⃣ آیا پس از تایید پرداخت، خریدار باید اطلاعاتی بفرستد؟\n"
            "متن راهنما را بفرستید (مثلاً `ایمیل | رمز | 2FA`) یا اگر نیازی ندارد `-` ارسال کنید:"
        )
    elif step == "input_prompt":
        fields["input_prompt"] = "" if val == "-" else val
        await state.clear()
        p = Product(category_id=data["cat_id"], **fields)
        session.add(p)
        await session.flush()
        await session.commit()
        text, kb = await _prod_view(session, p.id)
        await send_safe(
            message,
            "✅ محصول ثبت شد! (برای افزودن ترجمه انگلیسی از دکمه «🌐 ترجمه انگلیسی» استفاده کنید)\n\n" + text,
            kb,
        )


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "edit")))
async def prod_edit_start(call: CallbackQuery, callback_data: AdmCb, state: FSMContext):
    await state.set_state(AdminStates.prod_edit)
    await state.update_data(prod_id=callback_data.id, field=callback_data.extra)
    prompts = {
        "title": "✏️ نام جدید محصول (فارسی):",
        "price": "💰 قیمت جدید به تومان (عدد):",
        "price_usd": "💵 قیمت دلاری جدید (مثلاً `4.99` — برای محاسبه خودکار از نرخ تتر `0` یا `-` بفرستید):",
        "description": "📄 توضیحات جدید (فارسی):",
        "guide": "📖 راهنمای جدید (برای خالی `-`):",
        "duration_days": "⏱ مدت جدید به روز (0 برای دائمی):",
        "sort_order": "🔢 عدد ترتیب نمایش:",
        "input_prompt": "📝 متن اطلاعات درخواستی از خریدار پس از پرداخت (مثلاً `ایمیل | رمز | 2FA` — برای غیرفعال کردن `-` بفرستید):",
        "title_en": "🌐 نام انگلیسی محصول (برای پاک کردن `-` بفرستید):",
        "description_en": "🌐 توضیحات انگلیسی محصول (برای پاک کردن `-` بفرستید):",
        "guide_en": "🌐 راهنمای انگلیسی محصول (برای پاک کردن `-` بفرستید):",
        "input_prompt_en": "🌐 فرمت اطلاعات درخواستی انگلیسی مثل `Email | Password | 2FA` (برای پاک کردن `-` بفرستید):",
    }
    await call.message.answer(prompts.get(callback_data.extra, "مقدار جدید را ارسال کنید:"))
    await call.answer()


@router.message(AdminStates.prod_edit, F.text | F.caption, ~F.text.in_(MENU_BUTTONS))
async def prod_edit_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    p = await session.get(Product, data["prod_id"])
    if not p:
        await state.clear()
        return await message.answer("محصول پیدا نشد.")
    field = data["field"]
    val = _plain_text(message)
    if not val:
        return await message.answer("❗️ متن خالی است. لطفاً مقدار جدید را ارسال کنید:")
    if field in ("price", "duration_days", "sort_order"):
        n = parse_int(val)
        if n is None or (field != "sort_order" and n < 0):
            return await message.answer("❗️ عدد نامعتبر است.")
        setattr(p, field, (n if n > 0 else None) if field == "duration_days" else n)
    elif field == "price_usd":
        if val in ("-", "0"):
            p.price_usd_cents = None
        else:
            cents = parse_usd_cents(val)
            if cents is None:
                return await message.answer("❗️ مبلغ دلاری نامعتبر است (مثلاً `4.99` یا `0`).")
            p.price_usd_cents = cents if cents > 0 else None
    elif field in ("description", "guide", "description_en", "guide_en"):
        if field == "description":
            p.description = "" if val == "-" else _rich_text(message)
        else:
            setattr(p, field, "" if val == "-" else _rich_text(message))
    elif field in ("input_prompt", "title_en", "input_prompt_en"):
        setattr(p, field, "" if val == "-" else val)
    else:
        setattr(p, field, val)
    await state.clear()
    await session.flush()
    await session.commit()

    notice = "✅ ذخیره شد."
    if field == "description" and (p.description_en or "").strip():
        notice += (
            "\n⚠️ توجه: این محصول «توضیحات انگلیسی» جداگانه هم دارد؛ برای تغییر متن کاربران انگلیسی‌زبان، "
            "از «🌐 ترجمه انگلیسی» نیز آن را به‌روزرسانی یا با `-` پاک کنید."
        )
    elif field == "description_en":
        notice += "\nℹ️ توجه: کاربران فارسی‌زبان متن بخش «📄 توضیحات» فارسی را مشاهده می‌کنند."

    if field.endswith("_en"):
        text, kb = await _prod_en_view(session, p.id)
    else:
        text, kb = await _prod_view(session, p.id)
    await send_safe(message, f"{notice}\n\n{text}", kb)


@router.message(AdminStates.prod_edit, ~F.text.in_(MENU_BUTTONS))
async def prod_edit_invalid(message: Message):
    await message.answer("❗️ متنی در پیام یافت نشد. لطفاً متن جدید را ارسال کنید (اگر عکس/فایل می‌فرستید، متن را در کپشن آن بنویسید).")


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a.in_({"tgift", "tact"}))))
async def prod_toggle(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    p = await session.get(Product, callback_data.id)
    if not p:
        return await call.answer()
    if callback_data.a == "tgift":
        p.gift_allowed = not p.gift_allowed
        await session.flush()
        text, kb = await _prod_view(session, p.id)
        await edit_or_send(call, text, kb)
        return await call.answer("به‌روزرسانی شد.")

    p.is_active = not p.is_active
    await session.flush()
    waiting_count = (
        await session.scalar(select(func.count(ProductAlert.id)).where(ProductAlert.product_id == p.id)) or 0
    )
    text, kb = await _prod_view(session, p.id)
    await edit_or_send(call, text, kb)
    if p.is_active and waiting_count > 0:
        await call.answer(
            f"✅ محصول فعال شد! {waiting_count} نفر در لیست انتظار هستند؛ برای ارسال پیام موجود شدن روی دکمه بالای صفحه بزنید.",
            show_alert=True,
        )
    else:
        await call.answer("به‌روزرسانی شد.")


@router.callback_query(AdmCb.filter((F.s == "prod") & (F.a == "notify")))
async def prod_notify_stock(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, bot: Bot):
    p = await session.get(Product, callback_data.id)
    if not p or not p.is_active:
        return await call.answer("ابتدا باید محصول فعال باشد.", show_alert=True)
    alerts = (await session.scalars(select(ProductAlert).where(ProductAlert.product_id == p.id))).all()
    if not alerts:
        text, kb = await _prod_view(session, p.id)
        if text:
            await edit_or_send(call, text, kb)
        return await call.answer("کسی در لیست انتظار این محصول نیست.", show_alert=True)

    await call.answer("در حال ارسال اعلان به کاربران منتظر...")
    uids = [a.user_id for a in alerts]
    await session.execute(delete(ProductAlert).where(ProductAlert.product_id == p.id))
    await session.commit()

    ok = fail = 0
    for uid in uids:
        u = await session.get(User, uid)
        if u and u.is_banned:
            continue
        ulang = u.lang if u else "fa"
        msg_text = t("stock_back_in_stock_msg", ulang, title=html.escape(p.t_title(ulang)))
        buy_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=t("stock_buy_now_btn", ulang), callback_data=ShopCb(a="prod", id=p.id).pack())]
            ]
        )
        try:
            await bot.send_message(uid, msg_text, reply_markup=buy_kb)
            ok += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.5)
            try:
                await bot.send_message(uid, msg_text, reply_markup=buy_kb)
                ok += 1
            except Exception:  # noqa: BLE001
                fail += 1
        except TelegramForbiddenError:
            if u:
                u.blocked_bot = True
            fail += 1
        except Exception:  # noqa: BLE001
            fail += 1
        await asyncio.sleep(0.04)

    text, kb = await _prod_view(session, p.id)
    if text:
        await edit_or_send(call, f"✅ اعلان موجود شدن ارسال شد (موفق: {ok} | ناموفق: {fail})\n\n{text}", kb)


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
        en_flag = " 🌐" if f.question_en else ""
        b.button(text=f"🗑 {f.question[:46]}{en_flag}", callback_data=AdmCb(s="faq", a="del", id=f.id, extra=f"{scope}_{target_id}"))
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
    await call.message.answer("❓ متن سوال (فارسی) را ارسال کنید:")
    await call.answer()


@router.message(AdminStates.faq_add, F.text | F.caption, ~F.text.in_(MENU_BUTTONS))
async def faq_add_step(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    val = _plain_text(message)
    if not val:
        return await message.answer("❗️ لطفاً متن معتبر ارسال کنید:")
    if data["step"] == "q":
        await state.update_data(step="a", question=val)
        await message.answer("💬 متن پاسخ (فارسی) را ارسال کنید:")
    elif data["step"] == "a":
        await state.update_data(step="q_en", answer=_rich_text(message))
        await message.answer("🌐 متن سوال به <b>انگلیسی</b> را ارسال کنید (برای رد کردن `-` بفرستید):")
    elif data["step"] == "q_en":
        if val == "-":
            await _save_faq(message, session, state, data, "", "")
        else:
            await state.update_data(step="a_en", question_en=val)
            await message.answer("🌐 متن پاسخ به <b>انگلیسی</b> را ارسال کنید:")
    else:
        await _save_faq(message, session, state, data, data.get("question_en", ""), "" if val == "-" else _rich_text(message))


async def _save_faq(message: Message, session: AsyncSession, state: FSMContext, data: dict, q_en: str, a_en: str) -> None:
    await state.clear()
    f = FAQ(
        category_id=data["target_id"] if data["scope"] == "cat" else None,
        product_id=data["target_id"] if data["scope"] == "prod" else None,
        question=data["question"],
        question_en=q_en,
        answer=data["answer"],
        answer_en=a_en,
    )
    session.add(f)
    await session.flush()
    await session.commit()
    text, kb = await _faq_list_view(session, data["scope"], data["target_id"])
    await send_safe(message, "✅ سوال اضافه شد.\n\n" + text, kb)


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


# ================================================================ PRODUCT COMMENTS (MODERATION)
ADMIN_CMTS_PER_PAGE = 6


async def _admin_comments_view(session: AsyncSession, prod_id: int, page: int = 0):
    p = await session.get(Product, prod_id)
    if not p:
        return None, None
    page = max(page, 0)
    total = (
        await session.scalar(select(func.count(ProductComment.id)).where(ProductComment.product_id == prod_id)) or 0
    )
    rows = (
        await session.scalars(
            select(ProductComment)
            .where(ProductComment.product_id == prod_id)
            .order_by(ProductComment.id.desc())
            .offset(page * ADMIN_CMTS_PER_PAGE)
            .limit(ADMIN_CMTS_PER_PAGE)
        )
    ).all()

    lines = [f"💬 <b>مدیریت نظرات — {html.escape(p.title)}</b>", ""]
    b = InlineKeyboardBuilder()
    row_sizes: list[int] = []
    if not rows:
        lines.append("نظری برای این محصول ثبت نشده است.")
    for c in rows:
        badge = "✅ منتشرشده" if c.status == CommentStatus.APPROVED else "⏳ در انتظار تایید"
        dt_str = c.created_at.strftime("%Y-%m-%d") if c.created_at else ""
        lines.append(
            f"<b>#{c.id}</b> [{badge}] — 👤 {html.escape(c.author_name)} (<code>{c.user_id}</code>) | {dt_str}\n"
            f"{html.escape(c.text)}\n"
        )
        ctx = f"list_{prod_id}_{page}"
        if c.status == CommentStatus.PENDING:
            b.button(text=f"✅ تایید #{c.id}", callback_data=AdmCb(s="cmt", a="ok", id=c.id, extra=ctx))
            b.button(text=f"🗑 حذف #{c.id}", callback_data=AdmCb(s="cmt", a="del", id=c.id, extra=ctx))
            row_sizes.append(2)
        else:
            b.button(text=f"🗑 حذف نظر #{c.id}", callback_data=AdmCb(s="cmt", a="del", id=c.id, extra=ctx))
            row_sizes.append(1)

    nav = 0
    if page > 0:
        b.button(text="⬅️ قبلی", callback_data=AdmCb(s="cmt", a="prod", id=prod_id, extra=str(page - 1)))
        nav += 1
    if (page + 1) * ADMIN_CMTS_PER_PAGE < total:
        b.button(text="بعدی ➡️", callback_data=AdmCb(s="cmt", a="prod", id=prod_id, extra=str(page + 1)))
        nav += 1
    if nav:
        row_sizes.append(nav)

    b.button(text="🔙 بازگشت به محصول", callback_data=AdmCb(s="prod", a="view", id=prod_id))
    row_sizes.append(1)
    b.adjust(*row_sizes)
    return "\n".join(lines), b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "cmt") & (F.a == "prod")))
async def admin_prod_comments(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    await state.clear()
    page = parse_int(callback_data.extra) or 0
    text, kb = await _admin_comments_view(session, callback_data.id, page)
    if not text:
        return await call.answer("محصول پیدا نشد.", show_alert=True)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "cmt") & (F.a == "ok")))
async def admin_comment_approve(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, bot: Bot):
    cmt = await session.get(ProductComment, callback_data.id)
    if not cmt:
        return await call.answer("این نظر پیدا نشد یا قبلاً حذف شده است.", show_alert=True)
    was_pending = cmt.status != CommentStatus.APPROVED
    cmt.status = CommentStatus.APPROVED
    await session.flush()

    p = await session.get(Product, cmt.product_id)
    if was_pending and p:
        u = await session.get(User, cmt.user_id)
        ulang = u.lang if u else "fa"
        try:
            await bot.send_message(
                cmt.user_id,
                t("comment_approved_user", ulang, title=html.escape(p.t_title(ulang))),
            )
        except Exception:  # noqa: BLE001
            pass

    if callback_data.extra.startswith("list_"):
        _, pid_s, page_s = callback_data.extra.split("_", 2)
        text, kb = await _admin_comments_view(session, int(pid_s), int(page_s))
        if text:
            await edit_or_send(call, text, kb)
    else:
        del_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🗑 حذف این نظر",
                        callback_data=AdmCb(s="cmt", a="del", id=cmt.id, extra="notif").pack(),
                    )
                ]
            ]
        )
        await edit_or_send(call, (call.message.html_text or "") + "\n\n✅ <b>تایید و منتشر شد.</b>", del_kb)
    await call.answer("✅ نظر تایید و منتشر شد.")


@router.callback_query(AdmCb.filter((F.s == "cmt") & (F.a == "del")))
async def admin_comment_delete(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    cmt = await session.get(ProductComment, callback_data.id)
    prod_id = cmt.product_id if cmt else 0
    if cmt:
        await session.delete(cmt)
        await session.flush()

    if callback_data.extra.startswith("list_"):
        _, pid_s, page_s = callback_data.extra.split("_", 2)
        text, kb = await _admin_comments_view(session, int(pid_s or prod_id), int(page_s))
        if text:
            await edit_or_send(call, text, kb)
    else:
        await edit_or_send(call, (call.message.html_text or "💬 نظر") + "\n\n🗑 <b>این نظر حذف شد.</b>", None)
    await call.answer("🗑 نظر حذف شد.")
