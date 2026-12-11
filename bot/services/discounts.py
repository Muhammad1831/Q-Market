from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Discount


def amount_for(discount: Discount, subtotal: int) -> int:
    if discount.kind == "percent":
        value = subtotal * min(max(discount.value, 0), 100) // 100
    else:
        value = discount.value
    return max(0, min(value, subtotal))


async def validate(session: AsyncSession, code: str, product_id: int, subtotal: int) -> tuple[Discount | None, int, str]:
    """Returns (discount, amount, error_message)."""
    d = await session.scalar(select(Discount).where(func.lower(Discount.code) == code.strip().lower()))
    if d is None or not d.is_active:
        return None, 0, "❌ کد تخفیف نامعتبر است."
    if d.expires_at and d.expires_at < datetime.utcnow():
        return None, 0, "❌ این کد تخفیف منقضی شده است."
    if d.max_uses is not None and d.used_count >= d.max_uses:
        return None, 0, "❌ ظرفیت استفاده از این کد تمام شده است."
    if d.product_id is not None and d.product_id != product_id:
        return None, 0, "❌ این کد تخفیف برای این محصول معتبر نیست."
    return d, amount_for(d, subtotal), ""
