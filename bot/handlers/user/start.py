import html

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import User
from bot.i18n import BTN_LANGUAGE, norm_lang, t
from bot.keyboards import GUIDE_BTNS, LangCb, SUPPORT_BTNS, join_kb, lang_picker_kb, main_menu
from bot.services import membership, referral, settings
from bot.utils import render

router = Router(name="user_start")


async def send_main_menu(message: Message, session: AsyncSession, user: User, is_admin: bool) -> None:
    tpl = await settings.get_localized(session, "welcome_text", user.lang)
    text = render(tpl, name=html.escape(user.full_name or ""))
    await message.answer(text, reply_markup=main_menu(is_admin, lang=user.lang))


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, session: AsyncSession, user: User, is_new_user: bool, is_admin: bool, bot: Bot, state: FSMContext):
    await state.clear()
    arg = (command.args or "").strip()
    if is_new_user and arg.startswith("ref_"):
        try:
            await referral.register(session, user, int(arg[4:]))
        except ValueError:
            pass

    if not is_admin and not await membership.is_member(bot, user.id, use_cache=False):
        text = await settings.get_localized(session, "join_text", user.lang)
        await message.answer(text, reply_markup=join_kb(user.lang))
        return
    await membership.mark_verified(session, bot, user)
    await send_main_menu(message, session, user, is_admin)


@router.callback_query(F.data == "check_join")
async def check_join(call: CallbackQuery, session: AsyncSession, user: User, is_admin: bool, bot: Bot):
    if is_admin or await membership.is_member(bot, user.id, use_cache=False):
        await call.answer(t("join_ok_toast", user.lang))
        await membership.mark_verified(session, bot, user)
        try:
            await call.message.delete()
        except Exception:  # noqa: BLE001
            pass
        await send_main_menu(call.message, session, user, is_admin)
    else:
        await call.answer(t("join_fail_alert", user.lang), show_alert=True)


@router.message(Command("lang", "language"))
@router.message(F.text == BTN_LANGUAGE)
async def choose_language(message: Message, user: User, state: FSMContext):
    await state.clear()
    await message.answer(t("lang_prompt", user.lang), reply_markup=lang_picker_kb("menu"))


@router.callback_query(LangCb.filter())
async def set_language(call: CallbackQuery, callback_data: LangCb, session: AsyncSession, user: User, is_admin: bool, bot: Bot, state: FSMContext):
    await state.clear()
    user.lang = norm_lang(callback_data.code)
    await session.flush()

    if callback_data.ctx == "join" and not is_admin and not await membership.is_member(bot, user.id):
        text = await settings.get_localized(session, "join_text", user.lang)
        try:
            await call.message.edit_text(text, reply_markup=join_kb(user.lang))
        except Exception:  # noqa: BLE001
            await call.message.answer(text, reply_markup=join_kb(user.lang))
        await call.answer()
        return

    try:
        await call.message.delete()
    except Exception:  # noqa: BLE001
        pass
    await call.message.answer(t("lang_changed", user.lang))
    await send_main_menu(call.message, session, user, is_admin)
    await call.answer()


@router.message(F.text.in_(SUPPORT_BTNS))
async def support(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    text = await settings.get_localized(session, "support_text", user.lang)
    await message.answer(f"{text}\n\n🆔 {get_settings().support_username}")


@router.message(F.text.in_(GUIDE_BTNS))
async def guide(message: Message, session: AsyncSession, user: User, state: FSMContext):
    await state.clear()
    await message.answer(await settings.get_localized(session, "guide_text", user.lang))
