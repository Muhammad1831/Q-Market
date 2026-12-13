from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, User as TgUser
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.models import User
from bot.i18n import t


class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, sessionmaker: async_sessionmaker):
        self.sessionmaker = sessionmaker

    async def __call__(self, handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]], event: TelegramObject, data: dict[str, Any]) -> Any:
        async with self.sessionmaker() as session:
            data["session"] = session
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise


class UserMiddleware(BaseMiddleware):
    """Loads/creates the DB user for private-chat interactions and blocks banned users."""

    async def __call__(self, handler, event: TelegramObject, data: dict[str, Any]) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        chat = data.get("event_chat")
        cfg = get_settings()
        is_id_admin = bool(tg_user and tg_user.id in cfg.admin_ids)
        is_uname_admin = bool(tg_user and tg_user.username and tg_user.username.lower() in cfg.admin_usernames)
        data["is_admin"] = is_id_admin or is_uname_admin
        if tg_user is None or tg_user.is_bot or (chat is not None and chat.type != "private"):
            return await handler(event, data)

        session = data["session"]
        user = await session.get(User, tg_user.id)
        is_new = user is None
        if is_new:
            user = User(id=tg_user.id, username=tg_user.username, full_name=tg_user.full_name or "")
            session.add(user)
            await session.flush()
        else:
            user.username = tg_user.username
            user.full_name = tg_user.full_name or user.full_name
            if user.blocked_bot:
                user.blocked_bot = False
        data["user"] = user
        data["is_new_user"] = is_new

        if user.is_banned and not data["is_admin"]:
            msg = t("banned", user.lang)
            if isinstance(event, Message):
                await event.answer(msg)
            elif isinstance(event, CallbackQuery):
                await event.answer(msg, show_alert=True)
            return None
        return await handler(event, data)
