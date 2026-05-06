"""
execution_brain.py — Cerebro de Ejecución (Fase 1: Radar Pinnacle)
===================================================================
· Usa mtime del archivo como "signal" (reacciona SOLO cuando cambia)
· Garantiza ejecutar cada id_oportunidad UNA SOLA VEZ
· Se conecta al perfil AdsPower k1c4bb9v ya abierto (/api/v1/browser/active)
· Mapea pestañas, trae Pinnacle al frente e inyecta el search_keyword
· Handoff point tras Enter, esperando hardware (Arduino)
"""

import asyncio
import json
import os
import re
import time
import sys
import httpx
from pathlib import Path
from playwright.async_api import async_playwright, Page

# ── Configuración ─────────────────────────────────────────────────────
PROFILE_ID      = "k1c4bb9v"
ADSPOWER_ACTIVE = f"http://local.adspower.net:50325/api/v1/browser/active?user_id={PROFILE_ID}"
QUEUE_FILE      = Path("analysis_queue.jsonl")
SIGNAL_INTERVAL = 0.3   # segundos entre checks de mtime (muy ligero)

# ── Logging ───────────────────────────────────────────────────────────
def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ── Conexión AdsPower (navegador ya abierto) ─────────────────────────
async def get_adspower_ws() -> str:
    """Obtiene el ws.puppeteer del perfil AdsPower activo."""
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

# ── Monitor de Cola — basado en mtime (como un "signal") ─────────────
async def queue_monitor(get_pages):
    """
    Reacciona SOLO cuando el archivo cambia (mtime).
    Procesa cada nueva línea añadida al archivo, permitiendo repetir IDs.
    """
    last_line_count: int = 0
    last_mtime: float = 0.0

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
            
            # Ajustar el last_mtime a 0 para forzar que el loop inicial lo detecte de inmediato
            last_mtime = 0.0
        else:
            log(f"[QUEUE] Bootstrap: {last_line_count} oportunidades pre-existentes ignoradas.")

    log(f"[SIGNAL] Escuchando cambios en '{QUEUE_FILE}' ...")

    while True:
        await asyncio.sleep(SIGNAL_INTERVAL)

        try:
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
                
                if click_ts:
                    latency_ms = int((time.time() * 1000) - click_ts)
                    log(f"[LATENCY] Brain inició procesamiento en {latency_ms}ms desde el clic en UI")

                log(f"[QUEUE] ✦ Nueva oportunidad: {id_op} "
                    f"| {opp.get('deporte','')} | profit: {opp.get('profit_esperado','')}%")

                # Buscar la leg de Pinnacle
                leg_pinnacle = None
                for leg_key in ("leg_1", "leg_2"):
                    leg = opp.get(leg_key, {})
                    if "pinnacle" in leg.get("bookie", "").lower():
                        leg_pinnacle = leg
                        break

                if not leg_pinnacle:
                    log(f"[QUEUE] ℹ  {id_op} sin leg de Pinnacle — saltando.")
                    continue

                keyword = leg_pinnacle.get("search_keyword", "")
                mercado = leg_pinnacle.get("mercado", "")
                log(f"[QUEUE] Pinnacle leg → keyword='{keyword}'  mercado='{mercado}'")

                # Mapear pestañas frescas
                log("[BRAIN] Evaluando pestañas abiertas en AdsPower...")
                t0 = time.time()
                pages = await get_pages()
                bookie_pages = await map_tabs(pages)
                log(f"[BRAIN] Pestañas mapeadas en {time.time() - t0:.2f}s")

                if "pinnacle" not in bookie_pages:
                    log("[QUEUE] ⚠ No hay pestaña de Pinnacle abierta en AdsPower.")
                    continue

                # Fase 1: Encontrar y abrir el evento en Pinnacle
                pinnacle_executor = PinnacleExecutor(bookie_pages["pinnacle"])
                nav_success = await pinnacle_executor.execute(opp)
                
                if nav_success:
                    status = "OK (Evento abierto. Esperando nuevas reglas para selección de cuota)"
                else:
                    status = "FALLO_RADAR (sin match o error de clic al evento)"
                    
                log(f"[QUEUE] Resultado final para {id_op}: {status}")

        except Exception as e:
            log(f"[ERROR] queue_monitor: {e}")

# ── Main ──────────────────────────────────────────────────────────────
async def main():
    log("[BRAIN] Iniciando Cerebro de Ejecución...")
    log(f"[BRAIN] Perfil AdsPower: {PROFILE_ID}")

    ws_endpoint = await get_adspower_ws()

    # Pequeño retraso para no chocar con la conexión CDP de ws_interceptor.py
    await asyncio.sleep(2)

    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(ws_endpoint)
        context = browser.contexts[0]

        log(f"[BRAIN] Conectado. Pestañas abiertas: {len(context.pages)}")
        for p in context.pages:
            log(f"         · {p.url}")

        async def get_pages():
            return context.pages

        await queue_monitor(get_pages)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[BRAIN] Detenido.")
