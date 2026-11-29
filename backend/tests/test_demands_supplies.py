"""需求 / 供给的鉴权、身份来源与 CRUD 行为。"""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_buyer_identity_comes_from_token(buyer):
    response = buyer.post(
        "/api/v1/demands",
        json={
            "buyerId": "spoofed",
            "product": "显示器",
            "components": {"面板": "27寸"},
            "quantity": 50,
            "deliveryAddress": "上海",
            "budget": 20000,
            "deadline": "2027-01-31",
        },
    )
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["buyerId"] == "jia"
    assert body["data"]["product"] == "显示器"
    demand_id = body["data"]["id"]
    assert demand_id.startswith("D")


def test_buyer_can_read_own_demand_and_update_it(buyer):
    created = buyer.post(
        "/api/v1/demands",
        json={"product": "主机", "components": {"主板": "ATX"}, "quantity": 10},
    ).json()["data"]
    demand_id = created["id"]

    detail = buyer.get(f"/api/v1/demands/{demand_id}")
    assert detail.json()["data"]["quantity"] == 10

    updated = buyer.put(f"/api/v1/demands/{demand_id}", json={"quantity": 20})
    assert updated.json()["data"]["quantity"] == 20

    missing = buyer.get("/api/v1/demands/D999999")
    assert missing.json()["code"] == 40401


def test_demands_are_isolated_between_buyers(login_as):
    jia = login_as("jia")
    assert len(jia.get("/api/v1/demands").json()["data"]) == 1

    stranger = TestClient(jia.app)
    registered = stranger.post(
        "/api/v1/auth/register",
        json={"account": "buyer2", "password": "secret123", "role": "buyer"},
    )
    assert registered.json()["code"] == 0

    assert stranger.get("/api/v1/demands").json()["data"] == []
    assert stranger.get("/api/v1/demands/D001").json()["code"] == 40301
    assert stranger.get("/api/v1/match/D001").json()["code"] == 40301


def test_supplier_cannot_publish_demand(supplier_a):
    response = supplier_a.post(
        "/api/v1/demands", json={"components": {"主板": "ATX"}}
    )
    assert response.json()["code"] == 40301


def test_supplier_identity_comes_from_token(supplier_a):
    response = supplier_a.post(
        "/api/v1/supplies",
        json={
            "supplierId": "spoofed",
            "category": "CPU",
            "specs": "i5-13600 LGA1700",
            "origin": "苏州",
            "price": 200,
            "moq": 10,
            "stock": 100,
            "leadTime": 9,
        },
    )
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["supplierId"] == "a"
    assert body["data"]["category"] == "CPU"


def test_supply_crud_and_ownership(supplier_a):
    created = supplier_a.post(
        "/api/v1/supplies",
        json={"category": "CPU", "specs": "i5-13600 LGA1700", "price": 200},
    ).json()["data"]
    supply_id = created["id"]

    updated = supplier_a.put(f"/api/v1/supplies/{supply_id}", json={"price": 199})
    assert updated.json()["data"]["price"] == 199

    deleted = supplier_a.delete(f"/api/v1/supplies/{supply_id}")
    assert deleted.json()["data"]["status"] == "inactive"

    # 默认列表只含在架供给
    ids = [item["id"] for item in supplier_a.get("/api/v1/supplies").json()["data"]]
    assert supply_id not in ids

    # mine=1 只看自己的在架供给
    mine = supplier_a.get("/api/v1/supplies", params={"mine": 1}).json()["data"]
    assert all(item["supplierId"] == "a" for item in mine)


def test_supply_update_by_non_owner_is_forbidden(login_as, supplier_a):
    other = login_as("b")
    response = other.put("/api/v1/supplies/S001", json={"price": 1})
    assert response.json()["code"] == 40301


def test_supply_validation(supplier_a):
    missing = supplier_a.post("/api/v1/supplies", json={"category": "CPU"})
    assert missing.json()["code"] == 40001

    negative = supplier_a.post(
        "/api/v1/supplies",
        json={"category": "CPU", "specs": "x", "price": -1},
    )
    assert negative.json()["code"] == 40001


def test_supply_pool_visible_to_all_logged_in_users(buyer):
    supplies = buyer.get("/api/v1/supplies").json()["data"]
    assert len(supplies) == 10
    assert {"id", "supplierId", "category", "specs", "origin", "price", "moq", "stock", "leadTime", "status"} <= set(
        supplies[0]
    )


def test_price_history_tracks_only_price_changes(buyer, supplier_a):
    url = "/api/v1/supplies/S001"
    def prices():
        return [p["price"] for p in buyer.get(url + "/prices").json()["data"]]

    assert prices() == [150]
    assert supplier_a.put(url, json={"price": 160.25}).json()["code"] == 0
    assert supplier_a.put(url, json={"price": 160.25, "stock": 250}).json()["code"] == 0
    assert supplier_a.put(url, json={"price": 150}).json()["code"] == 0
    assert prices() == [150, 160.25, 150]
