from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(
    settings.DB_URL,
    echo=False,
    pool_pre_ping=True,
    pool_recycle=1800,
)
async_session = async_sessionmaker(engine, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "connect")
def _set_db_timezone(dbapi_connection, connection_record):
    """Ensure all timestamps are stored in Beijing time (UTC+8)."""
    cursor = dbapi_connection.cursor()
    cursor.execute("SET timezone = 'Asia/Shanghai'")
    cursor.close()


class Base(DeclarativeBase):
    pass
