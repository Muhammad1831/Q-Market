from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Transaction, User


class InsufficientFunds(Exception):
    pass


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
    attr = "cash_balance" if wallet == "cash" else "gift_balance"
    new_value = getattr(user, attr) + amount
    if new_value < 0 and not allow_negative:
        raise InsufficientFunds(f"{wallet} balance too low")
    setattr(user, attr, new_value)
    session.add(Transaction(user_id=user.id, kind=kind, wallet=wallet, amount=amount, ref=ref))
    await session.flush()


async def spend_gift(session: AsyncSession, user: User, amount: int, ref: str) -> None:
    from bot.services import referral

    if amount <= 0:
        return
    await change(session, user, "gift", -amount, "purchase", ref)
    await referral.consume(session, user.id, amount)


async def refund_gift(session: AsyncSession, user: User, amount: int, ref: str) -> None:
    from bot.services import referral

    if amount <= 0:
        return
    await change(session, user, "gift", amount, "refund", ref)
    await referral.unconsume(session, user.id, amount)
