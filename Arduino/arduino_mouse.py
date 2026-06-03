"""
Arduino/arduino_mouse.py — Traductor entre tinbet.py y el hardware Arduino
===========================================================================
El sistema de hardware tiene dos placas:

  ┌───────────────────────────────────────────────────────────┐
  │  PC (Python)  →  16u2 (USB-HID bridge)  →  Mega (motor)  │
  │                       ↑                                   │
  │         El 16u2 aparece ante Windows como mouse real      │
  └───────────────────────────────────────────────────────────┘

Protocolo de comandos que entiende el Mega (vía Serial @ 115200):
  · MC,<dx>,<dy>   → mover (dx,dy) relativo y hacer clic izquierdo
  · M,<dx>,<dy>    → solo mover (dx,dy) relativo
  · C              → solo clic izquierdo en la posición actual
  · S,<factor>     → ajustar velocidad (0.2 – 4.0)

Respuestas del Mega:
  · "DONE"          → comando ejecutado correctamente
  · "DISABLED"      → el Arduino está desactivado (toggle físico)
  · "READY"         → mensaje de inicio (solo en setup)
  · "SPEED_SET:X.X" → confirmación de cambio de velocidad

La clase ArduinoMouse expone una API de alto nivel pensada para
sustituir page.mouse.* y element.click() de Playwright en tinbet.py:

    mouse = ArduinoMouse()          # abre el puerto COM
    mouse.move_to(x, y)             # mueve a coordenadas absolutas de pantalla
    mouse.click(x, y)               # mueve y hace clic
    mouse.click_here()              # clic en la posición actual
    mouse.set_speed(factor)         # ajusta velocidad del motor biomimético

    mouse.close()                   # cierra el puerto serial
"""

import serial
import serial.tools.list_ports
import time
import logging
import threading

log = logging.getLogger("arduino_mouse")

# ── Configuración por defecto ──────────────────────────────────────────────
DEFAULT_BAUD    = 115200
DEFAULT_TIMEOUT = 8.0          # segundos máximos esperando "DONE" del Mega
INTER_CMD_DELAY = 0.05         # segundos mínimos entre comandos sucesivos


