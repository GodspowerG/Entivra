from logging.config import fileConfig

from alembic import context

from backend.database import Base, engine
import backend.models

import os
from sqlalchemy import create_engine

target_metadata = Base.metadata
migration_url = engine.url.set(
    username=os.environ["MIGRATION_DB_USER"],
    password=os.environ["MIGRATION_DB_PASSWORD"],
    database=os.getenv(
        "MIGRATION_DB_NAME",
        engine.url.database
    )
)

migration_engine = create_engine(
    migration_url,
    pool_pre_ping=True
)
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=migration_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with migration_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()