"""
execution_brain.py — Cerebro de Ejecución (Fase 1: Radar Pinnacle)
===================================================================
· Usa mtime del archivo como "signal" (reacciona SOLO cuando cambia)
· Garantiza ejecutar cada id_oportunidad UNA SOLA VEZ
· Se conecta al perfil AdsPower k1c4bb9v ya abierto (/api/v1/browser/active)
· Mapea pestañas, trae Pinnacle al frente e inyecta el search_keyword
· Modo automático: filtra oportunidades por deportes/casas resaltadas
· Cola máxima de 6 oportunidades, procesamiento secuencial
· Almacena resultados en carpeta resultados/
"""

import asyncio
import json
import os
import re
import time
import sys
import random
import httpx
from pathlib import Path
from playwright.async_api import async_playwright, Page

# ── Configuración ─────────────────────────────────────────────────────
PROFILE_ID      = "k1c4bb9v"
ADSPOWER_ACTIVE = f"http://local.adspower.net:50325/api/v1/browser/active?user_id={PROFILE_ID}"

# Perfil AdsPower de Tinbet (ventana independiente)
TINBET_PROFILE_ID = "k1c5cpeo"
ADSPOWER_TINBET   = f"http://local.adspower.net:50325/api/v1/browser/start?user_id={TINBET_PROFILE_ID}"

QUEUE_FILE           = Path("analysis_queue.jsonl")
SIGNAL_INTERVAL      = 0.3   # segundos entre checks de mtime (muy ligero)
AUTO_MODE_FILE       = Path("auto_mode.json")
HIGHLIGHT_FILE       = Path("raw_viewer/public/highlight_rules.json")
NORM_FILE            = Path("normalized_events.jsonl")
RESULTADOS_DIR       = Path("resultados")
MAX_QUEUE            = 6
MAX_EXECUTION_TIMEOUT = 90   # segundos máximos por evento antes de abortar con timeout


# ── Logging ───────────────────────────────────────────────────────────
def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ── Modo automático ───────────────────────────────────────────────────
def is_auto_mode() -> bool:
    """Lee el flag de modo automático desde auto_mode.json."""
    try:
        if AUTO_MODE_FILE.exists():
            data = json.loads(AUTO_MODE_FILE.read_text(encoding="utf-8"))
            return data.get("auto_mode", False)
    except Exception:
        pass
    return False