class ArduinoMouse:
    """
    Interfaz de alto nivel hacia el Arduino Mega que actúa como mouse HID.

    Uso básico
    ----------
        mouse = ArduinoMouse(port="COM3")
        mouse.move_to(960, 540)
        mouse.click(960, 540)
        mouse.close()

    Con detección automática de puerto
    ------------------------------------
        mouse = ArduinoMouse()          # detecta el primer Arduino disponible

    Contexto (recomendado)
    ----------------------
        with ArduinoMouse(port="COM3") as mouse:
            mouse.click(500, 300)
    """

    def __init__(self, port: str = None, baud: int = DEFAULT_BAUD,
                 timeout: float = DEFAULT_TIMEOUT):
        """
        Parámetros
        ----------
        port    : Puerto COM (ej: "COM3"). Si es None, se intenta auto-detectar.
        baud    : Velocidad serial. Debe coincidir con el Arduino (115200).
        timeout : Segundos máximos esperando respuesta "DONE" por comando.
        """
        self._timeout = timeout
        self._lock    = threading.Lock()   # seguro para llamadas desde hilos paralelos
        self._abs_x   = 0                 # posición absoluta estimada del cursor
        self._abs_y   = 0

        if port is None:
            port = self._auto_detect_port()

        if port is None:
            raise RuntimeError(
                "No se encontró ningún Arduino conectado. "
                "Pasa el puerto manualmente: ArduinoMouse(port='COM3')"
            )

        log.info(f"[ARDUINO] Conectando a {port} @ {baud} baud…")
        self._serial = serial.Serial(port, baud, timeout=2.0)

        # El Arduino resetea al abrir el puerto → esperamos el "READY"
        self._wait_startup()

    # ── Context manager ────────────────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # ── API pública ────────────────────────────────────────────────────────

    def move_to(self, x: int, y: int) -> bool:
        """
        Mueve el cursor a las coordenadas absolutas (x, y) de pantalla.
        Internamente envía el desplazamiento relativo al Arduino.

        Retorna True si el Arduino confirmó "DONE", False si hubo error.
        """
        dx = int(x) - self._abs_x
        dy = int(y) - self._abs_y
        return self._send_move(dx, dy, click=False)

    def click(self, x: int, y: int) -> bool:
        """
        Mueve el cursor a (x, y) y ejecuta un clic izquierdo.
        Equivale a: page.mouse.move(x, y) + element.click()

        Retorna True si el Arduino confirmó "DONE".
        """
        dx = int(x) - self._abs_x
        dy = int(y) - self._abs_y
        return self._send_move(dx, dy, click=True)

    def click_here(self) -> bool:
        """
        Ejecuta un clic izquierdo en la posición actual del cursor,
        sin mover el mouse. Equivale al comando "C" del Mega.

        Retorna True si el Arduino confirmó "DONE".
        """
        return self._send_raw_cmd("C")

    def set_speed(self, factor: float) -> bool:
        """
        Ajusta el factor de velocidad del motor biomimético del Mega.
        Rango válido: 0.2 (muy lento) – 4.0 (muy rápido).
        Valores fuera de rango son recortados por el propio Arduino.

        Retorna True si el Arduino confirmó el cambio.
        """
        factor = max(0.2, min(4.0, float(factor)))
        cmd    = f"S,{factor:.2f}"
        resp   = self._send_raw_cmd(cmd, expected_prefix="SPEED_SET")
        if resp:
            log.info(f"[ARDUINO] Velocidad ajustada → factor={factor:.2f}")
        return resp

    def set_phase_param(self, phase: int, param: str, value: float) -> bool:
        """
        Ajusta un parámetro físico de una fase específica.
        - phase: 1, 2, o 3
        - param: 'G' (Gravedad), 'W' (Viento), o 'V' (VMAX)
        """
        cmd = f"CFG,{phase},{param},{float(value):.2f}"
        resp = self._send_raw_cmd(cmd, expected_prefix="CFG_SET")
        if resp:
            log.info(f"[ARDUINO] Fase {phase} -> {param}={value:.2f}")
        return resp

    def set_phase1(self, g: float = None, w: float = None, vmax: float = None, p: float = None, pmin: float = None, pmax: float = None):
        """Ajusta pesos de Fase 1 (Trayecto largo y ondulado)"""
        if g is not None: self.set_phase_param(1, "G", g)
        if w is not None: self.set_phase_param(1, "W", w)
        if vmax is not None: self.set_phase_param(1, "V", vmax)
        if p is not None: self.set_phase_param(1, "P", p)
        if pmin is not None: self.set_phase_param(1, "PMIN", pmin)
        if pmax is not None: self.set_phase_param(1, "PMAX", pmax)

    def set_pause_prob(self, p: float) -> bool:
        """Ajusta la probabilidad de pausa entre la Fase 1 y Fase 2 (0 a 100)"""
        return self.set_phase_param(1, "P", p)

    def set_pause_limits(self, min_ms: float, max_ms: float):
        """Ajusta la duración mínima y máxima de la pausa humana en milisegundos"""
        self.set_phase_param(1, "PMIN", min_ms)
        self.set_phase_param(1, "PMAX", max_ms)

    def set_phase2(self, g: float = None, w: float = None, vmax: float = None):
        """Ajusta pesos de Fase 2 (Acercamiento final sin mosca)"""
        if g is not None: self.set_phase_param(2, "G", g)
        if w is not None: self.set_phase_param(2, "W", w)
        if vmax is not None: self.set_phase_param(2, "V", vmax)

    def set_phase3(self, g: float = None, vmax: float = None):
        """Ajusta pesos de Fase 3 (Aterrizaje en píxel)"""
        if g is not None: self.set_phase_param(3, "G", g)
        if vmax is not None: self.set_phase_param(3, "V", vmax)

    def set_gravity(self, g: float) -> bool:
        """Legacy: Ajusta la gravedad en Fase 1."""
        return self.set_phase_param(1, "G", g)

    def set_wind(self, w: float) -> bool:
        """Legacy: Ajusta la fuerza del viento en Fase 1."""
        return self.set_phase_param(1, "W", w)

    @property
    def position(self) -> tuple[int, int]:
        """Posición absoluta estimada actual del cursor (x, y)."""
        return (self._abs_x, self._abs_y)

    def reset_position(self, x: int = 0, y: int = 0):
        """
        Reinicia la posición absoluta estimada localmente (no mueve el mouse).
        Útil si el cursor se desincronizó (ej: el usuario movió el mouse).
        """
        self._abs_x = int(x)
        self._abs_y = int(y)
        log.debug(f"[ARDUINO] Posición reiniciada a ({self._abs_x}, {self._abs_y})")

    def is_enabled(self) -> bool:
        """
        Verifica si el Arduino está activado (toggle físico).
        Envía un clic sin movimiento y analiza la respuesta.
        """
        with self._lock:
            self._flush_input()
            self._serial.write(b"C\n")
            resp = self._read_response(timeout=3.0)
            if resp == "DISABLED":
                log.warning("[ARDUINO] Hardware desactivado (toggle en OFF).")
                return False
            return True

    def close(self):
        """Cierra el puerto serial de forma segura."""
        try:
            if self._serial and self._serial.is_open:
                self._serial.close()
                log.info("[ARDUINO] Puerto serial cerrado.")
        except Exception as e:
            log.debug(f"[ARDUINO] Error al cerrar puerto: {e}")

    # ── Internals ──────────────────────────────────────────────────────────

    def _auto_detect_port(self) -> str | None:
        """
        Busca el puerto COM del Arduino Mouse (16u2 con HID-Project).

        Estrategia (en orden de prioridad):
          1. VID=0x2341 + PID=0x484C  → huella exacta de ESTE hardware
          2. VID=0x2341 (cualquier Arduino SA)
          3. VIDs genéricos (CH340, FTDI, CP210x)
          4. Keywords en descripción
        """
        # Huella exacta del 16u2 con HID-Project en este equipo
        VID_MOUSE = 0x2341
        PID_MOUSE = 0x484C

        # VIDs de otros chips USB-Serial comunes
        FALLBACK_VIDS = {0x2341, 0x1A86, 0x0403, 0x10C4}
        FALLBACK_DESC = ("arduino", "ch340", "ch341", "usb serial")

        puertos = list(serial.tools.list_ports.comports())

        # Prioridad 1: VID + PID exactos (no cambia aunque cambie el número COM)
        for p in puertos:
            if p.vid == VID_MOUSE and p.pid == PID_MOUSE:
                log.info(f"[ARDUINO] Puerto detectado (VID/PID exacto): {p.device}")
                return p.device

        # Prioridad 2: cualquier Arduino SA
        for p in puertos:
            if p.vid == VID_MOUSE:
                log.info(f"[ARDUINO] Puerto detectado (Arduino SA VID): {p.device}")
                return p.device

        # Prioridad 3: otros chips USB-Serial conocidos o keywords
        for p in puertos:
            desc = (p.description or "").lower()
            if p.vid in FALLBACK_VIDS or any(k in desc for k in FALLBACK_DESC):
                log.info(f"[ARDUINO] Puerto detectado (fallback): {p.device} ({p.description})")
                return p.device

        all_ports = [p.device for p in puertos]
        log.warning(
            f"[ARDUINO] Arduino no encontrado. Puertos disponibles: {all_ports}. "
            f"Usa ArduinoMouse(port='COMX') para forzar el puerto."
        )
        return None

    def _wait_startup(self, timeout: float = 0.3):
        """
        Comprueba si el Arduino manda READY/DISABLED al abrir el puerto.

        El 16u2 actúa como puente USB-Serial puro: abrir el puerto COM
        en el PC NO genera un reset DTR en el Mega (el Mega está conectado
        al 16u2 por UART hardware, no por USB). Por tanto, si el Arduino
        ya estaba encendido, nunca mandará READY → el timeout es brevísimo
        (300ms) para no añadir demora innecesaria al arranque.

        Solo recibirá READY si el Mega se acaba de encender o fue reseteado
        manualmente justo antes de lanzar Python.
        """
        deadline = time.monotonic() + timeout
        buffer   = ""

        while time.monotonic() < deadline:
            if self._serial.in_waiting:
                chunk = self._serial.read(self._serial.in_waiting).decode("ascii", errors="ignore")
                buffer += chunk
                if "READY" in buffer:
                    log.info("[ARDUINO] Arduino recien encendido — READY recibido.")
                    return
                if "DISABLED" in buffer:
                    log.warning("[ARDUINO] Arduino en modo DISABLED (toggle fisico en OFF).")
                    return
            time.sleep(0.01)

        # Silencioso: lo normal es que el Arduino ya estuviera encendido
        log.debug("[ARDUINO] Arduino ya estaba encendido — listo para recibir comandos.")

    def _flush_input(self):
        """Vacía el buffer de entrada para evitar respuestas residuales."""
        try:
            self._serial.reset_input_buffer()
        except Exception:
            pass

    def _send_move(self, dx: int, dy: int, click: bool) -> bool:
        """
        Construye y envía el comando M o MC con el delta relativo.
        Actualiza la posición absoluta estimada si el Arduino confirma.
        """
        if dx == 0 and dy == 0 and not click:
            log.debug("[ARDUINO] Movimiento nulo ignorado.")
            return True

        prefix = "MC" if click else "M"
        cmd    = f"{prefix},{dx},{dy}"

        ok = self._send_raw_cmd(cmd)
        if ok:
            self._abs_x += dx
            self._abs_y += dy
        return ok

    def _send_raw_cmd(self, cmd: str, expected_prefix: str = "DONE") -> bool:
        """
        Envía un comando de texto al Arduino y espera la respuesta.

        Parámetros
        ----------
        cmd             : Cadena de texto sin '\\n' (se añade automáticamente).
        expected_prefix : Prefijo esperado en la respuesta ("DONE", "SPEED_SET"…).

        Retorna True si la respuesta empieza con expected_prefix.
        """
        with self._lock:
            self._flush_input()

            payload = (cmd + "\n").encode("ascii")
            log.debug(f"[ARDUINO] → {cmd}")

            try:
                self._serial.write(payload)
            except serial.SerialException as e:
                log.error(f"[ARDUINO] Error al escribir en el puerto: {e}")
                return False

            resp = self._read_response(timeout=self._timeout)

            if resp is None:
                log.error(f"[ARDUINO] Timeout — sin respuesta para: {cmd}")
                return False

            if resp == "DISABLED":
                log.warning("[ARDUINO] Arduino desactivado — toggle físico en OFF.")
                return False

            if resp.startswith(expected_prefix):
                log.debug(f"[ARDUINO] ← {resp}")
                time.sleep(INTER_CMD_DELAY)
                return True

            log.warning(f"[ARDUINO] Respuesta inesperada para '{cmd}': '{resp}'")
            return False

    def _read_response(self, timeout: float) -> str | None:
        """
        Lee líneas del buffer serial hasta recibir una respuesta válida
        o hasta que expire el timeout.

        Retorna la respuesta limpia (sin \\r\\n) o None si hubo timeout.
        """
        deadline = time.monotonic() + timeout
        buffer   = ""

        while time.monotonic() < deadline:
            if self._serial.in_waiting:
                chunk = self._serial.read(self._serial.in_waiting).decode("ascii", errors="ignore")
                buffer += chunk

                # Procesar líneas completas
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if line:
                        return line

            time.sleep(0.005)   # poll cada 5 ms

        return None


