"""端到端冒烟脚本：对着已启动的后端跑完整演示主线。

用法：
    python main.py --host 127.0.0.1 --port 8000      # 另开一个终端
    python scripts/smoke.py [http://127.0.0.1:8000] [--skip-spa]

--skip-spa：跳过静态首页检查（CI 没有前端构建产物时使用）。
脚本自带断言，全部通过才会打印 SMOKE OK；任何一步失败都会抛错并以非 0 退出。
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

import httpx

DEFAULT_ROOT = "http://127.0.0.1:8000"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Outsea 端到端冒烟")
    parser.add_argument("base_url", nargs="?", default=DEFAULT_ROOT, help="服务根地址")
    parser.add_argument(
        "--skip-spa",
        action="store_true",
        help="跳过静态首页检查（CI 无前端构建产物时使用）",
    )
    return parser.parse_args(argv)


def call(client: httpx.Client, method: str, path: str, expect: int = 0, **kwargs):
    response = client.request(method, path, **kwargs)
    assert response.status_code == 200, f"{method} {path} -> HTTP {response.status_code}"
    body = response.json()
    assert set(body) == {"code", "message", "requestId", "data"}, f"非法响应外壳: {body}"
    assert body["code"] == expect, f"{method} {path} -> {body}"
    return body["data"]


def main() -> None:
    args = parse_args()
    root = args.base_url.rstrip("/")
    api_base = root + "/api/v1"

    # 0. 健康检查（+ 单容器部署时由 FastAPI 托管的静态首页）
    with httpx.Client(base_url=root, timeout=10) as guest:
        health = call(guest, "GET", "/api/v1/health")
        assert health["status"] == "up"
        assert health["dependencies"]["database"] == "up"
        if not args.skip_spa:
            homepage = guest.get("/")
            assert homepage.status_code == 200 and "Outsea" in homepage.text, "SPA 首页未托管"
        unauthorized = guest.get("/api/v1/demands").json()
        assert unauthorized["code"] == 40101, "未登录访问应返回 40101"

    deadline = (date.today() + timedelta(days=30)).isoformat()
    with httpx.Client(base_url=api_base, timeout=10) as buyer:
        user = call(buyer, "POST", "/auth/login", json={"account": "jia", "password": "123456"})
        assert user["role"] == "buyer" and user["id"] == "jia"

        demand = call(
            buyer,
            "POST",
            "/demands",
            json={
                "product": "冒烟验证机",
                "components": {
                    "主板": "ATX",
                    "显卡": "RTX 4060",
                    "CPU": "LGA1700",
                    "电源": "750W",
                    "内存": "DDR5",
                },
                "quantity": 10,
                "deliveryAddress": "德国汉堡",
                "budget": 100000,
                "deadline": deadline,
            },
        )
        assert demand["buyerId"] == "jia"

        result = call(buyer, "GET", f"/match/{demand['id']}")
        assert len(result["matches_by_category"]) == 5
        assert result["recommendedGroup"], "推荐组不应为空"

        connection = call(
            buyer,
            "POST",
            "/connections",
            json={
                "demandId": demand["id"],
                "supplyIds": ["S001", "S002", "S005"],
                "skippedCategories": ["电源", "显卡"],
            },
        )
        assert connection["status"] == "connected"
        assert connection["totalAmount"] == 5200, connection
        assert len(connection["items"]) == 3

        repeated = call(
            buyer,
            "POST",
            "/connections",
            json={
                "demandId": demand["id"],
                "supplyIds": ["S001", "S002", "S005"],
                "skippedCategories": ["电源", "显卡"],
            },
        )
        assert repeated["id"] == connection["id"], "重复建单应幂等"

        paid = call(
            buyer,
            "POST",
            f"/connections/{connection['id']}/pay",
            json={"method": "微信支付"},
        )
        assert paid["status"] == "paid" and paid["txnNo"].startswith("PAY")

        duplicate_pay = buyer.post(
            f"/connections/{connection['id']}/pay", json={"method": "支付宝"}
        ).json()
        assert duplicate_pay["code"] == 40902, "重复支付应返回 40902"

        conversations = call(buyer, "GET", "/conversations")
        by_supplier = {item["supplierId"]: item for item in conversations}
        assert {"a", "b", "e"} <= set(by_supplier), by_supplier
        conversation = by_supplier["a"]
        text = f"冒烟消息 {date.today().isoformat()}"
        call(
            buyer,
            "POST",
            f"/conversations/{conversation['id']}/messages",
            json={"text": text},
        )

    with httpx.Client(base_url=api_base, timeout=10) as supplier:
        call(supplier, "POST", "/auth/login", json={"account": "a", "password": "123456"})
        received = call(supplier, "GET", "/connections")
        assert any(item["id"] == connection["id"] for item in received)

        page = call(supplier, "GET", f"/conversations/{conversation['id']}/messages")
        assert page["messages"][-1]["text"] == text
        mine = call(supplier, "GET", "/conversations")
        assert mine[0]["unreadCount"] >= 1, mine

        call(
            supplier,
            "POST",
            f"/conversations/{conversation['id']}/messages",
            json={"text": "可以提前到 8 天"},
        )
        call(supplier, "POST", f"/conversations/{conversation['id']}/read")

    with httpx.Client(base_url=api_base, timeout=10) as buyer_again:
        call(buyer_again, "POST", "/auth/login", json={"account": "jia", "password": "123456"})
        conversations = call(buyer_again, "GET", "/conversations")
        mine = next(item for item in conversations if item["id"] == conversation["id"])
        assert mine["unreadCount"] >= 1, mine
        call(buyer_again, "POST", f"/conversations/{conversation['id']}/read")
        conversations = call(buyer_again, "GET", "/conversations")
        mine = next(item for item in conversations if item["id"] == conversation["id"])
        assert mine["unreadCount"] == 0

        # 价格快照：供应商改价不影响已建意向单（测完还原价格，保证脚本可重复执行）
        supplier_client = httpx.Client(base_url=api_base, timeout=10)
        try:
            call(
                supplier_client,
                "POST",
                "/auth/login",
                json={"account": "a", "password": "123456"},
            )
            call(supplier_client, "PUT", "/supplies/S001", json={"price": 777})

            detail = call(buyer_again, "GET", f"/connections/{connection['id']}")
            assert detail["totalAmount"] == 5200, "价格快照被破坏"
            assert detail["items"][0]["unitPrice"] == 150
        finally:
            try:
                call(supplier_client, "PUT", "/supplies/S001", json={"price": 150})
            except Exception:  # 清理失败不掩盖主断言
                pass
            supplier_client.close()

    print("SMOKE OK")
    print(f"  demand={demand['id']} connection={connection['id']} total={detail['totalAmount']}")
    print(f"  conversations={len(conversations)} messages=2 payment={paid['txnNo']}")


if __name__ == "__main__":
    main()
