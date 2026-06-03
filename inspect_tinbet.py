import asyncio
import httpx
import sys
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright

sys.stdout.reconfigure(encoding="utf-8")

async def main():
    try:
        res = httpx.get('http://local.adspower.net:50325/api/v1/browser/active?user_id=k1c5cpeo').json()
        if 'data' not in res or 'ws' not in res['data']:
            print("No se pudo conectar a AdsPower.")
            return
            
        ws = res['data']['ws']['puppeteer']
        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(ws)
            page = browser.contexts[0].pages[0]
            
            print(f"Buscando en: {page.url}")
            
            # Buscar cualquier elemento que contenga "Buscar"
            print("\n--- Elementos con texto 'Buscar' ---")
            elements = await page.locator('text="Buscar"').all()
            for i, el in enumerate(elements):
                try:
                    tag = await el.evaluate('el => el.tagName')
                    classes = await el.evaluate('el => el.className')
                    visible = await el.is_visible()
                    print(f"[{i}] {tag} | class: {classes} | visible: {visible}")
                except Exception as e:
                    print(f"[{i}] Error: {e}")
                    
            # Buscar botones de lupa típicos (SVG o icon search)
            print("\n--- Elementos con clase 'search' ---")
            search_els = await page.locator('[class*="search" i]').all()
            for i, el in enumerate(search_els[:10]):  # Limitar a 10
                try:
                    tag = await el.evaluate('el => el.tagName')
                    classes = await el.evaluate('el => el.className')
                    visible = await el.is_visible()
                    print(f"[{i}] {tag} | class: {classes} | visible: {visible}")
                except:
                    pass

    except Exception as e:
        print(f"Error general: {e}")

asyncio.run(main())
