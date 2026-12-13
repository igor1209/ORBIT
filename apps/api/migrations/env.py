from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

# Import every model module so autogenerate sees the full metadata.
import orbit.access.models
import orbit.ai.models
import orbit.datastore.models
import orbit.deployments.models
import orbit.execution.models
import orbit.ops.models
import orbit.organizations.models
import orbit.workflows.models  # noqa: F401
from orbit.core.config import get_settings
from orbit.core.db import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def run_migrations_offline() -> None:
    context.configure(
        url=str(get_settings().database_url),
        target_metadata=Base.metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # psycopg 3 serves both sync (here) and async (application) from the same URL.
    engine = create_engine(str(get_settings().database_url))
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
