import subprocess
import sys
import time
import os

CWD = os.path.dirname(os.path.abspath(__file__))

def start(cmd: list, shell=False) -> subprocess.Popen:
    proc = subprocess.Popen(
        cmd,
        cwd=CWD,
        shell=shell
    )
    return proc

if __name__ == "__main__":
    print("=" * 60)
    print("  Panel de Calibración — Lanzador Maestro")
    print("=" * 60)

    procs = []

    print("[1/2] Iniciando Servidor Backend (Gestor de Ventanas en puerto 5174)...")
    # Python executable for backend
    backend_proc = start([sys.executable, "server_frente.py"])
    procs.append(("Backend Python", backend_proc))
    time.sleep(1)

    print("[2/2] Iniciando Servidor Frontend (Vite en puerto 5173)...")
    # npx command for Vite
    # Use npx.cmd on windows directly to avoid shell issues when terminating
    npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
    frontend_proc = start([npx_cmd, "vite", "."])
    procs.append(("Frontend Vite", frontend_proc))

    print("\n" + "=" * 60)
    print(" [OK] Sistema de Calibración Activo")
    print(" [INFO] Panel Web: http://localhost:5173")
    print(" [INFO] Backend:   http://localhost:5174")
    print(" [!] Presiona Ctrl+C para detener ambos servidores.")
    print("=" * 60 + "\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[STOP] Apagando el ecosistema de calibración...")
        for name, proc in procs:
            try:
                proc.terminate()
            except Exception:
                pass
            print(f"   ✓ {name} detenido.")
        print("[OK] Apagado completo.")
        sys.exit(0)
