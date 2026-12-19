from datetime import datetime, timedelta

import pytest

from bot.db.models import Discount, OrderStatus, Transaction
from bot.services import discounts, orders, wallet
from bot.utils import fmt_remaining, parse_int
from sqlalchemy import select


def test_split_gift_first_then_cash_then_card():
    s = orders.compute_split(100, cash_balance=50, gift_balance=30, gift_allowed=True)
    assert (s.gift, s.cash, s.card) == (30, 50, 20)


def test_split_gift_not_allowed():
    s = orders.compute_split(100, cash_balance=50, gift_balance=30, gift_allowed=False)
    assert (s.gift, s.cash, s.card) == (0, 50, 50)


def test_split_wallet_covers_all():
    s = orders.compute_split(100, cash_balance=500, gift_balance=60, gift_allowed=True)
    assert (s.gift, s.cash, s.card) == (60, 40, 0)


def test_discount_amounts():
    assert discounts.amount_for(Discount(kind="percent", value=20), 1000) == 200
    assert discounts.amount_for(Discount(kind="fixed", value=5000), 1000) == 1000


async def test_negative_balance_rejected(session, make_user):
    u = await make_user(1, cash=10)
    with pytest.raises(wallet.InsufficientFunds):
        await wallet.change(session, u, "cash", -20, "purchase")
    assert u.cash_balance == 10


async def test_full_wallet_payment_goes_to_delivery(session, make_user, make_product):
    u = await make_user(1, cash=200_000)
    p = await make_product(price=100_000)
    o = await orders.create_draft(session, u, p, 2)
    await orders.pay(session, u, o, p.gift_allowed)
    assert o.status == OrderStatus.AWAITING_DELIVERY
    assert u.cash_balance == 0 and o.card_due == 0
    txs = (await session.scalars(select(Transaction))).all()
    assert sum(t.amount for t in txs) == -200_000


async def test_mixed_payment_reject_refunds(session, make_user, make_product):
    u = await make_user(1, cash=50_000, gift=30_000)
    p = await make_product(price=100_000)
    o = await orders.create_draft(session, u, p, 1)
    await orders.pay(session, u, o, True)
    assert o.status == OrderStatus.AWAITING_RECEIPT
    assert (o.paid_gift, o.paid_cash, o.card_due) == (30_000, 50_000, 20_000)
    assert u.cash_balance == 0 and u.gift_balance == 0
    await orders.submit_receipt(session, o, "file")
    await orders.reject(session, o, "fake")
    assert o.status == OrderStatus.REJECTED
    assert u.cash_balance == 50_000 and u.gift_balance == 30_000


async def test_pay_twice_rejected(session, make_user, make_product):
    u = await make_user(1, cash=500_000)
    p = await make_product()
    o = await orders.create_draft(session, u, p, 1)
    await orders.pay(session, u, o, True)
    with pytest.raises(orders.OrderStateError):
        await orders.pay(session, u, o, True)


async def test_deliver_creates_subscriptions(session, make_user, make_product):
    u = await make_user(1, cash=500_000)
    p = await make_product(days=30)
    o = await orders.create_draft(session, u, p, 2)
    await orders.pay(session, u, o, True)
    with pytest.raises(orders.OrderStateError):
        await orders.deliver(session, o)
    await orders.start_processing(session, o)
    with pytest.raises(orders.OrderStateError):
        await orders.deliver(session, o)
    await orders.finish_processing(session, o)
    now = datetime(2026, 1, 1)
    subs = await orders.deliver(session, o, now=now)
    assert len(subs) == 2
    assert all(s.expires_at == now + timedelta(days=30) for s in subs)
    assert o.status == OrderStatus.DELIVERED


async def test_lifetime_product(session, make_user, make_product):
    u = await make_user(1, cash=500_000)
    p = await make_product(days=None)
    o = await orders.create_draft(session, u, p, 1)
    await orders.pay(session, u, o, True)
    await orders.start_processing(session, o)
    await orders.finish_processing(session, o)
    subs = await orders.deliver(session, o)
    assert subs[0].expires_at is None


async def test_renewal_extends_existing(session, make_user, make_product):
    u = await make_user(1, cash=500_000)
    p = await make_product(days=30)
    o = await orders.create_draft(session, u, p, 1)
    await orders.pay(session, u, o, True)
    await orders.start_processing(session, o)
    await orders.finish_processing(session, o)
    now = datetime(2026, 1, 1)
    sub = (await orders.deliver(session, o, now=now))[0]
    o2 = await orders.create_draft(session, u, p, 1, renew_of=sub.id)
    await orders.pay(session, u, o2, True)
    await orders.start_processing(session, o2)
    await orders.finish_processing(session, o2)
    subs = await orders.deliver(session, o2, now=now + timedelta(days=10))
    assert subs[0].id == sub.id
    assert sub.expires_at == now + timedelta(days=60)


async def test_cancel_awaiting_receipt_refunds(session, make_user, make_product):
    u = await make_user(1, cash=40_000)
    p = await make_product(price=100_000)
    o = await orders.create_draft(session, u, p, 1)
    await orders.pay(session, u, o, True)
    await orders.cancel(session, o, OrderStatus.EXPIRED)
    assert u.cash_balance == 40_000 and o.status == OrderStatus.EXPIRED


def test_remaining_format():
    now = datetime(2026, 1, 1)
    assert "12 روز و 5 ساعت" in fmt_remaining(now + timedelta(days=12, hours=5, minutes=1), now)
    assert "منقضی" in fmt_remaining(now - timedelta(seconds=1), now)
    assert "دائمی" in fmt_remaining(None, now)


def test_parse_int_persian():
    assert parse_int("۱۲۰,۰۰۰") == 120000
    assert parse_int("-۵۰۰") == -500
    assert parse_int("abc") is None
