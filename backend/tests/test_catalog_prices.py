from app.catalog_prices import collect_prices, include_price_references, keep_price_evidence, price_terms
from app.discovery import merge_price_pages
from app.routers.sourcing import Brief


def test_public_bulk_price_keeps_price_tiers_and_supplier_ownership():
    listing = {"title": "Acme wall dispenser wholesale", "url": "https://acme.example/ax42",
               "excerpt": "Acme AX42 500 ml ABS. 100-499 Pieces US$5.00. 500+ Pieces US$4.25."}
    other_seller = {**listing, "url": "https://other.example/ax42"}
    local = [{"id": "acme", "sourceUrl": "https://www.acme.example/about"}]
    spec = "AX42 500 ml ABS"
    rows = [
        {"id": "acme", "page": 0, "spec": spec, "quote": "100-499 Pieces US$5.00", "exactSpec": True},
        {"id": "acme", "page": 0, "spec": spec, "quote": "500+ Pieces US$4.25", "exactSpec": True},
        {"id": "acme", "page": 1, "spec": spec, "quote": "500+ Pieces US$4.25"},
        {"id": "acme", "page": 0, "spec": spec, "quote": "500+ Pieces US$0.01"},
    ]
    supplier, market = collect_prices([listing, other_seller], rows, local, {})
    assert [(p["low"], p["minQty"], p["maxQty"]) for p in supplier["acme"]] == [(5.0, 100, 499), (4.25, 500, None)]
    assert [p["url"] for p in market] == [other_seller["url"]]


def test_price_evidence_handles_distributor_tables_and_excludes_non_unit_prices():
    page = {"title": "ACME LM358P DIP-8", "url": "https://acme.example/lm358p",
            "excerpt": "All prices are in USD. Quantity | Unit Price | Ext Price. "
                       "100 | $0.17680 | $17.68. Sample price US$8.00 per piece. "
                       "Shipping fee US$25.00 per piece. US$300 per carton."}
    entries = [{"page": 0, "spec": "LM358P DIP-8", "quote": quote} for quote in (
        "100 | $0.17680 | $17.68", "Sample price US$8.00 per piece",
        "Shipping fee US$25.00 per piece", "US$300 per carton")]
    _, prices = collect_prices([page], entries, [], {})
    assert [(p["currency"], p["low"], p["minQty"], p["maxQty"]) for p in prices] == [("USD", 0.1768, 100, 100)]


def test_moq_is_not_a_price_tier():
    page = {"title": "批发产品 AX42", "url": "https://acme.example/ax42",
            "excerpt": "AX42 标准款。单价 4.5–5 元/件，起订量 100 件。"}
    _, prices = collect_prices([page], [
        {"page": 0, "spec": "AX42 标准款", "quote": "单价 4.5–5 元/件，起订量 100 件"}
    ], [], {})
    assert [(p["currency"], p["low"], p["high"], p["minQty"]) for p in prices] == [("CNY", 4.5, 5, None)]


def test_recorded_reference_preserves_sku_and_prefers_a_live_supplier_price():
    sku = Brief(product="LM358P 运放", batchQty=100, unit="件", role="distributor")
    supplier, market = {}, []
    include_price_references(sku, {"public-digikey"}, supplier, market)
    assert any(p["minQty"] == 100 and p["low"] == 0.1768 and p["recorded"] for p in supplier["public-digikey"])
    assert not market
    live = {"public-digikey": [{"low": 0.19}]}
    include_price_references(sku, {"public-digikey"}, live, market)
    assert live["public-digikey"] == [{"low": 0.19}]
    sku.product = "LM358PWR"
    sku.requirements = "替代 LM358P"
    include_price_references(sku, set(), {}, market)
    assert not market


def test_market_reference_uses_the_published_tier_for_requested_quantity():
    brief = Brief(product="皂液器", requirements="壁挂", batchQty=500, unit="件")
    prices = []
    include_price_references(brief, set(), {}, prices)
    assert [(p["low"], p["minQty"], p["maxQty"]) for p in prices] == [(5, 100, 999), (4.10, 500, 999)]


def test_late_and_separately_indexed_price_sections_survive_retrieval():
    quote = "100-499 Pieces US$5.00"
    excerpt = keep_price_evidence("Technical details. " * 210 + " Reference FOB Price. " + quote)
    assert quote in excerpt
    factory = {"url": "https://supplier.example/product", "title": "Wall-mounted dispenser",
               "excerpt": "Wall-mounted ABS dispenser", "_expiresAt": 60}
    price_page = {**factory, "excerpt": excerpt, "_expiresAt": 80}
    [merged] = merge_price_pages([factory], [price_page])
    assert factory["excerpt"] in merged["excerpt"] and quote in merged["excerpt"]
    assert merged["_expiresAt"] == 60


def test_published_price_next_to_moq_is_not_a_quantity_tier():
    quote = "US $128 / Piece. Min. Order: 100 Pieces"
    page = {"title": "Mini PC", "excerpt": f"FOB Price: {quote}"}
    assert price_terms(page, quote) == ("USD", 128, 128, "piece", None, None)


def test_mini_pc_reference_requires_base_configuration_and_keeps_moq_separate():
    brief = Brief(product="贴牌迷你主机", requirements="8 GB 内存、256 GB SSD", batchQty=20, unit="台")
    prices = []
    include_price_references(brief, set(), {}, prices)
    assert [(p["low"], p["orderMinimum"], p["minQty"]) for p in prices] == [(128, 100, None), (250, 1, None)]
    brief.requirements = "16 GB 内存、512 GB SSD"
    other = []
    include_price_references(brief, set(), {}, other)
    assert not other
