from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Discount
from bot.i18n import t


def amount_for(discount: Discount, subtotal: int) -> int:
    if discount.kind == "percent":
        value = subtotal * min(max(discount.value, 0), 100) // 100
    else:
        value = discount.value
    return max(0, min(value, subtotal))


async def validate(
    session: AsyncSession,
    code: str,
    product_id: int,
    subtotal: int,
    currency: str = "TMN",
    lang: str = "fa",
) -> tuple[Discount | None, int, str]:
    """Returns (discount, amount, error_message)."""
    d = await session.scalar(select(Discount).where(func.lower(Discount.code) == code.strip().lower()))
    if d is None or not d.is_active:
        return None, 0, t("disc_invalid", lang)
    if d.expires_at and d.expires_at < datetime.utcnow():
        return None, 0, t("disc_expired", lang)
    if d.max_uses is not None and d.used_count >= d.max_uses:
        return None, 0, t("disc_exhausted", lang)
    if d.product_id is not None and d.product_id != product_id:
        return None, 0, t("disc_wrong_product", lang)
    if d.kind == "fixed" and (d.currency or "TMN") != currency:
        return None, 0, t("disc_wrong_currency", lang)
    return d, amount_for(d, subtotal), ""
