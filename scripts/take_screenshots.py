"""Capture dashboard screenshots for the report (requires a running server and Playwright).

    python wsgi.py &            # in another terminal
    python scripts/take_screenshots.py [base_url]
"""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
PAGES = ["overview", "sales", "products", "geography", "warranty", "data"]


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    errors = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for name in PAGES:
            await page.goto(f"{BASE}/#{name}")
            await page.wait_for_timeout(4500)
            await page.screenshot(path=OUT / f"{name}.png", full_page=True)

        # Filtered state: Japan + Smartphone, 2024
        await page.goto(f"{BASE}/#overview"); await page.wait_for_timeout(3000)
        await page.click('[data-ms="country"] .ms-button'); await page.check('[data-ms="country"] input[value="Japan"]')
        await page.click('[data-ms="country"] [data-a="done"]')
        await page.click('[data-ms="category"] .ms-button'); await page.check('[data-ms="category"] input[value="CAT-4"]')
        await page.click('[data-ms="category"] [data-a="done"]')
        await page.select_option("#f-preset", "2024"); await page.wait_for_timeout(4000)
        await page.screenshot(path=OUT / "overview_filtered.png")
        # Open multi-select
        await page.click('[data-ms="store"] .ms-button'); await page.wait_for_timeout(400)
        await page.screenshot(path=OUT / "filter_dropdown.png", clip={"x": 220, "y": 60, "width": 1000, "height": 520})
        await page.keyboard.press("Escape")
        # Empty state: warranty in 2021 (claims exist only in 2024)
        await page.click("#f-reset"); await page.goto(f"{BASE}/#warranty"); await page.wait_for_timeout(2500)
        await page.select_option("#f-preset", "2021"); await page.wait_for_timeout(3000)
        await page.screenshot(path=OUT / "warranty_empty_state.png")
        # Mobile
        mobile = await browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        await mobile.goto(f"{BASE}/#overview"); await mobile.wait_for_timeout(4500)
        await mobile.screenshot(path=OUT / "mobile_overview.png")
        await browser.close()
    print("console errors:", errors or "none")


asyncio.run(main())
