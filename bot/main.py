import asyncio
import logging

from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import get_settings
from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.handlers.admin import build_admin_router
from bot.handlers.user import events, faq, referral, shop, start, subscriptions, wallet
from bot.jobs import job_update_rate, setup_scheduler
from bot.middlewares.channel_gate import ChannelGateMiddleware
from bot.middlewares.common import DbSessionMiddleware, UserMiddleware
from bot.services import rates


def build_dispatcher(sm) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(DbSessionMiddleware(sm))
    dp.message.outer_middleware(UserMiddleware())
    dp.callback_query.outer_middleware(UserMiddleware())

    # Admin router first (no channel gate)
    dp.include_router(build_admin_router())

    # Channel & bot-block events
    events.router._parent_router = None
    dp.include_router(events.router)

    # User routers behind channel membership gate
    user_root = Router(name="user_root")
    user_root.message.middleware(ChannelGateMiddleware())
    user_root.callback_query.middleware(ChannelGateMiddleware())
    user_subs = (
        start.router,
        shop.router,
        wallet.router,
        subscriptions.router,
        faq.router,
        referral.router,
    )
    for sub in user_subs:
        sub._parent_router = None
    user_root.include_routers(*user_subs)
    dp.include_router(user_root)
    return dp


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    cfg = get_settings()
    if not cfg.bot_token:
        raise RuntimeError("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

    engine = make_engine(cfg.db_url)
    await create_all(engine)
    sm = make_sessionmaker(engine)

    session = AiohttpSession(proxy=cfg.proxy_url) if cfg.proxy_url else None
    bot = Bot(
        token=cfg.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )
    dp = build_dispatcher(sm)

    # Fetch initial USDT rate if not cached yet
    async with sm() as s:
        if await rates.get_rate(s) == 0:
            await job_update_rate(sm, bot)

    sched = setup_scheduler(sm, bot)
    sched.start()
    try:
        await dp.start_polling(
            bot,
            allowed_updates=["message", "callback_query", "my_chat_member", "chat_member"],
        )
    finally:
        sched.shutdown(wait=False)
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
