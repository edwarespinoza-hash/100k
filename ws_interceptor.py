"""
ws_interceptor.py — Polling approach (probado y funcional)
==========================================================
· Inyecta hook via page.evaluate() (no add_init_script, no Runtime.addBinding)
· Sondea window.__tmCapture[] cada 300ms para extraer datos
· Emite snapshots completos al frontend vía WS (puerto 8765)
"""

import asyncio
import json
import time
import sys
import websockets
import httpx
from pathlib import Path
from playwright.async_api import async_playwright, Page
from keyword_extractor import build_payload
import study_extractor

EXPORT_FILE = Path("normalized_events.jsonl")

# ── Estado global para exportación (solo lo "actual") ────────────────
current_live:      list[dict] = []
current_prematch:  list[dict] = []

def sync_export_file():
    """Sobrescribe el archivo con el estado actual de ambos canales."""
    try:
        all_current = current_live + current_prematch
        with open(EXPORT_FILE, "w", encoding="utf-8") as f:
            for payload in all_current:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        # Enviar lista completa de oportunidades activas para tracking de duracion
        study_extractor.sync_opportunities(all_current)
    except Exception as e:
        print(f"\n[ERROR] sync_export: {e}")

if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

TARGET_URL    = "https://tmoneysport.com/es/home/live"
USER_DATA_DIR = Path("user_data_profile").absolute()

# ── Catálogo de casas (referencia) ───────────────────────────────────
# El filtro activo se gestiona desde el frontend (checklist UI).
# 1xbet, 888sport, bet365, betway, betfair, bwin, betano, betcris,
# codere, coolbet, ecuabet, lsbet, meridianbet, mozzart, novibet,
# pinnacle, pokerstars, retabet, rivalo, stake, sportium, winamax,
# william hill, yajuego, golden palace, apuestatotal, doradobet,
# fortunejack, betfury, tonybet, 20bet, ivibet, duelbits, unibet,
# olimpo.bet, rushbet, betplay, betwarrior, vbet, pentagol,
# betsson, betsafe, inkabet, totogaming, ganaexpress, tinbet

connected_clients: set = set()
frame_queue: asyncio.Queue = None

def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

