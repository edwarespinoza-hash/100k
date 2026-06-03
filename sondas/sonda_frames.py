"""
Sonda para inspeccionar el contexto real de Tinbet en AdsPower.
Ejecutar MIENTRAS npm run dev está corriendo con Tinbet abierto.
"""
import asyncio
import httpx
import sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.async_api import async_playwright

TINBET_PROFILE = "k1c5cpeo"

async def main():
    print("=" * 60)
    print("SONDA TINBET — Inspeccionando contexto CDP")
    print("=" * 60)

    res = httpx.get(f'http://local.adspower.net:50325/api/v1/browser/active?user_id={TINBET_PROFILE}').json()
    if 'data' not in res or 'ws' not in res['data']:
        print(f"ERROR: No se puede conectar a AdsPower. Respuesta: {res}")
        return

    ws = res['data']['ws']['puppeteer']
    print(f"WS CDP: {ws}")

    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(ws)

        print(f"\n>>> Contextos disponibles: {len(browser.contexts)}")
        for ci, ctx in enumerate(browser.contexts):
            print(f"\n  [Contexto {ci}] Páginas: {len(ctx.pages)}")
            for pi, page in enumerate(ctx.pages):
                url = page.url
                closed = page.is_closed()
                print(f"    [Página {pi}] cerrada={closed} URL={url}")

                if closed:
                    continue

                # Inspeccionar frames dentro de la página
                print(f"      Frames: {len(page.frames)}")
                for fi, frame in enumerate(page.frames):
                    fname = frame.name or "(sin nombre)"
                    furl = frame.url
                    try:
                        btn_count = await frame.evaluate("() => document.querySelectorAll('button').length")
                        nav_found = await frame.evaluate(
                            "() => !!document.querySelector('button.navigation_eu_fe_NavModeButton_navModeButton__button')"
                        )
                        all_classes = await frame.evaluate("""() => {
                            const btns = document.querySelectorAll('button');
                            return Array.from(btns).slice(0, 10).map(b => b.className.slice(0, 60));
                        }""")
                        print(f"      [Frame {fi}] name='{fname}' url={furl}")
                        print(f"         botones={btn_count} | NavMode_encontrado={nav_found}")
                        for i, cls in enumerate(all_classes):
                            print(f"         btn[{i}] class='{cls}'")
                    except Exception as e:
                        print(f"      [Frame {fi}] ERROR: {e}")

asyncio.run(main())
