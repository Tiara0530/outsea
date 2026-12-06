"""Exercise the guest procurement flow against a local server or the public demo."""
import argparse
import hashlib
import os
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen
from uuid import uuid4


def search(page, text, *, simulated=False):
    from playwright.sync_api import expect

    page.locator("#query").fill(text)
    with page.expect_response(lambda r: r.url.endswith("/public/sourcing-assistant/search"), timeout=135000) as sent:
        page.get_by_role("button", name="AI 搜工厂").click()
    body = sent.value.json()
    data = body.get("data") or {}
    assert data.get("mode") == "deepseek", f"Expected real model response; mode={data.get('mode')}, reason={data.get('reason')}, code={body.get('code')}"
    expect(page.locator("#status")).to_contain_text("已沿用上轮资料" if data.get("evidenceReused") else "DeepSeek 已分析", timeout=12000)
    label = "模拟响应" if simulated else "沿用上轮资料" if data.get("evidenceReused") else "真实搜索"
    print(label, data["brief"].get("product"), data["brief"].get("batchQty"),
          data.get("sources"), "知乎文章数", len(data.get("references", [])), "有明确推荐",
          sum(bool(r.get("recommendation")) for r in data["candidates"]),
          "厂商公开价格档", sum(len(r.get("unitPrices", [])) for r in data["candidates"]),
          "公开市场价格样本", len(data.get("marketPrices", [])),
          "公开候选", [r["id"] for r in data["candidates"]], flush=True)
    return data


