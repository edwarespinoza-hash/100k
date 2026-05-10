"""
Arduino/prueba-mouse.py — Prueba de conectividad del mouse Arduino
===================================================================
Detecta automáticamente el puerto COM del Arduino que actúa como
mouse HID (16u2 + Mega) y envía un movimiento de prueba M,500,500.

Hardware identificado en este equipo:
  · VID : 0x2341  (Arduino SA)
  · PID : 0x484C  (16u2 con firmware HID-Project)
  · SER : HIDGG   (número de serie del dispositivo)
  · Desc: "Dispositivo serie USB" (como aparece en Windows)

Ejecutar:
    python Arduino/prueba-mouse.py
"""

import time
import serial
import serial.tools.list_ports

# ══════════════════════════════════════════════════════════════════════════════
#  HUELLA ÚNICA DEL ARDUINO MOUSE EN ESTE EQUIPO
#  (obtenida con serial.tools.list_ports en el diagnóstico inicial)
# ══════════════════════════════════════════════════════════════════════════════
#  Si en algún momento conectas otro Arduino y falla la detección, ejecuta:
#      python -c "import serial.tools.list_ports; [print(p.device, p.hwid) for p in serial.tools.list_ports.comports()]"
#  y actualiza VID_MOUSE / PID_MOUSE con los valores que aparezcan.
# ══════════════════════════════════════════════════════════════════════════════

VID_MOUSE  = 0x2341   # Arduino SA
PID_MOUSE  = 0x484C   # 16u2 con HID-Project (tu firmware específico)
BAUD_RATE  = 115200
TIMEOUT_S  = 10.0     # segundos esperando DONE del Mega

# Movimiento de prueba (en píxeles relativos desde donde esté el cursor ahora)
DX_PRUEBA  = 500
DY_PRUEBA  = 500


# ── Detección automática del puerto ──────────────────────────────────────────

def detectar_puerto_mouse() -> str | None:
    """
    Escanea todos los puertos COM disponibles y retorna el nombre del puerto
    que corresponda al Arduino Mouse (16u2 con HID-Project).

    Estrategia (en orden de prioridad):
      1. VID + PID exactos (más fiable, no cambia aunque cambie el número COM)
      2. Número de serie "HIDGG" en el HWID (fallback por si el PID varía)
      3. Muestra todos los puertos si no encuentra nada → ayuda a diagnosticar
    """
    print("\n[DETECT] Escaneando puertos COM disponibles...\n")

    candidatos_vid_pid = []
    candidatos_serie   = []

    for p in serial.tools.list_ports.comports():
        hwid = (p.hwid or "").upper()
        desc = (p.description or "").lower()

        print(
            f"  {p.device:6s} | VID={hex(p.vid) if p.vid else 'None':8s} "
            f"PID={hex(p.pid) if p.pid else 'None':8s} | "
            f"DESC={p.description}"
        )

        # Prioridad 1: coincidencia exacta VID + PID
        if p.vid == VID_MOUSE and p.pid == PID_MOUSE:
            candidatos_vid_pid.append(p.device)

        # Prioridad 2: número de serie conocido en el HWID
        elif "HIDGG" in hwid:
            candidatos_serie.append(p.device)

    print()

    if candidatos_vid_pid:
        puerto = candidatos_vid_pid[0]
        print(f"[DETECT] [OK] Arduino Mouse encontrado (VID/PID): {puerto}")
        return puerto

    if candidatos_serie:
        puerto = candidatos_serie[0]
        print(f"[DETECT] [OK] Arduino Mouse encontrado (n/s HIDGG): {puerto}")
        return puerto

    print("[DETECT] [X] No se encontro el Arduino Mouse.")
    print("[DETECT]     Asegurate de que el cable USB esta conectado.")
    print(f"[DETECT]     Se busca VID=0x{VID_MOUSE:04X} PID=0x{PID_MOUSE:04X}")
    return None


# ── Leer respuesta del Mega con timeout ─────────────────────────────────────

