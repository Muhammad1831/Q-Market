from dataclasses import dataclass
from datetime import datetime, timedelta
import json

from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Discount, Order, OrderStatus, Product, Subscription, User
from bot.services import referral, wallet


class OrderStateError(Exception):
    pass


class PriceUnavailableError(Exception):
    pass


@dataclass
class Split:
    gift: int
    cash: int
    card: int


def resolve_product_unit_price(product: Product, currency: str, usdt_rate: int = 0) -> int | None:
    """Return unit price in Toman (for TMN) or USD cents (for USD)."""
    if currency != "USD":
        return product.price
    if product.price_usd_cents is not None and product.price_usd_cents > 0:
        return product.price_usd_cents
    if product.price <= 0:
        return 0
    if usdt_rate <= 0:
        return None
    return max(1, round(product.price * 100 / usdt_rate))


def compute_split(payable: int, cash_balance: int, gift_balance: int, gift_allowed: bool) -> Split:
    """Gift balance first (only on allowed products), then cash, remainder by card/USDT."""
    payable = max(payable, 0)
    use_gift = min(max(gift_balance, 0), payable) if gift_allowed else 0
    use_cash = min(max(cash_balance, 0), payable - use_gift)
    return Split(gift=use_gift, cash=use_cash, card=payable - use_gift - use_cash)


async def create_draft(
    session: AsyncSession,
    user: User,
    product: Product,
    qty: int,
    renew_of: int | None = None,
    currency: str | None = None,
    usdt_rate: int = 0,
) -> Order:
    lang = "en" if (user.lang == "en" or currency == "USD") else "fa"
    curr = currency or ("USD" if lang == "en" else "TMN")
    unit_price = resolve_product_unit_price(product, curr, usdt_rate)
    if unit_price is None:
        raise PriceUnavailableError("USDT rate is not set and product has no explicit USD price")

    order = Order(
        user_id=user.id,
        product_id=product.id,
        product_title=product.t_title(lang),
        currency=curr,
        quantity=qty,
        unit_price=unit_price,
        duration_days=product.duration_days,
        input_prompt=product.t_input_prompt(lang).strip(),
        renew_of=renew_of,
        status=OrderStatus.DRAFT,
    )
    session.add(order)
    await session.flush()
    return order


async def pay(session: AsyncSession, user: User, order: Order, gift_allowed: bool) -> Order:
    """Reserve wallet money. If fully covered -> awaiting_info/awaiting_delivery, else awaiting_receipt."""
    if order.status != OrderStatus.DRAFT:
        raise OrderStateError(order.status)
    eligible, _, _ = await referral.gift_eligibility(session, user.id)
    cash_bal, gift_bal = wallet.user_balances(user, order.currency)
    cash_w, _ = wallet.wallet_keys(order.currency)
    split = compute_split(order.payable, cash_bal, gift_bal, gift_allowed and eligible)
    ref = f"order:{order.id}"
    await wallet.spend_gift(session, user, split.gift, ref, currency=order.currency)
    await wallet.change(session, user, cash_w, -split.cash, "purchase", ref)
    order.paid_gift, order.paid_cash, order.card_due = split.gift, split.cash, split.card
    if order.discount_id:
        d = await session.get(Discount, order.discount_id)
        if d:
            d.used_count += 1
    if split.card == 0:
        order.status = OrderStatus.AWAITING_INFO if order.requires_input else OrderStatus.AWAITING_DELIVERY
        order.paid_at = datetime.utcnow()
    else:
        order.status = OrderStatus.AWAITING_RECEIPT
    await session.flush()
    return order


async def _refund(session: AsyncSession, order: Order) -> None:
    user = await session.get(User, order.user_id)
    ref = f"order:{order.id}"
    cash_w, _ = wallet.wallet_keys(order.currency)
    await wallet.refund_gift(session, user, order.paid_gift, ref, currency=order.currency)
    await wallet.change(session, user, cash_w, order.paid_cash, "refund", ref)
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


