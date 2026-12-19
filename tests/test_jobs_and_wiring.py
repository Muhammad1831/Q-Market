from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import httpx
import pytest

from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.db.models import Discount, Order, OrderStatus, Subscription, TopUp, User
from bot.jobs import job_expire_orders, job_expiry_reminders
from bot.main import build_dispatcher
from bot.services import discounts, orders, rates, topups


async def test_topup_lifecycle(session, make_user):
    u = await make_user(10, cash=0)
    t = await topups.create(session, u, 150_000)
    await topups.submit_receipt(session, t, "photo1")
    await topups.approve(session, t)
    assert t.status == "approved"
    assert u.cash_balance == 150_000

    t2 = await topups.create(session, u, 50_000)
    await topups.submit_receipt(session, t2, "photo2")
    await topups.reject(session, t2, "blurry")
    assert t2.status == "rejected"
    assert u.cash_balance == 150_000


async def test_discount_validation(session, make_product):
    p = await make_product(price=200_000)
    d = Discount(code="SAVE20", kind="percent", value=20, max_uses=1, used_count=0, is_active=True)
    session.add(d)
    await session.flush()

    found, amt, err = await discounts.validate(session, "save20", p.id, 200_000)
    assert found and amt == 40_000 and err == ""

    d.used_count = 1
    found, amt, err = await discounts.validate(session, "SAVE20", p.id, 200_000)
    assert found is None and "ظرفیت" in err

    d.used_count = 0
    d.expires_at = datetime.utcnow() - timedelta(minutes=1)
    found, amt, err = await discounts.validate(session, "SAVE20", p.id, 200_000)
    assert found is None and "منقضی" in err


