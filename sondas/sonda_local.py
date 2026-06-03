import asyncio
import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.async_api import async_playwright

async def main():
    url = "https://tinbet.pe/sportsbook/F%C3%BAtbol/Am%C3%A9rica-del-Sur/Copa-Libertadores/Flamengo-vs-Estudiantes-La-Plata/840049441707929600"
    print(f"Abriendo {url}...")
    
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle")
        
        # Esperar a que la página renderice (a veces las SPAs tardan)
        await page.wait_for_timeout(5000)
        
        print("\n--- Buscando lupa ---")
        locators = await page.locator("button, [class*='search' i], [class*='NavModeButton' i]").all()
        found = 0
        for i, el in enumerate(locators):
            try:
                cls = await el.evaluate("e => e.className")
                if "NAVMODE" in cls.upper() or "SEARCH" in cls.upper() or "LUPA" in cls.upper():
                    html_el = await el.evaluate("e => e.outerHTML")
                    print(f"[{i}] {cls}: {html_el[:150]}...")
                    found += 1
            except Exception:
                pass
        
        if found == 0:
            print("No se encontró ningún botón de búsqueda.")
            html = await page.content()
            with open(r"d:\100k\sondas\local_page.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("Página completa guardada en sondas/local_page.html para análisis.")
            
        await browser.close()

asyncio.run(main())
