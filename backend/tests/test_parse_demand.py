"""放到 backend/tests/，在 backend/ 下运行：python -m pytest -q"""
import json, os, sys
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from app.parse_demand import parse_demand, rules_extract

TODAY = date(2026, 12, 2)
CATS = ["主板", "显卡", "CPU", "电源", "内存"]
SPECS = {"主板": ["ATX B760", "M-ATX B660"], "显卡": ["RTX 4060 8G", "RTX 4070 12G"],
         "CPU": ["LGA1700 i5-13400", "LGA1700 i9-13900"], "电源": ["750W 80Plus", "650W 80Plus"],
         "内存": ["DDR5 32G", "DDR4 32G"]}
TEXT = "我要100台主机，显卡RTX 4060，预算5万，12月20号前到德国柏林"


def run(llm_out, text=TEXT):
    llm = (lambda p: llm_out) if not callable(llm_out) else llm_out
    return parse_demand(text, CATS, SPECS, llm=llm, today=TODAY)


def test_good():
    r = run(json.dumps({"product": "主机", "components": {"显卡": "RTX 4060"}, "quantity": 100,
                        "deliveryAddress": "德国柏林", "budget": 50000, "deadline": "2026-12-20"}))
    assert r["source"] == "llm" and r["warnings"] == []
    assert r["demand"]["components"] == {"显卡": "RTX 4060"} and r["demand"]["quantity"] == 100


def test_category_case_fixed():
    r = run('{"components": {"cpu": "LGA1700"}}')
    assert r["demand"]["components"] == {"CPU": "LGA1700"}


def test_unknown_category_dropped():
    r = run('{"components": {"机箱": "ATX", "显卡": "RTX 4060"}}')
    assert "机箱" not in r["demand"]["components"] and any("机箱" in w for w in r["warnings"])


def test_spec_nobody_supplies_warns():
    r = run('{"components": {"显卡": "RTX 5090"}}')
    assert r["demand"]["components"] == {"显卡": "RTX 5090"}
    assert any("没有任何供应商" in w for w in r["warnings"])


def test_bad_values_dropped():
    r = run('{"components": {"显卡": 123}, "quantity": 0, "budget": -5, "deadline": "2026-01-01"}',
            text="随便写点")
    d = r["demand"]
    assert "components" not in d and "quantity" not in d and "budget" not in d and "deadline" not in d
    assert any("过期" in w for w in r["warnings"])


def test_llm_error_falls_back_to_rules():
    def boom(p): raise TimeoutError()
    r = run(boom)
    assert r["source"] == "rules"
    assert r["demand"] == {"quantity": 100, "budget": 50000, "deadline": "2026-12-20"}
    assert any("AI 暂时不可用" in w for w in r["warnings"])


def test_garbage_falls_back():
    assert run("抱歉我不能处理")["source"] == "rules"


def test_rules_fill_gaps_after_llm():
    r = run('{"components": {"显卡": "RTX 4060"}}')
    assert r["source"] == "llm+rules" and r["demand"]["quantity"] == 100


def test_rules_extract_variants():
    assert rules_extract("预算 20000 元，需要 50 台", TODAY) == {"quantity": 50, "budget": 20000}
    assert rules_extract("3万预算", TODAY)["budget"] == 30000
    assert rules_extract("1月5日前", TODAY)["deadline"] == "2027-01-05"


def test_empty_text():
    assert parse_demand("  ", CATS, SPECS, today=TODAY)["demand"] == {}


def test_no_llm_mode():
    r = parse_demand(TEXT, CATS, SPECS, llm=None, today=TODAY)
    assert r["source"] == "rules" and r["demand"]["quantity"] == 100
