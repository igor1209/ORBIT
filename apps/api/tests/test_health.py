import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from orbit.core.config import Settings
from orbit.main import create_app


async def test_live(client: AsyncClient) -> None:
    r = await client.get("/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_ready_reports_database(client: AsyncClient) -> None:
    r = await client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["components"]["database"]["status"] == "ok"


async def test_ready_returns_503_when_database_unreachable() -> None:
    settings = Settings(
        environment="test",
        database_url="postgresql+psycopg://orbit@127.0.0.1:1/none",
        database_connect_timeout_s=1,
        log_json=False,
    )
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        r = await c.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["components"]["database"]["status"] == "error"


def test_refuses_to_start_in_production_without_auth() -> None:
    settings = Settings(environment="production", database_url="postgresql+psycopg://x@h/db")
    with pytest.raises(RuntimeError, match="Authentication is not implemented"):
        create_app(settings)


def test_app_imports_in_a_fresh_interpreter() -> None:
    """The test session imports modules in its own order; uvicorn starts from orbit.main."""
    import subprocess  # noqa: PLC0415
    import sys  # noqa: PLC0415

    for module in ("orbit.main", "orbit.execution.worker"):
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-c", f"import {module}"], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stderr
