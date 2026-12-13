import html
from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Discount
from bot.handlers.admin import AdmCb
from bot.handlers.admin.panel import edit_or_send
from bot.keyboards import MENU_BUTTONS
from bot.states import AdminStates
from bot.utils import fmt, fmt_cents, parse_int, parse_usd_cents

router = Router(name="admin_discounts")


async def _disc_list_view(session: AsyncSession):
    rows = (await session.scalars(select(Discount).order_by(Discount.id.desc()).limit(30))).all()
    b = InlineKeyboardBuilder()
    lines = ["🏷 <b>کدهای تخفیف</b>", "(برای فعال/غیرفعال روی کد بزنید)", ""]
    if not rows:
        lines.append("کد تخفیفی ثبت نشده است.")
    for d in rows:
        icon = "✅" if d.is_active else "🚫"
        if d.kind == "percent":
            val = f"{d.value}%"
        elif d.currency == "USD":
            val = fmt_cents(d.value)
        else:
            val = f"{fmt(d.value)} ت"
        uses = f"{d.used_count}/{d.max_uses}" if d.max_uses is not None else str(d.used_count)
        b.button(text=f"{icon} {d.code} ({val}) [{uses}]", callback_data=AdmCb(s="disc", a="toggle", id=d.id))
        b.button(text="🗑", callback_data=AdmCb(s="disc", a="del", id=d.id))
    b.button(text="➕ ساخت کد تخفیف جدید", callback_data=AdmCb(s="disc", a="add"))
    b.button(text="🔙 بازگشت", callback_data=AdmCb(s="home"))
    sizes = [2] * len(rows) + [1, 1]
    b.adjust(*sizes)
    return "\n".join(lines), b.as_markup()


@router.callback_query(AdmCb.filter((F.s == "disc") & (F.a == "list")))
async def disc_list(call: CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    text, kb = await _disc_list_view(session)
    await edit_or_send(call, text, kb)
    await call.answer()


@router.callback_query(AdmCb.filter((F.s == "disc") & (F.a == "toggle")))
async def disc_toggle(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    d = await session.get(Discount, callback_data.id)
    if d:
        d.is_active = not d.is_active
        await session.flush()
    text, kb = await _disc_list_view(session)
    await edit_or_send(call, text, kb)
    await call.answer("تغییر کرد.")


@router.callback_query(AdmCb.filter((F.s == "disc") & (F.a == "del")))
async def disc_del(call: CallbackQuery, callback_data: AdmCb, session: AsyncSession):
    d = await session.get(Discount, callback_data.id)
    if d:
        await session.delete(d)
        await session.flush()
    text, kb = await _disc_list_view(session)
    await edit_or_send(call, text, kb)
    await call.answer("حذف شد.")


@router.callback_query(AdmCb.filter((F.s == "disc") & (F.a == "add")))
async def disc_add_start(call: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.disc_add)
    await state.update_data(step="code", fields={})
    await call.message.answer("1️⃣ کد تخفیف را ارسال کنید (مثلاً `QUBIT20`):")
    await call.answer()


@router.message(AdminStates.disc_add, F.text, ~F.text.in_(MENU_BUTTONS))
async def disc_add_step(message: Message, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    step, fields = data["step"], data["fields"]
    val = message.text.strip()

    if step == "code":
        fields["code"] = val.upper()
        await state.update_data(step="kind", fields=fields)
        await message.answer("2️⃣ نوع تخفیف را بفرستید:\n• `درصدی` (روی تومان و دلار کار می‌کند)\n• `تومان` (مبلغ ثابت تومانی)\n• `دلار` (مبلغ ثابت دلاری):")
    elif step == "kind":
        if val in ("درصدی", "percent", "%"):
            fields["kind"] = "percent"
            fields["currency"] = "TMN"
            await state.update_data(step="value", fields=fields)
            await message.answer("3️⃣ درصد تخفیف (بین 1 تا 100):")
        elif val in ("مبلغی", "fixed", "تومان"):
            fields["kind"] = "fixed"
            fields["currency"] = "TMN"
            await state.update_data(step="value", fields=fields)
            await message.answer("3️⃣ مبلغ تخفیف به تومان (عدد):")
        elif val in ("دلار", "usd", "USD", "$"):
            fields["kind"] = "fixed"
            fields["currency"] = "USD"
            await state.update_data(step="value", fields=fields)
            await message.answer("3️⃣ مبلغ تخفیف به دلار (مثلاً `2` یا `1.50`):")
        else:
            await message.answer("❗️ یکی از گزینه‌های `درصدی`، `تومان` یا `دلار` را ارسال کنید:")
    elif step == "value":
        if fields["kind"] == "fixed" and fields.get("currency") == "USD":
            n = parse_usd_cents(val)
        else:
            n = parse_int(val)
        if n is None or n <= 0 or (fields["kind"] == "percent" and n > 100):
            return await message.answer("❗️ مقدار نامعتبر است:")
        fields["value"] = n
        await state.update_data(step="max_uses", fields=fields)
        await message.answer("4️⃣ حداکثر تعداد استفاده (0 برای نامحدود):")
    elif step == "max_uses":
        n = parse_int(val)
        if n is None or n < 0:
            return await message.answer("❗️ عدد نامعتبر است:")
        fields["max_uses"] = n if n > 0 else None
        await state.update_data(step="days", fields=fields)
        await message.answer("5️⃣ اعتبار به روز (0 برای بدون انقضا):")
    elif step == "days":
        n = parse_int(val)
        if n is None or n < 0:
            return await message.answer("❗️ عدد نامعتبر است:")
        fields["expires_at"] = (datetime.utcnow() + timedelta(days=n)) if n > 0 else None
        await state.clear()
        d = Discount(**fields)
        session.add(d)
        try:
            await session.flush()
        except Exception:  # noqa: BLE001
            await session.rollback()
            return await message.answer(f"❌ کد «{html.escape(fields['code'])}» تکراری است.")
        text, kb = await _disc_list_view(session)
        await message.answer("✅ کد تخفیف ساخته شد.\n\n" + text, reply_markup=kb)
