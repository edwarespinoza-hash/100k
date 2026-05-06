"""
inject_test_event.py
====================
Inyecta un evento de prueba directamente en analysis_queue.jsonl
para simular un clic en "Analizar" sin necesidad de la UI.

Uso:
    python inject_test_event.py                    # usa test_event.json por defecto
    python inject_test_event.py mi_evento.json     # usa otro archivo JSON

El brain lo detectará automáticamente y lo procesará.
"""

import json
import sys
import os
import time
import uuid

QUEUE_FILE = "analysis_queue.jsonl"
DEFAULT_TEMPLATE = "test_event.json"

def inject(template_path: str):
    if not os.path.exists(template_path):
        print(f"[ERROR] No existe: {template_path}")
        sys.exit(1)

    with open(template_path, encoding="utf-8") as f:
        event = json.load(f)

    # Generar ID único para cada inyección (evita ser ignorado como pre-existente)
    event["id_oportunidad"] = f"SB-TEST-{uuid.uuid4().hex[:8].upper()}"
    event["click_ts"] = int(time.time() * 1000)

    line = json.dumps(event, ensure_ascii=False)

    with open(QUEUE_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")

    print(f"[OK] Evento inyectado: {event['id_oportunidad']}")
    print(f"     Deporte : {event.get('deporte')}")
    print(f"     Mercado : {event['leg_1'].get('mercado')} | {event['leg_2'].get('mercado')}")
    print(f"     Evento  : {event['leg_1'].get('evento')}")
    print(f"     Buscando: keyword='{event['leg_1'].get('search_keyword')}'")
    print()
    print("El brain lo detectará en ~1 segundo y comenzará la ejecución.")

if __name__ == "__main__":
    template = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TEMPLATE
    inject(template)
