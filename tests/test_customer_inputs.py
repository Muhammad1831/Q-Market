import sqlite3
from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.db.models import Category, Order, OrderStatus, Product, User
from bot.jobs import job_expire_orders
from bot.services import notify, orders


async def _make_input_product(session, prompt: str = "ایمیل | رمز | 2FA", price: int = 100_000) -> Product:
    c = Category(title="Google")
    session.add(c)
    await session.flush()
    p = Product(category_id=c.id, title="Gemini Advanced", price=price, duration_days=30, input_prompt=prompt)
    session.add(p)
    await session.flush()
    return p


async def test_wallet_pay_with_input_prompt_collects_step_by_step(session, make_user):
    u = await make_user(101, cash=300_000)
    p = await _make_input_product(session)
    o = await orders.create_draft(session, u, p, qty=2)
    await orders.pay(session, u, o, gift_allowed=False)

    assert o.status == OrderStatus.AWAITING_INFO
    assert o.paid_at is not None

    # Cannot deliver before buyer submits both entries
    with pytest.raises(orders.OrderStateError):
        await orders.deliver(session, o)

    done = await orders.add_customer_input(session, o, "u1@gmail.com | pass1 | 111111")
    assert done is False
    assert o.status == OrderStatus.AWAITING_INFO
    assert o.inputs_list == ["u1@gmail.com | pass1 | 111111"]

    done = await orders.add_customer_input(session, o, "u2@gmail.com | pass2 | 222222")
    assert done is True
    assert o.status == OrderStatus.AWAITING_DELIVERY
    assert o.inputs_list == [
        "u1@gmail.com | pass1 | 111111",
        "u2@gmail.com | pass2 | 222222",
    ]

    caption = notify.order_caption(o, u)
    assert "u1@gmail.com | pass1 | 111111" in caption
    assert "u2@gmail.com | pass2 | 222222" in caption
    assert notify.delivery_kb(o) is not None


async def test_card_approve_and_revision_cycle(session, make_user):
    u = await make_user(102, cash=0)
    p = await _make_input_product(session)
    o = await orders.create_draft(session, u, p, qty=2)
    await orders.pay(session, u, o, gift_allowed=False)
    assert o.status == OrderStatus.AWAITING_RECEIPT

    await orders.submit_receipt(session, o, "receipt_photo_id")
    await orders.approve(session, o)
    assert o.status == OrderStatus.AWAITING_INFO

    await orders.add_customer_input(session, o, "wrong1")
    await orders.add_customer_input(session, o, "wrong2")
    assert o.status == OrderStatus.AWAITING_DELIVERY

    # Admin requests revision
    await orders.request_input_revision(session, o)
    assert o.status == OrderStatus.AWAITING_INFO
    assert o.inputs_list == []

    # Buyer re-submits corrected credentials
    assert await orders.add_customer_input(session, o, "ok1@gmail.com | p1 | 2fa1") is False
    assert await orders.add_customer_input(session, o, "ok2@gmail.com | p2 | 2fa2") is True
    assert o.status == OrderStatus.AWAITING_DELIVERY

    await orders.start_processing(session, o)
    assert o.status == OrderStatus.PROCESSING
    await orders.finish_processing(session, o)
    assert o.status == OrderStatus.READY_TO_DELIVER

    subs = await orders.deliver(session, o)
    assert len(subs) == 2
    assert o.status == OrderStatus.DELIVERED
    assert notify.delivery_kb(o) is None


async def test_paid_awaiting_info_order_never_expires():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_all(engine)
    sm = make_sessionmaker(engine)
    bot = AsyncMock()

    async with sm() as s:
        s.add(User(id=55, full_name="paid_buyer"))
        await s.flush()
        o = Order(
            user_id=55,
            product_id=1,
            product_title="Gemini",
            quantity=1,
            unit_price=100_000,
            input_prompt="email | pass | 2fa",
            status=OrderStatus.AWAITING_INFO,
            created_at=datetime.utcnow() - timedelta(hours=72),
            paid_at=datetime.utcnow() - timedelta(hours=71),
        )
        s.add(o)
        await s.commit()

    await job_expire_orders(sm, bot)

    async with sm() as s:
        refreshed = await s.get(Order, o.id)
        assert refreshed.status == OrderStatus.AWAITING_INFO

    await engine.dispose()


async def test_sqlite_auto_migration_preserves_existing_data(tmp_path):
    db_file = tmp_path / "legacy.db"
    # Simulate an existing pre-feature SQLite DB without input_prompt / customer_inputs
    con = sqlite3.connect(db_file)
    con.executescript(
        """
        CREATE TABLE categories (
            id INTEGER PRIMARY KEY,
            title VARCHAR(128) NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT 1
        );
        CREATE TABLE products (
            id INTEGER PRIMARY KEY,
            category_id INTEGER NOT NULL,
            title VARCHAR(128) NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            guide TEXT NOT NULL DEFAULT '',
            price INTEGER NOT NULL DEFAULT 0,
            duration_days INTEGER,
            gift_allowed BOOLEAN NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            user_id BIGINT NOT NULL,
            product_id INTEGER NOT NULL,
            product_title VARCHAR(128) NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,
            unit_price INTEGER NOT NULL,
            duration_days INTEGER,
            discount_id INTEGER,
            discount_amount INTEGER NOT NULL DEFAULT 0,
            paid_gift INTEGER NOT NULL DEFAULT 0,
            paid_cash INTEGER NOT NULL DEFAULT 0,
            card_due INTEGER NOT NULL DEFAULT 0,
            status VARCHAR(32) NOT NULL,
            receipt_file_id VARCHAR(256),
            reject_reason TEXT,
            renew_of INTEGER,
            created_at DATETIME NOT NULL,
            paid_at DATETIME,
            delivered_at DATETIME
        );
        INSERT INTO categories (id, title) VALUES (1, 'LegacyCat');
        INSERT INTO products (id, category_id, title, price) VALUES (1, 1, 'LegacyProd', 90000);
        INSERT INTO orders (id, user_id, product_id, product_title, quantity, unit_price, status, created_at)
        VALUES (1, 999, 1, 'LegacyProd', 1, 90000, 'delivered', '2026-01-01 00:00:00');
        """
    )
    con.commit()
    con.close()

    engine = make_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    await create_all(engine)
    sm = make_sessionmaker(engine)

    async with sm() as s:
        p = await s.get(Product, 1)
        o = await s.get(Order, 1)
        assert p.title == "LegacyProd" and p.input_prompt == ""
        assert o.product_title == "LegacyProd" and o.requires_input is False and o.inputs_list == []

    await engine.dispose()
