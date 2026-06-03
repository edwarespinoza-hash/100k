import asyncio
import httpx
import json
import sys
from playwright.async_api import async_playwright

sys.stdout.reconfigure(encoding="utf-8")

async def main():
    try:
        print("Iniciando sonda en AdsPower...")
        res = httpx.get('http://local.adspower.net:50325/api/v1/browser/active?user_id=k1c5cpeo').json()
        if 'data' not in res or 'ws' not in res['data']:
            print("No se pudo conectar a AdsPower.")
            return
            
        ws = res['data']['ws']['puppeteer']
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(ws)
            # Find tinbet tab
            page = None
            for p in browser.contexts[0].pages:
                if not p.is_closed() and "tinbet" in p.url.lower():
                    page = p
                    break
            if not page:
                if browser.contexts[0].pages:
                    page = browser.contexts[0].pages[-1]
                else:
                    print("No pages found")
                    return
            
            print(f"Sonda conectada a: {page.url}")
            
            # Guardar HTML completo
            html = await page.content()
            with open(r"d:\100k\sondas\tinbet_full.html", "w", encoding="utf-8") as f:
                f.write(html)
            print("HTML guardado en sondas/tinbet_full.html")
            
            # Guardar screenshot
            await page.screenshot(path=r"d:\100k\sondas\tinbet_screenshot.png", full_page=True)
            print("Captura de pantalla guardada en sondas/tinbet_screenshot.png")
            
            # Buscar elementos sospechosos
            elementos = []
            locators = await page.locator("button, [class*='search' i], [class*='NavModeButton' i]").all()
            print(f"Evaluando {len(locators)} elementos candidatos...")
            for i, el in enumerate(locators):
                try:
                    tag = await el.evaluate("e => e.tagName")
                    cls = await el.evaluate("e => e.className")
                    vis = await el.is_visible()
                    if vis and ("NAVMODE" in cls.upper() or "SEARCH" in cls.upper()):
                        html_el = await el.evaluate("e => e.outerHTML")
                        elementos.append({"tag": tag, "class": cls, "html": html_el})
                except Exception:
                    pass
            
            with open(r"d:\100k\sondas\tinbet_elements.json", "w", encoding="utf-8") as f:
                json.dump(elementos, f, indent=2)
            print(f"Elementos clave guardados en sondas/tinbet_elements.json ({len(elementos)} encontrados)")
            
    except Exception as e:
        print(f"Error en sonda: {e}")

asyncio.run(main())
