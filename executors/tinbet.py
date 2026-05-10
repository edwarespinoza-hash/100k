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
OFFSET_MONITOR_Y = 152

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

    # Restaurar si está minimizada
    user32.ShowWindow(hwnd, SW_RESTORE)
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

    user32.ShowWindow(hwnd, SW_RESTORE)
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
                current_url = self.page.url
            except Exception:
                log("[TINBET] ⚠ Página de Tinbet ya no es válida.")
                return False

            # 1) Traer pestaña al frente dentro del navegador (siempre)
            try:
                await self.page.bring_to_front()
            except Exception:
                pass

            # 2) Obtener título actual de la página
            try:
                page_title = await self.page.title()
            except Exception:
                page_title = ""

            log(f"[TINBET] Forzando activación — título: '{page_title[:60]}'")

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
                await asyncio.sleep(0.3)

            log(f"[TINBET] ⚠ No se pudo activar ventana tras 3 intentos.")
            return False
        except Exception as e:
            log(f"[TINBET] Error al traer ventana al frente: {e}")
            return False


# ══════════════════════════════════════════════════════════════════════════════
#  SISTEMA DE VISIÓN — apuntar_a_cuota()
# ══════════════════════════════════════════════════════════════════════════════

async def apuntar_a_cuota(
    page: Page,
    ser: serial.Serial,
    selector: str = 'button:has(div[url*="collapse-expand-icon.svg"])',
    timeout_ms: int = 8_000,
    handshake_timeout: float = 10.0,
) -> bool:
    """
    Sistema de visión: localiza un botón en el DOM de Tinbet y ordena al
    Arduino que mueva el ratón físico hasta él.

    FLUJO
    -----
    1. Localizar el botón en el DOM con Playwright (sin eventos sintéticos).
    2. Extraer bounding_box() → coordenadas relativas al viewport.
    3. Calcular un punto aleatorio dentro de la caja (scatter anti-bot).
    4. Transformar a coordenadas absolutas del monitor (+ OFFSET).
    5. Calcular el desplazamiento relativo desde la posición ACTUAL del ratón.
    6. Enviar comando M,dx,dy\n al Arduino por puerto Serial.
    7. Esperar confirmación "DONE" del hardware (handshake síncrono).

    REGLAS DE SEGURIDAD APLICADAS
    ------------------------------
    ✗ NO se usa page.click() / page.hover() / page.mouse.*
    ✗ NO se mueve el ratón por software (pyautogui solo en modo lectura)
    ✓ pyautogui.position() → lectura pasiva de la posición actual del cursor
    ✓ El movimiento físico real lo ejecuta exclusivamente el Arduino

    Parámetros
    ----------
    page             : Página Playwright con Tinbet ya en primer plano.
    ser              : Puerto serial ya abierto hacia el Arduino (115200 baud).
    selector         : Selector CSS del botón objetivo.
    timeout_ms       : Tiempo máximo (ms) esperando que el elemento sea visible.
    handshake_timeout: Tiempo máximo (s) esperando "DONE" del Arduino.

    Retorna
    -------
    True  → Arduino confirmó que el movimiento terminó.
    False → Error en cualquier paso del flujo.
    """

    # ── PASO 1: Localizar el elemento en el DOM ────────────────────────────
    log(f"[TINBET][VISION] Buscando elemento: {selector}")
    try:
        elemento = page.locator(selector).first
        await elemento.wait_for(state="visible", timeout=timeout_ms)
    except Exception as e:
        log(f"[TINBET][VISION] ✗ Elemento no encontrado o no visible: {e}")
        return False

    # ── PASO 2: Extraer bounding_box (coordenadas relativas al viewport) ───
    bbox = await elemento.bounding_box()
    if not bbox:
        log("[TINBET][VISION] ✗ bounding_box() devolvió None — elemento oculto.")
        return False

    log(
        f"[TINBET][VISION] BBox → "
        f"x={bbox['x']:.1f} y={bbox['y']:.1f} "
        f"w={bbox['width']:.1f} h={bbox['height']:.1f}"
    )

    # ── PASO 3: Scatter aleatorio anti-bot ────────────────────────────────
    # Margen del 20% desde cada borde para evitar el centro exacto y los bordes.
    # Resultado: el punto cae en el 60% central de la caja, de forma aleatoria.
    margen_x = bbox["width"]  * 0.20
    margen_y = bbox["height"] * 0.20

    # Coordenadas relativas al viewport con scatter
    rel_x = random.uniform(
        bbox["x"] + margen_x,
        bbox["x"] + bbox["width"]  - margen_x,
    )
    rel_y = random.uniform(
        bbox["y"] + margen_y,
        bbox["y"] + bbox["height"] - margen_y,
    )

    log(f"[TINBET][VISION] Punto viewport (scatter) → ({rel_x:.1f}, {rel_y:.1f})")

    # ── PASO 4: Compensación OS — viewport → coordenadas absolutas monitor ─
    # Los offsets se configuran al principio del archivo.
    # rel_x / rel_y son relativas al viewport del navegador.
    # abs_x / abs_y son las coordenadas reales en el espacio de pantalla de Windows.
    abs_x = int(rel_x) + OFFSET_MONITOR_X
    abs_y = int(rel_y) + OFFSET_MONITOR_Y

    log(
        f"[TINBET][VISION] Offset aplicado → "
        f"(+{OFFSET_MONITOR_X}, +{OFFSET_MONITOR_Y}) "
        f"= absoluto ({abs_x}, {abs_y})"
    )

    # ── PASO 5: Cálculo diferencial — posición actual → objetivo ──────────
    # Se usa ctypes (GetCursorPos) en MODO LECTURA PASIVA únicamente.
    # NO se mueve el ratón por software.
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    cur_x, cur_y  = pt.x, pt.y

    # Desplazamiento relativo que el Arduino necesita recorrer
    dx = abs_x - cur_x
    dy = abs_y - cur_y

    log(
        f"[TINBET][VISION] Cursor actual → ({cur_x}, {cur_y}) "
        f"| Δ relativo → dx={dx:+d} dy={dy:+d}"
    )

    # ── PASO 6: Transmisión serial al Arduino ─────────────────────────────
    # Formato exacto: M,dx,dy\n
    # El comando M (Solo Mover) no hace clic — se envía un clic por separado
    # cuando el executor decida que es el momento correcto.
    comando = f"M,{dx},{dy}\n"
    log(f"[TINBET][VISION] Enviando al Arduino → {comando.strip()}")

    try:
        # Limpiar buffer de entrada antes de escribir para evitar respuestas viejas
        ser.reset_input_buffer()
        ser.write(comando.encode("ascii"))
    except serial.SerialException as e:
        log(f"[TINBET][VISION] ✗ Error al escribir en el puerto Serial: {e}")
        return False

    # ── PASO 7: Handshake síncrono — esperar "DONE" del Arduino ───────────
    # El Arduino responde "DONE\n" cuando el motor biomimético termina el
    # movimiento completo (incluidos todos los actos: flick, micro-ajuste,
    # asentamiento). Esperamos como máximo `handshake_timeout` segundos.
    log(f"[TINBET][VISION] Esperando DONE del Arduino (timeout={handshake_timeout}s)…")
    deadline = time.monotonic() + handshake_timeout
    buffer   = ""

    while time.monotonic() < deadline:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
            buffer += chunk

            # Procesar todas las líneas disponibles en el buffer
            while "\n" in buffer:
                linea, buffer = buffer.split("\n", 1)
                linea = linea.strip()

                if not linea:
                    continue

                log(f"[TINBET][VISION] Arduino responde → '{linea}'")

                if linea == "DONE":
                    log("[TINBET][VISION] ✓ Movimiento confirmado por hardware.")
                    return True

                if linea == "DISABLED":
                    log("[TINBET][VISION] ✗ Arduino desactivado (toggle en OFF).")
                    return False

        time.sleep(0.005)   # poll cada 5 ms para no saturar la CPU

    log(
        f"[TINBET][VISION] ✗ Timeout ({handshake_timeout}s): "
        f"Arduino no respondió DONE."
    )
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

            # -- Fase 2: apuntar al botón con el ratón físico ----------------
            # El selector por defecto busca el ícono collapse-expand de Tinbet.
            # Puedes pasar un selector diferente según el botón que necesites.
            movio = await apuntar_a_cuota(
                page             = tinbet_page,
                ser              = ser,
                selector         = 'button:has(div[url*="collapse-expand-icon.svg"])',
                timeout_ms       = 8_000,
                handshake_timeout= 10.0,
            )

            if movio:
                log("[TINBET] ✓ Ratón posicionado. Listo para hacer clic.")
                # -- Fase 3 (ejemplo): enviar el clic al Arduino -------------
                # El clic se envía con el comando "C\n", separado del movimiento
                # para poder decidir el momento exacto de forma independiente.
                ser.reset_input_buffer()
                ser.write(b"C\n")
                # Esperar confirmación del clic
                resp = ser.readline().decode("ascii", errors="ignore").strip()
                log(f"[TINBET] Respuesta al clic → '{resp}'")
            else:
                log("[TINBET] ✗ El ratón no llegó al destino. Abortando.")

            ser.close()
            log("[TINBET] Puerto serial cerrado.")

    try:
        asyncio.run(main_con_vision())
    except KeyboardInterrupt:
        log("\n[TINBET] Detenido.")
