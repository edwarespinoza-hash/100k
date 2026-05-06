"""
probe_ws.py — Sonda Avanzada de Reconocimiento T-Money Sport
=============================================================
Abre la página, espera 45 segundos y vuelca TODOS los eventos de
red (WebSockets, Server-Sent Events, Fetch, y XHR) a `probe_output.jsonl`.
"""

import asyncio
import json
import time
from pathlib import Path
from playwright.async_api import async_playwright

OUTPUT = Path("probe_output.jsonl")
WAIT_S = 45   # segundos de captura


async def probe():
    print(f"[PROBE] Sonda activa por {WAIT_S} segundos...")
    OUTPUT.write_text("")

    HOOK = """
    (function(){
        const orig = window.WebSocket;
        window.__probe = [];
        function H(url,p){
            const ws = p ? new orig(url,p) : new orig(url);
            ws.addEventListener('message', ev => {
                window.__probe.push({ts:Date.now(),type:'ws',url,raw:typeof ev.data==='string'?ev.data:'[bin]'});
            });
            return ws;
        }
        H.prototype = orig.prototype;
        window.WebSocket = H;
        const origES = window.EventSource;
        function HE(url,i){
            const es = i ? new origES(url,i) : new origES(url);
            es.addEventListener('message', ev => {
                window.__probe.push({ts:Date.now(),type:'sse',url,raw:ev.data});
            });
            return es;
        }
        HE.prototype = origES.prototype;
        window.EventSource = HE;
        console.log('[Probe] hooks instalados');
    })();
    """

    async with async_playwright() as pw:
        # Usamos el perfil local para asegurar que la sesión iniciada funcione
        USER_DATA_DIR = Path("user_data_profile").absolute()
        print(f"[PROBE] Lanzando Chromium con perfil en: {USER_DATA_DIR}")
        
        ctx = await pw.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
            viewport={"width": 1440, "height": 900}
        )
        await ctx.add_init_script(HOOK)
        
        if len(ctx.pages) > 0:
            page = ctx.pages[0]
        else:
            page = await ctx.new_page()

        # Activar CDP para Websockets
        client = await page.context.new_cdp_session(page)
        await client.send("Network.enable")

        all_frames = []

        # CDP WS
        def on_ws_frame(ev):
            payload = ev.get("response", {}).get("payloadData", "")
            if payload:
                all_frames.append({"ts": time.time(), "type": "ws_cdp",
                                   "url": ev.get("url",""), "raw": payload})

        client.on("Network.webSocketFrameReceived", on_ws_frame)

        # XHR/Fetch
        async def on_response(response):
            if response.request.resource_type in ["fetch", "xhr"]:
                url = response.url
                # Ignorar estáticos
                if any(x in url for x in [".png", ".jpg", ".css", ".js", ".woff", ".svg"]):
                    return
                # Ignorar OPTIONS
                if response.request.method == "OPTIONS":
                    return
                try:
                    text = await response.text()
                    if text and len(text) > 5:
                        all_frames.append({
                            "ts": time.time(),
                            "type": response.request.resource_type,
                            "url": url,
                            "raw": text
                        })
                except Exception:
                    pass

        page.on("response", on_response)

        print("[PROBE] Cargando tmoneysport.com/es/home/live ...")
        try:
            await page.goto("https://tmoneysport.com/es/home/live", wait_until="domcontentloaded", timeout=60_000)
        except Exception as e:
            print(f"[WARN] goto timeout o error: {e}")

        print(f"[PROBE] Página cargada. Capturando tráfico HTTP/WS/SSE por {WAIT_S}s...")
        await asyncio.sleep(WAIT_S)

        # Recoger frames del hook JS (por si CDP falla o elude)
        js_frames = await page.evaluate("window.__probe || []")
        
        for f in js_frames:
            all_frames.append(f)

        print(f"\n[OK] Total frames/peticiones capturados: {len(all_frames)}")
        
        with OUTPUT.open("w", encoding="utf-8") as f:
            for frame in all_frames:
                f.write(json.dumps(frame, ensure_ascii=False) + "\n")

        print(f"\n[OK] Guardado en {OUTPUT}")
        print("\n── Muestra de frames (primeros 3) ───────────────────────")
        for frame in all_frames[:3]:
            raw = str(frame.get("raw",""))[:200]
            print(f"  [{frame['type'].upper()}] URL: {frame.get('url', '')[:100]}")
            print(f"  {raw}...")
            print()

        await ctx.close()


if __name__ == "__main__":
    asyncio.run(probe())
