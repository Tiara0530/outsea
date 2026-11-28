"""pytest 公共夹具：每个用例独立 SQLite 文件 + 独立应用实例。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.seed import seed

DEMO_PASSWORD = "123456"


@pytest.fixture()
def settings(tmp_path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        jwt_secret="test-secret-0123456789abcdef-0123456789",
        environment="test",
        seed_on_startup=False,
        static_dir=str(tmp_path / "no-static"),
        cors_origins=[],
    )


@pytest.fixture()
def app(settings):
    application = create_app(settings)
    with application.state.db.session() as session:
        seed(session, force=True)
    yield application
    application.state.db.dispose()


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def login_as(app):
    """按账号登录并返回带 Cookie 的 TestClient。"""

    clients: list[TestClient] = []

    def _login(account: str = "jia", password: str = DEMO_PASSWORD) -> TestClient:
        test_client = TestClient(app)
        response = test_client.post(
            "/api/v1/auth/login", json={"account": account, "password": password}
        )
        assert response.status_code == 200, response.text
        assert response.json()["code"] == 0, response.text
        clients.append(test_client)
        return test_client

    yield _login

    for test_client in clients:
        test_client.close()


@pytest.fixture()
def buyer(login_as):
    return login_as("jia")


@pytest.fixture()
def supplier_a(login_as):
    return login_as("a")
