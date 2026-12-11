"""USDT/Toman rate fetching with fallback sources and DB cache."""

import logging
from datetime import datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from bot.services import settings

log = logging.getLogger(__name__)

NOBITEX_URL = "https://api.nobitex.ir/market/stats"
WALLEX_URL = "https://api.wallex.ir/v1/markets"
HEADERS = {"User-Agent": "Mozilla/5.0 (QMarketBot)"}


def parse_nobitex(data: dict) -> int | None:
    """Nobitex returns prices in Rial."""
    try:
        latest = data["stats"]["usdt-rls"]["latest"]
        rial = float(latest)
        return int(rial // 10) if rial > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def parse_wallex(data: dict) -> int | None:
    """Wallex USDTTMN price is in Toman."""
    try:
        price = float(data["result"]["symbols"]["USDTTMN"]["stats"]["lastPrice"])
        return int(price) if price > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


async def fetch_rate(client: httpx.AsyncClient | None = None) -> tuple[int, str] | None:
    own = client is None
    client = client or httpx.AsyncClient(timeout=15, headers=HEADERS)
    try:
        sources = [
            ("nobitex", NOBITEX_URL, {"srcCurrency": "usdt", "dstCurrency": "rls"}, parse_nobitex),
            ("wallex", WALLEX_URL, None, parse_wallex),
        ]
        for name, url, params, parser in sources:
            try:
                r = await client.get(url, params=params)
                r.raise_for_status()
                rate = parser(r.json())
                if rate:
                    return rate, name
                log.warning("rate source %s returned unparsable data", name)
            except Exception as e:  # noqa: BLE001
                log.warning("rate source %s failed: %s", name, e)
        return None
    finally:
        if own:
            await client.aclose()


async def update_rate(session: AsyncSession) -> tuple[int, str] | None:
    result = await fetch_rate()
    if result:
        rate, source = result
        await save_rate(session, rate, source)
    return result


async def save_rate(session: AsyncSession, rate: int, source: str) -> None:
    await settings.set_(session, "usdt_rate", str(rate))
    await settings.set_(session, "usdt_rate_source", source)
    await settings.set_(session, "usdt_rate_updated_at", datetime.utcnow().isoformat(timespec="minutes"))


async def get_rate(session: AsyncSession) -> int:
    return await settings.get_int(session, "usdt_rate")