async def submit_receipt(
    session: AsyncSession,
    order: Order,
    file_id: str | None = None,
    receipt_text: str | None = None,
) -> None:
    if order.status != OrderStatus.AWAITING_RECEIPT:
        raise OrderStateError(order.status)
    if not file_id and not (receipt_text and receipt_text.strip()):
        raise ValueError("Either file_id or receipt_text is required")
    order.receipt_file_id = file_id
    order.receipt_text = receipt_text.strip() if receipt_text else None
    order.status = OrderStatus.AWAITING_APPROVAL
    await session.flush()


async def approve(session: AsyncSession, order: Order) -> None:
    if order.status != OrderStatus.AWAITING_APPROVAL:
        raise OrderStateError(order.status)
    order.status = OrderStatus.AWAITING_INFO if order.requires_input else OrderStatus.AWAITING_DELIVERY
    order.paid_at = datetime.utcnow()
    await session.flush()


async def add_customer_input(session: AsyncSession, order: Order, value: str) -> bool:
    """Append one buyer-submitted entry. Returns True when all `quantity` entries are collected."""
    if order.status != OrderStatus.AWAITING_INFO:
        raise OrderStateError(order.status)
    items = order.inputs_list
    items.append(value.strip())
    order.customer_inputs = json.dumps(items, ensure_ascii=False)
    completed = len(items) >= order.quantity
    if completed:
        order.status = OrderStatus.AWAITING_DELIVERY
    await session.flush()
    return completed


async def start_processing(session: AsyncSession, order: Order) -> None:
    """Move a paid (and info-complete) order to PROCESSING."""
    if order.status != OrderStatus.AWAITING_DELIVERY:
        raise OrderStateError(order.status)
    order.status = OrderStatus.PROCESSING
    await session.flush()


async def finish_processing(session: AsyncSession, order: Order) -> None:
    """Mark order processing complete so admin can deliver via reply."""
    if order.status != OrderStatus.PROCESSING:
        raise OrderStateError(order.status)
    order.status = OrderStatus.READY_TO_DELIVER
    await session.flush()


async def request_input_revision(session: AsyncSession, order: Order) -> None:
    """Clear previously submitted entries and move order back to awaiting_info."""
    if order.status not in (
        OrderStatus.AWAITING_DELIVERY,
        OrderStatus.PROCESSING,
        OrderStatus.READY_TO_DELIVER,
    ) or not order.requires_input:
        raise OrderStateError(order.status)
    order.customer_inputs = "[]"
    order.status = OrderStatus.AWAITING_INFO
    await session.flush()


async def fail_and_refund_to_wallet(session: AsyncSession, order: Order, reason: str) -> int:
    """Cancel an already-paid order that could not be processed and refund full payable to user's bot wallet."""
    if order.status not in (
        OrderStatus.AWAITING_INFO,
        OrderStatus.AWAITING_DELIVERY,
        OrderStatus.PROCESSING,
        OrderStatus.READY_TO_DELIVER,
    ):
        raise OrderStateError(order.status)
    user = await session.get(User, order.user_id)
    ref = f"order:{order.id}"
    cash_w, _ = wallet.wallet_keys(order.currency)
    cash_refund = order.paid_cash + order.card_due
    await wallet.refund_gift(session, user, order.paid_gift, ref, currency=order.currency)
    await wallet.change(session, user, cash_w, cash_refund, "refund", ref)
    if order.discount_id:
        d = await session.get(Discount, order.discount_id)
        if d and d.used_count > 0:
            d.used_count -= 1
    order.status = OrderStatus.CANCELLED
    order.reject_reason = reason
    await session.flush()
    return order.paid_gift + cash_refund


async def reject(session: AsyncSession, order: Order, reason: str) -> None:
    if order.status != OrderStatus.AWAITING_APPROVAL:
        raise OrderStateError(order.status)
    await _refund(session, order)
    order.status = OrderStatus.REJECTED
    order.reject_reason = reason
    await session.flush()


async def deliver(session: AsyncSession, order: Order, now: datetime | None = None) -> list[Subscription]:
    if order.status != OrderStatus.READY_TO_DELIVER:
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
