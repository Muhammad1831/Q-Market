from aiogram import BaseMiddleware, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import TelegramObject


class AdminOnlyMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: TelegramObject, data: dict):
        if not data.get("is_admin"):
            return None
        return await handler(event, data)


class AdmCb(CallbackData, prefix="a"):
    s: str  # section: home, cat, prod, faq, ord, set, rate, disc, usr, bc, st
    a: str = "-"  # action
    id: int = 0
    extra: str = "-"


def build_admin_router() -> Router:
    from bot.handlers.admin import broadcast, catalog, discounts, panel, receipts, settings, stats, users

    r = Router(name="admin_root")
    r.message.middleware(AdminOnlyMiddleware())
    r.callback_query.middleware(AdminOnlyMiddleware())
    sub_routers = (
        panel.router,
        receipts.router,
        catalog.router,
        settings.router,
        users.router,
        discounts.router,
        broadcast.router,
        stats.router,
    )
    for sub in sub_routers:
        sub._parent_router = None
    r.include_routers(*sub_routers)
    return r
