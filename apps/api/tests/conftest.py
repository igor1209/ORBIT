import os
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text

from orbit.core.config import Settings, get_settings
from orbit.main import create_app

TEST_DB_URL = os.environ.get("ORBIT_TEST_DATABASE_URL")
API_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session")
def database_url() -> str:
    if not TEST_DB_URL:
        pytest.fail("ORBIT_TEST_DATABASE_URL must point to a disposable PostgreSQL database")
    return TEST_DB_URL


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """Rebuild the schema from migrations, proving they apply on an empty database."""
    engine = create_engine(database_url)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    engine.dispose()
    os.environ["ORBIT_DATABASE_URL"] = database_url
    get_settings.cache_clear()
    command.upgrade(Config(os.path.join(API_DIR, "alembic.ini")), "head")
    return database_url


@pytest.fixture
async def client(migrated_database: str) -> AsyncIterator[AsyncClient]:
    engine = create_engine(migrated_database)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE organizations, workflows, workflow_versions CASCADE"))
    engine.dispose()
    settings = Settings(environment="test", database_url=migrated_database, log_json=False)
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c