def exercise(page, base_url):
    page.goto(base_url)
    page.locator("#query").wait_for()
    assert not page.locator("#cards").is_visible()
    reading = page.request.post(base_url.split("/demo/")[0] + "/api/v1/public/sourcing-assistant/zhihu-reading",
                                data={"product": "低功耗芯片", "requirements": "智能门锁样机验证", "batchQty": 500},
                                timeout=120000)
    result = reading.json()["data"]
    assert result["status"] in {"ready", "empty"} and len(result["articles"]) <= 2, result["status"]
    print("真实知乎选文", result["status"], [entry["title"] for entry in result["articles"]], flush=True)
    vague = search(page, "新项目：我想找厂家做个外壳，材料和数量暂时没定。")
    assert "CNC" not in vague["brief"]["requirements"].upper()
    assert "材料" in vague["question"] and not vague["candidates"]
    first = search(page, "新项目：准备在德国推出贴牌迷你主机，先打样2台，首批100台。")
    assert first["brief"]["batchQty"] == 100 and first["brief"]["sampleQty"] == 2
    assert first["candidates"]
    assert first["brief"]["product"] in page.locator("#task h2").inner_text()
    assert page.locator(".first-choice").count() <= 1
    assert page.locator(".pick").count() == 1
    assert page.locator(".card-specs").first.is_visible()
    revised = search(page, "只把首批数量改为20台，其余不变。")
    assert revised["brief"]["batchQty"] == 20 and revised["brief"]["sampleQty"] == 2
    assert "20" in page.locator("#terms .changed").inner_text()
    assert revised["brief"]["market"] == first["brief"]["market"]
    parts = search(page, "我们改成自行组装，只采购主板，沿用之前的市场和批量。")
    assert (parts["brief"]["batchQty"], parts["brief"]["market"]) == (20, revised["brief"]["market"])
    assert parts["brief"].get("role") != "oem"
    assert parts["sources"]["web"] == "live"
    found = search(page, "新项目：给日本酒店定制壁挂式皂液器，找生产厂家，先做3套样品，首批200套。")
    assert found["brief"]["sampleQty"] == 3 and found["sources"]["web"] == "live"
    leads = found.get("discovered") or []
    if not leads:
        assert not page.locator(".first-choice").count()
        print("皂液器本轮缺少厂商证据，检查另一笔真实采购。", flush=True)
        found = search(page, "新项目：采购工业用 mini ITX 主板，首批200块，打样3块。")
        leads = found.get("discovered") or []
    assert leads, "Neither procurement search returned a sourced out-of-directory product"
    lead = leads[0]
    assert lead["sourceUrl"].startswith("https://") and lead["evidence"]
    assert lead["sourceType"] in {"公开产品资料", "供应商店铺页"}
    print("新来源", lead["sourceType"], lead["name"], lead["sourceUrl"], flush=True)
    card = page.locator(f'#cards article[data-capability="{lead["id"]}"]')
    card.get_by_role("button", name="查看厂商详情").click()
    page.locator("#sample-add").click()
    with page.expect_download() as download:
        page.locator("#download").click()
    draft = Path(download.value.path()).read_text(encoding="utf-8-sig")
    assert lead["sourceUrl"] in draft and "本厂待确认：" in draft
    page.get_by_role("button", name="登记报价").click()
    for name, value in {"currency":"CNY", "price":"12", "sample":"30", "tooling":"0", "freight":"50",
                        "extra":"0", "days":"14", "terms":"浏览器验收使用的样例报价"}.items():
        page.locator(f'#quote-form [name="{name}"]').fill(value)
    page.get_by_role("button", name="保存本版报价").click()
    assert "2,480" in page.locator("#comparison").inner_text()
    page.reload()
    page.locator('a[href="#basket"]').click()
    assert lead["name"] in page.locator("#comparison").inner_text()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    priced = search(page, "新项目：现货采购 100 件 Espressif ESP32-WROOM-32E-N4 Wi-Fi 模组，查分销商阶梯单价。")
    supplier_prices = sum(len(row.get("unitPrices", [])) for row in priced["candidates"])
    assert supplier_prices or priced.get("marketPrices"), "Standard component should have a sourced unit price"
    if supplier_prices:
        assert page.locator("#cards .unit-price a").first.is_visible()
    if priced.get("marketPrices"):
        if supplier_prices:
            page.locator("#market-prices > summary").click()
        assert page.locator("#market-prices .unit-price a").first.is_visible()
    mini = search(page, "新项目：找厂生产贴牌迷你主机，8 GB 内存、256 GB SSD，首批 100 台，找公开批量参考价。")
    assert any(price["low"] == 128 and price.get("orderMinimum") == 100 for price in mini["marketPrices"])
    if not any(row.get("unitPrices") for row in mini["candidates"]):
        assert page.locator("#market-prices[open] .unit-price").first.is_visible()
    print("浏览器通过：搜索、修改数量、切换部件、查证新来源、打样、导出、刷新恢复及窄屏。")


