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

# ── MARCADOR_DE_LOGS: Cambia esto a True para ver todos los logs en el terminal ──
SHOW_DEBUG_LOGS = False

def log(msg: str):
    if not SHOW_DEBUG_LOGS:
        return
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
        # Enviar estado actual del modo automático
        auto_path = Path("d:/100k/auto_mode.json")
        try:
            auto_mode = False
            if auto_path.exists():
                auto_mode = json.loads(auto_path.read_text(encoding="utf-8")).get("auto_mode", False)
            await websocket.send(json.dumps({
                "type": "auto_mode_status",
                "auto_mode": auto_mode
            }))
        except Exception:
            pass
        # Enviar IDs ya analizados (para marcar en rojo en el frontend)
        try:
            analyzed = []
            if RESULTADOS_DIR.exists():
                for fp in RESULTADOS_DIR.glob("*.json"):
                    try:
                        d = json.loads(fp.read_text(encoding="utf-8"))
                        aid = d.get("id_oportunidad")
                        if aid:
                            analyzed.append(aid)
                    except Exception:
                        pass
            if analyzed:
                await websocket.send(json.dumps({
                    "type": "analyzed_ids",
                    "ids": analyzed
                }))
        except Exception:
            pass
        async for message in websocket:
            try:
                data = json.loads(message)
                if data.get("action") == "analyze":
                    id_op = data.get("id_oportunidad")
                    raw_payload = data.get("payload")
                    if id_op and raw_payload:
                        from keyword_extractor import build_payload
                        # Detectar canal desde el header del raw_payload
                        channel = raw_payload.get("header", {}).get("channel", "live")
                        if channel not in ("live", "prematch"):
                            channel = "live"
                        # Convertir el raw item del frontend a la estructura backend
                        payload = build_payload(raw_payload, channel=channel)
                        if payload:
                            click_ts = data.get("click_ts")
                            if click_ts:
                                latency_ms = int((time.time() * 1000) - click_ts)
                                payload["click_ts"] = click_ts
                                log(f"[LATENCY] Clic recibido en Interceptor en {latency_ms}ms")
                            
                            # IMPORTANTE: preservar el id_oportunidad original del frontend
                            # (el build_payload genera uno nuevo por SHA1, pero el frontend
                            # trackea con el id que él mismo asignó)
                            payload["id_oportunidad"] = id_op
                            # Marcar como encolado manualmente (no auto)
                            payload["auto_enqueued"] = False
                            with open("analysis_queue.jsonl", "a", encoding="utf-8") as f:
                                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
                            log(f"[ANALYSIS] Evento encolado desde frontend: {id_op} | canal={channel} | leg_1={payload.get('leg_1',{}).get('bookie','')} | leg_2={payload.get('leg_2',{}).get('bookie','')}")
                        else:
                            log(f"[ANALYSIS] Fallo al construir payload para {id_op} — raw_payload={json.dumps(raw_payload)[:200]}")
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
                elif data.get("action") == "toggle_auto_mode":
                    auto_path = Path("d:/100k/auto_mode.json")
                    try:
                        current = False
                        if auto_path.exists():
                            current = json.loads(auto_path.read_text(encoding="utf-8")).get("auto_mode", False)
                        new_val = not current
                        auto_path.write_text(json.dumps({"auto_mode": new_val}), encoding="utf-8")
                        await broadcast({
                            "type": "auto_mode_status",
                            "auto_mode": new_val
                        })
                        log(f"[AUTO] Modo automático: {'ACTIVADO' if new_val else 'DESACTIVADO'}")
                    except Exception as e:
                        log(f"[AUTO] Error toggling auto mode: {e}")
                elif data.get("action") == "reset_stats":
                    try:
                        import shutil
                        res_dir = Path("d:/100k/resultados")
                        if res_dir.exists():
                            shutil.rmtree(res_dir)
                        res_dir.mkdir(parents=True, exist_ok=True)
                        _result_processed.clear()
                        await broadcast({
                            "type": "analysis_stats",
                            "stats": {"total": 0, "errores": 0, "coincidieron": 0, "no_coincidieron": 0}
                        })
                        log("[STATS] Contadores reiniciados y carpeta resultados/ limpiada.")
                    except Exception as e:
                        log(f"[STATS] Error reiniciando stats: {e}")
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