# ── Helpers para tinbet.py ─────────────────────────────────────────────────

def get_element_center(bounding_box: dict) -> tuple[int, int]:
    """
    Calcula el centro de un elemento a partir del bounding_box de Playwright.

    Uso:
        bbox = await element.bounding_box()
        cx, cy = get_element_center(bbox)
        mouse.click(cx, cy)
    """
    if not bounding_box:
        raise ValueError("bounding_box es None — el elemento puede estar oculto.")

    cx = int(bounding_box["x"] + bounding_box["width"]  / 2)
    cy = int(bounding_box["y"] + bounding_box["height"] / 2)
    return cx, cy


async def arduino_click_element(mouse: ArduinoMouse, element) -> bool:
    """
    Hace scroll al elemento para que sea visible, obtiene su bounding_box
    y envía el clic vía Arduino.

    Equivalente a: await element.scroll_into_view_if_needed() + element.click()
    pero usando el hardware Arduino en lugar de Playwright.

    Parámetros
    ----------
    mouse   : Instancia de ArduinoMouse ya conectada.
    element : ElementHandle o Locator de Playwright.

    Retorna True si el clic fue confirmado por el Arduino.
    """
    try:
        await element.scroll_into_view_if_needed()
    except Exception:
        pass    # no es crítico si el scroll falla

    bbox = await element.bounding_box()
    if not bbox:
        log.warning("[ARDUINO] No se pudo obtener bounding_box del elemento.")
        return False

    cx, cy = get_element_center(bbox)
    return mouse.click(cx, cy)


