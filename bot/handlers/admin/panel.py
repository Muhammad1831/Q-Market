import re
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import get_settings
from bot.handlers.admin import AdmCb
from bot.keyboards import Btn

router = Router(name="admin_panel")
_TAG_RE = re.compile(r"<[^>]+>")


def split_chunks(text: str, limit: int = 4000) -> list[str]:
    if len(text) <= 4096:
        return [text]
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for line in text.split("\n"):
        while len(line) > limit:
            if cur:
                chunks.append("\n".join(cur))
                cur, cur_len = [], 0
            chunks.append(line[:limit])
            line = line[limit:]
        add_len = len(line) + (1 if cur else 0)
        if cur and cur_len + add_len > limit:
            chunks.append("\n".join(cur))
            cur, cur_len = [line], len(line)
        else:
            cur.append(line)
            cur_len += add_len
    if cur:
        chunks.append("\n".join(cur))
    return chunks or [text[:4096]]


async def send_safe(message: Message, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    parts = split_chunks(text)
    for idx, part in enumerate(parts):
        markup = kb if idx == len(parts) - 1 else None
        try:
            await message.answer(part, reply_markup=markup)
        except TelegramBadRequest as e:
            if "can't parse entities" in str(e).lower():
                await message.answer(_TAG_RE.sub("", part), reply_markup=markup, parse_mode=None)
            else:
                raise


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
