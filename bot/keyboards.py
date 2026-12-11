from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import get_settings


class Btn:
    SHOP = "🛍 فروشگاه"
    SUBS = "📦 اشتراک‌های من"
    WALLET = "👛 کیف پول"
    SUPPORT = "📞 پشتیبانی"
    GUIDE = "📖 راهنما"
    FAQ = "❓ سوالات متداول"
    REFERRAL = "🎁 معرفی دوستان"
    ADMIN = "⚙️ پنل مدیریت"


MENU_BUTTONS = {Btn.SHOP, Btn.SUBS, Btn.WALLET, Btn.SUPPORT, Btn.GUIDE, Btn.FAQ, Btn.REFERRAL, Btn.ADMIN}


class ShopCb(CallbackData, prefix="s"):
    a: str  # cats | cat | prod | guide | pfaq | faqa | order | qty
    id: int = 0
    n: int = 0


class FaqCb(CallbackData, prefix="f"):
    a: str  # cats | cat | q
    id: int = 0


class InvCb(CallbackData, prefix="i"):
    a: str  # pay | cancel | disc | rmdisc
    id: int


class WalCb(CallbackData, prefix="w"):
    a: str  # topup | cancel
    id: int = 0


class SubCb(CallbackData, prefix="sb"):
    a: str  # renew
    id: int


def main_menu(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text=Btn.SHOP)],
        [KeyboardButton(text=Btn.SUBS), KeyboardButton(text=Btn.WALLET)],
        [KeyboardButton(text=Btn.REFERRAL), KeyboardButton(text=Btn.SUPPORT)],
        [KeyboardButton(text=Btn.GUIDE), KeyboardButton(text=Btn.FAQ)],
    ]
    if is_admin:
        rows.append([KeyboardButton(text=Btn.ADMIN)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def join_kb() -> InlineKeyboardMarkup:
    ch = get_settings().channel_username.lstrip("@")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📢 عضویت در کانال", url=f"https://t.me/{ch}")],
            [InlineKeyboardButton(text="✅ بررسی عضویت", callback_data="check_join")],
        ]
    )


def back_row(text: str, cb: CallbackData | str) -> list[InlineKeyboardButton]:
    data = cb if isinstance(cb, str) else cb.pack()
    return [InlineKeyboardButton(text=text, callback_data=data)]


def grid(builder: InlineKeyboardBuilder, width: int = 1) -> InlineKeyboardBuilder:
    builder.adjust(width)
    return builder
