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


# ── MARCADOR_DE_LOGS: Cambia esto a True para ver todos los logs en el terminal ──
SHOW_DEBUG_LOGS = True

def log(msg: str):
    if not SHOW_DEBUG_LOGS:
        allowed = (
            "Arduino conectado exitosamente" in msg or
            "Conectado (Pinnacle)." in msg or
            "Conectado (Tinbet)." in msg or
            "[TINBET]" in msg or
            "· https://" in msg
        )
        if not allowed:
            return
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

    if data.get("code") != 0 or "ws" not in data.get("data", {}):
        status = data.get("data", {}).get("status", "desconocido")
        raise RuntimeError(
            f"AdsPower Pinnacle no está activo (estado: {status}). "
            f"Asegúrate de que el perfil {PROFILE_ID} esté abierto en AdsPower."
        )

    ws_endpoint = data["data"]["ws"]["puppeteer"]
    log(f"[ADS] Endpoint CDP obtenido: {ws_endpoint}")
    return ws_endpoint

async def get_tinbet_ws() -> str:
    """Obtiene el ws.puppeteer del perfil AdsPower de Tinbet."""
    async with httpx.AsyncClient() as client:
        response = await client.get(ADSPOWER_TINBET)
        data = response.json()

    if data.get("code") != 0 or "ws" not in data.get("data", {}):
        raise RuntimeError(
            f"AdsPower Tinbet no disponible: {data.get('msg')} "
            f"— ¿Se pudo iniciar el perfil {TINBET_PROFILE_ID}?"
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

# ── Registro global de oportunidades expiradas ──────────────────────
# Cualquier ID que aparezca aquí será ignorado/cancelado inmediatamente.
_expired_ids: set[str] = set()

async def scanner_cleaner():
    """
    Tarea de fondo que revisa continuamente la cola vs el escáner.
    Si un ID encolado ya no aparece en normalized_events.jsonl,
    lo agrega a _expired_ids y lo elimina físicamente de la cola.
    """
    while True:
        await asyncio.sleep(1)  # Verificar cada segundo
        if not is_auto_mode():
            continue
        try:
            if not NORM_FILE.exists() or not QUEUE_FILE.exists():
                continue

            # Leer IDs activos del escáner en vivo
            try:
                norm_content = NORM_FILE.read_text(encoding="utf-8")
            except Exception:
                continue

            # Leer cola actual
            queue_lines = QUEUE_FILE.read_text(encoding="utf-8").splitlines()
            alive_lines = []
            purged = []

            for line in queue_lines:
                line_s = line.strip()
                if not line_s:
                    continue
                try:
                    opp = json.loads(line_s)
                    opp_id = opp.get("id_oportunidad", "")
                    if opp_id and f'"{opp_id}"' not in norm_content:
                        # Ya no está en el escáner: marcar como expirado
                        if opp_id not in _expired_ids:
                            _expired_ids.add(opp_id)
                            purged.append(opp_id)
                    else:
                        alive_lines.append(line_s)
                except Exception:
                    alive_lines.append(line_s)  # Conservar líneas que no se puedan parsear

            if purged:
                # Reescribir la cola solo con los eventos vivos
                with open(QUEUE_FILE, "w", encoding="utf-8") as f:
                    for l in alive_lines:
                        f.write(l + "\n")
                log(f"[CLEANER] 🗑️ {len(purged)} oportunidades expiradas purgadas de la cola: {purged}")

        except Exception as e:
            log(f"[CLEANER] Error: {e}")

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

                # ── VERIFICACIÓN PREVIA: ¿Ya está marcado como expirado? ─────────────────
                if is_auto_mode() and id_op in _expired_ids:
                    log(f"[QUEUE] ⏭️ {id_op} ya expiró — descartando sin procesar.")
                    save_result(opp, "ERROR", "Oportunidad expiró antes de ser procesada.", started_at)
                    continue
                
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
                    
                    from executors.tinbet import TinbetExecutor, apuntar_y_clicar_produccion, calibrar_elemento, scroll_con_arduino
                    from executors import tinbet_soccer_rules, tinbet_tennis_rules
                    executor = TinbetExecutor(tinbet_pg)
                    try:
                        result = await executor.bring_to_front()
                        if result:
                            ser = get_arduino_serial()
                            if ser:
                                # =========================================================
                                # PASO 0: LOCALIZAR EL FRAME CORRECTO
                                # El contenido real de Tinbet está en un iframe sin URL.
                                # El frame principal (index 0) solo tiene 2 botones de login.
                                # =========================================================
                                log(f"[TINBET] Buscando frame correcto entre {len(tinbet_pg.frames)} frames...")
                                frame_tinbet = None
                                for _fi, _fr in enumerate(tinbet_pg.frames):
                                    try:
                                        _nav_found = await _fr.evaluate(
                                            "() => !!document.querySelector('button.navigation_eu_fe_NavModeButton_navModeButton__button')"
                                        )
                                        _btn_count = await _fr.evaluate("() => document.querySelectorAll('button').length")
                                        log(f"[TINBET]   Frame[{_fi}] url='{_fr.url[:60]}' botones={_btn_count} NavMode={_nav_found}")
                                        if _nav_found:
                                            frame_tinbet = _fr
                                            log(f"[TINBET] ✓ Frame correcto encontrado: Frame[{_fi}]")
                                            break
                                    except Exception as _fe:
                                        log(f"[TINBET]   Frame[{_fi}] error: {type(_fe).__name__}")

                                if frame_tinbet is None:
                                    log("[TINBET] ✗ No se encontró frame con botones de Tinbet. Abortando.")
                                    return False

                                # =========================================================
                                # VERIFICACIÓN INTELIGENTE (BYPASS PASO 1)
                                # Nota: usar frame_tinbet en lugar de tinbet_pg
                                # =========================================================
                                primer_movimiento = True
                                selector_buscar = 'button.navigation_eu_fe_BetSearch_button[title="Buscar"]'
                                boton_buscar = frame_tinbet.locator(selector_buscar).first

                                is_buscar_visible = False
                                try:
                                    is_buscar_visible = await boton_buscar.is_visible(timeout=2000)
                                    log(f"[TINBET] Lupa visible: {is_buscar_visible}")
                                except Exception as e:
                                    log(f"[TINBET] Lupa no encontrada: {type(e).__name__}")

                                if not is_buscar_visible:
                                    # =========================================================
                                    # PASO 1: ABRIR MENÚ LATERAL
                                    # =========================================================
                                    selector_boton = 'button.navigation_eu_fe_NavModeButton_navModeButton__button'
                                    log(f"[TINBET] ── Lupa no visible → abriendo menú lateral (Paso 1) ──")

                                    movio, razon = await apuntar_y_clicar_produccion(
                                        page              = frame_tinbet,
                                        ser               = ser,
                                        selector          = selector_boton,
                                        timeout_ms        = 8_000,
                                        handshake_timeout = 10.0,
                                        from_below        = primer_movimiento
                                    )
                                    primer_movimiento = False
                                    
                                    if not movio:
                                        log(f"[TINBET] ✗ Falló el Paso 1: {razon}")
                                        return False
                                        
                                    log("[TINBET] ✓ Menú lateral abierto con éxito.")
                                    await asyncio.sleep(random.uniform(0.5, 1.2))
                                else:
                                    log(f"[TINBET] ── Bypass: Lupa YA visible. Omitiendo menú lateral. ──")
                                
                                # =========================================================
                                # PASO 2: BOTÓN BUSCAR (MODO PRODUCCIÓN - KILL SHOT)
                                # =========================================================
                                log(f"[TINBET] ── Acción: Clic en botón Buscar (Iframe) ──")
                                
                                movio_cal, razon_cal = await apuntar_y_clicar_produccion(
                                    page              = frame_tinbet,
                                    ser               = ser,
                                    selector          = selector_buscar,
                                    timeout_ms        = 8_000,
                                    handshake_timeout = 10.0,
                                    from_below        = primer_movimiento
                                )
                                primer_movimiento = False
                                
                                if not movio_cal:
                                    log(f"[TINBET] ✗ Falló el Paso 2 (Clic en Buscar): {razon_cal}")
                                    return False
                                    
                                log("[TINBET] ✓ Clic físico en el botón Buscar realizado con éxito.")
                                
                                # Breve pausa para que se despliegue el contenedor de búsqueda
                                await asyncio.sleep(random.uniform(0.3, 0.7))
                                
                                # =========================================================
                                # PASO 2.5: ACTIVAR INPUT DE BÚSQUEDA (MODO PRODUCCIÓN - KILL SHOT)
                                # =========================================================
                                selector_input = 'input.navigation_eu_fe_BetSearch_input, input[placeholder="Buscar liga/evento"]'
                                log(f"[TINBET] ── Acción: Clic físico en el Input de Texto para enfocarlo ──")
                                
                                movio_input, razon_input = await apuntar_y_clicar_produccion(
                                    page              = frame_tinbet,
                                    ser               = ser,
                                    selector          = selector_input,
                                    timeout_ms        = 8_000,
                                    handshake_timeout = 10.0,
                                )
                                
                                if not movio_input:
                                    log(f"[TINBET] ✗ Falló la activación del input de búsqueda: {razon_input}")
                                    return False
                                    
                                log("[TINBET] ✓ Foco establecido físicamente en el Input.")
                                
                                # =========================================================
                                # PASO 2.7: LIMPIAR TEXTO ANTERIOR (SOBRESCRITURA NATIVA)
                                # =========================================================
                                try:
                                    valor_actual = await frame_tinbet.locator(selector_input).input_value(timeout=1000)
                                    if valor_actual and len(valor_actual.strip()) > 0:
                                        log(f"[TINBET] ── Acción: Texto detectado ('{valor_actual}'). Seleccionando para sobrescribir... ──")
                                        await frame_tinbet.locator(selector_input).click(click_count=3, delay=50)
                                        log("[TINBET] ✓ Texto seleccionado.")
                                        await asyncio.sleep(random.uniform(0.2, 0.4))
                                except Exception as e:
                                    log(f"[TINBET] Error al verificar/limpiar el texto del input: {e}")
                                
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
                                        pt1 = (await parts.nth(0).inner_text()).strip()
                                        pt2 = (await parts.nth(1).inner_text()).strip()
                                        match_str = f"{pt1} vs {pt2}"
                                        
                                        # Obtener todo el texto para chequear si es "EN VIVO"
                                        full_text = (await boton.inner_text()).lower()
                                        is_live = "en vivo" in full_text
                                        
                                        sure_teams = surebet_str.split(" vs ")
                                        if len(sure_teams) == 2:
                                            s_t1, s_t2 = sure_teams[0].strip(), sure_teams[1].strip()
                                            score_t1 = difflib.SequenceMatcher(None, s_t1, pt1.lower()).ratio() * 100
                                            score_t2 = difflib.SequenceMatcher(None, s_t2, pt2.lower()).ratio() * 100
                                            score = (score_t1 + score_t2) / 2
                                        else:
                                            score = difflib.SequenceMatcher(None, surebet_str, match_str.lower()).ratio() * 100
                                            
                                        # Gran bono si el evento está EN VIVO (prioridad para surebets en vivo)
                                        if is_live:
                                            score += 40.0
                                            
                                        log(f"[TINBET][MATCHING] - '{match_str}' (Live: {is_live}) -> Score: {score:.1f}")
                                        
                                        if score > mejor_score:
                                            mejor_score = score
                                            mejor_boton = boton
                                            mejor_match_str = match_str
                                
                                if mejor_boton is not None:
                                    log(f"[TINBET][MATCHING] ✓ Mejor candidato seleccionado: '{mejor_match_str}' (Score: {mejor_score:.1f}%)")
                                    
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
                                    
                                    # =========================================================
                                    # PASO 4.5: LIMPIAR BETSLIP ANTERIOR
                                    # =========================================================
                                    # Pausa para que la página del evento cargue
                                    await asyncio.sleep(random.uniform(1.5, 2.5))
                                    
                                    SEL_CLEAR = "button.betslip_fe_PlaceBetBlockSecondary_clearAll, button:has(div[url*='dustbin.svg'])"
                                    try:
                                        clear_btn = frame_bti.locator(SEL_CLEAR).first
                                        is_visible_clear = await clear_btn.is_visible()
                                        if is_visible_clear:
                                            log("[TINBET][PASO4.5] Apuesta anterior detectada. Limpiando betslip...")
                                            movio_clear, razon_clear = await apuntar_y_clicar_produccion(
                                                page=frame_bti, ser=ser, elemento=clear_btn, timeout_ms=4000, handshake_timeout=8.0
                                            )
                                            if movio_clear:
                                                log("[TINBET][PASO4.5] ✓ Betslip limpiado.")
                                                await asyncio.sleep(random.uniform(0.3, 0.6))
                                            else:
                                                log(f"[TINBET][PASO4.5] ⚠ No se pudo limpiar betslip: {razon_clear}")
                                        else:
                                            log("[TINBET][PASO4.5] Betslip limpio — sin apuestas previas.")
                                    except Exception as e_clear:
                                        log(f"[TINBET][PASO4.5] Info: botón clearAll no encontrado ({e_clear})")
                                    
                                    # =========================================================
                                    # PASO 5: BUSCAR Y CLICAR LA CUOTA EN EL MERCADO
                                    # =========================================================
                                    # sin sleep extra — ya esperamos en PASO 4.5
                                    
                                    # Extraer datos de la surebet para obtener el mercado
                                    sport       = opp.get("deporte", "").lower()
                                    leg_tinbet_d = opp.get("leg_1", {}) if opp.get("leg_1", {}).get("bookie", "").lower() == "tinbet" else opp.get("leg_2", {})
                                    mercado_tb   = leg_tinbet_d.get("mercado", "")
                                    cuota_tb     = float(leg_tinbet_d.get("cuota", 0.0) or 0.0)
                                    team1_tb, team2_tb = "", ""
                                    
                                    # Obtener nombres de equipo desde la oportunidad
                                    evento_str   = opp.get("evento", "")
                                    if " - " in evento_str:
                                        parts_ev = evento_str.split(" - ", 1)
                                        team1_tb = parts_ev[0].strip()
                                        team2_tb = parts_ev[1].strip()
                                    elif " vs " in evento_str.lower():
                                        parts_ev = evento_str.lower().split(" vs ", 1)
                                        team1_tb = parts_ev[0].strip()
                                        team2_tb = parts_ev[1].strip()
                                    
                                    log(f"[TINBET][PASO5] Deporte='{sport}' | Mercado='{mercado_tb}' | Cuota esperada={cuota_tb}")
                                    
                                    # Resolver regla según deporte
                                    regla_tb = None
                                    if sport == "soccer":
                                        regla_tb = tinbet_soccer_rules.parse_market_rule(mercado_tb)
                                        if regla_tb:
                                            tinbet_soccer_rules.apply_team_names(regla_tb, team1_tb, team2_tb)
                                    elif sport == "tennis":
                                        regla_tb = tinbet_tennis_rules.parse_market_rule(mercado_tb)
                                        if regla_tb:
                                            tinbet_tennis_rules.apply_team_names(regla_tb, team1_tb, team2_tb)
                                    
                                    if not regla_tb:
                                        log(f"[TINBET][PASO5] ⚠ Sin regla para deporte='{sport}' mercado='{mercado_tb}'. Saltando búsqueda de cuota.")
                                    else:
                                        seccion_buscada = regla_tb["section_name"]
                                        texto_cuota     = regla_tb["button_text"]
                                        btn_index       = regla_tb.get("button_index")  # None, 0, o 1
                                        log(f"[TINBET][PASO5] Regla resuelta → sección='{seccion_buscada}' | cuota='{texto_cuota}' | col={btn_index}")
                                        
                                        # ─ Localizar sección del mercado ────────────────────
                                        # El padre 'expanded' contiene TANTO el header (Markets_market)
                                        # como el bloque de cuotas (Markets_selectionsBlock → OverUnder_card)
                                        SEL_MARKET = "div.eventpage_fe_Markets_expanded"
                                        todas_secciones = frame_bti.locator(SEL_MARKET)
                                        n_sec = await todas_secciones.count()
                                        log(f"[TINBET][PASO5] Secciones de mercado encontradas: {n_sec}")
                                        
                                        seccion_el = None
                                        mejor_sec_score = 0.0
                                        import difflib
                                        
                                        for si in range(n_sec):
                                            sec = todas_secciones.nth(si)
                                            try:
                                                # El título está dentro del div.Markets_market hijo
                                                titulo_el = sec.locator(".eventpage_fe_MarketsItem_headerLeftTitleWrapper")
                                                titulo_txt = (await titulo_el.inner_text(timeout=500)).strip()
                                                
                                                if seccion_buscada.lower() in titulo_txt.lower():
                                                    seccion_el = sec
                                                    log(f"[TINBET][PASO5] ✓ Sección encontrada (match directo): '{titulo_txt}'")
                                                    break
                                                    
                                                # Búsqueda heurística para secciones con equipos (ej: "Niza: Total de Córners...")
                                                if ":" in seccion_buscada and ":" in titulo_txt:
                                                    sufijo_buscado = seccion_buscada.split(":", 1)[1].strip().lower()
                                                    sufijo_real = titulo_txt.split(":", 1)[1].strip().lower()
                                                    
                                                    if sufijo_buscado == sufijo_real:
                                                        pref_buscado = seccion_buscada.split(":", 1)[0].strip().lower()
                                                        pref_real = titulo_txt.split(":", 1)[0].strip().lower()
                                                        score = difflib.SequenceMatcher(None, pref_buscado, pref_real).ratio() * 100
                                                        
                                                        log(f"[TINBET][PASO5] Candidato '{titulo_txt}' -> Score equipo ({pref_real} vs {pref_buscado}): {score:.1f}%")
                                                        if score > mejor_sec_score and score > 30.0:  # Umbral mínimo de similitud
                                                            mejor_sec_score = score
                                                            seccion_el = sec
                                            except Exception:
                                                pass
                                                
                                        if seccion_el and mejor_sec_score > 0.0:
                                            log(f"[TINBET][PASO5] ✓ Sección seleccionada por heurística: con score {mejor_sec_score:.1f}%")
                                            
                                        if not seccion_el:
                                            log(f"[TINBET][PASO5] ✗ No se encontró la sección '{seccion_buscada}'.")
                                        else:
                                            # ─ Scroll Arduino si el elemento está muy abajo ──────
                                            try:
                                                bbox_sec = await seccion_el.bounding_box()
                                                if bbox_sec:
                                                    # Buscar el contenedor superior estático (searchWrapper) para posicionar el ratón debajo de él
                                                    container_el = frame_bti.locator("div.eventpage_fe_MarketsTabs_searchWrapper").first
                                                    c_bbox = await container_el.bounding_box() if container_el else None
                                                    
                                                    vp_h = await frame_bti.locator("html").evaluate("el => el.clientHeight")
                                                    await scroll_con_arduino(
                                                        ser=ser,
                                                        elem_y=bbox_sec["y"],
                                                        elem_h=bbox_sec["height"],
                                                        viewport_h=float(vp_h or 900),
                                                        container_bbox=c_bbox
                                                    )
                                            except Exception as e_sc:
                                                log(f"[TINBET][PASO5] Info: scroll omitido ({e_sc})")

                                            # ─ Verificar si la sección está expandida ──────
                                            try:
                                                flecha = seccion_el.locator(".eventpage_fe_MarketsItem_arrow")
                                                flecha_url = await flecha.get_attribute("url", timeout=500) or ""
                                                is_expandida = "arrow-down" in flecha_url
                                            except Exception:
                                                is_expandida = True

                                            if not is_expandida:
                                                log(f"[TINBET][PASO5] Sección colapsada. Expandiendo con Kill Shot...")
                                                flecha_el = seccion_el.locator(".eventpage_fe_MarketsItem_headerLeftTitleWrapper")
                                                movio_sec, razon_sec = await apuntar_y_clicar_produccion(
                                                    page=frame_bti, ser=ser, elemento=flecha_el, timeout_ms=5000, handshake_timeout=8.0
                                                )
                                                if not movio_sec:
                                                    log(f"[TINBET][PASO5] ✗ Fallo al expandir sección: {razon_sec}")
                                                else:
                                                    await asyncio.sleep(random.uniform(0.5, 1.0))
                                                    log(f"[TINBET][PASO5] ✓ Sección expandida.")
                                            else:
                                                log(f"[TINBET][PASO5] Sección ya expandida.")
                                            
                                            # ─ Activar el saButton 'slider' si existe y no está activo ──
                                            try:
                                                sa_buttons = seccion_el.locator(".eventpage_fe_Markets_saButton")
                                                sa_count = await sa_buttons.count()
                                                if sa_count >= 2:
                                                    slider_btn = sa_buttons.nth(1)  # El de ícono slider es el segundo
                                                    is_selected = "eventpage_fe_Markets_selected" in (await slider_btn.get_attribute("class") or "")
                                                    if not is_selected:
                                                        log(f"[TINBET][PASO5] Activando botón de opciones extendidas (slider)...")
                                                        movio_sa, razon_sa = await apuntar_y_clicar_produccion(
                                                            page=frame_bti, ser=ser, elemento=slider_btn, timeout_ms=5000, handshake_timeout=8.0
                                                        )
                                                        if movio_sa:
                                                            await asyncio.sleep(random.uniform(0.5, 1.0))
                                                            log(f"[TINBET][PASO5] ✓ Botón slider activado.")
                                                        else:
                                                            log(f"[TINBET][PASO5] ⚠ No se pudo activar slider: {razon_sa}")
                                                    else:
                                                        log(f"[TINBET][PASO5] Botón slider ya activo.")
                                            except Exception as e_sa:
                                                log(f"[TINBET][PASO5] Info: sin saButton en esta sección ({e_sa})")
                                            
                                            # ─ Buscar el botón de cuota ─────────────────────
                                            # DOM real de Tinbet:
                                            #   div.eventpage_fe_OverUnder_card
                                            #     div.eventpage_fe_OverUnder_markets
                                            #       div.eventpage_fe_OverUnder_column  (col izq=0, der=1)
                                            #         button.eventpage_fe_OverUnderSelection_line  ← cuota
                                            # Seleccionamos cualquier botón de cuota (Over/Under, Handicap, 1x2, etc.)
                                            SEL_CUOTA = "button[class*='Selection_line']"
                                            await asyncio.sleep(0.8)  # Dar tiempo tras activar slider
                                            
                                            candidatos_cuota = seccion_el.locator(SEL_CUOTA)
                                            n_cuotas = await candidatos_cuota.count()
                                            log(f"[TINBET][PASO5] Botones de cuota encontrados en sección: {n_cuotas}")
                                            
                                            mejor_cuota_el = None
                                            mejor_cuota_idx = -1
                                            
                                            for ci in range(n_cuotas):
                                                btn_c = candidatos_cuota.nth(ci)
                                                try:
                                                    raw     = (await btn_c.inner_text(timeout=500)).strip().replace("\n", " ")
                                                    raw_norm = " ".join(raw.split())
                                                    log(f"[TINBET][PASO5]   [{ci}] texto='{raw_norm}'")
                                                    
                                                    match_found = False
                                                    if not texto_cuota:
                                                        match_found = True
                                                    else:
                                                        target_str = texto_cuota.lower()
                                                        btn_str = raw_norm.lower()
                                                        
                                                        # Lógica 1: Match directo con límites (boundaries)
                                                        import re
                                                        escaped_target = re.escape(target_str)
                                                        # Asegurar que el target esté rodeado de espacios o al inicio/fin
                                                        pattern = r'(^|\s)' + escaped_target + r'(\s|$)'
                                                        if re.search(pattern, btn_str):
                                                            match_found = True
                                                            
                                                    # Lógica 2: Heurística del penúltimo elemento (ideal para Handicaps "Equipo X 0.5 1.62")
                                                    parts = raw_norm.split()
                                                    if len(parts) >= 2:
                                                        penultimate = parts[-2]
                                                        # Comparamos ignorando el '+' inicial para cubrir si la bookie lo pone o no
                                                        if penultimate.lstrip('+') == texto_cuota.lstrip('+'):
                                                            match_found = True
                                                    
                                                    if match_found:
                                                        if btn_index is not None:
                                                            if ci % 2 == btn_index:
                                                                mejor_cuota_el  = btn_c
                                                                mejor_cuota_idx = ci
                                                                break
                                                        else:
                                                            mejor_cuota_el  = btn_c
                                                            mejor_cuota_idx = ci
                                                            break
                                                except Exception:
                                                    pass
                                            
                                            if not mejor_cuota_el:
                                                log(f"[TINBET][PASO5] ✗ Cuota '{texto_cuota}' NO encontrada en la sección.")
                                            else:
                                                log(f"[TINBET][PASO5] ✓ Cuota encontrada en [{mejor_cuota_idx}]. Desplazando y ejecutando Kill Shot...")
                                                try:
                                                    await mejor_cuota_el.scroll_into_view_if_needed()
                                                    await asyncio.sleep(0.3)
                                                except Exception:
                                                    pass
                                                
                                                movio_cuota, razon_cuota = await apuntar_y_clicar_produccion(
                                                    page=frame_bti, ser=ser, elemento=mejor_cuota_el, timeout_ms=5000, handshake_timeout=10.0
                                                )
                                                
                                                if movio_cuota:
                                                    log(f"[TINBET][PASO5] ✓ Kill Shot en cuota ejecutado.")
                                                    # Verificar si la cuota real coincide con la esperada
                                                    if cuota_tb > 0:
                                                        try:
                                                            cuota_real_txt = await mejor_cuota_el.inner_text(timeout=1000)
                                                            # Extraer número de la cuota del texto
                                                            import re as _re
                                                            nums = _re.findall(r'\d+\.\d+|\d+', cuota_real_txt)
                                                            if nums:
                                                                cuota_real = float(nums[-1])
                                                                diff_pct = abs(cuota_real - cuota_tb) / cuota_tb * 100
                                                                log(f"[TINBET][PASO5] Cuota esperada={cuota_tb} | Cuota real={cuota_real} | Diff={diff_pct:.1f}%")
                                                                if diff_pct > 5.0:
                                                                    log(f"[TINBET][PASO5] ⚠ Cuota variación > 5%. Proceder con precaución.")
                                                        except Exception:
                                                            pass
                                                else:
                                                    log(f"[TINBET][PASO5] ✗ Fallo Kill Shot en cuota: {razon_cuota}")
                                else:
                                    log(f"[TINBET] ✗ No se encontró ningún evento válido para hacer clic.")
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

                async def monitor_alive():
                    """Vigila si el evento desaparece del escáner MIENTRAS se está ejecutando."""
                    await asyncio.sleep(2)  # Espera mínima antes de empezar a vigilar
                    while not pinnacle_task.done() or not tinbet_task.done():
                        await asyncio.sleep(1.5)
                        if is_auto_mode() and id_op in _expired_ids:
                            log(f"[QUEUE] 🚨 Evento {id_op} expirado durante ejecución. Cancelando tareas...")
                            if not pinnacle_task.done(): pinnacle_task.cancel()
                            if not tinbet_task.done(): tinbet_task.cancel()
                            break

                monitor_task = asyncio.create_task(monitor_alive())

                try:
                    results = await asyncio.wait_for(
                        asyncio.gather(pinnacle_task, tinbet_task, monitor_task, return_exceptions=True),
                        timeout=MAX_EXECUTION_TIMEOUT
                    )
                    pinnacle_result, tinbet_result, _ = results
                except asyncio.TimeoutError:
                    log(f"[QUEUE] ⏰ TIMEOUT ({MAX_EXECUTION_TIMEOUT}s) procesando {id_op} — cancelando tareas")
                    pinnacle_task.cancel()
                    tinbet_task.cancel()
                    monitor_task.cancel()
                    save_result(opp, "ERROR", f"Timeout {MAX_EXECUTION_TIMEOUT}s", started_at)
                    continue

                if isinstance(pinnacle_result, asyncio.CancelledError) or isinstance(tinbet_result, asyncio.CancelledError):
                    save_result(opp, "ERROR", "Evento expiró del radar en vivo durante la ejecución.", started_at)
                    continue

                # ── Procesar resultado de Pinnacle ────────────────────────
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
_tinbet_context = None
_arduino_serial = None

def get_tinbet_page() -> Page | None:
    """Busca dinámicamente la pestaña de Tinbet en el contexto."""
    global _tinbet_page, _tinbet_context
    if _tinbet_context:
        paginas_activas = [p for p in _tinbet_context.pages if not p.is_closed()]
        
        # Paso 1: Buscar explícitamente una pestaña con tinbet.pe en la URL
        for p in paginas_activas:
            if "tinbet" in p.url.lower():
                _tinbet_page = p
                return p
        
        # Paso 2: Fallback inteligente — tomar la última pestaña que NO sea panel/chrome-extension
        for p in reversed(paginas_activas):
            url = p.url.lower()
            if url.startswith("http") and "adspower" not in url:
                _tinbet_page = p
                log(f"[TINBET][WARN] Fallback: usando página '{p.url}'")
                return p
        
        # Paso 3: Último recurso — loguear lo que hay y retornar None
        log(f"[TINBET][WARN] No se encontró página Tinbet. URLs disponibles: {[p.url for p in paginas_activas]}")
    return None

def get_arduino_serial():
    """Retorna la conexión serial del Arduino (si fue inicializada)."""
    return _arduino_serial

async def main():
    global _tinbet_page, _tinbet_context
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

                _tinbet_context = tinbet_context

                # Buscar pestaña con "tinbet" en la URL (al inicio)
                for p in tinbet_context.pages:
                    if "tinbet" in p.url.lower():
                        tinbet_page = p
                        log(f"[BRAIN] ✓ Pestaña Tinbet encontrada por URL: {p.url}")
                        break
                
                if not tinbet_page and tinbet_context.pages:
                    # Fallback
                    tinbet_page = tinbet_context.pages[0]
                    log(f"[BRAIN] ✓ Pestaña Tinbet asignada por Fallback (primer tab disponible).")

                if not tinbet_page:
                    log("[BRAIN] ⚠ No se encontró pestaña de Tinbet inicialmente, se reintentará.")
            except Exception as e:
                log(f"[BRAIN] ⚠ Error conectando a Tinbet: {e}")

        _tinbet_page = tinbet_page

        async def get_pages():
            return context.pages

        # Lanzar el limpiador de cola en paralelo con el monitor
        await asyncio.gather(
            queue_monitor(get_pages),
            scanner_cleaner(),
            return_exceptions=True
        )

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[BRAIN] Detenido.")