# ── WebSocket server ──────────────────────────────────────────────────
async def ws_handler(websocket):
    connected_clients.add(websocket)
    log(f"[WS] Frontend conectado ({len(connected_clients)})")
    try:
        import study_extractor
        await websocket.send(json.dumps({
            "type": "study_status",
            "is_paused": getattr(study_extractor, 'is_paused', False)
        }))
        async for message in websocket:
            try:
                data = json.loads(message)
                if data.get("action") == "analyze":
                    id_op = data.get("id_oportunidad")
                    raw_payload = data.get("payload")
                    if id_op and raw_payload:
                        from keyword_extractor import build_payload
                        # Convertir el raw item del frontend a la estructura backend
                        payload = build_payload(raw_payload, channel="live")
                        if payload:
                            click_ts = data.get("click_ts")
                            if click_ts:
                                latency_ms = int((time.time() * 1000) - click_ts)
                                payload["click_ts"] = click_ts
                                log(f"[LATENCY] Clic recibido en Interceptor en {latency_ms}ms")
                            
                            # Asegurar que el id se mantiene
                            payload["id_oportunidad"] = id_op
                            with open("analysis_queue.jsonl", "a", encoding="utf-8") as f:
                                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
                            log(f"[ANALYSIS] Evento encolado desde frontend: {id_op}")
                        else:
                            log(f"[ANALYSIS] Fallo al construir payload para {id_op}")
                    else:
                        log(f"[ANALYSIS] Petición inválida (sin payload o id): {data}")
                elif data.get("action") == "clear_study":
                    import shutil
                    p = Path("d:/100k/study_data")
                    if p.exists():
                        shutil.rmtree(p)
                    import study_extractor
                    study_extractor._active_opportunities.clear()
                    log("[STUDY] Carpeta study_data eliminada y memoria reiniciada.")
                elif data.get("action") == "load_test_event":
                    try:
                        import uuid, os
                        test_path = Path("d:/100k/test_event.json")
                        if not test_path.exists():
                            log("[ERROR] No se encuentra test_event.json")
                            continue
                        with open(test_path, "r", encoding="utf-8") as f:
                            t_ev = json.load(f)
                        fake_id = f"SB-TEST-{uuid.uuid4().hex[:8].upper()}"
                        fake_item = {
                            "id_oportunidad": fake_id,
                            "header": {
                                "id": "SB-SIM-TEST",
                                "sportName": t_ev.get("deporte", "Soccer"),
                                "percent": f"{t_ev.get('profit_esperado', 5.0)}%",
                                "percent_color": "green",
                                "time": t_ev.get("tiempo", "test"),
                                "channel": t_ev.get("canal", "live")
                            },
                            "sections": [
                                {
                                    "book_name": t_ev.get("leg_1", {}).get("bookie", "PINNACLE").upper(),
                                    "event_name": t_ev.get("leg_1", {}).get("evento", "Test"),
                                    "league_name": t_ev.get("leg_1", {}).get("liga", "Test League"),
                                    "market": t_ev.get("leg_1", {}).get("mercado", "Test"),
                                    "odds": t_ev.get("leg_1", {}).get("cuota", 2.0),
                                    "arrowClass": t_ev.get("leg_1", {}).get("direccion_cuota", "up")
                                },
                                {
                                    "book_name": t_ev.get("leg_2", {}).get("bookie", "TINBET").upper(),
                                    "event_name": t_ev.get("leg_2", {}).get("evento", "Test"),
                                    "league_name": t_ev.get("leg_2", {}).get("liga", "Test League"),
                                    "market": t_ev.get("leg_2", {}).get("mercado", "Test"),
                                    "odds": t_ev.get("leg_2", {}).get("cuota", 2.0),
                                    "arrowClass": t_ev.get("leg_2", {}).get("direccion_cuota", "down")
                                }
                            ]
                        }
                        await websocket.send(json.dumps({
                            "type": "force_reserve",
                            "item": fake_item
                        }))
                        log(f"[WS] Evento de prueba cargado en EN ANÁLISIS: {fake_id}")
                    except Exception as e:
                        log(f"[ERROR] load_test_event: {e}")
                elif data.get("action") == "toggle_pause_study":
                    import study_extractor
                    study_extractor.is_paused = not getattr(study_extractor, 'is_paused', False)
                    await broadcast({
                        "type": "study_status",
                        "is_paused": study_extractor.is_paused
                    })
                    log(f"[STUDY] Estudio pausado: {study_extractor.is_paused}")
                elif data.get("action") == "get_results":
                    import study_extractor
                    if not getattr(study_extractor, 'is_paused', False):
                        await websocket.send(json.dumps({
                            "type": "study_error",
                            "message": "Debes pausar el estudio primero para poder ver los resultados."
                        }))
                        continue
                    results = study_extractor.build_study_results()
                    await websocket.send(json.dumps({
                        "type": "study_results",
                        "data": results
                    }))
                    log("[STUDY] Resultados enviados al frontend.")
            except Exception as e:
                log(f"[ERROR] ws_handler msg parse: {e}")
    except Exception as e:
        import traceback
        log(f"[FATAL WS ERROR] {e}")
        log(traceback.format_exc())
    finally:
        connected_clients.discard(websocket)

