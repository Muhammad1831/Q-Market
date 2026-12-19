import base64
import gzip
import logging
import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

log = logging.getLogger(__name__)
SQLITE_MAGIC = b"SQLite format 3\x00"


class Base(DeclarativeBase):
    pass


def maybe_seed_sqlite(db_path: Path, seed_b64: str | None = None) -> bool:
    """Bootstrap Persistent Volume with initial SQLite DB from SEED_DB_GZ_B64 once (tracked by .seeded marker)."""
    b64 = (seed_b64 if seed_b64 is not None else os.environ.get("SEED_DB_GZ_B64", "")).strip()
    if not b64:
        return False
    marker = db_path.with_name(db_path.name + ".seeded")
    if marker.exists() and db_path.exists() and db_path.stat().st_size > 0:
        return False
    raw = gzip.decompress(base64.b64decode(b64))
    if not raw.startswith(SQLITE_MAGIC):
        raise ValueError("SEED_DB_GZ_B64 does not contain a valid SQLite database")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm"):
        aux = db_path.with_name(db_path.name + suffix)
        if aux.exists():
            aux.unlink()
    tmp = db_path.with_name(db_path.name + ".seed_tmp")
    tmp.write_bytes(raw)
    tmp.replace(db_path)
    marker.write_text("1", encoding="ascii")
    log.info("Bootstrapped initial SQLite database at %s (%d bytes)", db_path, len(raw))
    return True


def make_engine(url: str) -> AsyncEngine:
    if url.startswith("sqlite") and ":///" in url:
        path = url.split(":///", 1)[1]
        if path and path != ":memory:":
            db_path = Path(path)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                maybe_seed_sqlite(db_path)
            except Exception as e:  # noqa: BLE001
                log.error("Failed to seed initial SQLite DB: %s", e)
    return create_async_engine(url, echo=False)


def make_sessionmaker(engine: AsyncEngine) -> async_sessionmaker:
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_all(engine: AsyncEngine) -> None:
    from bot.db import models  # noqa: F401  (register models)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if engine.dialect.name == "sqlite":
            await _migrate_sqlite(conn)


async def _migrate_sqlite(conn) -> None:
    """Idempotent column additions for existing SQLite databases."""
    migrations = [
        ("users", "lang", "VARCHAR(8) NOT NULL DEFAULT 'fa'"),
        ("users", "usd_cash_cents", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "usd_gift_cents", "INTEGER NOT NULL DEFAULT 0"),
        ("categories", "title_en", "VARCHAR(128) NOT NULL DEFAULT ''"),
        ("products", "title_en", "VARCHAR(128) NOT NULL DEFAULT ''"),
        ("products", "description_en", "TEXT NOT NULL DEFAULT ''"),
        ("products", "guide_en", "TEXT NOT NULL DEFAULT ''"),
        ("products", "price_usd_cents", "INTEGER"),
        ("products", "input_prompt", "TEXT NOT NULL DEFAULT ''"),
        ("products", "input_prompt_en", "TEXT NOT NULL DEFAULT ''"),
        ("faqs", "question_en", "VARCHAR(256) NOT NULL DEFAULT ''"),
        ("faqs", "answer_en", "TEXT NOT NULL DEFAULT ''"),
        ("discounts", "currency", "VARCHAR(8) NOT NULL DEFAULT 'TMN'"),
        ("orders", "currency", "VARCHAR(8) NOT NULL DEFAULT 'TMN'"),
        ("orders", "discount_code", "VARCHAR(64)"),
        ("orders", "input_prompt", "TEXT NOT NULL DEFAULT ''"),
        ("orders", "customer_inputs", "TEXT NOT NULL DEFAULT '[]'"),
        ("orders", "receipt_text", "TEXT"),
        ("topups", "currency", "VARCHAR(8) NOT NULL DEFAULT 'TMN'"),
        ("topups", "receipt_text", "TEXT"),
        ("referrals", "currency", "VARCHAR(8) NOT NULL DEFAULT 'TMN'"),
    ]
    for table, column, col_def in migrations:
        rows = (await conn.execute(text(f"PRAGMA table_info({table})"))).fetchall()
        existing = {r[1] for r in rows}
        if rows and column not in existing:
            await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}"))
