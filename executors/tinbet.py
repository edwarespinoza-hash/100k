"""
executors/tinbet.py — Executor para casa de apuestas Tinbet
============================================================
· Se conecta a un perfil AdsPower diferente (k1c5cpeo)
· Identifica la pestaña que contiene "tinbet" en la URL
· Trae la pestaña Y la ventana completa del navegador al frente (OS level)
· Diseñado para ejecutarse en paralelo con pinnacle.py
"""

import asyncio
import json
import time
import sys
import ctypes
import httpx
from pathlib import Path
from playwright.async_api import async_playwright, Page

# ── Configuración ─────────────────────────────────────────────────────
TINBET_PROFILE_ID = "k1c5cpeo"
ADSPOWER_START_URL = f"http://local.adspower.net:50325/api/v1/browser/start?user_id={TINBET_PROFILE_ID}"

# ── Logging ───────────────────────────────────────────────────────────
def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

if sys.stdout.encoding.lower() != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


# ── Windows API para activar ventana a nivel OS ───────────────────────
user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Clase de ventana de Chrome/Chromium (AdsPower usa Chromium)
_CHROME_CLASS = "Chrome_WidgetWin_1"

def _activate_os_window_by_class(title_substring: str, class_name: str = _CHROME_CLASS) -> bool:
    """
    Busca una ventana del SO que sea de clase `class_name` (ej: Chrome)
    Y cuyo título contenga `title_substring`.
    La trae al frente de forma forzada.
    """
    SW_RESTORE = 9
    found_hwnd = ctypes.c_void_p(0)
    search_lower = title_substring.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        # Verificar clase de ventana
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        if class_name.lower() not in cls_buf.value.lower():
            return True  # No es Chrome, seguir buscando
        # Verificar título
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                found_hwnd.value = hwnd
                return False  # detener enumeración
        return True

    user32.EnumWindows(enum_callback, 0)

    hwnd = found_hwnd.value
    if not hwnd:
        return False

    # Restaurar si está minimizada
    user32.ShowWindow(hwnd, SW_RESTORE)
    ctypes.windll.user32.Sleep(50)

    # Forzar ventana al frente usando AttachThreadInput
    fg_hwnd = user32.GetForegroundWindow()
    fg_tid  = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(fg_tid, cur_tid, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(fg_tid, cur_tid, False)

    # Verificar
    ctypes.windll.user32.Sleep(50)
    new_fg = user32.GetForegroundWindow()
    if new_fg == hwnd:
        return True

    # Segundo intento con Alt key trick
    user32.keybd_event(0x12, 0, 0, 0)  # Alt press
    user32.keybd_event(0x12, 0, 2, 0)  # Alt release
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True


class TinbetExecutor:
    """
    Executor para la casa de apuestas Tinbet.
    Se conecta a una ventana AdsPower independiente y opera sobre ella.
    """

    def __init__(self, page: Page):
        self.page = page

    async def bring_to_front(self) -> bool:
        """
        Trae la pestaña de Tinbet al frente dentro del navegador
        Y activa la ventana completa del SO (solo Chrome/Chromium).
        Se ejecuta CADA VEZ que se procesa una oportunidad con tinbet.
        """
        try:
            # 0) Verificar que la página sigue abierta
            try:
                current_url = self.page.url
            except Exception:
                log("[TINBET] ⚠ Página de Tinbet ya no es válida.")
                return False

            # 1) Traer pestaña al frente dentro del navegador
            try:
                await self.page.bring_to_front()
            except Exception:
                pass

            # 2) Obtener título actual de la página
            try:
                page_title = await self.page.title()
            except Exception:
                page_title = ""

            # 3) Activar ventana del SO — SOLO ventanas Chrome (no Notepad, etc.)
            #    Buscar por título de página primero, luego por "tinbet" genérico
            activated = False
            if page_title:
                activated = _activate_os_window_by_class(page_title)
            if not activated:
                activated = _activate_os_window_by_class("tinbet")

            if activated:
                log(f"[TINBET] ✓ Ventana Chrome activada (título: '{page_title[:50]}')")
            else:
                log(f"[TINBET] ⚠ No se encontró ventana Chrome con tinbet.")
            return activated
        except Exception as e:
            log(f"[TINBET] Error al traer ventana al frente: {e}")
            return False


# ── Conexión AdsPower ─────────────────────────────────────────────────
async def get_tinbet_ws() -> str:
    """Obtiene el ws.puppeteer del perfil AdsPower de Tinbet."""
    async with httpx.AsyncClient() as client:
        response = await client.get(ADSPOWER_START_URL)
        data = response.json()

    if data.get("code") != 0:
        raise RuntimeError(
            f"AdsPower Tinbet no disponible: {data.get('msg')} "
            f"— ¿Está el perfil {TINBET_PROFILE_ID} abierto?"
        )

    ws_endpoint = data["data"]["ws"]["puppeteer"]
    log(f"[TINBET] Endpoint CDP obtenido: {ws_endpoint}")
    return ws_endpoint


async def find_tinbet_tab(pages: list[Page]) -> Page | None:
    """
    Busca la pestaña que contiene 'tinbet' en la URL.
    Retorna el objeto Page si la encuentra, None si no.
    """
    log(f"[TINBET] Escaneando {len(pages)} pestañas...")

    for i, page in enumerate(pages):
        url = page.url.lower()
        log(f"[TINBET]   [{i}] URL: {url}")

        if "tinbet" in url:
            log(f"[TINBET] ✓ Pestaña Tinbet encontrada en [{i}] → {page.url}")
            return page

    log("[TINBET] ✗ No se encontró pestaña con 'tinbet' en la URL.")
    return None


# ── Main (prueba independiente) ──────────────────────────────────────
async def main():
    """
    Conecta al perfil AdsPower de Tinbet, encuentra la pestaña
    y la trae al frente. Esto es solo la Fase 1.
    """
    log("[TINBET] Iniciando conexión a Tinbet...")
    log(f"[TINBET] Perfil AdsPower: {TINBET_PROFILE_ID}")

    ws_endpoint = await get_tinbet_ws()

    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(ws_endpoint)
        context = browser.contexts[0]

        log(f"[TINBET] Conectado. Pestañas abiertas: {len(context.pages)}")
        for p in context.pages:
            log(f"         · {p.url}")

        # Buscar pestaña de Tinbet
        tinbet_page = await find_tinbet_tab(context.pages)

        if not tinbet_page:
            log("[TINBET] ✗ No se encontró Tinbet. Abortando.")
            return

        # Crear executor y traer al frente
        executor = TinbetExecutor(tinbet_page)
        success = await executor.bring_to_front()

        if success:
            log("[TINBET] ✓ Fase 1 completada: Tinbet listo en primer plano.")
        else:
            log("[TINBET] ✗ No se pudo traer Tinbet al frente.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log("\n[TINBET] Detenido.")
