"""放到 backend/tests/，在 backend/ 下运行：python -m pytest -q"""
import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from app.engine import match
from app.explain import explain_match

# 按 03 文档 §4.4/§6 和 --demo 输出还原的演示数据（价格、交期、MOQ 与截图一致）
def S(id, sup, cat, specs, price, moq, lt):
    return {"id": id, "supplierId": sup, "category": cat, "specs": specs, "price": price,
            "moq": moq, "stock": 100, "leadTime": lt, "status": "active"}

SUPPLIES = [
    S("S001", "a", "主板", "ATX B760", 150, 50, 10), S("S006", "a2", "主板", "M-ATX B660", 120, 50, 18),
    S("S002", "b", "显卡", "RTX 4060 8G", 280, 20, 8), S("S007", "b2", "显卡", "RTX 4070 12G", 420, 20, 9),
    S("S003", "c", "CPU", "LGA1700 i5-13400", 320, 10, 12), S("S008", "c2", "CPU", "LGA1700 i9-13900", 480, 10, 10),
    S("S004", "d", "电源", "750W 80Plus", 60, 100, 6), S("S009", "d2", "电源", "650W 80Plus", 45, 200, 20),
    S("S005", "e", "内存", "DDR5 32G", 90, 50, 7), S("S010", "e2", "内存", "DDR4 32G", 70, 100, 25),
]
DEMAND = {"id": "D001", "buyerId": "jia", "product": "主机", "quantity": 100, "budget": 50000,
          "deadline": (date.today() + timedelta(days=21)).isoformat(),
          "components": {"主板": "ATX", "显卡": "RTX 4060", "CPU": "LGA1700", "电源": "750W", "内存": "DDR5"}}


def test_engine_matches_screenshot():
    r = match(DEMAND, SUPPLIES)
    assert r["recommendedGroup"] == ["S001", "S002", "S003", "S004", "S005"]
    cpu = r["matches_by_category"]["CPU"]
    assert cpu[0]["score"] == 1.0 and cpu[1]["score"] == 0.35


def test_template_text():
    out = explain_match(DEMAND, match(DEMAND, SUPPLIES))["byCategory"]
    assert len(out) == 5
    gpu = out["显卡"]["text"]
    assert "推荐 b（S002）" in gpu and "b2（S007）规格不匹配" in gpu and "RTX 4060" in gpu
    cpu = out["CPU"]["text"]
    assert "便宜 160 元" in cpu and "交期长 2 天" in cpu
    assert all(v["source"] == "template" for v in out.values())


def test_summary():
    o = explain_match(DEMAND, match(DEMAND, SUPPLIES))
    assert "共 5 个品类，其中 5 个" in o["summary"]


def test_llm_good():
    llm = lambda p: "推荐 b（S002）：单价 280 元，交期 8 天，起订量 20；b2（S007）规格不匹配，已排除。"
    out = explain_match(DEMAND, match(DEMAND, SUPPLIES), llm=llm)["byCategory"]
    assert out["显卡"]["source"] == "llm"


def test_llm_invented_number_rejected():
    out = explain_match(DEMAND, match(DEMAND, SUPPLIES), llm=lambda p: "b 便宜 999 元")["byCategory"]
    assert out["显卡"]["source"] == "template"


def test_llm_error_rejected():
    def boom(p): raise TimeoutError()
    out = explain_match(DEMAND, match(DEMAND, SUPPLIES), llm=boom)["byCategory"]
    assert all(v["source"] == "template" for v in out.values())


def test_empty_and_all_excluded():
    d = {"quantity": 10, "budget": 1000, "deadline": (date.today() + timedelta(days=30)).isoformat(),
         "components": {"显卡": "rtx", "内存": "ddr5"}}
    s = [S("X1", "x", "显卡", "gtx", 1, 1, 1)]
    o = explain_match(d, match(d, s))
    assert "没有符合要求" in o["byCategory"]["显卡"]["text"]
    assert "暂无供应商" in o["byCategory"]["内存"]["text"]
    assert "暂无符合要求" in o["summary"]
