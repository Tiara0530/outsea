"""Exercise the deployed frontend bundle and the real guest API on a CI loopback server."""
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def search(page, text):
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


def exercise(page):
    page.goto("http://127.0.0.1:8000/")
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


if __name__ == "__main__":
    server = subprocess.Popen([sys.executable, "main.py", "--host", "127.0.0.1", "--port", "8000"])
    try:
        for _ in range(60):
            try:
                with urlopen("http://127.0.0.1:8000/api/v1/health", timeout=1):
                    break
            except URLError:
                time.sleep(.5)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            exercise(browser.new_page(accept_downloads=True))
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)
