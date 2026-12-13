import base64
import os
from collections.abc import AsyncIterator

import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text

import orbit.access.models
import orbit.ai.models
import orbit.datastore.models
import orbit.deployments.models
import orbit.execution.models
import orbit.ops.models
import orbit.organizations.models
import orbit.workflows.models  # noqa: F401  (register every table in Base.metadata)
from orbit.core.config import Settings, get_settings
from orbit.core.db import Base
from orbit.execution.worker import Worker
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
def settings(migrated_database: str) -> Settings:
    engine = create_engine(migrated_database)
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    engine.dispose()
    return Settings(
        environment="test",
        database_url=migrated_database,
        log_json=False,
        http_allow_private=True,  # the tests' HTTP server listens on 127.0.0.1
        worker_lease_s=5,
        secret_key=base64.b64encode(os.urandom(32)).decode(),
    )


@pytest.fixture
async def worker(settings: Settings) -> AsyncIterator[Worker]:
    w = Worker(settings, worker_id="test-worker")
    yield w
    await w.close()


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c
