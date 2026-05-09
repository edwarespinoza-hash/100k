import serial
import time
import sys

# ==========================================================
# CONFIGURACIÓN DEL PUERTO
# Cambia 'COM3' por el puerto de tu Arduino Mega.
# ==========================================================
PUERTO = 'COM6'  
BAUDIOS = 115200

def iniciar_terminal():
    try:
        print(f"[*] Conectando al Arduino en el puerto {PUERTO}...")
        # timeout=1 evita que el script se quede colgado esperando
        arduino = serial.Serial(PUERTO, BAUDIOS, timeout=1)
        
        # Damos 2 segundos para que el Arduino se reinicie tras la conexión serial
        time.sleep(2) 

        # Leer cualquier mensaje de inicio (READY o DISABLED)
        while arduino.in_waiting:
            mensaje_inicio = arduino.readline().decode('utf-8').strip()
            if mensaje_inicio:
                print(f"[Sistema] Estado inicial: {mensaje_inicio}")

        print("\n=================================================")
        print("      TERMINAL DE CONTROL BIOMIMÉTICO V6.1       ")
        print("=================================================")
        print(" Comandos:")
        print("  - MC,x,y  -> Mover y Clic (Ej: MC,150,-40)")
        print("  - M,x,y   -> Solo Mover   (Ej: M,-200,100)")
        print("  - C       -> Solo Clic")
        print("  - S,vel   -> Factor Vel.  (Ej: S,1.5)")
        print("  - salir   -> Cierra la conexión")
        print("=================================================\n")

        # Bucle principal de la terminal interactiva
        while True:
            comando = input("Comando > ").strip()
            
            if comando.lower() in ['salir', 'exit', 'quit']:
                print("[*] Cerrando conexión segura...")
                break
            
            if comando:
                # 1. Enviar el comando al Arduino (con salto de línea \n)
                comando_bytes = f"{comando}\n".encode('utf-8')
                arduino.write(comando_bytes)
                
                # 2. Esperar el Handshake (Respuesta del Arduino)
                esperando_respuesta = True
                tiempo_inicio = time.time()
                
                while esperando_respuesta:
                    if arduino.in_waiting:
                        respuesta = arduino.readline().decode('utf-8').strip()
                        
                        if respuesta:
                            print(f"   [Mega] -> {respuesta}")
                            
                            # Si recibimos la confirmación, liberamos la terminal
                            if respuesta in ["DONE", "DISABLED"] or respuesta.startswith("SPEED_SET"):
                                esperando_respuesta = False
                    
                    # Timeout de seguridad (si el Arduino se cuelga y no responde en 15s)
                    if time.time() - tiempo_inicio > 15:
                        print("   [!] Timeout: El Arduino tardó demasiado en responder.")
                        esperando_respuesta = False
                        
                    time.sleep(0.01) # Pequeña pausa para no saturar el CPU de tu PC

    except serial.SerialException as e:
        print(f"\n[!] ERROR DE CONEXIÓN: {e}")
        print("Soluciones:")
        print("1. Verifica que el puerto COM sea el correcto.")
        print("2. Asegúrate de cerrar el Monitor Serie del IDE de Arduino.")
        print("3. Revisa que el cable USB esté bien conectado.")
    except KeyboardInterrupt:
        print("\n\n[*] Interrupción manual (Ctrl+C). Cerrando...")
    finally:
        # Siempre cerramos el puerto limpiamente al salir
        if 'arduino' in locals() and arduino.is_open:
            arduino.close()
            print("[*] Puerto serial liberado.")

if __name__ == "__main__":
    iniciar_terminal()