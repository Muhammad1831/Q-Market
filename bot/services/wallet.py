from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Transaction, User


class InsufficientFunds(Exception):
    pass


WALLET_ATTRS = {
    "cash": "cash_balance",
    "gift": "gift_balance",
    "usd_cash": "usd_cash_cents",
    "usd_gift": "usd_gift_cents",
}


def wallet_keys(currency: str) -> tuple[str, str]:
    """Return (cash_wallet_name, gift_wallet_name) for TMN or USD."""
    return ("usd_cash", "usd_gift") if currency == "USD" else ("cash", "gift")


def user_balances(user: User, currency: str) -> tuple[int, int]:
    """Return (cash_balance, gift_balance) in the requested currency."""
    if currency == "USD":
        return user.usd_cash_cents, user.usd_gift_cents
    return user.cash_balance, user.gift_balance


async def change(
    session: AsyncSession,
    user: User,
    wallet: str,
    amount: int,
    kind: str,
    ref: str = "",
    allow_negative: bool = False,
) -> None:
    """Atomically change a balance (within the caller's DB transaction) and log it."""
    if amount == 0:
        return
    attr = WALLET_ATTRS.get(wallet)
    if not attr:
        raise ValueError(f"Unknown wallet: {wallet}")
    new_value = getattr(user, attr) + amount
    if new_value < 0 and not allow_negative:
        raise InsufficientFunds(f"{wallet} balance too low")
    setattr(user, attr, new_value)
    session.add(Transaction(user_id=user.id, kind=kind, wallet=wallet, amount=amount, ref=ref))
    await session.flush()


async def spend_gift(session: AsyncSession, user: User, amount: int, ref: str, currency: str = "TMN") -> None:
    from bot.services import referral

    if amount <= 0:
        return
    _, gift_w = wallet_keys(currency)
    await change(session, user, gift_w, -amount, "purchase", ref)
    await referral.consume(session, user.id, amount, currency=currency)


async def refund_gift(session: AsyncSession, user: User, amount: int, ref: str, currency: str = "TMN") -> None:
    from bot.services import referral

    if amount <= 0:
        return
    _, gift_w = wallet_keys(currency)
    await change(session, user, gift_w, amount, "refund", ref)
    await referral.unconsume(session, user.id, amount, currency=currency)
