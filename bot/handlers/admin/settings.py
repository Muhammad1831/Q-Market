import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.seed import EDITABLE, NUMERIC_KEYS
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.keyboards import MENU_BUTTONS
from bot.services import rates, settings
from bot.states import AdminStates
from bot.utils import fmt, parse_int

router = Router(name="admin_settings")


def _settings_kb():
    b = InlineKeyboardBuilder()
    for key, label in EDITABLE.items():
        b.button(text=label, callback_data=AdmCb(s="set", a="edit", extra=key))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(1)
    return b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "set") & (F.a == "list")))
async def settings_list(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await edit_or_send(call, "💳 <b>تنظیمات و متن‌های قابل ویرایش</b>\nمورد مورد نظر را انتخاب کنید:", _settings_kb())
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "set") & (F.a == "edit")))
async def setting_edit_start(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession, state: FSMContext):
    key = callback_data.extra
    if key not in EDITABLE:
        return await call.answer()
    current = await settings.get(session, key)
    await state.set_state(AdminStates.setting_edit)
    await state.update_data(key=key)
    await call.message.answer(
        f"✏️ <b>{EDITABLE[key]}</b>\n\nمقدار فعلی:\n<code>{html.escape(current)}</code>\n\nمقدار جدید را ارسال کنید:"
    )
    await call.answer()


@router.message(AdminStates.setting_edit, F.text, ~F.text.in_(MENU_BUTTONS))
async def setting_edit_save(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    key = data["key"]
    val = message.text.strip()
    if key in NUMERIC_KEYS:
        n = parse_int(val)
        if n is None or n < 0:
            return await message.answer("❗️ این فیلد باید یک عدد صحیح نامنفی باشد.")
        val = str(n)
    await state.clear()
    await settings.set_(session, key, val)
    await message.answer(f"✅ «{EDITABLE[key]}» به‌روزرسانی شد.", reply_markup=_settings_kb())


# ================================================================ USDT RATE
async def _rate_view(session: AsyncSession):
    rate = await rates.get_rate(session)
    src = await settings.get(session, "usdt_rate_source") or "—"
    upd = await settings.get(session, "usdt_rate_updated_at") or "—"
    text = (
        "💵 <b>نرخ دلار (USDT)</b>\n\n"
        f"نرخ فعلی: <b>{fmt(rate)}</b> تومان\n"
        f"منبع: {html.escape(src)}\n"
        f"آخرین به‌روزرسانی: {html.escape(upd)} UTC"
    )
    b = InlineKeyboardBuilder()
    b.button(text="🔄 به‌روزرسانی فوری از API", callback_data=AdmCb(s="rate", a="refresh"))
    b.button(text="✏️ تنظیم دستی نرخ", callback_data=AdmCb(s="rate", a="manual"))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    b.adjust(1)
    return text, b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "rate") & (F.a == "view")))
async def rate_view(call: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _rate_view(session)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "rate") & (F.a == "refresh")))
async def rate_refresh(call: CallbackQuery, session: AsyncSession):
    await call.answer("در حال دریافت نرخ...")
    res = await rates.update_rate(session)
    text, kb = await _rate_view(session)
    if not res:
        text += "\n\n⚠️ دریافت از API ناموفق بود (می‌توانید دستی تنظیم کنید)."
    await edit_or_send(call, text, kb)


@router.callback_query(AdmCb.filter((F.s == "rate") & (F.a == "manual")))
async def rate_manual_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.rate_edit)
    await call.message.answer("💵 نرخ دلار را به <b>تومان</b> (عدد، مثلاً 105000) ارسال کنید:")
    await call.answer()


@router.message(AdminStates.rate_edit, F.text, ~F.text.in_(MENU_BUTTONS))
async def rate_manual_save(message: Message, session: AsyncSession, state: FSMContext):
    n = parse_int(message.text)
    if n is None or n <= 0:
        return await message.answer("❗️ عدد نامعتبر است.")
    await state.clear()
    await rates.save_rate(session, n, "manual")
    text, kb = await _rate_view(session)
    await message.answer("✅ نرخ ذخیره شد.\n\n" + text, reply_markup=kb)
