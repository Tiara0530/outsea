"""匹配推荐接口 + 引擎直测（保证算法与初始版一致）。"""

from __future__ import annotations

import data as demo_data
import matching


def test_match_for_owner(buyer):
    body = buyer.get("/api/v1/match/D001").json()
    assert body["code"] == 0
    result = body["data"]

    assert list(result["matches_by_category"]) == ["主板", "显卡", "CPU", "电源", "内存"]
    assert result["recommendedGroup"] == ["S001", "S002", "S003", "S004", "S005"]

    mainboard = result["matches_by_category"]["主板"]
    excluded = [item for item in mainboard if item["excluded"]]
    assert [item["supply"]["id"] for item in excluded] == ["S006"]
    assert excluded[0]["dimensions"]["compatibility"] == 0
    assert excluded[0]["score"] == 0

    cpu = result["matches_by_category"]["CPU"]
    assert [item["supply"]["id"] for item in cpu] == ["S003", "S008"]
    assert cpu[0]["dimensions"]["compatibility"] == 1


def test_match_denied_for_supplier(supplier_a):
    body = supplier_a.get("/api/v1/match/D001").json()
    assert body["code"] == 40301


def test_match_unknown_demand(buyer):
    assert buyer.get("/api/v1/match/D999999").json()["code"] == 40401


def test_match_requires_login(client):
    assert client.get("/api/v1/match/D001").json()["code"] == 40101


def test_rematch_picks_up_new_supply(supplier_a, buyer):
    created = supplier_a.post(
        "/api/v1/supplies",
        json={
            "category": "CPU",
            "specs": "i5-13600 LGA1700",
            "origin": "苏州",
            "price": 200,
            "moq": 10,
            "stock": 100,
            "leadTime": 9,
        },
    ).json()["data"]

    result = buyer.get("/api/v1/match/D001").json()["data"]
    cpu_ids = [item["supply"]["id"] for item in result["matches_by_category"]["CPU"] if not item["excluded"]]
    assert created["id"] in cpu_ids
    assert created["id"] in result["recommendedGroup"]


def test_engine_recommended_group_matches_contract():
    demand = demo_data.demo_demand()
    supplies = [dict(item) for item in demo_data.SUPPLIES]
    result = matching.match(demand, supplies)
    assert result["recommendedGroup"] == ["S001", "S002", "S003", "S004", "S005"]

    # 兼容但更贵的 S008 仍有分，但低于 S003
    cpu = result["matches_by_category"]["CPU"]
    assert cpu[0]["supply"]["id"] == "S003"
    assert cpu[1]["supply"]["id"] == "S008"
    assert 0 < cpu[1]["score"] < cpu[0]["score"]


def test_engine_scores_follow_weights():
    demand = demo_data.demo_demand()
    result = matching.match(demand, [dict(item) for item in demo_data.SUPPLIES])
    item = result["matches_by_category"]["主板"][0]
    dims = item["dimensions"]
    expected = round(
        0.45 * dims["cost"] + 0.20 * dims["profit"] + 0.35 * dims["efficiency"], 3
    )
    assert item["score"] == expected
    assert set(item["reasons"]) == {"规格匹配", "交期满足", "MOQ满足", "单价150"}