async def test_rate_fallback_to_wallex():
    def handler(request: httpx.Request) -> httpx.Response:
        if "nobitex" in str(request.url):
            return httpx.Response(503)
        return httpx.Response(200, json={"result": {"symbols": {"USDTTMN": {"stats": {"lastPrice": "98500"}}}}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        res = await rates.fetch_rate(client=client)
    assert res == (98500, "wallex")


async def test_jobs_reminders_and_expiry():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_all(engine)
    sm = make_sessionmaker(engine)
    bot = AsyncMock()

    now = datetime.utcnow()
    async with sm() as s:
        u = User(id=7, full_name="test", cash_balance=50_000)
        s.add(u)
        await s.flush()

        # Stale order with reserved cash
        o = Order(
            user_id=7,
            product_id=1,
            product_title="P",
            quantity=1,
            unit_price=100_000,
            paid_cash=50_000,
            card_due=50_000,
            status=OrderStatus.AWAITING_RECEIPT,
            created_at=now - timedelta(hours=30),
        )
        u.cash_balance = 0
        s.add(o)
        await s.flush()

        # Subscription expiring in 2 days
        sub = Subscription(user_id=7, order_id=o.id, product_id=1, title="GPT", expires_at=now + timedelta(days=2))
        s.add(sub)
        t = TopUp(user_id=7, amount=100_000, status="awaiting_receipt", created_at=now - timedelta(hours=30))
        s.add(t)
        await s.commit()

    await job_expire_orders(sm, bot)
    await job_expiry_reminders(sm, bot)

    async with sm() as s:
        u = await s.get(User, 7)
        o = await s.get(Order, o.id)
        sub = await s.get(Subscription, sub.id)
        t = await s.get(TopUp, t.id)
        assert u.cash_balance == 50_000
        assert o.status == OrderStatus.EXPIRED
        assert t.status == "expired"
        assert sub.reminded_3d is True
        assert sub.reminded_1d is False

    # Running reminders again shouldn't send a duplicate 3d reminder
    calls_before = bot.send_message.await_count
    await job_expiry_reminders(sm, bot)
    assert bot.send_message.await_count == calls_before

    # Smoke-test dispatcher wiring
    dp = build_dispatcher(sm)
    assert len(dp.sub_routers) == 3

    await engine.dispose()


def test_callback_data_roundtrip():
    from bot.handlers.admin import AdmCb
    from bot.keyboards import FaqCb, InfoCb, InvCb, LangCb, ShopCb, SubCb, WalCb
    from bot.services.notify import ReviewCb

    samples = [
        LangCb(code="en", ctx="join"),
        LangCb(code="fa", ctx="menu"),
        AdmCb(s="home"),
        AdmCb(s="cat", a="list"),
        AdmCb(s="prod", a="edit", id=5, extra="input_prompt"),
        AdmCb(s="faq", a="del", id=3, extra="cat_7"),
        ShopCb(a="cats"),
        ShopCb(a="qty", id=1, n=3),
        FaqCb(a="cats"),
        InvCb(a="pay", id=9),
        InfoCb(a="fill", id=12),
        WalCb(a="topup"),
        SubCb(a="renew", id=2),
        ReviewCb(kind="order", a="ok", id=4),
        ReviewCb(kind="order", a="rev", id=4),
        ReviewCb(kind="order", a="proc", id=4),
        ReviewCb(kind="order", a="done", id=4),
        ReviewCb(kind="order", a="fail", id=4),
        AdmCb(s="disc", a="uses", id=2),
        AdmCb(s="prod", a="notify", id=3),
        AdmCb(s="cmt", a="ok", id=5, extra="list_3_0"),
        ShopCb(a="alrt", id=3),
        ShopCb(a="cmts", id=3, n=1),
        ShopCb(a="cadd", id=3),
    ]
    for cb in samples:
        packed = cb.pack()
        assert type(cb).unpack(packed) == cb


def test_seed_sqlite_and_resilient_admin_ids(tmp_path):
    import base64
    import gzip
    import sqlite3

    from bot.config import Settings
    from bot.db.base import maybe_seed_sqlite

    s = Settings(_env_file=None, bot_token="1:a", admin_ids="12345, @qubit_support", admin_usernames="other_admin")
    assert s.admin_ids == [12345]
    assert "qubit_support" in s.admin_usernames and "other_admin" in s.admin_usernames

    src = tmp_path / "src.db"
    con = sqlite3.connect(src)
    con.execute("CREATE TABLE t (x INT);")
    con.execute("INSERT INTO t VALUES (42);")
    con.commit()
    con.close()

    b64 = base64.b64encode(gzip.compress(src.read_bytes(), 9)).decode()
    dst = tmp_path / "vol" / "qmarket.db"
    # Even if a blank placeholder file existed before first seed, it seeds once and writes .seeded marker
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(b"placeholder")
    assert maybe_seed_sqlite(dst, b64) is True
    assert dst.exists() and dst.with_name("qmarket.db.seeded").exists()
    # Second call must NOT overwrite existing DB
    con2 = sqlite3.connect(dst)
    assert con2.execute("SELECT x FROM t").fetchone() == (42,)
    con2.execute("INSERT INTO t VALUES (99);")
    con2.commit()
    con2.close()
    assert maybe_seed_sqlite(dst, b64) is False
    con3 = sqlite3.connect(dst)
    assert [r[0] for r in con3.execute("SELECT x FROM t").fetchall()] == [42, 99]
    con3.close()


async def test_strict_membership_check_and_channel_normalization():
    from types import SimpleNamespace
    from aiogram.enums import ChatMemberStatus
    from bot.config import Settings
    from bot.services import membership

    assert Settings(_env_file=None, channel_username="qubit_10").channel_username == "@qubit_10"
    assert Settings(_env_file=None, channel_username="https://t.me/qubit_10").channel_username == "@qubit_10"
    assert Settings(_env_file=None, channel_username="-10012345").channel_username == "-10012345"

    bot = AsyncMock()
    bot.get_chat_member.return_value = SimpleNamespace(status=ChatMemberStatus.MEMBER, is_member=True)
    assert await membership.is_member(bot, 111) is True

    # Immediately after leaving, next check must return False (no stale cache)
    bot.get_chat_member.return_value = SimpleNamespace(status=ChatMemberStatus.LEFT, is_member=False)
    assert await membership.is_member(bot, 111) is False

    # API error (e.g. bad channel / bot not admin) must fail CLOSED (False), never open
    bot.get_chat_member.side_effect = RuntimeError("Bad Request: chat not found")
    assert await membership.is_member(bot, 111) is False
