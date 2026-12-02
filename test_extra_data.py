"""放到 backend/tests/，在 backend/ 下运行：python -m pytest -q"""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from app.engine import match
from app.extra_data import USERS, SUPPLIES, make_demands

def _s(id, sup, cat, specs, price, moq, lt):
    return {"id": id, "supplierId": sup, "category": cat, "specs": specs, "price": price,
            "moq": moq, "stock": 100, "leadTime": lt}

# 原有 D001 演示数据（按 03 文档与 --demo 输出还原）
OLD = [
    _s("S001", "a", "主板", "ATX B760", 150, 50, 10), _s("S006", "a2", "主板", "M-ATX B660", 120, 50, 18),
    _s("S002", "b", "显卡", "RTX 4060 8G", 280, 20, 8), _s("S007", "b2", "显卡", "RTX 4070 12G", 420, 20, 9),
    _s("S003", "c", "CPU", "LGA1700 i5-13400", 320, 10, 12), _s("S008", "c2", "CPU", "LGA1700 i9-13900", 480, 10, 10),
    _s("S004", "d", "电源", "750W 80Plus", 60, 100, 6), _s("S009", "d2", "电源", "650W 80Plus", 45, 200, 20),
    _s("S005", "e", "内存", "DDR5 32G", 90, 50, 7), _s("S010", "e2", "内存", "DDR4 32G", 70, 100, 25),
]
D001 = {"id": "D001", "quantity": 100, "budget": 50000,
        "deadline": (date.today() + timedelta(days=21)).isoformat(),
        "components": {"主板": "ATX", "显卡": "RTX 4060", "CPU": "LGA1700", "电源": "750W", "内存": "DDR5"}}
DEM = {d["id"]: d for d in make_demands()}


def test_schema():
    ids = [s["id"] for s in SUPPLIES]
    assert len(ids) == len(set(ids)) and not set(ids) & {s["id"] for s in OLD}
    accounts = {u["account"] for u in USERS}
    assert len(accounts) == len(USERS)
    for s in SUPPLIES:
        assert s["supplierId"] in accounts
        assert s["category"] and s["specs"]
        assert s["price"] >= 0 and s["moq"] >= 0 and s["stock"] >= 0 and s["leadTime"] >= 0
    for d in DEM.values():
        assert d["quantity"] >= 1 and d["budget"] >= 0 and d["components"]
        assert all(isinstance(v, str) for v in d["components"].values())
        assert d["deadline"] > date.today().isoformat()


def test_d001_unchanged():
    assert match(D001, OLD + SUPPLIES) == match(D001, OLD)


def test_d002_edges():
    m = match(DEM["D002"], SUPPLIES)["matches_by_category"]
    hd = {r["supply"]["id"]: r for r in m["硬盘"]}
    assert hd["S014"]["excluded"] and any("MOQ不满足" in x for x in hd["S013"]["reasons"])
    jx = {r["supply"]["id"]: r for r in m["机箱"]}
    assert jx["S017"]["excluded"] and any("偏长" in x for x in jx["S018"]["reasons"])
    assert m["机箱"][0]["supply"]["id"] in ("S015", "S016")  # 交期过长的 S018 不应夺冠


def test_d003_single_candidate():
    m = match(DEM["D003"], SUPPLIES)["matches_by_category"]
    ok = [r for r in m["支架"] if not r["excluded"]]
    assert len(ok) == 1 and ok[0]["score"] == 1.0
    assert [r["supply"]["id"] for r in m["面板"] if r["excluded"]] == ["S021"]


def test_d004_partial_recommendation():
    r = match(DEM["D004"], SUPPLIES)
    assert all(x["excluded"] for x in r["matches_by_category"]["鼠标"])
    assert r["matches_by_category"]["耳机"] == []
    assert len(r["recommendedGroup"]) == 1 and r["recommendedGroup"][0] in ("S024", "S025")