def check_recommendation_ui(browser, base_url):
    """Fixed evidence exercises both card states even when live sources do not publish MOQ."""
    page = browser.new_page()
    try:
        page.goto(base_url)
        requests = []
        def answer(route):
            request = route.request.post_data_json
            requests.append(request)
            quantity = 20 if "20" in request["text"] else 100
            snapshot = request.get("previousSearch") if quantity == 20 else str(uuid4())
            conflict = quantity < 50
            row = {"id": "public-advantech", "matchedProducts": ["工业电脑"], "matchedProcesses": [],
                   "minimum": 50, "conflict": conflict, "gaps": [], "unitPrices": [{
                       "currency": "USD", "low": 84.25, "high": 88, "unit": "unit", "minQty": 50, "maxQty": 200,
                       "spec": "测试工业电脑", "evidence": "50–200 units USD 84.25–88", "exactSpec": True,
                       "url": "https://example.test/factory-price"}]}
            if not conflict:
                row["firstChoice"] = "测试资料：公开起订量 50 台"
            else:
                backup = {"id": "public-asus-iot", "matchedProducts": ["工业电脑"], "matchedProcesses": [],
                          "gaps": [], "inquiryLead": "起订量待询"}
            route.fulfill(json={"code": 0, "data": {"mode": "deepseek", "brief": {
                "product": "工业电脑", "role": "oem", "market": "德国", "batchQty": quantity, "unit": "台"},
                "candidates": [row, backup] if conflict else [row], "references": [],
                "searchSnapshot": snapshot, "evidenceReused": conflict}})
        page.route("**/public/sourcing-assistant/search", answer)
        article = {"title": "样机测试记录", "url": "https://zhuanlan.zhihu.com/p/12345",
                   "topic": "工程选型", "scope": "工艺参考", "reason": "核对样机测试条件。",
                   "question": "能提供样机测试条件吗？"}
        page.route("**/public/sourcing-assistant/zhihu-reading", lambda route: route.fulfill(
            json={"code": 0, "data": {"status": "ready", "articles": [article]}}))
        assert not page.locator("#zhihu-reading").is_visible()
        first = search(page, "首批100台", simulated=True)
        page.locator("#zhihu-reading").get_by_text(article["title"]).wait_for()
        assert page.locator("#zhihu-reading + section #results-title").is_visible()
        assert page.locator(".first-choice").count() == 1
        assert "参考货款 USD 8,425–USD 8,800" in page.locator("#cards .unit-price").inner_text()
        page.route("**/public/sourcing-assistant/zhihu-reading", lambda route: route.fulfill(
            json={"code": 0, "data": {"status": "empty", "articles": []}}), times=1)
        other = search(page, "新项目：另一笔工业电脑首批100台", simulated=True)
        page.get_by_text("本轮选入 1 篇通用采购参考", exact=True).wait_for()
        fallback = page.locator("#zhihu-reading")
        assert fallback.get_by_text("加入询价问题", exact=True).is_visible()
        assert fallback.get_by_role("link").get_attribute("href").startswith("https://zhuanlan.zhihu.com/p/")
        assert other["searchSnapshot"] != first["searchSnapshot"]
        page.locator("#previous-search").click()
        search(page, "首批改为20台", simulated=True)
        assert requests[-1]["previousSearch"] == first["searchSnapshot"]
        assert not page.locator(".first-choice").count()
        assert page.get_by_text("AI 建议先询价", exact=True).is_visible()
        assert "撤下" in page.locator("#decision").inner_text()
        assert "与本单数量档或单位不同" in page.locator("#cards article").first.inner_text()
        assert "参考货款" not in page.locator("#cards").inner_text()
        assert not page.locator("#references").is_visible()
        page.locator("#previous-search").click()
        assert "100" in page.locator("#terms").inner_text()
        assert page.locator(".first-choice").count() == 1
        page.get_by_role("button", name="加入询价问题").click()
        page.locator("#reading-question textarea").fill("请提供高温测试记录。")
        page.get_by_role("button", name="保存问题").click()
        assert "请提供高温测试记录。" in page.locator(".pending-questions").inner_text()
        page.get_by_role("button", name="加入询价清单", exact=True).click()
        with page.expect_download() as downloaded:
            page.locator("#download").click()
        draft = Path(downloaded.value.path()).read_text(encoding="utf-8-sig")
        assert article["url"] in draft and "请提供高温测试记录。" in draft
        page.locator("#comparison").get_by_role("button", name="修改问题").click()
        page.locator("#reading-question textarea").fill("请补充样机测试温度。")
        page.get_by_role("button", name="保存问题").click()
        assert "请补充样机测试温度。" in page.locator("#comparison").inner_text()
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#search-home").click()
        assert page.locator("#query").input_value() == ""
        assert not page.locator("#task").is_visible()
        assert not page.locator("#cards").is_visible()
        assert page.locator('a[href="#basket"]').is_visible()
        page.locator('a[href="#basket"]').click()
        assert "Advantech" in page.locator("#comparison").inner_text()
        assert "参考 USD 8,425–USD 8,800" in page.locator("#comparison").inner_text()
        search(page, "新项目：工业电脑首批100台", simulated=True)
        assert requests[-1]["previousSearch"] is None and requests[-1]["previous"] is None
        assert page.locator('#comparison a[href="https://example.test/factory-price"]').is_visible()
        print("固定样例通过：单价与数量档匹配、跨档不估货款、回退恢复报价参考、询价清单保留价格来源。", flush=True)
    finally:
        page.close()