async def broadcast(data: dict):
    if not connected_clients:
        return
    try:
        msg = json.dumps(data, ensure_ascii=False, allow_nan=False)
    except ValueError:
        import math
        def sanitize(obj):
            if isinstance(obj, float) and (math.isinf(obj) or math.isnan(obj)):
                return 0.0
            elif isinstance(obj, dict):
                return {k: sanitize(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [sanitize(v) for v in obj]
            return obj
        msg = json.dumps(sanitize(data), ensure_ascii=False)

    dead = set()
    for c in list(connected_clients):
        try:
            await c.send(msg)
        except Exception:
            dead.add(c)
    connected_clients.difference_update(dead)

async def queue_worker():
    while True:
        try:
            frame = await frame_queue.get()
            await broadcast(frame)
            frame_queue.task_done()
        except asyncio.CancelledError:
            break
        except Exception:
            pass

# ── JS Hook (inyectado via evaluate, no init_script) ─────────────────
# Guarda snapshots en window.__tmCapture[] para ser sondeado desde Python
HOOK_JS = """
(function() {
    if (window.__tmHooked) return 'already_hooked';
    window.__tmHooked = true;
    window.__tmCapture = [];
    window.__tmChannel = 'unknown';

    const _orig = JSON.parse;
    JSON.parse = function(text, reviver) {
        let result;
        try { result = _orig(text, reviver); }
        catch(e) { throw e; }

        try {
            if (typeof text !== 'string' || text.length < 10) return result;

            // 1. Detectar canal demo-live / demo-prematch
            if (Array.isArray(result) && result.length >= 2 && typeof result[0] === 'string') {
                const n = result[0];
                let ch = null;
                if (n === 'demo-live'     || n === 'live')     ch = 'live';
                if (n === 'demo-prematch' || n === 'prematch') ch = 'prematch';
                
                if (ch) {
                    window.__tmChannel = ch;
                    // Si el servidor envía explícitamente 0 eventos, lo capturamos para limpiar la UI
                    if (Array.isArray(result[1]) && result[1].length === 0) {
                        window.__tmCapture.push({ ch: ch, items: [], ts: Date.now() });
                        if (window.__tmCapture.length > 5) window.__tmCapture.shift();
                    }
                    return result;
                }
            }

            // 2. Detectar array de surebets: [{header, sections}, ...]
            if (Array.isArray(result) && result.length > 0) {
                const f = result[0];
                if (f && typeof f === 'object' && 'header' in f && 'sections' in f) {
                    window.__tmCapture.push({
                        ch:    window.__tmChannel,
                        items: result,
                        ts:    Date.now()
                    });
                    // Mantener solo los 5 más recientes
                    if (window.__tmCapture.length > 5) window.__tmCapture.shift();
                }
            }
        } catch(_) {}

        return result;
    };
    return 'hooked';
})();
"""

async def inject_hook(page: Page) -> bool:
    """Inyecta el hook. Retorna True si tuvo éxito."""
    try:
        result = await page.evaluate(HOOK_JS)
        log(f"[HOOK] Resultado: {result}")
        return True
    except Exception as e:
        log(f"[HOOK] Error al inyectar: {e}")
        return False

async def poll_and_broadcast(page: Page):
    """
    Sondea window.__tmCapture[] cada 300ms.
    Cuando hay datos nuevos, los encola para broadcast.
    """
    last_ts = 0
    no_data_count = 0

    while True:
        try:
            # Leer y vaciar el buffer JS atomicamente
            items = await page.evaluate(
                "(() => { const d = window.__tmCapture || []; window.__tmCapture = []; return d; })()"
            )

            if items:
                no_data_count = 0
                for item in items:
                    ts   = item.get("ts", 0) / 1000
                    ch   = item.get("ch", "unknown")
                    rows = item.get("items", [])

                    if ts <= last_ts:
                        continue
                    last_ts = ts

                    # ── Procesar Payloads Estandarizados ─────────────────────
                    snapshot_payloads = []
                    for raw_row in rows:
                        p = build_payload(raw_row, channel=ch)
                        if p:
                            snapshot_payloads.append(p)
                            raw_row["id_oportunidad"] = p["id_oportunidad"]

                    # Actualizar el canal correspondiente y sincronizar archivo
                    if ch == "live":
                        global current_live
                        current_live = snapshot_payloads
                    else:
                        global current_prematch
                        current_prematch = snapshot_payloads
                    
                    sync_export_file()

                    frame = {
                        "ts":      time.time(),
                        "channel": ch,
                        "count":   len(rows),
                        "items":   rows   # Sin filtrar — el frontend aplica la whitelist
                    }
                    frame_queue.put_nowait(frame)
                    print(f"\r[{ch.upper():>8}] {len(rows):>3} surebets   ", end="", flush=True)

            else:
                no_data_count += 1
                # Cada 20 ciclos sin datos (~6s), re-inyectar el hook por si la página navegó
                if no_data_count % 20 == 0:
                    try:
                        hooked = await page.evaluate("!!window.__tmHooked")
                        if not hooked:
                            log("\n[HOOK] Hook perdido, re-inyectando...")
                            await inject_hook(page)
                    except Exception:
                        pass

        except asyncio.CancelledError:
            break
        except Exception:
            # Página probablemente cerrada o navegando
            await asyncio.sleep(1)
            continue

        await asyncio.sleep(0.3)

# ── Playwright loop ───────────────────────────────────────────────────
async def playwright_loop():
    log("[SYSTEM] Motor de captura iniciado.")
    PROFILE_ID = "k1c4bb9v"
    ADSPOWER_API_URL = f"http://local.adspower.net:50325/api/v1/browser/start?user_id={PROFILE_ID}"

    async with async_playwright() as pw:
        while True:
            context = None
            browser = None
            try:
                log(f"[SYSTEM] Conectando a AdsPower (perfil: {PROFILE_ID})")
                
                async with httpx.AsyncClient() as client:
                    response = await client.get(ADSPOWER_API_URL)
                    data = response.json()
                    
                if data.get("code") != 0:
                    raise Exception(f"Error al iniciar perfil AdsPower: {data.get('msg')}")
                    
                ws_endpoint = data["data"]["ws"]["puppeteer"]
                
                browser = await pw.chromium.connect_over_cdp(ws_endpoint)
                context = browser.contexts[0]
                
                # Buscar la pestaña de tmoneysport SIN cambiar ninguna URL
                page = None
                for p in context.pages:
                    url_lower = p.url.lower()
                    log(f"[TABS] Pestaña encontrada: {p.url}")
                    if "tmoneysport" in url_lower:
                        page = p
                        log(f"[TABS] ✓ Pestaña tmoneysport identificada: {p.url}")
                        break
                
                if not page:
                    log("[TABS] ✗ No se encontró pestaña de tmoneysport. Creando nueva...")
                    page = await context.new_page()
                    log(f"[NAV] Navegando nueva pestaña a {TARGET_URL} ...")
                    try:
                        await page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=60_000)
                    except Exception as e:
                        log(f"[WARN] goto: {e}")
                else:
                    log(f"[TABS] Usando pestaña existente (sin cambiar URL)")

                # Inyectar DESPUÉS de que la página cargue (garantiza que el DOM existe)
                await asyncio.sleep(1.5)
                ok = await inject_hook(page)
                if not ok:
                    log("[ERROR] No se pudo inyectar el hook. Reconectando...")
                    await context.close()
                    await asyncio.sleep(5)
                    continue

                log("[STATUS] Hook activo. Sondeando datos en tiempo real...")

                # Lanzar polling y esperar al cierre de página concurrentemente
                poll_task = asyncio.create_task(poll_and_broadcast(page))
                try:
                    await page.wait_for_event("close", timeout=0)
                except asyncio.CancelledError:
                    poll_task.cancel()
                    raise
                except Exception:
                    pass

                poll_task.cancel()
                log("\n[SYSTEM] Página cerrada. Reconectando en 5s...")

            except asyncio.CancelledError:
                log("[SYSTEM] Cancelado. Cerrando...")
                if browser:
                    try: await browser.close()
                    except Exception: pass
                return
            except Exception as e:
                log(f"\n[ERROR] {e}")
            finally:
                if browser:
                    try: await browser.close()
                    except Exception: pass

            await asyncio.sleep(5)

# ── Main ──────────────────────────────────────────────────────────────
async def main():
    global frame_queue
    frame_queue = asyncio.Queue()

    async with websockets.serve(ws_handler, "localhost", 8765):
        log("[WS] Feed en ws://localhost:8765")
        await asyncio.gather(queue_worker(), playwright_loop())

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[SYSTEM] Detenido.")

