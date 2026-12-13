from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.config import get_settings
from bot.i18n import BTN_LANGUAGE, MenuLabels, menu_set, norm_lang, t


class Btn:
    SHOP = MenuLabels.SHOP["fa"]
    SUBS = MenuLabels.SUBS["fa"]
    WALLET = MenuLabels.WALLET["fa"]
    SUPPORT = MenuLabels.SUPPORT["fa"]
    GUIDE = MenuLabels.GUIDE["fa"]
    FAQ = MenuLabels.FAQ["fa"]
    REFERRAL = MenuLabels.REFERRAL["fa"]
    LANGUAGE = BTN_LANGUAGE
    ADMIN = MenuLabels.ADMIN


SHOP_BTNS = menu_set(MenuLabels.SHOP)
SUBS_BTNS = menu_set(MenuLabels.SUBS)
WALLET_BTNS = menu_set(MenuLabels.WALLET)
SUPPORT_BTNS = menu_set(MenuLabels.SUPPORT)
GUIDE_BTNS = menu_set(MenuLabels.GUIDE)
FAQ_BTNS = menu_set(MenuLabels.FAQ)
REFERRAL_BTNS = menu_set(MenuLabels.REFERRAL)

MENU_BUTTONS = (
    SHOP_BTNS
    | SUBS_BTNS
    | WALLET_BTNS
    | SUPPORT_BTNS
    | GUIDE_BTNS
    | FAQ_BTNS
    | REFERRAL_BTNS
    | {BTN_LANGUAGE, Btn.ADMIN}
)


class LangCb(CallbackData, prefix="lg"):
    code: str  # fa | en
    ctx: str = "menu"  # menu | join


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


class InfoCb(CallbackData, prefix="in"):
    a: str  # fill
    id: int


def main_menu(is_admin: bool = False, lang: str = "fa") -> ReplyKeyboardMarkup:
    code = norm_lang(lang)
    rows = [
        [KeyboardButton(text=MenuLabels.SHOP[code])],
        [KeyboardButton(text=MenuLabels.SUBS[code]), KeyboardButton(text=MenuLabels.WALLET[code])],
        [KeyboardButton(text=MenuLabels.REFERRAL[code]), KeyboardButton(text=MenuLabels.SUPPORT[code])],
        [KeyboardButton(text=MenuLabels.GUIDE[code]), KeyboardButton(text=MenuLabels.FAQ[code])],
    ]
    if is_admin:
        rows.append([KeyboardButton(text=BTN_LANGUAGE), KeyboardButton(text=Btn.ADMIN)])
    else:
        rows.append([KeyboardButton(text=BTN_LANGUAGE)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def lang_picker_kb(ctx: str = "menu") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇮🇷 فارسی", callback_data=LangCb(code="fa", ctx=ctx).pack()),
                InlineKeyboardButton(text="🇬🇧 English", callback_data=LangCb(code="en", ctx=ctx).pack()),
            ]
        ]
    )


def join_kb(lang: str = "fa") -> InlineKeyboardMarkup:
    code = norm_lang(lang)
    other = "en" if code == "fa" else "fa"
    ch = get_settings().channel_username.lstrip("@")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t("join_channel_btn", code), url=f"https://t.me/{ch}")],
            [InlineKeyboardButton(text=t("check_join_btn", code), callback_data="check_join")],
            [InlineKeyboardButton(text=t("switch_lang_btn", code), callback_data=LangCb(code=other, ctx="join").pack())],
        ]
    )


def back_row(text: str, cb: CallbackData | str) -> list[InlineKeyboardButton]:
    data = cb if isinstance(cb, str) else cb.pack()
    return [InlineKeyboardButton(text=text, callback_data=data)]


def grid(builder: InlineKeyboardBuilder, width: int = 1) -> InlineKeyboardBuilder:
    builder.adjust(width)
    return builder