# ── Modo automático ───────────────────────────────────────────────────
AUTO_MODE_FILE = Path("auto_mode.json")
HIGHLIGHT_FILE = Path("raw_viewer/public/highlight_rules.json")
MAX_QUEUE_AUTO = 6

def is_auto_mode() -> bool:
    try:
        if AUTO_MODE_FILE.exists():
            return json.loads(AUTO_MODE_FILE.read_text(encoding="utf-8")).get("auto_mode", False)
    except Exception:
        pass
    return False

def load_highlight_rules() -> list[dict]:
    try:
        if HIGHLIGHT_FILE.exists():
            return json.loads(HIGHLIGHT_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []

def opp_matches_highlight(opp: dict) -> bool:
    rules = load_highlight_rules()
    if not rules:
        return False
    deporte = opp.get("deporte", "").lower()
    bookies = set()
    for leg_key in ("leg_1", "leg_2"):
        leg = opp.get(leg_key, {})
        bookie = leg.get("bookie", "").lower()
        if bookie:
            bookies.add(bookie)
    for rule in rules:
        rule_sport = rule.get("deporte", "").lower()
        rule_casas = [c.lower() for c in rule.get("casas", [])]
        if deporte == rule_sport and all(c in bookies for c in rule_casas):
            return True
    return False

def norm_to_frontend_item(opp: dict) -> dict:
    """Convierte un evento normalizado al formato que espera el frontend (force_reserve)."""
    leg1 = opp.get("leg_1", {})
    leg2 = opp.get("leg_2", {})
    profit = opp.get("profit_esperado", 0)
    return {
        "id_oportunidad": opp.get("id_oportunidad", ""),
        "header": {
            "id": opp.get("id_oportunidad", ""),
            "sportName": opp.get("deporte", ""),
            "percent": f"{profit}%",
            "percent_color": "green" if profit > 0 else "grey",
            "time": opp.get("tiempo", "—"),
            "channel": opp.get("canal", "live"),
        },
        "sections": [
            {
                "book_name": leg1.get("bookie", "").upper(),
                "event_name": leg1.get("evento", ""),
                "league_name": leg1.get("liga", ""),
                "market": leg1.get("mercado", ""),
                "odds": leg1.get("cuota", 0),
                "arrowClass": leg1.get("direccion_cuota", "up"),
            },
            {
                "book_name": leg2.get("bookie", "").upper(),
                "event_name": leg2.get("evento", ""),
                "league_name": leg2.get("liga", ""),
                "market": leg2.get("mercado", ""),
                "odds": leg2.get("cuota", 0),
                "arrowClass": leg2.get("direccion_cuota", "down"),
            },
        ]
    }

async def auto_scanner():
    """
    Escanea normalized_events.jsonl cada 2s en modo automático.
    Agrega oportunidades resaltadas a 'EN ANÁLISIS' (force_reserve)
    y las encola en analysis_queue.jsonl para execution_brain.
    """
    log("[AUTO] Escáner automático iniciado.")
    processed_ids: set[str] = set()

    while True:
        await asyncio.sleep(2)

        if not is_auto_mode():
            continue

        if not EXPORT_FILE.exists():
            continue

        try:
            lines = EXPORT_FILE.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue

        added = 0
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                opp = json.loads(line)
            except json.JSONDecodeError:
                continue

            opp_id = opp.get("id_oportunidad", "")
            if not opp_id or opp_id in processed_ids:
                continue

            # Verificar si coincide con las reglas de resaltado
            if not opp_matches_highlight(opp):
                continue

            # Verificar que tenga leg de Pinnacle
            has_pinnacle = False
            for leg_key in ("leg_1", "leg_2"):
                leg = opp.get(leg_key, {})
                if "pinnacle" in leg.get("bookie", "").lower():
                    has_pinnacle = True
                    break
            if not has_pinnacle:
                continue

            # Convertir al formato del frontend y enviar force_reserve
            frontend_item = norm_to_frontend_item(opp)
            await broadcast({
                "type": "force_reserve",
                "item": frontend_item
            })

            # Encolar para execution_brain
            opp["click_ts"] = int(time.time() * 1000)
            opp["auto_enqueued"] = True
            with open("analysis_queue.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(opp, ensure_ascii=False, default=str) + "\n")

            processed_ids.add(opp_id)
            log(f"[AUTO] ✓ {opp_id} ({opp.get('deporte','')}) → EN ANÁLISIS + cola")
            added += 1

            if added >= MAX_QUEUE_AUTO:
                break

        if added > 0:
            log(f"[AUTO] {added} oportunidades agregadas automáticamente.")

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
                    if SHOW_DEBUG_LOGS:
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

        await asyncio.sleep(0.5)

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

# ── Result watcher: monitorea resultados y envía remove_reserve + stats ─
RESULTADOS_DIR = Path("resultados")
_result_processed: set[str] = set()

def _calc_stats() -> dict:
    """Calcula estadísticas desde los archivos en resultados/."""
    stats = {"total": 0, "errores": 0, "coincidieron": 0, "no_coincidieron": 0}
    try:
        if not RESULTADOS_DIR.exists():
            return stats
        for fp in RESULTADOS_DIR.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                stats["total"] += 1
                st = data.get("status", "")
                if st == "ERROR":
                    stats["errores"] += 1
                elif st == "COINCIDIO":
                    stats["coincidieron"] += 1
                elif st == "NO_COINCIDIO":
                    stats["no_coincidieron"] += 1
            except Exception:
                pass
    except Exception:
        pass
    return stats

async def result_watcher():
    """
    Monitorea la carpeta resultados/ cada 1s.
    Cuando aparece un nuevo resultado:
    1. Envía 'remove_reserve' al frontend para sacarlo de EN ANÁLISIS
    2. Calcula y envía estadísticas actualizadas
    """
    log("[RESULTS] Watcher de resultados iniciado.")
    RESULTADOS_DIR.mkdir(parents=True, exist_ok=True)
    
    is_first_run = True

    while True:
        await asyncio.sleep(1)
        try:
            new_results = []
            for fp in RESULTADOS_DIR.glob("*.json"):
                if fp.name not in _result_processed:
                    _result_processed.add(fp.name)
                    try:
                        data = json.loads(fp.read_text(encoding="utf-8"))
                        new_results.append(data)
                    except Exception:
                        pass

            for data in new_results:
                id_op = data.get("id_oportunidad", "")
                status = data.get("status", "UNKNOWN")
                
                if not is_first_run:
                    log(f"[RESULTS] Completado: {id_op} → {status}")

                # Enviar remove_reserve SOLO en modo automático.
                # En modo manual el usuario necesita ver la tarjeta para inspeccionar errores.
                opp_data = data.get("oportunidad", {})
                was_auto = opp_data.get("auto_enqueued", False)
                if id_op and was_auto:
                    await broadcast({
                        "type": "remove_reserve",
                        "id_oportunidad": id_op
                    })
                elif id_op and not was_auto:
                    # Modo manual: notificar resultado pero mantener la tarjeta
                    await broadcast({
                        "type": "analysis_result",
                        "id_oportunidad": id_op,
                        "status": status,
                        "error": data.get("error")
                    })

            # Si hubo nuevos resultados, enviar stats actualizadas
            if new_results:
                stats = _calc_stats()
                await broadcast({
                    "type": "analysis_stats",
                    "stats": stats
                })
                if not is_first_run:
                    log(f"[RESULTS] Stats: {stats}")
            
            is_first_run = False
        except Exception as e:
            log(f"[RESULTS] Error en watcher: {e}")

# ── Main ──────────────────────────────────────────────────────────────
async def main():
    global frame_queue
    frame_queue = asyncio.Queue()

    async with websockets.serve(ws_handler, "localhost", 8765):
        log("[WS] Feed en ws://localhost:8765")
        await asyncio.gather(queue_worker(), auto_scanner(), result_watcher(), playwright_loop())

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[SYSTEM] Detenido.")