def load_highlight_rules() -> list[dict]:
    """Carga las reglas de resaltado desde highlight_rules.json."""
    try:
        if HIGHLIGHT_FILE.exists():
            return json.loads(HIGHLIGHT_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []

def opp_matches_highlight(opp: dict) -> bool:
    """Verifica si una oportunidad coincide con las reglas de resaltado."""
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

# ── Resultados ────────────────────────────────────────────────────────
def save_result(opp: dict, status: str, error: str = None, started_at: float = None):
    """Guarda el resultado de una ejecución en la carpeta resultados/."""
    try:
        RESULTADOS_DIR.mkdir(parents=True, exist_ok=True)
        id_op = opp.get("id_oportunidad", "UNKNOWN")
        ts = int(time.time() * 1000)
        filename = f"{ts}_{id_op}.json"
        filepath = RESULTADOS_DIR / filename

        result = {
            "id_oportunidad": id_op,
            "status": status,  # "COINCIDIO", "NO_COINCIDIO", "ERROR"
            "error": error,
            "oportunidad": opp,
            "timestamps": {
                "encolado": opp.get("click_ts"),
                "inicio_analisis": started_at,
                "fin_analisis": time.time() * 1000,
                "duracion_ms": int((time.time() * 1000) - started_at) if started_at else None,
            }
        }
        filepath.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        log(f"[RESULTADO] {status} → {filename}")
    except Exception as e:
        log(f"[RESULTADO] Error guardando resultado: {e}")

# ── Conexión AdsPower (navegador ya abierto) ─────────────────────────
async def get_adspower_ws() -> str:
    """Obtiene el ws.puppeteer del perfil AdsPower activo (Pinnacle/Tmoney)."""
    async with httpx.AsyncClient() as client:
        response = await client.get(ADSPOWER_ACTIVE)
        data = response.json()

    if data.get("code") != 0:
        raise RuntimeError(
            f"AdsPower no disponible: {data.get('msg')} "
            f"— ¿Está el perfil {PROFILE_ID} abierto?"
        )

    ws_endpoint = data["data"]["ws"]["puppeteer"]
    log(f"[ADS] Endpoint CDP obtenido: {ws_endpoint}")
    return ws_endpoint

async def get_tinbet_ws() -> str:
    """Obtiene el ws.puppeteer del perfil AdsPower de Tinbet."""
    async with httpx.AsyncClient() as client:
        response = await client.get(ADSPOWER_TINBET)
        data = response.json()

    if data.get("code") != 0:
        raise RuntimeError(
            f"AdsPower Tinbet no disponible: {data.get('msg')} "
            f"— ¿Está el perfil {TINBET_PROFILE_ID} abierto?"
        )

    ws_endpoint = data["data"]["ws"]["puppeteer"]
    log(f"[ADS-TINBET] Endpoint CDP obtenido: {ws_endpoint}")
    return ws_endpoint

# ── Tab Manager ───────────────────────────────────────────────────────
async def map_tabs(pages: list[Page]) -> dict[str, Page]:
    """
    Mapea {bookie_name: page} según la URL de cada pestaña.
    Busca 'pinnacle' y 'tmoneysport' en las URLs para identificar cada uno.
    """
    bookie_pages: dict[str, Page] = {}
    
    log(f"[TABS] Escaneando {len(pages)} pestañas abiertas...")
    
    for i, page in enumerate(pages):
        url = page.url.lower()
        log(f"[TABS]   [{i}] URL: {url}")
        
        # Identificar Pinnacle - buscar 'pinnacle' en la URL
        if "pinnacle" in url:
            # Verificar que no sea una redirección o página de error
            if "pinnacle.com" in url:
                bookie_pages["pinnacle"] = page
                log(f"[TABS] ✓ Pinnacle identificado en pestaña [{i}] → {page.url}")
            else:
                log(f"[TABS] ⚠ URL contiene 'pinnacle' pero no es 'pinnacle.com': {page.url}")
        
        # Identificar T-Money - buscar 'tmoneysport' en la URL
        elif "tmoneysport" in url:
            # Verificar que sea tmoneysport.com
            if "tmoneysport.com" in url:
                bookie_pages["tmoney"] = page
                log(f"[TABS] ✓ T-Money identificado en pestaña [{i}] → {page.url}")
            else:
                log(f"[TABS] ⚠ URL contiene 'tmoneysport' pero no es 'tmoneysport.com': {page.url}")
        
        # Pestaña no reconocida
        else:
            log(f"[TABS]   [{i}] Pestaña no reconocida (ni pinnacle ni tmoneysport)")
    
    # Verificar que se encontraron ambas pestañas
    if "pinnacle" not in bookie_pages:
        log(f"[TABS] ✗ ERROR: No se encontró pestaña de Pinnacle")
    if "tmoney" not in bookie_pages:
        log(f"[TABS] ℹ  INFO: No se encontró pestaña de T-Money (opcional)")
    
    log(f"[TABS] Mapeo final: {list(bookie_pages.keys())}")
    return bookie_pages

from executors import PinnacleExecutor
from executors.tinbet import TinbetExecutor


# ── Leer todas las oportunidades del archivo ─────────────────────────
def read_all_opportunities() -> list[dict]:
    """Lee todas las líneas válidas del QUEUE_FILE."""
    opps = []
    if not QUEUE_FILE.exists():
        return opps
    for line in QUEUE_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            opps.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return opps

# ── Auto-enqueue ──────────────────────────────────────────────────────
async def auto_scanner(get_pages):
    """
    En modo automático: escanea normalized_events.jsonl buscando
    oportunidades que coincidan con las reglas de resaltado.
    Agrega hasta MAX_QUEUE oportunidades a la cola.
    """
    log("[AUTO] Escáner automático iniciado.")

    processed_ids = set()

    while True:
        await asyncio.sleep(2)  # Escanear cada 2 segundos

        if not is_auto_mode():
            continue

        # Leer cola actual para saber cuántos hay pendientes
        queue_opps = read_all_opportunities()
        pending = [o for o in queue_opps if not o.get("_processed")]
        available_slots = MAX_QUEUE - len(pending)

        if available_slots <= 0:
            continue

        # Leer eventos normalizados
        if not NORM_FILE.exists():
            continue

        try:
            lines = NORM_FILE.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue

        added = 0
        for line in reversed(lines):  # Los más recientes primero
            line = line.strip()
            if not line:
                continue
            try:
                opp = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Verificar si ya fue procesado
            opp_id = opp.get("id_oportunidad", "")
            if opp_id in processed_ids:
                continue

            # Verificar si ya está en la cola
            if any(o.get("id_oportunidad") == opp_id for o in queue_opps):
                processed_ids.add(opp_id)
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

            # Agregar a la cola con timestamp
            opp["click_ts"] = int(time.time() * 1000)
            opp["auto_enqueued"] = True
            with open(QUEUE_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(opp, ensure_ascii=False, default=str) + "\n")

            processed_ids.add(opp_id)
            log(f"[AUTO] ✓ Oportunidad {opp_id} ({opp.get('deporte','')}) agregada automáticamente")
            queue_opps.append(opp)
            added += 1

            if added >= available_slots:
                break

        if added > 0:
            log(f"[AUTO] {added} oportunidades agregadas. Cola: {len(queue_opps)}/{MAX_QUEUE}")

# ── Monitor de Cola — basado en mtime (como un "signal") ─────────────
async def queue_monitor(get_pages):
    """
    Reacciona SOLO cuando el archivo cambia (mtime).
    Procesa cada nueva línea añadida al archivo, permitiendo repetir IDs.
    En modo automático, también escanea oportunidades resaltadas.
    """
    last_line_count: int = 0
    last_mtime: float = 0.0
    _heartbeat_counter: int = 0
    HEARTBEAT_INTERVAL = int(30 / SIGNAL_INTERVAL)  # cada ~30s

    # ── Bootstrap: contar cuántas líneas existen para no re-ejecutar, EXCEPTO recientes
    if QUEUE_FILE.exists():
        all_opps = read_all_opportunities()
        last_line_count = len(all_opps)
        last_mtime = os.path.getmtime(QUEUE_FILE)
        
        # Recuperar clics que se hayan hecho mientras el script iniciaba (o en el último minuto)
        recent_count = 0
        now_ms = time.time() * 1000
        for opp in reversed(all_opps):
            ts = opp.get("click_ts")
            if ts and (now_ms - ts) < 60000:  # 60 segundos de gracia
                recent_count += 1
            else:
                break
                
        if recent_count > 0:
            last_line_count -= recent_count
            log(f"[QUEUE] Bootstrap: {last_line_count} ignoradas, {recent_count} clics recientes recuperados.")
            last_mtime = 0.0
        else:
            log(f"[QUEUE] Bootstrap: {last_line_count} oportunidades pre-existentes ignoradas.")

    mode_str = "AUTOMÁTICO" if is_auto_mode() else "MANUAL"
    log(f"[SIGNAL] Escuchando cambios en '{QUEUE_FILE}' ... (modo: {mode_str})")

    # Lanzar auto-scanner en paralelo
    auto_task = asyncio.create_task(auto_scanner(get_pages))

    while True:
        await asyncio.sleep(SIGNAL_INTERVAL)

        # ── Heartbeat: confirmar que el brain sigue vivo ─────────────
        _heartbeat_counter += 1
        if _heartbeat_counter >= HEARTBEAT_INTERVAL:
            _heartbeat_counter = 0
            mode_str = "AUTO" if is_auto_mode() else "MANUAL"
            log(f"[HEARTBEAT] Brain activo | modo={mode_str} | cola_lineas={last_line_count}")

        try:
            # Log del modo actual si cambió
            current_auto = is_auto_mode()
            
            if not QUEUE_FILE.exists():
                continue

            # ── SIGNAL: ¿cambió el archivo? ──────────────────────────
            current_mtime = os.path.getmtime(QUEUE_FILE)
            if current_mtime <= last_mtime:
                continue   # sin cambio → no hacer nada
            last_mtime = current_mtime

            log("[SIGNAL] ✦ Cambio detectado en la cola.")

            # ── Procesar solo líneas nuevas ────────────────────────────
            all_opps = read_all_opportunities()
            current_line_count = len(all_opps)
            
            if current_line_count > last_line_count:
                new_opps = all_opps[last_line_count:]
                last_line_count = current_line_count
            else:
                new_opps = []

            if not new_opps:
                log("[SIGNAL] No hay oportunidades nuevas en este cambio (posible reescritura).")
                # Ajustar en caso de que el archivo se haya vaciado o editado
                last_line_count = current_line_count
                continue

            for opp in new_opps:
                id_op = opp.get("id_oportunidad", "UNKNOWN")
                click_ts = opp.get("click_ts")
                started_at = time.time() * 1000
                
                if click_ts:
                    latency_ms = int(started_at - click_ts)
                    log(f"[LATENCY] Brain inició procesamiento en {latency_ms}ms desde el clic en UI")

                log(f"[QUEUE] ✦ Nueva oportunidad: {id_op} "
                    f"| {opp.get('deporte','')} | profit: {opp.get('profit_esperado','')}%")

                # ── Detectar casas de apuestas en la oportunidad ──────────
                opp_bookies = set()
                leg_pinnacle = None
                leg_tinbet = None
                for leg_key in ("leg_1", "leg_2"):
                    leg = opp.get(leg_key, {})
                    bookie_raw = leg.get("bookie", "")
                    bookie = bookie_raw.lower()
                    if bookie:
                        opp_bookies.add(bookie)
                    if "pinnacle" in bookie:
                        leg_pinnacle = leg
                    if "tinbet" in bookie:
                        leg_tinbet = leg
                    log(f"[QUEUE] {leg_key}: bookie='{bookie_raw}' → '{bookie}'")

                has_tinbet = "tinbet" in opp_bookies
                log(f"[QUEUE] Casas: {opp_bookies} | Tinbet={'SÍ' if has_tinbet else 'NO'} | Página Tinbet={'SÍ' if get_tinbet_page() else 'NO'}")

                # ── Preparar tareas paralelas ──────────────────────────────
                async def run_pinnacle():
                    """Ejecuta Pinnacle executor y retorna (success, error_msg)."""
                    if not leg_pinnacle:
                        return (False, "Sin leg de Pinnacle")

                    keyword = leg_pinnacle.get("search_keyword", "")
                    mercado = leg_pinnacle.get("mercado", "")
                    log(f"[PINNACLE] keyword='{keyword}'  mercado='{mercado}'")

                    pages = await get_pages()
                    bookie_pages = await map_tabs(pages)

                    if "pinnacle" not in bookie_pages:
                        return (False, "No hay pestaña de Pinnacle")

                    executor = PinnacleExecutor(bookie_pages["pinnacle"])
                    try:
                        nav_success = await executor.execute(opp)
                        return (nav_success, None)
                    except Exception as e:
                        return (False, str(e))
                    finally:
                        log("[QUEUE] 🏁 pinnacle_task finalizado.")

                async def run_tinbet():
                    """Activa la ventana de Tinbet al frente y mueve el ratón."""
                    if "tinbet" not in opp_bookies:
                        return True
                    tinbet_pg = get_tinbet_page()
                    if not tinbet_pg:
                        log("[TINBET] ⚠ No hay página de Tinbet conectada.")
                        return False
                    
                    from executors.tinbet import TinbetExecutor, apuntar_y_clicar_produccion, calibrar_elemento
                    executor = TinbetExecutor(tinbet_pg)
                    try:
                        result = await executor.bring_to_front()
                        if result:
                            ser = get_arduino_serial()
                            if ser:
                                log(f"[TINBET] ── Detección de Iframe BTI ──")
                                frame_bti = tinbet_pg.frame_locator('#btiSportsBookIframe')
                                
                                # =========================================================
                                # PASO 1: ABRIR MENÚ (MODO PRODUCCIÓN - KILL SHOT)
                                # =========================================================
                                selector_boton = 'button.navigation_eu_fe_NavModeButton_navModeButton__button, button:has(div[url*="collapse-expand-icon.svg"])'
                                log(f"[TINBET] ── Acción: Abriendo menú lateral (Iframe) ──")
                                
                                movio, razon = await apuntar_y_clicar_produccion(
                                    page              = frame_bti,
                                    ser               = ser,
                                    selector          = selector_boton,
                                    timeout_ms        = 8_000,
                                    handshake_timeout = 10.0,
                                )
                                
                                if not movio:
                                    log(f"[TINBET] ✗ Falló el Paso 1: {razon}")
                                    return False
                                    
                                log("[TINBET] ✓ Clic físico en el menú realizado con éxito.")
                                
                                # Pausa breve para que el DOM reaccione al clic
                                await asyncio.sleep(random.uniform(0.5, 1.2))
                                
                                # =========================================================
                                # PASO 2: BOTÓN BUSCAR (MODO PRODUCCIÓN - KILL SHOT)
                                # =========================================================
                                selector_buscar = 'button.navigation_eu_fe_BetSearch_button[title="Buscar"], button:has(div[url*="icon.search.svg"])'
                                log(f"[TINBET] ── Acción: Clic en botón Buscar (Iframe) ──")
                                
                                movio_cal, razon_cal = await apuntar_y_clicar_produccion(
                                    page              = frame_bti,
                                    ser               = ser,
                                    selector          = selector_buscar,
                                    timeout_ms        = 8_000,
                                    handshake_timeout = 10.0,
                                )
                                
                                if not movio_cal:
                                    log(f"[TINBET] ✗ Falló el Paso 2 (Clic en Buscar): {razon_cal}")
                                    return False
                                    
                                log("[TINBET] ✓ Clic físico en el botón Buscar realizado con éxito.")
                                
                                # =========================================================
                                # PASO 3: INSERCIÓN BIOMIMÉTICA DE TEXTO (HARDWARE)
                                # =========================================================
                                # Extraer keyword a buscar
                                keyword = ""
                                if leg_tinbet:
                                    keyword = leg_tinbet.get("search_keyword", "")
                                elif leg_pinnacle:
                                    keyword = leg_pinnacle.get("search_keyword", "")
                                    
                                if not keyword:
                                    log("[TINBET] ⚠ No hay keyword de búsqueda definida. Abortando Paso 3.")
                                    return False

                                log(f"[TINBET] ── Acción: Escribiendo vía Hardware '{keyword}' ──")
                                
                                # Pausa humana simulando movimiento de la mano al teclado
                                await asyncio.sleep(random.uniform(0.4, 0.8))
                                
                                # Enviar Texto
                                cmd_text = f"T,{keyword}\n"
                                log(f"[TINBET][HARDWARE] Enviando texto: {cmd_text.strip()}")
                                try:
                                    ser.reset_input_buffer()
                                    ser.write(cmd_text.encode("ascii"))
                                except Exception as e:
                                    log(f"[TINBET] ✗ Error escribiendo texto en serial: {e}")
                                    return False
                                    
                                # Esperar DONE del texto
                                deadline = time.monotonic() + 10.0
                                buffer = ""
                                text_ok = False
                                while time.monotonic() < deadline:
                                    if ser.in_waiting:
                                        chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
                                        buffer += chunk
                                        while "\n" in buffer:
                                            linea, buffer = buffer.split("\n", 1)
                                            if linea.strip() == "DONE":
                                                text_ok = True
                                                break
                                    if text_ok: break
                                    await asyncio.sleep(0.01)
                                    
                                if not text_ok:
                                    log("[TINBET] ✗ Timeout esperando DONE tras tipeo de texto.")
                                    return False
                                    
                                log("[TINBET][HARDWARE] ✓ Texto insertado por Arduino.")
                                
                                # Micro-retraso antes del Enter
                                await asyncio.sleep(random.uniform(0.1, 0.3))
                                
                                # Enviar ENTER
                                cmd_enter = "K,ENTER\n"
                                log(f"[TINBET][HARDWARE] Presionando: ENTER")
                                try:
                                    ser.reset_input_buffer()
                                    ser.write(cmd_enter.encode("ascii"))
                                except Exception as e:
                                    log(f"[TINBET] ✗ Error enviando ENTER: {e}")
                                    return False
                                    
                                # Esperar DONE del Enter
                                deadline = time.monotonic() + 5.0
                                buffer = ""
                                enter_ok = False
                                while time.monotonic() < deadline:
                                    if ser.in_waiting:
                                        chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
                                        buffer += chunk
                                        while "\n" in buffer:
                                            linea, buffer = buffer.split("\n", 1)
                                            if linea.strip() == "DONE":
                                                enter_ok = True
                                                break
                                    if enter_ok: break
                                    await asyncio.sleep(0.01)
                                    
                                if not enter_ok:
                                    log("[TINBET] ✗ Timeout esperando DONE tras presionar ENTER.")
                                    return False
                                    
                                log("[TINBET][HARDWARE] ✓ Búsqueda gatillada (ENTER).")
                                
                                # =========================================================
                                # PASO 4: EVALUACIÓN Y SELECCIÓN DE EVENTO
                                # =========================================================
                                log(f"[TINBET] ── Acción: Esperando resultados de búsqueda ──")
                                
                                import difflib
                                
                                # Extraer nombre del evento completo
                                evento_base = leg_tinbet.get("evento", "") if leg_tinbet else ""
                                if not evento_base:
                                    evento_base = leg_pinnacle.get("evento", "") if leg_pinnacle else ""
                                    
                                if not evento_base:
                                    log("[TINBET] ✗ No se pudo extraer el nombre del evento de la surebet. Abortando Paso 4.")
                                    return False
                                    
                                # Normalizar separadores a ' vs ' para favorecer el fuzzy match
                                surebet_str = evento_base.replace(" - ", " vs ").replace("-", " vs ").lower()
                                
                                try:
                                    container_sel = '.master_fe_SearchResults_cardsWrapper, .master_fe_SearchResults_noMoreResults'
                                    container = frame_bti.locator(container_sel).first
                                    await container.wait_for(state="visible", timeout=12_000)
                                    
                                    clase = await container.get_attribute("class")
                                    if clase and "noMoreResults" in clase:
                                        log("[TINBET] ✗ No se encontraron resultados (noMoreResults). Abortando.")
                                        return False
                                        
                                except Exception as e:
                                    log(f"[TINBET] ✗ Timeout esperando el contenedor de resultados: {e}")
                                    return False
                                    
                                log("[TINBET][MATCHING] Contenedor de resultados cargado.")
                                
                                selector_evento = '.master_fe_SearchResults_cardsWrapper button.master_fe_Event_container'
                                botones_evento = frame_bti.locator(selector_evento)
                                count = await botones_evento.count()
                                
                                if count == 0:
                                    log("[TINBET] ✗ No se encontraron botones de evento dentro del contenedor.")
                                    return False
                                    
                                log(f"[TINBET][MATCHING] Analizando {count} eventos para: '{surebet_str}'")
                                
                                mejor_score = 0.0
                                mejor_boton = None
                                mejor_match_str = ""
                                
                                for i in range(count):
                                    boton = botones_evento.nth(i)
                                    parts = boton.locator('.master_fe_Event_participantName')
                                    p_count = await parts.count()
                                    
                                    if p_count >= 2:
                                        pt1 = await parts.nth(0).inner_text()
                                        pt2 = await parts.nth(1).inner_text()
                                        match_str = f"{pt1.strip()} vs {pt2.strip()}"
                                        
                                        score = difflib.SequenceMatcher(None, surebet_str, match_str.lower()).ratio() * 100
                                        log(f"[TINBET][MATCHING] - '{match_str}' -> Score: {score:.1f}%")
                                        
                                        if score > mejor_score:
                                            mejor_score = score
                                            mejor_boton = boton
                                            mejor_match_str = match_str
                                
                                if mejor_score > 70.0 and mejor_boton is not None:
                                    log(f"[TINBET][MATCHING] ✓ GANADOR: '{mejor_match_str}' (Score: {mejor_score:.1f}%)")
                                    
                                    try:
                                        await mejor_boton.scroll_into_view_if_needed()
                                        await asyncio.sleep(0.5)
                                    except Exception:
                                        pass
                                        
                                    log("[TINBET] ── Acción: Clic en Evento Ganador (Kill Shot) ──")
                                    movio_ev, razon_ev = await apuntar_y_clicar_produccion(
                                        page              = frame_bti,
                                        ser               = ser,
                                        elemento          = mejor_boton,
                                        timeout_ms        = 5_000,
                                        handshake_timeout = 10.0,
                                    )
                                    
                                    if not movio_ev:
                                        log(f"[TINBET] ✗ Falló Kill Shot al evento: {razon_ev}")
                                        return False
                                        
                                    log("[TINBET] ✓ Evento seleccionado físicamente.")
                                else:
                                    log(f"[TINBET] ✗ Ningún evento superó el umbral del 70%. Mejor score: {mejor_score:.1f}%")
                                    return False
                                
                            else:
                                log("[TINBET] ⚠ Arduino no conectado, omitiendo movimiento físico.")
                        return result
                    except Exception as e:
                        log(f"[TINBET] ⚠ Error: {e}")
                        return False
                    finally:
                        log("[QUEUE] 🏁 tinbet_task finalizado.")

                # ── Ejecutar AMBOS en paralelo con timeout global ──────────
                pinnacle_task = asyncio.create_task(run_pinnacle())
                tinbet_task   = asyncio.create_task(run_tinbet())

                try:
                    results = await asyncio.wait_for(
                        asyncio.gather(pinnacle_task, tinbet_task, return_exceptions=True),
                        timeout=MAX_EXECUTION_TIMEOUT
                    )
                    pinnacle_result, _ = results
                except asyncio.TimeoutError:
                    log(f"[QUEUE] ⏰ TIMEOUT ({MAX_EXECUTION_TIMEOUT}s) procesando {id_op} — cancelando tareas")
                    pinnacle_task.cancel()
                    tinbet_task.cancel()
                    save_result(opp, "ERROR", f"Timeout {MAX_EXECUTION_TIMEOUT}s", started_at)
                    continue

                # Procesar resultado de Pinnacle
                if isinstance(pinnacle_result, Exception):
                    log(f"[QUEUE] Error ejecutando Pinnacle: {pinnacle_result}")
                    save_result(opp, "ERROR", str(pinnacle_result), started_at)
                    continue

                nav_success, error_msg = pinnacle_result
                if error_msg and not nav_success:
                    if error_msg == "Sin leg de Pinnacle":
                        log(f"[QUEUE] ℹ  {id_op} sin leg de Pinnacle — saltando.")
                        save_result(opp, "NO_COINCIDIO", error_msg, started_at)
                    else:
                        log(f"[QUEUE] ⚠ {error_msg}")
                        save_result(opp, "ERROR", error_msg, started_at)
                    continue

                if nav_success:
                    status = "COINCIDIO"
                    log(f"[QUEUE] ✓ Resultado para {id_op}: {status}")
                else:
                    status = "NO_COINCIDIO"
                    log(f"[QUEUE] ✗ Resultado para {id_op}: {status}")

                save_result(opp, status, started_at=started_at)

        except Exception as e:
            log(f"[ERROR] queue_monitor: {e}")

# ── Main ──────────────────────────────────────────────────────────────
_tinbet_page: Page | None = None
_arduino_serial = None

def get_tinbet_page() -> Page | None:
    """Retorna la página de Tinbet (si fue conectada)."""
    return _tinbet_page

def get_arduino_serial():
    """Retorna la conexión serial del Arduino (si fue inicializada)."""
    return _arduino_serial

async def main():
    global _tinbet_page
    import os as _os
    log("[BRAIN] ══════════════════════════════════════════")
    log(f"[BRAIN] Cerebro de Ejecución iniciado (PID={_os.getpid()})")
    log(f"[BRAIN] Perfil AdsPower (Pinnacle): {PROFILE_ID}")
    log(f"[BRAIN] Perfil AdsPower (Tinbet):   {TINBET_PROFILE_ID}")
    log(f"[BRAIN] Modo: {'AUTOMÁTICO' if is_auto_mode() else 'MANUAL'}")
    log(f"[BRAIN] Timeout por evento: {MAX_EXECUTION_TIMEOUT}s")
    log("[BRAIN] ══════════════════════════════════════════")

    # ── Conexión a Arduino (Auto-detect al estilo prueba-mouse.py) ──────
    global _arduino_serial
    import serial
    import serial.tools.list_ports
    
    PUERTO_SERIAL = None
    VID_MOUSE = 0x2341
    PID_MOUSE = 0x484C
    
    log("[BRAIN] Escaneando puertos COM para detectar Arduino Mouse...")
    candidatos_vid_pid = []
    candidatos_serie   = []
    
    for p in serial.tools.list_ports.comports():
        hwid = (p.hwid or "").upper()
        # Prioridad 1: coincidencia exacta VID + PID
        if p.vid == VID_MOUSE and p.pid == PID_MOUSE:
            candidatos_vid_pid.append(p.device)
        # Prioridad 2: número de serie conocido en el HWID
        elif "HIDGG" in hwid:
            candidatos_serie.append(p.device)
            
    if candidatos_vid_pid:
        PUERTO_SERIAL = candidatos_vid_pid[0]
        log(f"[BRAIN] Arduino Mouse encontrado por VID/PID: {PUERTO_SERIAL}")
    elif candidatos_serie:
        PUERTO_SERIAL = candidatos_serie[0]
        log(f"[BRAIN] Arduino Mouse encontrado por n/s HIDGG: {PUERTO_SERIAL}")
    else:
        log("[BRAIN] ⚠ No se encontró el Arduino Mouse. Verifica la conexión USB.")
        
    if PUERTO_SERIAL:
        BAUD_RATE = 115200
        try:
            _arduino_serial = serial.Serial(PUERTO_SERIAL, BAUD_RATE, timeout=2)
            log(f"[BRAIN] Arduino conectado exitosamente en {PUERTO_SERIAL} @ {BAUD_RATE}")
            await asyncio.sleep(0.5) # Pequeña pausa de inicialización
            _arduino_serial.reset_input_buffer()
        except Exception as e:
            log(f"[BRAIN] ⚠ No se pudo abrir {PUERTO_SERIAL}: {e}")
            _arduino_serial = None
    else:
        _arduino_serial = None

    ws_endpoint = await get_adspower_ws()

    # Conectar a Tinbet (perfil independiente)
    tinbet_page = None
    try:
        tinbet_ws = await get_tinbet_ws()
    except Exception as e:
        log(f"[BRAIN] ⚠ No se pudo conectar a Tinbet: {e}")
        tinbet_ws = None

    # Pequeño retraso para no chocar con la conexión CDP de ws_interceptor.py
    await asyncio.sleep(2)

    async with async_playwright() as pw:
        # ── Conectar al perfil principal (Pinnacle/Tmoney) ──────────
        browser = await pw.chromium.connect_over_cdp(ws_endpoint)
        context = browser.contexts[0]

        log(f"[BRAIN] Conectado (Pinnacle). Pestañas: {len(context.pages)}")
        for p in context.pages:
            log(f"         · {p.url}")

        # ── Conectar al perfil de Tinbet ────────────────────────────
        if tinbet_ws:
            try:
                tinbet_browser = await pw.chromium.connect_over_cdp(tinbet_ws)
                tinbet_context = tinbet_browser.contexts[0]

                log(f"[BRAIN] Conectado (Tinbet). Pestañas: {len(tinbet_context.pages)}")
                for p in tinbet_context.pages:
                    log(f"         · {p.url}")

                # Buscar pestaña con "tinbet" en la URL
                for p in tinbet_context.pages:
                    if "tinbet" in p.url.lower():
                        tinbet_page = p
                        log(f"[BRAIN] ✓ Pestaña Tinbet encontrada: {p.url}")
                        break

                if not tinbet_page:
                    log("[BRAIN] ⚠ No se encontró pestaña de Tinbet.")
            except Exception as e:
                log(f"[BRAIN] ⚠ Error conectando a Tinbet: {e}")

        _tinbet_page = tinbet_page

        async def get_pages():
            return context.pages

        await queue_monitor(get_pages)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[BRAIN] Detenido.")
