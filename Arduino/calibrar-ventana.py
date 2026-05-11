import time
import ctypes
from ctypes.wintypes import POINT

def main():
    print("============================================================")
    print("  CALIBRADOR DE VENTANA — POSICIÓN ABSOLUTA DEL RATÓN")
    print("============================================================")
    print("\n[INFO] Tienes 15 segundos para posicionar el ratón en la esquina exacta del elemento que deseas medir.")
    print("[INFO] El script leerá la posición física del cursor sin moverlo.\n")

    # Cuenta regresiva de 15 segundos
    for i in range(15, 0, -1):
        print(f"  Tomando medición en {i} segundos...")
        time.sleep(1)

    # Llamada pasiva a la API de Windows para obtener la posición del cursor
    user32 = ctypes.windll.user32
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    
    x, y = pt.x, pt.y

    print("\n" + "=" * 60)
    print("                      MEDICIÓN LISTA                      ")
    print("=" * 60)
    print(f"\n📍 POSICIÓN ABSOLUTA DEL MONITOR:")
    print(f"      X = {x}")
    print(f"      Y = {y}\n")
    print("=" * 60)

if __name__ == "__main__":
    main()