def check_registration(browser, base_url):
    page = browser.new_page()
    try:
        if base_url.startswith("https://"):
            login = page.request.post(base_url + "/api/v1/auth/login",
                                      data={"account": "jia", "password": "123456"})
            assert login.json()["code"] == 0, "Published demo buyer must be accessible"
            assert page.request.get(base_url + "/api/v1/auth/me").json()["data"]["role"] == "buyer"
            page.request.post(base_url + "/api/v1/auth/logout")
        page.goto(base_url + "/?workspace=1")
        page.get_by_role("button", name="注册账号", exact=True).click()
        page.get_by_role("heading", name="注册新账号").wait_for()
        assert page.get_by_role("button", name="注册并进入").is_visible()
    finally:
        page.close()


def verify_release(base_url, commit, dist, timeout=600):
    index = dist / "index.html"
    assets = list((dist / "assets").glob("*.js"))
    if not index.is_file() or not assets:
        raise RuntimeError("Build frontend/dist before checking deployment")
    files = {p.relative_to(dist).as_posix(): hashlib.sha256(p.read_bytes()).digest()
             for p in dist.rglob("*") if p.is_file()}
    deadline = time.monotonic() + timeout
    last_error = "no response"
    while time.monotonic() < deadline:
        try:
            suffix = f"?verify={commit}-{time.time_ns()}"
            with urlopen(base_url + "/api/v1/health" + suffix, timeout=15) as r:
                deployed = json.load(r)["data"].get("commit")
            if deployed != commit:
                raise ValueError(f"expected commit {commit}, deployed {deployed}")
            for path, digest in files.items():
                with urlopen(f"{base_url}/{path}{suffix}", timeout=15) as r:
                    if hashlib.sha256(r.read()).digest() != digest:
                        raise ValueError(f"asset differs: {path}")
            print(f"Verified deployed commit {commit} and {len(files)} frontend files", flush=True)
            return
        except (OSError, ValueError, KeyError) as exc:
            if str(exc) != last_error:
                print(exc, flush=True)
            last_error = str(exc)
            time.sleep(8)
    raise RuntimeError(f"Public deployment did not match: {last_error}")


def run_browser(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        try:
            check_registration(browser, base_url)
            check_recommendation_ui(browser, base_url + "/demo/selection.html")
            exercise(browser.new_page(accept_downloads=True), base_url)
        finally:
            browser.close()


def wait_for_health(base_url, seconds):
    deadline = time.monotonic() + seconds
    last_error = None
    while time.monotonic() < deadline:
        try:
            with urlopen(f"{base_url}/api/v1/health", timeout=10) as response:
                health = json.load(response)["data"]
            if health.get("status") == "up":
                return
            last_error = "unexpected health status"
        except (OSError, KeyError, TypeError, ValueError) as exc:
            last_error = exc
        time.sleep(2)
    raise RuntimeError(f"{base_url} did not become ready: {last_error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true", help="Test the public Render service as a guest")
    if parser.parse_args().render:
        public_url = "https://outsea-sourcing-demo.onrender.com"
        wait_for_health(public_url, 300)
        verify_release(public_url, os.environ["GITHUB_SHA"], Path(__file__).resolve().parents[2] / "frontend/dist")
        run_browser(public_url)
        sys.exit(0)
    local_url = "http://127.0.0.1:8000"
    server = subprocess.Popen([sys.executable, "main.py", "--host", "127.0.0.1", "--port", "8000"])
    try:
        wait_for_health(local_url, 30)
        run_browser(local_url)
    finally:
        server.terminate()
        server.wait(timeout=15)
