"""意向单：价格快照、跳过品类、幂等、支付与权限。"""

from __future__ import annotations

from fastapi.testclient import TestClient

DEFAULT_IDS = ["S001", "S002", "S005"]


def _create(client, supply_ids=None, skipped=None):
    return client.post(
        "/api/v1/connections",
        json={
            "demandId": "D001",
            "supplyIds": supply_ids or DEFAULT_IDS,
            "skippedCategories": skipped or [],
        },
    )


def test_create_connection_with_snapshot_and_skips(buyer):
    response = _create(buyer, skipped=["电源", "显卡"])
    body = response.json()
    assert body["code"] == 0
    data = body["data"]

    assert data["demandId"] == "D001"
    assert data["buyerId"] == "jia"
    assert data["supplyIds"] == DEFAULT_IDS
    assert data["skippedCategories"] == ["电源", "显卡"]
    assert data["status"] == "connected"
    assert data["totalAmount"] == 52000  # 100 * (150 + 280 + 90)
    assert data["paidAt"] is None and data["txnNo"] is None
    assert len(data["items"]) == 3

    first = data["items"][0]
    assert first["supplyId"] == "S001"
    assert first["supplierId"] == "a"
    assert first["category"] == "主板"
    assert first["unitPrice"] == 150
    assert first["quantity"] == 100
    assert first["subtotal"] == 15000


def test_connection_is_idempotent(buyer):
    first = _create(buyer).json()["data"]
    second = _create(buyer).json()["data"]
    assert first["id"] == second["id"]

    listed = buyer.get("/api/v1/connections").json()["data"]
    assert len(listed) == 1


def test_connection_requires_existing_supplies(buyer):
    body = _create(buyer, supply_ids=["S001", "S999"]).json()
    assert body["code"] == 40401
    assert "S999" in body["message"]

    empty = buyer.post(
        "/api/v1/connections",
        json={"demandId": "D001", "supplyIds": []},
    ).json()
    assert empty["code"] == 40001


def test_connection_requires_demand_owner(login_as):
    buyer = login_as("jia")
    stranger = TestClient(buyer.app)
    registered = stranger.post(
        "/api/v1/auth/register",
        json={"account": "buyer3", "password": "secret123", "role": "buyer"},
    )
    assert registered.json()["code"] == 0

    body = _create(stranger).json()
    assert body["code"] == 40301


def test_supplier_only_sees_related_connections(login_as, buyer):
    connection = _create(buyer).json()["data"]

    supplier_a = login_as("a")
    mine = supplier_a.get("/api/v1/connections").json()["data"]
    assert [item["id"] for item in mine] == [connection["id"]]

    supplier_c = login_as("c")
    assert supplier_c.get("/api/v1/connections").json()["data"] == []


def test_get_connection_permissions(login_as, buyer):
    connection = _create(buyer).json()["data"]
    supplier_a = login_as("a")
    assert supplier_a.get(f"/api/v1/connections/{connection['id']}").json()["code"] == 0

    supplier_c = login_as("c")
    assert supplier_c.get(f"/api/v1/connections/{connection['id']}").json()["code"] == 40301
    assert buyer.get("/api/v1/connections/C999999").json()["code"] == 40401


def test_pay_flow(buyer, login_as):
    connection = _create(buyer).json()["data"]
    paid = buyer.post(
        f"/api/v1/connections/{connection['id']}/pay", json={"method": "微信支付"}
    ).json()
    assert paid["code"] == 0
    data = paid["data"]
    assert data["status"] == "paid"
    assert data["paymentMethod"] == "微信支付"
    assert data["txnNo"].startswith("PAY")
    assert data["paidAt"] is not None

    duplicate = buyer.post(
        f"/api/v1/connections/{connection['id']}/pay", json={"method": "支付宝"}
    ).json()
    assert duplicate["code"] == 40902

    supplier_a = login_as("a")
    forbidden = supplier_a.post(
        f"/api/v1/connections/{connection['id']}/pay", json={"method": "支付宝"}
    ).json()
    assert forbidden["code"] == 40301


def test_price_snapshot_survives_supply_price_change(login_as, buyer):
    connection = _create(buyer).json()["data"]

    supplier_a = login_as("a")
    updated = supplier_a.put("/api/v1/supplies/S001", json={"price": 999})
    assert updated.json()["code"] == 0

    detail = buyer.get(f"/api/v1/connections/{connection['id']}").json()["data"]
    assert detail["totalAmount"] == 52000
    assert detail["items"][0]["unitPrice"] == 150


def test_anonymous_cannot_create_connection(client):
    body = _create(client).json()
    assert body["code"] == 40101


def test_split_snapshot_and_allocation_identity(buyer):
    def split(a, b):
        return buyer.post("/api/v1/connections", json={
            "demandId": "D001", "supplyIds": ["S003", "S008"],
            "quantities": {"S003": a, "S008": b},
        }).json()

    first = split(60, 40)["data"]
    assert first["totalAmount"] == 38400
    assert [x["quantity"] for x in first["items"]] == [60, 40]
    assert split(60, 40)["data"]["id"] == first["id"]
    assert split(40, 60)["data"]["id"] != first["id"]
    for a, b in [(60, 39), (10, 90), (95, 5), (True, 99), (60.5, 39.5)]:
        assert split(a, b)["code"] == 40001
    missing = buyer.post("/api/v1/connections", json={
        "demandId": "D001", "supplyIds": ["S003", "S008"], "quantities": {"S003": 100},
    }).json()
    assert missing["code"] == 40001


def test_order_confirms_displayed_unit_prices(buyer, login_as):
    payload = {"demandId": "D001", "supplyIds": ["S003"], "quantities": {"S003": 100},
               "unitPrices": {"S003": 320}}
    first = buyer.post("/api/v1/connections", json=payload).json()["data"]
    assert login_as("c").put("/api/v1/supplies/S003", json={"price": 300}).json()["code"] == 0
    payload["unitPrices"]["S003"] = 310
    assert buyer.post("/api/v1/connections", json=payload).json()["code"] == 40902
    payload["unitPrices"]["S003"] = 300
    second = buyer.post("/api/v1/connections", json=payload).json()["data"]
    assert first["id"] != second["id"]
    assert second["totalAmount"] == 30000
