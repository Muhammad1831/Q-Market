from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Setting
from bot.db.seed import DEFAULTS


async def get(session: AsyncSession, key: str) -> str:
    row = await session.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS.get(key, "")


async def get_int(session: AsyncSession, key: str) -> int:
    try:
        return int(float(await get(session, key) or 0))
    except ValueError:
        return int(DEFAULTS.get(key, "0") or 0)


async def set_(session: AsyncSession, key: str, value: str) -> None:
    row = await session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value
    await session.flush()
