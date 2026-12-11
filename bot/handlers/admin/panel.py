from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import get_settings
from bot.handlers.admin import AdmCb
from bot.keyboards import Btn

router = Router(name="admin_panel")


def admin_home_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📦 کاتالوگ (دسته‌ها و محصولات)", callback_data=AdmCb(s="cat", a="list"))
    b.button(text="🧾 سفارشات در انتظار", callback_data=AdmCb(s="ord", a="list"))
    b.button(text="💳 تنظیمات و متن‌ها", callback_data=AdmCb(s="set", a="list"))
    b.button(text="💵 نرخ دلار", callback_data=AdmCb(s="rate", a="view"))
    b.button(text="🏷 کدهای تخفیف", callback_data=AdmCb(s="disc", a="list"))
    b.button(text="👥 مدیریت کاربران", callback_data=AdmCb(s="usr", a="search"))
    b.button(text="📢 پیام همگانی", callback_data=AdmCb(s="bc", a="start"))
    b.button(text="📊 آمار", callback_data=AdmCb(s="st", a="view"))
    b.adjust(1, 2, 2, 2, 1)
    return b.as_markup()


async def edit_or_send(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except Exception:  # noqa: BLE001
        await call.message.answer(text, reply_markup=kb)


@router.message(Command("admin"))
@router.message(F.text == Btn.ADMIN)
async def open_panel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("⚙️ <b>پنل مدیریت Q Market</b>\n\nبرای بکاپ دیتابیس: /backup", reply_markup=admin_home_kb())


@router.callback_query(AdmCb.filter(F.s == "home"))
async def home_cb(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await edit_or_send(call, "⚙️ <b>پنل مدیریت Q Market</b>\n\nبرای بکاپ دیتابیس: /backup", admin_home_kb())
    await call.answer()


@router.message(Command("backup"))
async def backup_db(message: Message):
    url = get_settings().db_url
    if ":///" not in url:
        await message.answer("بکاپ فقط برای SQLite پشتیبانی می‌شود.")
        return
    path = Path(url.split(":///", 1)[1])
    if not path.exists():
        await message.answer("فایل دیتابیس پیدا نشد.")
        return
    await message.answer_document(FSInputFile(path), caption="💾 بکاپ دیتابیس")
