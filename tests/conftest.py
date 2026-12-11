import pytest

from bot.db.base import create_all, make_engine, make_sessionmaker
from bot.db.models import Category, Product, User


@pytest.fixture
async def session():
    engine = make_engine("sqlite+aiosqlite:///:memory:")
    await create_all(engine)
    sm = make_sessionmaker(engine)
    async with sm() as s:
        yield s
    await engine.dispose()


@pytest.fixture
async def make_user(session):
    async def _make(uid: int, cash: int = 0, gift: int = 0) -> User:
        u = User(id=uid, full_name=f"u{uid}", cash_balance=cash, gift_balance=gift)
        session.add(u)
        await session.flush()
        return u

    return _make


@pytest.fixture
async def make_product(session):
    async def _make(price: int = 100_000, days: int | None = 30, gift_allowed: bool = True) -> Product:
        c = Category(title="AI")
        session.add(c)
        await session.flush()
        p = Product(category_id=c.id, title="ChatGPT Plus", price=price, duration_days=days, gift_allowed=gift_allowed)
        session.add(p)
        await session.flush()
        return p

    return _make