async def arduino_move_to_element(mouse: ArduinoMouse, element) -> bool:
    """
    Mueve el cursor encima de un elemento (sin clicar).
    Útil para simular hover antes de un clic.
    """
    try:
        await element.scroll_into_view_if_needed()
    except Exception:
        pass

    bbox = await element.bounding_box()
    if not bbox:
        log.warning("[ARDUINO] No se pudo obtener bounding_box del elemento.")
        return False

    cx, cy = get_element_center(bbox)
    return mouse.move_to(cx, cy)


# ── Prueba standalone ──────────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)-7s %(message)s"
    )

    print("=== Test Arduino Mouse ===")
    print("Detectando puerto COM del Arduino…\n")

    try:
        with ArduinoMouse() as mouse:
            print(f"✓ Conectado. Posición inicial: {mouse.position}")

            # Test 1: Ajustar velocidad
            print("\n[TEST 1] Ajustando velocidad a 1.0…")
            mouse.set_speed(1.0)
            time.sleep(0.5)

            # Test 2: Mover sin clic
            print("[TEST 2] Moviendo 100px a la derecha y 50px abajo…")
            mouse.move_to(mouse.position[0] + 100, mouse.position[1] + 50)
            time.sleep(0.5)

            # Test 3: Mover y clicar
            print("[TEST 3] Moviendo al centro y clicando…")
            mouse.click(mouse.position[0] + 50, mouse.position[1] + 50)
            time.sleep(0.5)

            # Test 4: Solo clic
            print("[TEST 4] Clic en posición actual…")
            mouse.click_here()
            time.sleep(0.3)

            print(f"\n✓ Todos los tests completados. Posición final: {mouse.position}")

    except RuntimeError as e:
        print(f"\n✗ Error: {e}")
    except KeyboardInterrupt:
        print("\nInterrumpido.")
