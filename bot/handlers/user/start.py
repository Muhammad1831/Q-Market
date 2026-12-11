import html

from aiogram import Bot, F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.models import User
from bot.keyboards import Btn, join_kb, main_menu
from bot.services import membership, referral, settings
from bot.utils import render

router = Router(name="user_start")


async def send_main_menu(message: Message, session: AsyncSession, user: User, is_admin: bool) -> None:
    text = render(await settings.get(session, "welcome_text"), name=html.escape(user.full_name or ""))
    await message.answer(text, reply_markup=main_menu(is_admin))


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
        await message.answer(await settings.get(session, "join_text"), reply_markup=join_kb())
        return
    await membership.mark_verified(session, bot, user)
    await send_main_menu(message, session, user, is_admin)


@router.callback_query(F.data == "check_join")
async def check_join(call: CallbackQuery, session: AsyncSession, user: User, is_admin: bool, bot: Bot):
    if is_admin or await membership.is_member(bot, user.id, use_cache=False):
        await call.answer("✅ عضویت شما تایید شد.")
        await membership.mark_verified(session, bot, user)
        try:
            await call.message.delete()
        except Exception:  # noqa: BLE001
            pass
        await send_main_menu(call.message, session, user, is_admin)
    else:
        await call.answer("❌ هنوز در کانال عضو نشده‌اید.", show_alert=True)


@router.message(F.text == Btn.SUPPORT)
async def support(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    text = await settings.get(session, "support_text")
    await message.answer(f"{text}\n\n🆔 {get_settings().support_username}")


@router.message(F.text == Btn.GUIDE)
async def guide(message: Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    await message.answer(await settings.get(session, "guide_text"))
