from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import TopUp, User
from bot.services import wallet
from bot.services.orders import OrderStateError


async def create(session: AsyncSession, user: User, amount: int) -> TopUp:
    t = TopUp(user_id=user.id, amount=amount)
    session.add(t)
    await session.flush()
    return t


async def submit_receipt(session: AsyncSession, topup: TopUp, file_id: str) -> None:
    if topup.status != "awaiting_receipt":
        raise OrderStateError(topup.status)
    topup.receipt_file_id = file_id
    topup.status = "awaiting_approval"
    await session.flush()


async def approve(session: AsyncSession, topup: TopUp) -> None:
    if topup.status != "awaiting_approval":
        raise OrderStateError(topup.status)
    user = await session.get(User, topup.user_id)
    await wallet.change(session, user, "cash", topup.amount, "topup", f"topup:{topup.id}")
    topup.status = "approved"
    await session.flush()


async def reject(session: AsyncSession, topup: TopUp, reason: str) -> None:
    if topup.status != "awaiting_approval":
        raise OrderStateError(topup.status)
    topup.status = "rejected"
    topup.reject_reason = reason
    await session.flush()
