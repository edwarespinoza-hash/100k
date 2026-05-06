"""
launch_all.py — Lanzador maestro del sistema T-Money Live Monitor
=================================================================
Ejecuta los 3 procesos en paralelo con un solo comando:
    python launch_all.py

Procesos:
  1. ws_interceptor.py  → captura WS/SSE → raw_frames.jsonl
  2. normalizer.py      → parsea y normaliza → normalized_events.jsonl
  3. dashboard.py       → Streamlit dashboard en http://localhost:8501
"""

import subprocess
import sys
import time
import os

PYTHON = sys.executable
CWD    = os.path.dirname(os.path.abspath(__file__))


def start(script: str, extra_args: list = None) -> subprocess.Popen:
    args = [PYTHON, script] + (extra_args or [])
    proc = subprocess.Popen(
        args,
        cwd=CWD,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(f"[>] Iniciado [{script}] PID={proc.pid}")
    return proc


if __name__ == "__main__":
    print("=" * 60)
    print("  T-Money Sport — Sistema de Monitoreo Live")
    print("=" * 60)

    procs = []

    # 1. Interceptor
    procs.append(("ws_interceptor", start("ws_interceptor.py")))
    time.sleep(1)

    # 2. Normalizador
    procs.append(("normalizer",     start("normalizer.py")))
    time.sleep(0.5)

    # 3. Dashboard Streamlit
    procs.append(("dashboard",      start(
        "-m", ["streamlit", "run", "dashboard.py",
               "--server.port", "8501",
               "--server.headless", "true"]
    )))

    print("\n[OK] Todos los procesos activos.")
    print("[INFO] Dashboard: http://localhost:8501")
    print("   Ctrl+C para detener todo.\n")

    try:
        while True:
            for name, proc in procs:
                if proc.poll() is not None:
                    print(f"[WARN] [{name}] terminó inesperadamente (código {proc.returncode}). Reiniciando...")
                    # Reiniciar
                    if name == "ws_interceptor":
                        proc = start("ws_interceptor.py")
                    elif name == "normalizer":
                        proc = start("normalizer.py")
                    procs = [(n, p) if n != name else (name, proc) for n, p in procs]
            time.sleep(3)
    except KeyboardInterrupt:
        print("\n[STOP] Deteniendo todos los procesos...")
        for name, proc in procs:
            proc.terminate()
            print(f"   [{name}] detenido.")
        print("[OK] Sistema apagado.")
