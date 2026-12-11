"""Scheduled background jobs (APScheduler)."""

import html
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.models import Order, OrderStatus, Subscription, TopUp
from bot.keyboards import SubCb
from bot.services import notify, orders, rates, settings
from bot.utils import fmt

log = logging.getLogger(__name__)


async def job_update_rate(sm: async_sessionmaker, bot: Bot) -> None:
    async with sm() as session:
        res = await rates.update_rate(session)
        await session.commit()
        if res:
            log.info("USDT rate updated: %s (%s)", res[0], res[1])
            return
        log.warning("USDT rate update failed from all sources")
        for aid in await notify.get_admin_chat_ids(session):
            try:
                await bot.send_message(
                    aid,
                    "⚠️ دریافت خودکار نرخ دلار از API ناموفق بود.\n"
                    "می‌توانید از «پنل مدیریت ← نرخ دلار» قیمت را دستی تنظیم کنید.",
                )
            except Exception:  # noqa: BLE001
                pass


async def job_expiry_reminders(sm: async_sessionmaker, bot: Bot) -> None:
    now = datetime.utcnow()
    in_3d = now + timedelta(days=3)
    in_1d = now + timedelta(days=1)

    async with sm() as session:
        subs = (
            await session.scalars(
                select(Subscription).where(
                    Subscription.expires_at.is_not(None),
                    Subscription.expires_at > now,
                    Subscription.expires_at <= in_3d,
                )
            )
        ).all()

        for s in subs:
            send_label = None
            if s.expires_at <= in_1d and not s.reminded_1d:
                s.reminded_1d = True
                s.reminded_3d = True
                send_label = "کمتر از ۱ روز"
            elif not s.reminded_3d:
                s.reminded_3d = True
                send_label = "کمتر از ۳ روز"
            if not send_label:
                continue

            kb = (
                InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text="🔁 تمدید اشتراک", callback_data=SubCb(a="renew", id=s.id).pack())]]
                )
                if s.product_id
                else None
            )
            try:
                await bot.send_message(
                    s.user_id,
                    f"⏰ یادآوری انقضای اشتراک\n\n"
                    f"اشتراک <b>#{s.id} ({html.escape(s.title)})</b> تا <b>{send_label}</b> دیگر منقضی می‌شود.",
                    reply_markup=kb,
                )
            except Exception as e:  # noqa: BLE001
                log.debug("reminder failed for user %s: %s", s.user_id, e)
        await session.commit()


async def job_expire_orders(sm: async_sessionmaker, bot: Bot) -> None:
    async with sm() as session:
        hours = await settings.get_int(session, "order_expire_hours") or 24
        cutoff = datetime.utcnow() - timedelta(hours=hours)

        stale_orders = (
            await session.scalars(
                select(Order).where(
                    Order.status.in_([OrderStatus.DRAFT, OrderStatus.AWAITING_RECEIPT]),
                    Order.created_at < cutoff,
                )
            )
        ).all()
        for o in stale_orders:
            refunded = o.paid_cash + o.paid_gift
            await orders.cancel(session, o, OrderStatus.EXPIRED)
            if refunded:
                try:
                    await bot.send_message(
                        o.user_id,
                        f"⌛️ مهلت ارسال فیش سفارش #{o.id} تمام شد و سفارش منقضی گردید.\n"
                        f"↩️ مبلغ {fmt(refunded)} تومان رزروشده به کیف پول شما برگشت داده شد.",
                    )
                except Exception:  # noqa: BLE001
                    pass

        stale_topups = (
            await session.scalars(
                select(TopUp).where(TopUp.status == "awaiting_receipt", TopUp.created_at < cutoff)
            )
        ).all()
        for t in stale_topups:
            t.status = "expired"

        await session.commit()


def setup_scheduler(sm: async_sessionmaker, bot: Bot) -> AsyncIOScheduler:
    tz = ZoneInfo(get_settings().timezone)
    sched = AsyncIOScheduler(timezone=tz)
    sched.add_job(
        job_update_rate,
        CronTrigger(hour="1,9,13,17,21", minute=0, timezone=tz),
        args=[sm, bot],
        id="usdt_rate",
    )
    sched.add_job(job_expiry_reminders, IntervalTrigger(hours=1), args=[sm, bot], id="expiry_reminders")
    sched.add_job(job_expire_orders, IntervalTrigger(minutes=30), args=[sm, bot], id="expire_orders")
    return sched
