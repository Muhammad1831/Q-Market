from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Discount, Order, OrderStatus, Product, Subscription, User
from bot.services import wallet


class OrderStateError(Exception):
    pass


@dataclass
class Split:
    gift: int
    cash: int
    card: int


def compute_split(payable: int, cash_balance: int, gift_balance: int, gift_allowed: bool) -> Split:
    """Gift balance first (only on allowed products), then cash, remainder by card."""
    payable = max(payable, 0)
    use_gift = min(max(gift_balance, 0), payable) if gift_allowed else 0
    use_cash = min(max(cash_balance, 0), payable - use_gift)
    return Split(gift=use_gift, cash=use_cash, card=payable - use_gift - use_cash)


async def create_draft(session: AsyncSession, user: User, product: Product, qty: int, renew_of: int | None = None) -> Order:
    order = Order(
        user_id=user.id,
        product_id=product.id,
        product_title=product.title,
        quantity=qty,
        unit_price=product.price,
        duration_days=product.duration_days,
        renew_of=renew_of,
        status=OrderStatus.DRAFT,
    )
    session.add(order)
    await session.flush()
    return order


async def pay(session: AsyncSession, user: User, order: Order, gift_allowed: bool) -> Order:
    """Reserve wallet money. If fully covered -> awaiting_delivery, else awaiting_receipt."""
    if order.status != OrderStatus.DRAFT:
        raise OrderStateError(order.status)
    split = compute_split(order.payable, user.cash_balance, user.gift_balance, gift_allowed)
    ref = f"order:{order.id}"
    await wallet.spend_gift(session, user, split.gift, ref)
    await wallet.change(session, user, "cash", -split.cash, "purchase", ref)
    order.paid_gift, order.paid_cash, order.card_due = split.gift, split.cash, split.card
    if order.discount_id:
        d = await session.get(Discount, order.discount_id)
        if d:
            d.used_count += 1
    if split.card == 0:
        order.status = OrderStatus.AWAITING_DELIVERY
        order.paid_at = datetime.utcnow()
    else:
        order.status = OrderStatus.AWAITING_RECEIPT
    await session.flush()
    return order


async def _refund(session: AsyncSession, order: Order) -> None:
    user = await session.get(User, order.user_id)
    ref = f"order:{order.id}"
    await wallet.refund_gift(session, user, order.paid_gift, ref)
    await wallet.change(session, user, "cash", order.paid_cash, "refund", ref)
    if order.discount_id:
        d = await session.get(Discount, order.discount_id)
        if d and d.used_count > 0:
            d.used_count -= 1


async def cancel(session: AsyncSession, order: Order, status: str = OrderStatus.CANCELLED) -> None:
    if order.status == OrderStatus.DRAFT:
        order.status = status
    elif order.status in (OrderStatus.AWAITING_RECEIPT, OrderStatus.AWAITING_APPROVAL):
        await _refund(session, order)
        order.status = status
    else:
        raise OrderStateError(order.status)
    await session.flush()


async def submit_receipt(session: AsyncSession, order: Order, file_id: str) -> None:
    if order.status != OrderStatus.AWAITING_RECEIPT:
        raise OrderStateError(order.status)
    order.receipt_file_id = file_id
    order.status = OrderStatus.AWAITING_APPROVAL
    await session.flush()


async def approve(session: AsyncSession, order: Order) -> None:
    if order.status != OrderStatus.AWAITING_APPROVAL:
        raise OrderStateError(order.status)
    order.status = OrderStatus.AWAITING_DELIVERY
    order.paid_at = datetime.utcnow()
    await session.flush()


async def reject(session: AsyncSession, order: Order, reason: str) -> None:
    if order.status != OrderStatus.AWAITING_APPROVAL:
        raise OrderStateError(order.status)
    await _refund(session, order)
    order.status = OrderStatus.REJECTED
    order.reject_reason = reason
    await session.flush()


async def deliver(session: AsyncSession, order: Order, now: datetime | None = None) -> list[Subscription]:
    if order.status != OrderStatus.AWAITING_DELIVERY:
        raise OrderStateError(order.status)
    now = now or datetime.utcnow()
    days = order.duration_days
    subs: list[Subscription] = []

    renewed = await session.get(Subscription, order.renew_of) if order.renew_of else None
    if renewed is not None and renewed.user_id == order.user_id and order.quantity == 1 and days:
        base = max(now, renewed.expires_at) if renewed.expires_at else now
        renewed.expires_at = base + timedelta(days=days)
        renewed.reminded_1d = renewed.reminded_3d = False
        subs.append(renewed)
    else:
        for _ in range(order.quantity):
            sub = Subscription(
                user_id=order.user_id,
                order_id=order.id,
                product_id=order.product_id,
                title=order.product_title,
                delivered_at=now,
                expires_at=(now + timedelta(days=days)) if days else None,
            )
            session.add(sub)
            subs.append(sub)
    order.status = OrderStatus.DELIVERED
    order.delivered_at = now
    await session.flush()
    return subs
