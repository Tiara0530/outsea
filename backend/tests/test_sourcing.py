from uuid import uuid4

from app import demo
from app.matching_engine.contract import assert_valid
from app.matching_engine.engine import match
from app.routers import sourcing


def test_uploaded_engine_import_and_report(buyer):
    report = match(demo.demo_demand(), demo.SUPPLIES)
    assert_valid(report)
    assert report["plans"][0]["totalAmount"] == 90_000
    body = buyer.get("/api/v1/match/D001?report=true").json()
    assert body["code"] == 0
    assert body["data"]["plans"][0]["totalAmount"] == 90_000


def test_factory_inquiries_are_scoped_and_keep_quote_versions(app, buyer, login_as, supplier_a):
    app.state.settings.seed_on_startup = True
    supplier_b = login_as("b")
    other = login_as("c")
    directory = buyer.get("/api/v1/factories").json()["data"]
    assert any(item["demo"] and item["canInquire"] for item in directory["capabilities"])
    assert any(not item["demo"] and not item["canInquire"] and item["sourceUrl"] for item in directory["capabilities"])
    assert len({item["industry"] for item in directory["capabilities"]}) >= 4
    assert all("account" not in item for item in directory["capabilities"])

    base = "/api/v1/factory-inquiries"
    brief = {"product": "贴牌台式机", "market": "德国", "role": "oem",
             "batchQty": 100, "sampleQty": 2, "unit": "台"}
    payload = {"projectKey": str(uuid4()), "brief": brief, "capabilityIds": ["pc-a", "pc-b"]}
    assert buyer.post(base, json={**payload, "capabilityIds": ["pc-a", "cpu-c"]}).json()["code"] == 40001
    assert buyer.get(base).json()["data"] == []
    payload["brief"] = {**brief, "requirements": "德文包装"}
    created = buyer.post(base, json=payload).json()
    assert created["code"] == 0
    rows = created["data"]
    assert [row["status"] for row in rows] == ["sent", "sent"]
    assert buyer.post(base, json=payload).json()["data"] == rows
    assert buyer.post(base, json={**payload, "brief": {**brief, "batchQty": 300}}).json()["code"] == 40901
    assert other.get(base).json()["data"] == []
    assert supplier_a.get(base).json()["data"] == rows[:1]
    assert supplier_b.get(base).json()["data"] == rows[1:]

    url = f"{base}/{rows[0]['id']}/quotes"
    quote = {"revision": 0, "currency": "EUR", "unitPrice": 180, "terms": "100 台，不含运费"}
    assert supplier_b.post(url, json=quote).json()["code"] == 40401
    reply = supplier_a.post(url, json=quote).json()["data"]
    assert reply["status"] == "replied"
    assert supplier_a.post(url, json=quote).json()["data"] == reply
    assert supplier_a.post(url, json={**quote, "unitPrice": 190}).json()["code"] == 40901
    assert supplier_a.post(url, json={**quote, "revision": 1, "unitPrice": 190}).json()["code"] == 0
    updated = next(row for row in buyer.get(base).json()["data"] if row["id"] == rows[0]["id"])
    assert [item["unitPrice"] for item in updated["quotes"]] == [180, 190]


def test_factory_order_from_latest_quote_and_mock_payment(app, buyer, supplier_a):
    app.state.settings.seed_on_startup = True
    base = "/api/v1/factory-inquiries"
    brief = {"product": "贴牌台式机", "market": "德国", "role": "oem",
             "batchQty": 100, "sampleQty": 2, "unit": "台", "requirements": "德文包装"}
    payload = {"projectKey": str(uuid4()), "brief": brief, "capabilityIds": ["pc-a"]}
    body = buyer.post(base, json=payload).json()
    assert body["code"] == 0, body
    inquiry = body["data"][0]
    order_url = f"{base}/{inquiry['id']}/order"
    assert buyer.post(order_url).json()["code"] == 40001

    quote = {"revision": 0, "currency": "EUR", "unitPrice": 180, "sampleFee": 30,
             "toolingFee": 100, "leadDays": 12, "terms": "100 台，含样机与模具"}
    assert supplier_a.post(f"{base}/{inquiry['id']}/quotes", json=quote).json()["code"] == 0
    created = buyer.post(order_url).json()["data"]
    assert created["status"] == "created"
    assert created["subtotal"] == 18_000 and created["total"] == 18_130
    assert created["quote"]["revision"] == 1
    assert buyer.post(order_url).json()["data"]["id"] == created["id"]
    assert supplier_a.get("/api/v1/factory-orders").json()["data"][0]["id"] == created["id"]

    paid = buyer.post(f"/api/v1/factory-orders/{created['id']}/pay", json={"method": "对公转账"}).json()["data"]
    assert paid["status"] == "paid" and paid["txnNo"].startswith("PAY")
    assert buyer.post(f"/api/v1/factory-orders/{created['id']}/pay", json={"method": "对公转账"}).json()["code"] == 40902


