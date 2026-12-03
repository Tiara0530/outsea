"""Exercise the guest procurement flow against a local server or the public demo."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen


def search(page, text):
    from playwright.sync_api import expect

    page.locator("#query").fill(text)
    with page.expect_response(lambda r: r.url.endswith("/public/sourcing-assistant/search"), timeout=135000) as sent:
        page.get_by_role("button", name="AI 搜工厂").click()
    body = sent.value.json()
    data = body.get("data") or {}
    assert data.get("mode") == "deepseek", f"Expected real model response; mode={data.get('mode')}, reason={data.get('reason')}, code={body.get('code')}"
    expect(page.locator("#status")).to_contain_text("DeepSeek 已分析", timeout=12000)
    print("真实搜索", data["brief"].get("product"), data["brief"].get("batchQty"),
          data.get("sources"), "知乎文章数", len(data.get("references", [])), "有明确推荐",
          sum(bool(r.get("recommendation")) for r in data["candidates"]),
          "公开候选", [r["id"] for r in data["candidates"]], flush=True)
    return data


def exercise(page, base_url):
    page.goto(base_url)
    page.locator("#query").wait_for()
    assert not page.locator("#cards").is_visible()
    first = search(page, "准备在德国推出贴牌迷你主机，先打样2台，首批100台。")
    assert first["brief"]["batchQty"] == 100 and first["brief"]["sampleQty"] == 2
    assert first["candidates"]
    revised = search(page, "只把首批数量改为20台，其余不变。")
    assert revised["brief"]["batchQty"] == 20 and revised["brief"]["sampleQty"] == 2
    assert revised["brief"]["market"] == first["brief"]["market"]
    parts = search(page, "我们改成自行组装，只采购主板，沿用之前的市场和批量。")
    assert (parts["brief"]["batchQty"], parts["brief"]["market"]) == (20, revised["brief"]["market"])
    assert parts["brief"].get("role") != "oem"
    assert parts["sources"]["web"] == "live"
    found = search(page, "新项目：给日本酒店定制壁挂式皂液器，找生产厂家，先做3套样品，首批200套。")
    assert found["brief"]["sampleQty"] == 3 and found["sources"]["web"] == "live"
    leads = found.get("discovered") or []
    assert leads, "No sourced out-of-directory product returned"
    lead = leads[0]
    assert lead["sourceUrl"].startswith("https://") and lead["evidence"]
    assert lead["sourceType"] in {"公开产品资料", "供应商店铺页"}
    print("新来源", lead["sourceType"], lead["name"], lead["sourceUrl"], flush=True)
    card = page.locator(f'#cards article[data-capability="{lead["id"]}"]')
    card.get_by_role("button", name="查看厂商详情").click()
    page.locator("#sample-add").click()
    with page.expect_download() as download:
        page.locator("#download").click()
    assert lead["sourceUrl"] in Path(download.value.path()).read_text(encoding="utf-8-sig")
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
    print("浏览器通过：搜索、修改数量、切换部件、查证新来源、打样、导出、刷新恢复及窄屏。")


def run_browser(base_url):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        try:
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
