"""健康检查、响应外壳与鉴权行为。"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

REQUEST_ID_RE = re.compile(r"^[0-9a-f]{8}$")


def test_health_envelope_and_dependencies(buyer):
    response = buyer.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"code", "message", "requestId", "data"}
    assert body["code"] == 0
    assert REQUEST_ID_RE.match(body["requestId"])
    data = body["data"]
    assert data["status"] == "up"
    assert data["demands"] == 1
    assert data["supplies"] == 10
    assert data["users"] == 12
    assert data["dependencies"]["database"] == "up"
    # 每次请求的 requestId 都不同
    other = buyer.get("/api/v1/health").json()["requestId"]
    assert other != body["requestId"]


def test_health_is_public(client):
    response = client.get("/api/v1/health")
    assert response.json()["code"] == 0


def test_login_sets_httponly_cookie_and_me_works(login_as):
    client = login_as("jia")
    set_cookie = client.post(
        "/api/v1/auth/login", json={"account": "jia", "password": "123456"}
    ).headers.get("set-cookie", "")
    assert "outsea_token=" in set_cookie
    assert "HttpOnly" in set_cookie

    me = client.get("/api/v1/auth/me")
    body = me.json()
    assert body["code"] == 0
    assert body["data"]["id"] == "jia"
    assert body["data"]["role"] == "buyer"
    assert "password" not in str(body["data"])


def test_login_rejects_wrong_password(client):
    response = client.post(
        "/api/v1/auth/login", json={"account": "jia", "password": "bad-password"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 40101
    assert body["data"] is None


def test_me_requires_login(client):
    response = client.get("/api/v1/auth/me")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 40101


def test_logout_clears_session(login_as):
    client = login_as("jia")
    response = client.post("/api/v1/auth/logout")
    assert response.json()["code"] == 0
    assert client.get("/api/v1/auth/me").json()["code"] == 40101


def test_bearer_token_is_accepted(login_as):
    client = login_as("jia")
    token = client.cookies.get("outsea_token")
    assert token

    fresh = TestClient(client.app)
    response = fresh.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.json()["code"] == 0
    assert response.json()["data"]["id"] == "jia"


def test_register_new_account_and_duplicate_conflict(client):
    payload = {
        "account": "buyer2",
        "password": "secret123",
        "name": "测试买家",
        "role": "buyer",
    }
    created = client.post("/api/v1/auth/register", json=payload)
    body = created.json()
    assert body["code"] == 0
    assert body["data"]["id"] == "buyer2"
    assert body["data"]["role"] == "buyer"

    duplicate = client.post("/api/v1/auth/register", json=payload)
    assert duplicate.json()["code"] == 40901

    me = client.get("/api/v1/auth/me")
    assert me.json()["data"]["id"] == "buyer2"


def test_register_validates_password_length(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"account": "shortpw", "password": "123", "role": "buyer"},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 40001


def test_unknown_route_returns_40401(client):
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 200
    assert response.json()["code"] == 40401


def test_role_guard(login_as):
    supplier = login_as("a")
    response = supplier.post("/api/v1/demands", json={"components": {"主板": "ATX"}})
    assert response.json()["code"] == 40301

    buyer = login_as("jia")
    response = buyer.post(
        "/api/v1/supplies", json={"category": "主板", "specs": "ATX B760"}
    )
    assert response.json()["code"] == 40301


def test_custom_settings_are_isolated(tmp_path):
    custom = Settings(
        database_url=f"sqlite:///{(tmp_path / 'empty.db').as_posix()}",
        jwt_secret="other",
        seed_on_startup=False,
        static_dir=str(tmp_path / "none"),
        cors_origins=[],
    )
    application = create_app(custom)
    with TestClient(application) as client:
        response = client.post(
            "/api/v1/auth/login", json={"account": "jia", "password": "123456"}
        )
        assert response.json()["code"] == 40101  # 未播种，账号不存在
    application.state.db.dispose()
