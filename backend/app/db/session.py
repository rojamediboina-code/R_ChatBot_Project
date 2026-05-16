from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    poolclass=NullPool,
    connect_args={"statement_cache_size": 0},
)
SessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


async def get_db_session() -> AsyncSession:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    import app.models.image_asset  # noqa: F401
    import app.models.message  # noqa: F401
    import app.models.research_session  # noqa: F401
    import app.models.research_update  # noqa: F401
    import app.models.thread_attachment  # noqa: F401
    import app.models.thread  # noqa: F401
    import app.models.user  # noqa: F401
    from app.db.base import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
