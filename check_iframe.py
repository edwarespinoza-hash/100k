import asyncio
import httpx
import sys
sys.stdout.reconfigure(encoding='utf-8')
from playwright.async_api import async_playwright

async def main():
    res = httpx.get('http://local.adspower.net:50325/api/v1/browser/active?user_id=k1c5cpeo').json()
    ws = res['data']['ws']['puppeteer']
    
    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(ws)
        page = browser.contexts[0].pages[0]
        
        frames = page.frames
        print(f"URL: {page.url}")
        print(f"Total frames: {len(frames)}")
        for f in frames:
            print(f" - Frame name/url: {f.name} | {f.url}")
            
        iframe = await page.query_selector('#btiSportsBookIframe')
        if iframe:
            print("Found #btiSportsBookIframe!")
            # Also check if the 'Buscar' button exists inside
            try:
                # The frame object
                bti_frame = await iframe.content_frame()
                if bti_frame:
                    search_btn = await bti_frame.query_selector('button.navigation_eu_fe_BetSearch_button[title="Buscar"], button:has(div[url*="icon.search.svg"])')
                    if search_btn:
                        print("Search button FOUND in iframe!")
                    else:
                        print("Search button NOT found in iframe!")
            except Exception as e:
                print("Error looking into iframe:", e)
        else:
            print("#btiSportsBookIframe NOT FOUND on the main page.")

asyncio.run(main())