def leer_respuesta(ser: serial.Serial, timeout: float) -> str | None:
    """
    Lee líneas del puerto serial hasta recibir una respuesta no vacía
    o hasta que expire el timeout. Retorna la línea recibida o None.
    """
    deadline = time.monotonic() + timeout
    buffer   = ""

    while time.monotonic() < deadline:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting).decode("ascii", errors="ignore")
            buffer += chunk
            while "\n" in buffer:
                linea, buffer = buffer.split("\n", 1)
                linea = linea.strip()
                if linea:
                    return linea
        time.sleep(0.005)

    return None  # timeout


# ── Test principal ───────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  PRUEBA DE MOUSE ARDUINO — M,500,500")
    print("=" * 60)

    # 1. Detectar el puerto automáticamente
    puerto = detectar_puerto_mouse()
    if not puerto:
        print("\n[ERROR] No se puede continuar sin el puerto.")
        return

    # 2. Abrir conexión serial
    print(f"\n[SERIAL] Abriendo {puerto} @ {BAUD_RATE} baud...")
    try:
        ser = serial.Serial(puerto, BAUD_RATE, timeout=2)
    except serial.SerialException as e:
        print(f"[ERROR] No se pudo abrir {puerto}: {e}")
        return

    # 3. Chequeo rápido de arranque (máx 300ms)
    #    El 16u2 NO genera reset DTR en el Mega al abrir el puerto desde el PC.
    #    Si el Arduino ya estaba encendido (caso normal), no manda READY
    #    y salimos del loop enseguida — sin demora apreciable.
    deadline_boot = time.monotonic() + 0.3
    boot_msg = ""
    while time.monotonic() < deadline_boot:
        if ser.in_waiting:
            boot_msg += ser.read(ser.in_waiting).decode("ascii", errors="ignore")
            if "READY" in boot_msg or "DISABLED" in boot_msg:
                break
        time.sleep(0.01)

    if "DISABLED" in boot_msg:
        print("[WARN]  Arduino en modo DISABLED (toggle fisico en OFF).")
        print("[WARN]  Activa el Arduino y vuelve a ejecutar el script.")
        ser.close()
        return
    elif "READY" in boot_msg:
        print("[OK]    Arduino recien encendido (READY).")
    else:
        print("[OK]    Arduino ya estaba encendido — listo.")

    # Vaciar buffer antes de enviar el comando
    ser.reset_input_buffer()

    # 4. Enviar el movimiento de prueba
    comando = f"M,{DX_PRUEBA},{DY_PRUEBA}\n"
    print(f"\n[TEST]  Enviando comando: {comando.strip()}")
    print(f"[TEST]  El raton deberia moverse {DX_PRUEBA}px derecha y {DY_PRUEBA}px abajo")
    print(f"[TEST]  Esperando confirmación DONE (timeout={TIMEOUT_S}s)...\n")

    ser.write(comando.encode("ascii"))
    t_inicio = time.monotonic()

    # 5. Handshake: esperar "DONE"
    respuesta = leer_respuesta(ser, timeout=TIMEOUT_S)
    t_total   = time.monotonic() - t_inicio

    if respuesta == "DONE":
        print(f"[OK]    DONE recibido en {t_total:.2f}s")
        print("[OK]    El mouse Arduino esta funcionando correctamente.")
    elif respuesta == "DISABLED":
        print("[ERROR] Arduino responde DISABLED — activa el toggle físico.")
    elif respuesta is None:
        print(f"[ERROR] Timeout ({TIMEOUT_S}s): no se recibió respuesta del Arduino.")
        print("[ERROR] Verifica que el Mega está encendido y el cable conectado.")
    else:
        print(f"[WARN]  Respuesta inesperada: '{respuesta}'")

    # 6. Cerrar puerto
    ser.close()
    print(f"\n[SERIAL] Puerto {puerto} cerrado.")
    print("=" * 60)


if __name__ == "__main__":
    main()