def test_assistant_unconfigured_fallback_and_parsed_response(app, buyer, monkeypatch):
    body = {"text": "德国市场，先打样 2 台，量产 100 台"}
    url = "/api/v1/sourcing-assistant"
    app.state.settings.deepseek_api_key = None
    assert buyer.post(url, json=body).json()["data"] == {"status": "unconfigured", "brief": None}

    from pydantic import SecretStr

    app.state.settings.deepseek_api_key = SecretStr("test-placeholder")
    def failed(*args):
        raise TimeoutError()

    monkeypatch.setattr(sourcing, "extract_brief", failed)
    assert buyer.post(url, json=body).json()["data"] == {"status": "unavailable", "brief": None}
    monkeypatch.setattr(sourcing, "extract_brief", lambda *args: sourcing.Brief(market="德国", batchQty=100, sampleQty=2))
    result = buyer.post(url, json=body).json()["data"]
    assert result["status"] == "deepseek"
    assert (result["brief"]["batchQty"], result["brief"]["sampleQty"]) == (100, 2)


def test_analysis_verifies_candidate_ids_and_falls_back(app, buyer, monkeypatch):
    from pydantic import SecretStr

    app.state.settings.deepseek_api_key = SecretStr("test-placeholder")
    url = "/api/v1/sourcing-assistant/analyze"
    body = {"brief": {"product": "CPU", "role": "distributor", "batchQty": 100, "unit": "件"},
            "industry": "电脑与电子", "useAI": True}
    monkeypatch.setattr(sourcing, "deepseek_json", lambda *args, **kwargs: {"order": ["unknown"]})
    result = buyer.post(url, json=body).json()["data"]
    assert result["mode"] == "rules"
    assert {item["id"] for item in result["candidates"]} == {"public-mouser", "public-digikey"}
    monkeypatch.setattr(sourcing, "deepseek_json", lambda *args, **kwargs: {"order": ["public-digikey", "public-mouser"]})
    result = buyer.post(url, json=body).json()["data"]
    assert result["mode"] == "deepseek"
    assert [item["id"] for item in result["candidates"]] == ["public-digikey", "public-mouser"]


def test_guest_analysis_uses_only_public_records(app, client, monkeypatch):
    from collections import deque
    from pydantic import SecretStr

    app.state.settings.deepseek_api_key = SecretStr("private-placeholder")
    monkeypatch.setattr(sourcing, "_guest_calls", deque())
    monkeypatch.setattr(sourcing, "deepseek_json", lambda *args, **kwargs: {"order": ["public-digikey", "public-mouser"]})
    payload = {"brief": {"product": "CPU", "role": "distributor"}, "useAI": True, "demo": True}
    url = "/api/v1/public/sourcing-assistant/analyze"
    response = client.post(url, json=payload)
    assert response.json()["data"]["mode"] == "deepseek"
    assert [row["id"] for row in response.json()["data"]["candidates"]] == ["public-digikey", "public-mouser"]
    assert "private-placeholder" not in response.text
    sourcing._guest_calls.extend([sourcing.monotonic()] * 11)
    assert client.post(url, json=payload).status_code == 429
    assert client.get("/api/v1/factory-inquiries").json()["code"] == 40101


def test_guest_search_grounds_factory_details_in_public_catalog(app, client, monkeypatch):
    from collections import deque
    from pydantic import SecretStr
    import json

    app.state.settings.deepseek_api_key = None
    url = "/api/v1/public/sourcing-assistant/search"
    assert client.post(url, json={"text": "德国贴牌主机"}).json()["data"]["mode"] == "unconfigured"
    app.state.settings.deepseek_api_key = SecretStr("placeholder")
    monkeypatch.setattr(sourcing, "_guest_calls", deque())

    def reply(text, instructions, settings, **kwargs):
        assert kwargs["phase"] == "public_directory"
        request = json.loads(text)["request"]
        return {"brief": {"product": "迷你主机", "market": "德国", "role": "oem", "sampleQty": 2,
                          "batchQty": 100 if "100" in request else 20, "unit": "台"},
                "matches": [{"id": "public-advantech", "evidence": ["工业电脑", "保证最低价"]},
                            {"id": "invented", "evidence": ["工业电脑"]}]}

    monkeypatch.setattr(sourcing, "deepseek_json", reply)
    monkeypatch.setattr("app.discovery.retrieve", lambda *args: ({"web": "live", "zhihu": "web"}, [], []))
    for quantity in (100, 20):
        data = client.post(url, json={"text": f"德国贴牌迷你主机，打样 2 台，首批 {quantity} 台"}).json()["data"]
        assert data["mode"] == "deepseek" and data["brief"]["batchQty"] == quantity
        assert len(data["candidates"]) == 1 and data["candidates"][0]["matchedProducts"] == ["工业电脑"]
        assert "保证最低价" not in str(data)


