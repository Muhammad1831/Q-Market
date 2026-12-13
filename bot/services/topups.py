from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import TopUp, User
from bot.services import wallet
from bot.services.orders import OrderStateError


async def create(session: AsyncSession, user: User, amount: int, currency: str = "TMN") -> TopUp:
    t = TopUp(user_id=user.id, amount=amount, currency=currency)
    session.add(t)
    await session.flush()
    return t


async def submit_receipt(
    session: AsyncSession,
    topup: TopUp,
    file_id: str | None = None,
    receipt_text: str | None = None,
) -> None:
    if topup.status != "awaiting_receipt":
        raise OrderStateError(topup.status)
    if not file_id and not (receipt_text and receipt_text.strip()):
        raise ValueError("Either file_id or receipt_text is required")
    topup.receipt_file_id = file_id
    topup.receipt_text = receipt_text.strip() if receipt_text else None
    topup.status = "awaiting_approval"
    await session.flush()


async def approve(session: AsyncSession, topup: TopUp) -> None:
    if topup.status != "awaiting_approval":
        raise OrderStateError(topup.status)
    user = await session.get(User, topup.user_id)
    cash_w, _ = wallet.wallet_keys(topup.currency)
    await wallet.change(session, user, cash_w, topup.amount, "topup", f"topup:{topup.id}")
    topup.status = "approved"
    await session.flush()


async def reject(session: AsyncSession, topup: TopUp, reason: str) -> None:
    if topup.status != "awaiting_approval":
        raise OrderStateError(topup.status)
    topup.status = "rejected"
    topup.reject_reason = reason
    await session.flush()
