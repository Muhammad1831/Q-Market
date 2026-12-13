from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from bot.i18n import t
from bot.keyboards import join_kb
from bot.services import membership, settings


class ChannelGateMiddleware(BaseMiddleware):
    """Inner middleware for the user router: requires channel membership before any handler runs."""

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        if data.get("is_admin") or "user" not in data:
            return await handler(event, data)
        if isinstance(event, CallbackQuery) and (event.data == "check_join" or (event.data or "").startswith("lg:")):
            return await handler(event, data)
        if isinstance(event, Message) and (event.text or "").startswith("/start"):
            return await handler(event, data)

        bot = data["bot"]
        user = data["user"]
        if await membership.is_member(bot, user.id):
            await membership.mark_verified(data["session"], bot, user)
            return await handler(event, data)

        text = await settings.get_localized(data["session"], "join_text", user.lang)
        kb = join_kb(user.lang)
        if isinstance(event, CallbackQuery):
            await event.answer(t("join_first_alert", user.lang), show_alert=True)
            if event.message:
                await event.message.answer(text, reply_markup=kb)
        elif isinstance(event, Message):
            await event.answer(text, reply_markup=kb)
        return None
