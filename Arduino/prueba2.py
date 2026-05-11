import time
import serial
import serial.tools.list_ports

VID_MOUSE  = 0x2341
PID_MOUSE  = 0x484C
BAUD_RATE  = 115200
TIMEOUT_S  = 10.0

def detectar_puerto_mouse() -> str | None:
    print("\n[DETECT] Escaneando puertos COM disponibles...\n")
    candidatos_vid_pid = []
    candidatos_serie   = []

    for p in serial.tools.list_ports.comports():
        hwid = (p.hwid or "").upper()
        if p.vid == VID_MOUSE and p.pid == PID_MOUSE:
            candidatos_vid_pid.append(p.device)
        elif "HIDGG" in hwid:
            candidatos_serie.append(p.device)

    if candidatos_vid_pid:
        puerto = candidatos_vid_pid[0]
        print(f"[DETECT] [OK] Arduino Mouse encontrado (VID/PID): {puerto}")
        return puerto
    if candidatos_serie:
        puerto = candidatos_serie[0]
        print(f"[DETECT] [OK] Arduino Mouse encontrado (n/s HIDGG): {puerto}")
        return puerto

    print("[DETECT] [X] No se encontro el Arduino Mouse.")
    return None

def leer_respuesta(ser: serial.Serial, timeout: float) -> str | None:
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
    return None

def enviar_comando_y_esperar(ser: serial.Serial, comando: str) -> bool:
    print(f"  [>] Enviando: {comando.strip()}")
    ser.reset_input_buffer()
    ser.write(comando.encode("ascii"))
    respuesta = leer_respuesta(ser, timeout=TIMEOUT_S)
    
    if respuesta == "DONE":
        print("  [<] DONE recibido.")
        return True
    elif respuesta == "DISABLED":
        print("  [!] Arduino responde DISABLED — activa el toggle físico.")
        return False
    else:
        print(f"  [X] Error o Timeout. Respuesta: {respuesta}")
        return False

def main():
    print("=" * 60)
    print("  PRUEBA 2 MOUSE ARDUINO — 20 repeticiones (Movimiento + Clic)")
    print("=" * 60)

    puerto = detectar_puerto_mouse()
    if not puerto:
        return

    print(f"\n[SERIAL] Abriendo {puerto} @ {BAUD_RATE} baud...")
    try:
        ser = serial.Serial(puerto, BAUD_RATE, timeout=2)
    except serial.SerialException as e:
        print(f"[ERROR] No se pudo abrir {puerto}: {e}")
        return

    # Esperar arranque
    time.sleep(1)
    ser.reset_input_buffer()

    print("\n[INICIO] Esperando 10 segundos antes de empezar para que puedas prepararte...")
    for seg in range(10, 0, -1):
        print(f"         Comenzando en {seg}s...")
        time.sleep(1)

    print("\n[INICIO] Comenzando bucle de 20 repeticiones...\n")

    # Secuencia para trazar un cuadrado de 20x20
    movimientos_cuadrado = [
        ("M,20,0\n",  "Derecha 20px"),
        ("M,0,20\n",  "Abajo 20px"),
        ("M,-20,0\n", "Izquierda 20px"),
        ("M,0,-20\n", "Arriba 20px"),
    ]

    for i in range(20):
        comando, direccion = movimientos_cuadrado[i % 4]
        print(f"--- Iteración {i+1}/20 (Movimiento: {direccion}) ---")
        
        # Mover a la siguiente esquina del cuadrado
        exito_mov = enviar_comando_y_esperar(ser, comando)
        if not exito_mov:
            break
            
        # Hacer clic en la esquina
        exito_clic = enviar_comando_y_esperar(ser, "C\n")
        if not exito_clic:
            break
            
        # Esperar 2 segundos
        print("  [Z] Esperando 2 segundos...\n")
        time.sleep(2)

    print("\n[FIN] Prueba finalizada.")
    ser.close()
    print(f"[SERIAL] Puerto {puerto} cerrado.")
    print("=" * 60)

if __name__ == "__main__":
    main()
