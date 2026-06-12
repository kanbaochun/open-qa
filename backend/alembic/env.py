import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

# Add backend directory to Python path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings
from app.models.annotation import Annotation, AnnotationTask  # noqa: F401
from app.models.base import Base

# Import all models so Base.metadata is complete
from app.models.chat import ConsultationMetric, Conversation, Message  # noqa: F401
from app.models.consult_page import ConsultPageConfig  # noqa: F401
from app.models.knowledge import Document, DocumentChunk, KnowledgeBase, KnowledgeFaq, KnowledgeFaqChunk  # noqa: F401
from app.models.quality import MessageQualityFeedback  # noqa: F401
from app.models.service_record import ServiceRecord  # noqa: F401
from app.models.skill import Skill  # noqa: F401
from app.models.sensitive_word import SensitiveWordSet  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", settings.DB_URL)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = create_async_engine(settings.DB_URL)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
