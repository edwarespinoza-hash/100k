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
import random
import httpx
import serial                              # pip install pyserial
from pathlib import Path
from playwright.async_api import async_playwright, Page

# ══════════════════════════════════════════════════════════════════════════════
#  OFFSETS DE MONITOR — COMPENSACIÓN SISTEMA OPERATIVO
# ══════════════════════════════════════════════════════════════════════════════
# Playwright devuelve coordenadas RELATIVAS al viewport del navegador.
# El monitor físico empieza en otro punto del espacio de coordenadas de Windows.
#
# Cómo calibrar estos valores:
#   1. Abre AdsPower con la ventana de Tinbet y ponla en primer plano.
#   2. Ejecuta en Python:  import pyautogui; print(pyautogui.position())
#      mientras el ratón está posado visualmente sobre la esquina superior-
#      izquierda del VIEWPORT del navegador (justo donde la página empieza,
#      debajo de la barra de URL).
#   3. Esos valores X e Y son exactamente OFFSET_MONITOR_X y OFFSET_MONITOR_Y.
#
# Ejemplo típico en un monitor 1920×1080 con AdsPower maximizado:
#   · La barra de pestañas + URL mide ~90 px de alto
#   · Si AdsPower está en el monitor principal (0,0), el viewport empieza en (0, 90)
#
# Si usas MÚLTIPLES MONITORES y AdsPower está en el segundo monitor:
#   · Suma también el desplazamiento X del monitor secundario (ej: 1920 para un
#     segundo monitor a la derecha del principal).
# ══════════════════════════════════════════════════════════════════════════════
OFFSET_MONITOR_X = 0   
OFFSET_MONITOR_Y = 121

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

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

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

    # Restaurar solo si está estrictamente minimizada
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9) # SW_RESTORE
    kernel32.Sleep(50)

    # Forzar ventana al frente usando AttachThreadInput
    fg_hwnd = user32.GetForegroundWindow()
    fg_tid  = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(fg_tid, cur_tid, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(fg_tid, cur_tid, False)

    # Verificar
    kernel32.Sleep(50)
    new_fg = user32.GetForegroundWindow()
    if new_fg == hwnd:
        return True

    # Segundo intento con Alt key trick
    user32.keybd_event(0x12, 0, 0, 0)  # Alt press
    user32.keybd_event(0x12, 0, 2, 0)  # Alt release
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True

def _activate_any_window(title_substring: str) -> bool:
    """
    Fallback: busca CUALQUIER ventana visible con el título dado.
    No filtra por clase de ventana.
    """
    SW_RESTORE = 9
    found_hwnd = ctypes.c_void_p(0)
    search_lower = title_substring.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                # Excluir Notepad y otras apps no-navegador
                cls_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buf, 256)
                cls = cls_buf.value.lower()
                if "notepad" in cls or "edit" in cls:
                    return True  # skip
                found_hwnd.value = hwnd
                return False
        return True

    user32.EnumWindows(enum_callback, 0)

    hwnd = found_hwnd.value
    if not hwnd:
        return False

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9) # SW_RESTORE
    kernel32.Sleep(50)

    fg_hwnd = user32.GetForegroundWindow()
    fg_tid  = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(fg_tid, cur_tid, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(fg_tid, cur_tid, False)

    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True


def _log_windows_with(search: str):
    """
    Diagnóstico: lista todas las ventanas visibles del SO cuyo título
    contenga `search`, mostrando su clase y HWND.
    """
    search_lower = search.lower()
    results = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                cls_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buf, 256)
                results.append((hwnd, buf.value[:80], cls_buf.value))
        return True

    user32.EnumWindows(enum_callback, 0)

    if not results:
        log(f"[TINBET][DIAG] No se encontró NINGUNA ventana con '{search}' en el título.")
    else:
        for hwnd, title, cls in results:
            log(f"[TINBET][DIAG] HWND={hwnd} clase='{cls}' título='{title}'")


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
        Y activa la ventana completa del SO.
        SIEMPRE fuerza la activación, nunca asume que ya está al frente.
        Reintenta hasta 3 veces si falla.
        """
        try:
            # 0) Verificar que la página sigue abierta
            try:
                log("[TINBET-DEBUG] Comprobando self.page.url...")
                current_url = self.page.url
                log(f"[TINBET-DEBUG] URL es: {current_url}")
            except Exception as e:
                log(f"[TINBET] ⚠ Página de Tinbet ya no es válida: {e}")
                return False

            # 1) Traer pestaña al frente dentro del navegador (siempre)
            try:
                log("[TINBET-DEBUG] Llamando a await self.page.bring_to_front()...")
                await asyncio.wait_for(self.page.bring_to_front(), timeout=5.0)
                log("[TINBET-DEBUG] bring_to_front() completado.")
            except Exception as e:
                log(f"[TINBET-DEBUG] Error en bring_to_front(): {e}")

            # 2) Obtener título actual de la página
            try:
                log("[TINBET-DEBUG] Llamando a await self.page.title()...")
                page_title = await asyncio.wait_for(self.page.title(), timeout=5.0)
                log(f"[TINBET-DEBUG] title() completado: {page_title}")
            except Exception as e:
                log(f"[TINBET-DEBUG] Error en title(): {e}")
                page_title = ""

            log(f"[TINBET] Forzando activación — título: '{page_title[:60]}'")

            # Diagnóstico: listar ventanas con "tinbet" en el título
            _log_windows_with("tinbet")

            # 3) Intentar activar ventana del SO — hasta 3 intentos
            for attempt in range(3):
                # Estrategia A: Buscar ventana Chrome con el título de la página
                if page_title and _activate_os_window_by_class(page_title):
                    log(f"[TINBET] ✓ Ventana activada (intento {attempt+1}, por título)")
                    return True

                # Estrategia B: Buscar ventana Chrome con "tinbet" en el título
                if _activate_os_window_by_class("tinbet"):
                    log(f"[TINBET] ✓ Ventana activada (intento {attempt+1}, por 'tinbet')")
                    return True

                # Estrategia C: Fallback — buscar CUALQUIER ventana visible con "tinbet"
                # (por si AdsPower usa una clase de ventana diferente)
                if _activate_any_window("tinbet"):
                    log(f"[TINBET] ✓ Ventana activada (intento {attempt+1}, fallback sin clase)")
                    return True

                log(f"[TINBET] Intento {attempt+1}/3 falló, reintentando...")
                await asyncio.sleep(0.5)

            log(f"[TINBET] ⚠ No se pudo activar ventana tras 3 intentos.")
            return False
        except Exception as e:
            log(f"[TINBET] Error al traer ventana al frente: {e}")
            return False


# ══════════════════════════════════════════════════════════════════════════════
#  SISTEMA DE VISIÓN — apuntar_a_cuota()
# ══════════════════════════════════════════════════════════════════════════════

async def scroll_con_arduino(
    ser: serial.Serial,
    elem_y: float,
    elem_h: float,
    viewport_h: float,
    container_bbox: dict = None,
    handshake_timeout: float = 5.0,
    px_por_tick: int = 100,
) -> int:
    """
    1. Mueve el mouse a un punto aleatorio dentro del contenedor de mercados
       (Markets_container) usando M,dx,dy — sin clic, igual que haría un humano.
    2. Si el centro del elemento está en la mitad inferior del viewport,
       hace scroll hacia arriba con la rueda del ratón (Arduino HID) hasta que
       quede en el 35% superior del viewport.
    """
    center_y = elem_y + elem_h / 2.0
    target_y  = viewport_h * 0.35

    if center_y <= target_y:
        return 0

    pixels_to_scroll = center_y - target_y
    ticks_needed = int(pixels_to_scroll / px_por_tick) + 1
    ticks_needed = min(ticks_needed, 30)

    log(f"[TINBET][SCROLL] centro_y={center_y:.0f} target_y={target_y:.0f} | ticks={ticks_needed}")

    def _esperar_done(ser, timeout):
        deadline = time.monotonic() + timeout
        buf = ""
        while time.monotonic() < deadline:
            if ser.in_waiting:
                buf += ser.read(ser.in_waiting).decode("ascii", errors="ignore")
                if "DONE" in buf:
                    return True
            time.sleep(0.004)
        return False

    # ── PASO 1: mover el mouse al contenedor antes de scrollear ──────────────
    if container_bbox:
        try:
            mx = container_bbox["x"]
            my = container_bbox["y"]
            mw = container_bbox["width"]
            mh = container_bbox["height"]
            margin_x = mw * 0.15
            # El contenedor pasado es el superior estático (searchWrapper).
            # Vamos al final de este contenedor (my + mh) y bajamos aleatoriamente unos píxeles
            # para posicionarnos en un área segura antes de hacer scroll.
            offset_y_random = random.uniform(30, 90)
            
            rand_x = random.uniform(mx + margin_x, mx + mw - margin_x)
            rand_y = my + mh + offset_y_random
            
            # Limitar por si la ventana es muy pequeña (poco probable)
            if rand_y > viewport_h * 0.85:
                rand_y = viewport_h * 0.85
            
            abs_x = int(rand_x) + OFFSET_MONITOR_X
            abs_y = int(rand_y) + OFFSET_MONITOR_Y
            
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx_m = abs_x - pt.x
            dy_m = abs_y - pt.y
            
            cmd_move = f"M,{dx_m},{dy_m}\n"
            log(f"[TINBET][SCROLL] Posicionando mouse en contenedor M,{dx_m},{dy_m}")
            ser.reset_input_buffer()
            ser.write(cmd_move.encode("ascii"))
            if _esperar_done(ser, handshake_timeout):
                log(f"[TINBET][SCROLL] Mouse posicionado OK.")
                await asyncio.sleep(random.uniform(0.08, 0.18))
            else:
                log(f"[TINBET][SCROLL] Timeout al posicionar mouse.")
        except Exception as e_mv:
            log(f"[TINBET][SCROLL] Info: posicionamiento omitido ({e_mv})")
    else:
        log(f"[TINBET][SCROLL] Sin container_bbox - scrolleando sin reposicionar.")

    # ── PASO 2: enviar ticks de scroll en lotes biomiméticos ─────────────────
    tick_size = 3
    remaining = ticks_needed
    while remaining > 0:
        batch = min(tick_size, remaining)
        cmd = f"SW,-{batch}\n"
        try:
            ser.reset_input_buffer()
            ser.write(cmd.encode("ascii"))
        except Exception as e:
            log(f"[TINBET][SCROLL] Error serial scroll: {e}")
            break
        if not _esperar_done(ser, handshake_timeout):
            log(f"[TINBET][SCROLL] Timeout DONE en scroll")
            break
        remaining -= batch
        await asyncio.sleep(random.uniform(0.04, 0.09))

    log(f"[TINBET][SCROLL] Scroll completado.")
    return ticks_needed


async def apuntar_y_clicar_produccion(
    page,
    ser: serial.Serial,
    selector: str = None,
    timeout_ms: int = 8_000,
    handshake_timeout: float = 10.0,
    elemento = None,
    from_below: bool = False
) -> tuple[bool, str]:
    """Rutina de producción (Kill Shot): Aplica scatter aleatorio y ejecuta MC,dx,dy\\n"""
    try:
        if elemento is None:
            log(f"[TINBET][PRODUCCION] Buscando elemento: {selector}")
            elemento = page.locator(selector).first
        else:
            log("[TINBET][PRODUCCION] Elemento Locator pre-resuelto recibido.")
            
        await elemento.wait_for(state="visible", timeout=timeout_ms)
    except Exception as e:
        msg = f"Timeout o selector no encontrado: {selector}"
        log(f"[TINBET][PRODUCCION] ✗ {msg}")
        return False, msg

    bbox = await elemento.bounding_box()
    if not bbox:
        return False, "bounding_box() devolvió None"

    # Scatter aleatorio anti-bot (Margen del 20%)
    margen_x = bbox["width"]  * 0.20
    margen_y = bbox["height"] * 0.20
    rel_x = random.uniform(bbox["x"] + margen_x, bbox["x"] + bbox["width"]  - margen_x)
    rel_y = random.uniform(bbox["y"] + margen_y, bbox["y"] + bbox["height"] - margen_y)

    # Offset Monitor
    abs_x = int(rel_x) + OFFSET_MONITOR_X
    abs_y = int(rel_y) + OFFSET_MONITOR_Y

    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    cur_x, cur_y = pt.x, pt.y

    if from_below:
        # ── Paso 1: Posicionarse 300px debajo del objetivo ──
        abs_y_pre = abs_y + 300
        dx1 = abs_x - cur_x
        dy1 = abs_y_pre - cur_y

        comando1 = f"M,{dx1},{dy1}\n"
        log(f"[TINBET][PRODUCCION] Paso 1: Moviendo 300px debajo del objetivo → {comando1.strip()}")

        try:
            ser.reset_input_buffer()
            ser.write(comando1.encode("ascii"))
        except serial.SerialException as e:
            return False, f"Error serial paso 1: {e}"

        deadline = time.monotonic() + handshake_timeout
        buffer = ""
        paso1_ok = False
        while time.monotonic() < deadline:
            if ser.in_waiting:
                chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
                buffer += chunk
                while "\n" in buffer:
                    linea, buffer = buffer.split("\n", 1)
                    linea = linea.strip()
                    if linea == "DONE":
                        paso1_ok = True
                        break
                    if linea == "DISABLED":
                        return False, "Arduino DISABLED"
            if paso1_ok:
                break
            time.sleep(0.005)

        if not paso1_ok:
            return False, "Timeout esperando DONE del paso 1"
            
        await asyncio.sleep(random.uniform(0.05, 0.15))

        # ── Paso 2: Kill Shot final (subir los 300px y clickear) ──
        user32.GetCursorPos(ctypes.byref(pt))
        cur_x, cur_y = pt.x, pt.y

    # Movimiento final y Clic
    dx2 = abs_x - cur_x
    dy2 = abs_y - cur_y

    comando2 = f"MC,{dx2},{dy2}\n"
    log(f"[TINBET][PRODUCCION] Enviando Kill Shot al objetivo → {comando2.strip()}")

    try:
        ser.reset_input_buffer()
        ser.write(comando2.encode("ascii"))
    except serial.SerialException as e:
        return False, f"Error serial paso 2: {e}"

    deadline = time.monotonic() + handshake_timeout
    buffer = ""
    while time.monotonic() < deadline:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
            buffer += chunk
            while "\n" in buffer:
                linea, buffer = buffer.split("\n", 1)
                linea = linea.strip()
                if linea == "DONE":
                    log("[TINBET][PRODUCCION] ✓ Kill Shot confirmado por hardware.")
                    return True, "Hardware OK"
                if linea == "DISABLED":
                    return False, "Arduino DISABLED"
        time.sleep(0.005)

    return False, "Timeout esperando DONE del Kill Shot"


async def calibrar_elemento(
    page,
    ser: serial.Serial,
    selector: str,
    timeout_ms: int = 8_000,
    handshake_timeout: float = 10.0,
) -> tuple[bool, str]:
    """Rutina de auditoría física (6 puntos): Recorre los bordes y el centro usando M,dx,dy\\n"""
    log(f"[TINBET][CALIBRACION] Buscando elemento: {selector}")
    try:
        elemento = page.locator(selector).first
        await elemento.wait_for(state="visible", timeout=timeout_ms)
    except Exception as e:
        msg = f"Timeout o selector no encontrado: {selector}"
        log(f"[TINBET][CALIBRACION] ✗ {msg}")
        return False, msg

    bbox = await elemento.bounding_box()
    if not bbox:
        return False, "bounding_box() devolvió None"

    pad = 1.0
    pad = min(pad, bbox["width"] / 2.0 - 0.5, bbox["height"] / 2.0 - 0.5)
    pad = max(pad, 0.0)

    cal_x = bbox["x"] + pad
    cal_y = bbox["y"] + pad
    cal_w = bbox["width"] - (pad * 2)
    cal_h = bbox["height"] - (pad * 2)

    puntos = [
        ("Esquina 1 (Arr-Izq)", cal_x, cal_y),
        ("Esquina 2 (Arr-Der)", cal_x + cal_w, cal_y),
        ("Esquina 3 (Abj-Der)", cal_x + cal_w, cal_y + cal_h),
        ("Esquina 4 (Abj-Izq)", cal_x, cal_y + cal_h),
        ("Esquina 1 (Arr-Izq, vuelta)", cal_x, cal_y),
        ("Centro del Botón", bbox["x"] + bbox["width"] / 2, bbox["y"] + bbox["height"] / 2),
    ]

    for i, (nombre_pto, rel_x, rel_y) in enumerate(puntos):
        abs_x = int(rel_x) + OFFSET_MONITOR_X
        abs_y = int(rel_y) + OFFSET_MONITOR_Y

        log(f"[TINBET][CALIBRACION] 📍 {nombre_pto} físico: X={abs_x}, Y={abs_y}")

        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        dx = abs_x - pt.x
        dy = abs_y - pt.y

        comando = f"M,{dx},{dy}\n"
        log(f"[TINBET][CALIBRACION] Enviando → {comando.strip()}")

        try:
            ser.reset_input_buffer()
            ser.write(comando.encode("ascii"))
        except Exception as e:
            return False, f"Error serial: {e}"

        deadline = time.monotonic() + handshake_timeout
        buffer = ""
        movimiento_ok = False
        while time.monotonic() < deadline:
            if ser.in_waiting:
                chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
                buffer += chunk
                while "\n" in buffer:
                    linea, buffer = buffer.split("\n", 1)
                    linea = linea.strip()
                    if linea == "DONE":
                        log(f"[TINBET][CALIBRACION] ✓ {nombre_pto} alcanzado.")
                        movimiento_ok = True
                        break
                    if linea == "DISABLED":
                        return False, "Arduino DISABLED"
            if movimiento_ok: break
            time.sleep(0.005)

        if not movimiento_ok:
            return False, f"Timeout DONE en {nombre_pto}"

        if i < len(puntos) - 1:
            await asyncio.sleep(2.0)

    log("[TINBET][CALIBRACION] ✓ Auditoría de 6 puntos completada.")
    return True, "Calibración completada"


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
    # ── Ejemplo de uso de apuntar_a_cuota() tras bring_to_front() ─────────
    #
    # El flujo real en producción sería:
    #
    #   1. executor.bring_to_front()  ← la página ya está visible
    #   2. Abrir puerto serial
    #   3. Llamar a apuntar_a_cuota() con la página y el puerto
    #   4. Si retorna True → el ratón ya está encima del botón
    #   5. Enviar comando C\n al Arduino para hacer el clic físico
    #
    # ─────────────────────────────────────────────────────────────────────

    async def main_con_vision():
        log("[TINBET] Iniciando con sistema de visión + Arduino…")

        # -- Abrir puerto serial ANTES de la automatización ------------------
        # Cambia "COM3" por el puerto real de tu Arduino.
        # Puedes encontrarlo en Administrador de Dispositivos → Puertos (COM).
        PUERTO_SERIAL = "COM3"   # ← AJUSTA aquí
        BAUD_RATE     = 115200

        try:
            ser = serial.Serial(PUERTO_SERIAL, BAUD_RATE, timeout=2)
            log(f"[TINBET] Puerto serial abierto: {PUERTO_SERIAL} @ {BAUD_RATE}")
            # Esperar a que el Arduino inicialice tras el reset por apertura USB
            time.sleep(2)
            # Vaciar el mensaje de arranque ("READY" / "DISABLED")
            ser.reset_input_buffer()
        except serial.SerialException as e:
            log(f"[TINBET] ✗ No se pudo abrir {PUERTO_SERIAL}: {e}")
            return

        # -- Conexión AdsPower + Playwright ----------------------------------
        ws_endpoint = await get_tinbet_ws()

        async with async_playwright() as pw:
            browser = await pw.chromium.connect_over_cdp(ws_endpoint)
            context = browser.contexts[0]

            tinbet_page = await find_tinbet_tab(context.pages)
            if not tinbet_page:
                log("[TINBET] ✗ Pestaña Tinbet no encontrada.")
                ser.close()
                return

            executor = TinbetExecutor(tinbet_page)

            # -- Fase 1: traer la ventana al frente --------------------------
            ok = await executor.bring_to_front()
            if not ok:
                log("[TINBET] ✗ No se pudo activar la ventana.")
                ser.close()
                return

            # Pequeña pausa para que el OS termine la animación de foco
            await asyncio.sleep(0.4)

            # -- Fase 2: Colapsar/Expandir barra lateral ---------------------
            selector_sidebar = 'button:has(div[url*="collapse-expand-icon.svg"])'
            log(f"[TINBET] ── Acción: Moviendo al botón de la barra lateral ──")
            
            movio, razon = await calibrar_elemento(
                page             = tinbet_page,
                ser              = ser,
                selector         = selector_sidebar,
                timeout_ms       = 8_000,
                handshake_timeout= 10.0,
            )

            if movio:
                log("[TINBET] ✓ Ratón posicionado físicamente sobre el botón (Modo Hover - SIN CLIC).")
            else:
                log("[TINBET] ✗ Error: El ratón no llegó al destino. Acción abortada.")

            ser.close()
            log("[TINBET] Puerto serial cerrado.")

    try:
        asyncio.run(main_con_vision())
    except KeyboardInterrupt:
        log("\n[TINBET] Detenido.")
