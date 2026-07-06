from playwright.sync_api import sync_playwright
import time

with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
    pg.goto("http://localhost:5173", wait_until="networkidle")
    time.sleep(2)
    pg.screenshot(path="shot_home.png", full_page=True)
    print("home done")
    try:
        # 深度分析默认开启，直接点开始审计
        pg.click("button.primary")
        pg.wait_for_selector(".results", timeout=90000)
        time.sleep(1.2)
        # 展开第一个漏洞（高危 LLM 发现）
        heads = pg.query_selector_all(".finding-head")
        if heads:
            heads[0].click()
        time.sleep(0.8)
        pg.screenshot(path="shot_results.png", full_page=True)
        print("results done")
    except Exception as e:
        print("results failed:", str(e)[:150])
    b.close()
