from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Setting
from bot.db.seed import DEFAULTS
from bot.utils import parse_usd_cents


async def get(session: AsyncSession, key: str) -> str:
    row = await session.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS.get(key, "")


async def get_localized(session: AsyncSession, base_key: str, lang: str = "fa") -> str:
    if lang == "en":
        en_val = await get(session, f"{base_key}_en")
        if en_val and en_val.strip():
            return en_val
    return await get(session, base_key)


async def get_int(session: AsyncSession, key: str) -> int:
    try:
        return int(float(await get(session, key) or 0))
    except ValueError:
        return int(DEFAULTS.get(key, "0") or 0)


async def get_usd_cents(session: AsyncSession, key: str) -> int:
    val = await get(session, key)
    cents = parse_usd_cents(val)
    if cents is not None:
        return cents
    return parse_usd_cents(DEFAULTS.get(key, "0")) or 0


async def set_(session: AsyncSession, key: str, value: str) -> None:
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value
    await session.flush()