def test_web_discovery_rejects_unsourced_claims_and_preserves_moq_warning(monkeypatch):
    from app.discovery import discover
    brief = sourcing.Brief(product="皂液器", role="manufacturer", batchQty=20, unit="套")
    page = {"title":"Acme wall dispenser", "excerpt":"Acme manufactures model AX-42. Minimum order 100 sets.",
            "url":"https://manufacturer.example/ax-42"}
    ref = {"title":"AX-42 选型", "excerpt":"同类产品里我推荐 AX-42，拆洗方便。",
           "url":"https://www.zhihu.com/question/42"}
    monkeypatch.setattr("app.discovery.retrieve", lambda *args: ({"web":"live","zhihu":"official"}, [page], [ref]))
    lead = {"page":0, "name":"Acme", "product":"壁挂皂液器 AX-42", "role":"manufacturer",
            "quote":"Acme manufactures model AX-42.", "minQty":100, "minQuote":"Minimum order 100 sets."}
    reply = {"leads":[dict(lead, quote="invented capability"), lead],
             "endorsements":[{"id":"0","ref":0,"target":"AX-42","quote":"我推荐 AX-42，拆洗方便"}]}
    data = discover(brief, "soap dispenser", [], None, lambda *args: reply)
    assert len(data["records"]) == 1 and data["matches"][0]["conflict"]
    assert data["records"][0]["sourceUrl"] == page["url"]
    assert not data["endorsements"] and not data["references"]
    ref.update(title="皂液器工厂打样", excerpt="Acme 为我们完成了皂液器打样，批量交付准时。")
    reply["endorsements"] = [{"id":"0","ref":0,"target":"Acme","quote":ref["excerpt"]}]
    assert discover(brief, "soap dispenser", [], None, lambda *args: reply)["endorsements"]


def test_model_brief_keeps_requirements_returned_as_a_list():
    parsed = sourcing.read_search_result({"brief":{"product":"工控机","batchQty":20,"requirements":["贴牌","静音"],
                                                   "sampleDate":"待定"}, "matches":[]})
    assert parsed.brief.requirements == "贴牌；静音"
    assert parsed.brief.batchQty == 20 and parsed.brief.sampleDate is None


def test_parts_pivot_keeps_confirmed_market_and_batch():
    previous = sourcing.Brief(product="迷你主机", batchQty=20, market="德国")
    inferred = sourcing.Brief(product="主板", batchQty=100, market="美国")
    revised = sourcing.retain_requested_terms(inferred, previous, "只采购主板，沿用之前的市场和批量")
    assert (revised.product, revised.batchQty, revised.market) == ("主板", 20, "德国")


def test_first_choice_tracks_order_and_suppresses_ties():
    brief = sourcing.Brief(product="主板", batchQty=100, unit="块")
    def row(name, minimum, qty):
        return {"id": name, "matchedProducts": ["主板"], "minimum": minimum,
                "conflict": minimum is not None and qty < minimum}
    for qty, second, expected in [(100, None, True), (20, None, False), (100, 20, False)]:
        brief.batchQty = qty
        rows = [row("A", 50, qty), row("B", second, qty)]
        sourcing.mark_first_choice(rows, brief, [])
        assert bool(rows[0].get("firstChoice")) == expected
        assert not rows[1].get("firstChoice")


def test_inquiry_lead_without_moq_excludes_conflict_and_unverified_storefront():
    brief = sourcing.Brief(product="主板", batchQty=20, unit="块")
    rows = [
        {"id": "conflict", "matchedProducts": ["主板"], "minimum": 50, "conflict": True},
        {"id": "store", "matchedProducts": ["主板"]},
        {"id": "factory", "matchedProducts": ["工业主板"]},
    ]
    storefronts = [{"id": "store", "sourceType": "供应商店铺页"}]
    sourcing.mark_first_choice(rows, brief, storefronts)
    assert rows[0]["id"] == "factory"
    assert "20 块" in rows[0]["inquiryLead"]
    assert "待厂商确认" in rows[0]["inquiryLead"]
    assert not any(row.get("firstChoice") for row in rows)
    remaining = rows[1:]
    sourcing.mark_first_choice(remaining, brief, storefronts)
    assert not any(row.get("inquiryLead") for row in remaining)
