import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.db.models import Base, User
from app.services.user import UserService


@pytest_asyncio.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


@pytest_asyncio.fixture
async def user(session: AsyncSession) -> User:
    user, _ = await UserService.get_or_create(
        session,
        telegram_id=123456,
        username="testuser",
        first_name="Test",
        source="src_direct",
    )
    await session.commit()
    return user


@pytest.fixture
def settings() -> Settings:
    return Settings(
        bot_token="000000000:TEST",
        database_url="sqlite+aiosqlite:///:memory:",
        practicum_price=3900,
        discount_max=400,
        price_floor=3500,
    )
