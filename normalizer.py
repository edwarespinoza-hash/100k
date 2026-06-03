"""
normalizer.py — Normalizador de Payloads T-Money Sport
=======================================================
Lee `raw_frames.jsonl` en tiempo real (tail -f) y extrae:
    Evento | Cuota1 | Cuota2 | Profit | Timestamp

Escribe los datos normalizados en `normalized_events.jsonl`
que consume el dashboard Streamlit.

Estrategias de parseo (en orden de prioridad):
  1. Socket.IO v3/v4 (42[...])
  2. JSON plano con claves de cuotas
  3. Estructura genérica: busca keys odds/coefficient/price
"""

import json
import re
import time
from pathlib import Path
from typing import Optional

# ── MARCADOR_DE_LOGS: Cambia esto a True para ver todos los logs en el terminal ──
SHOW_DEBUG_LOGS = False

# ── Ficheros ─────────────────────────────────────────────────────────────────
INPUT_FILE  = Path("raw_frames.jsonl")
OUTPUT_FILE = Path("normalized_events.jsonl")

# ── Patrones de extracción ────────────────────────────────────────────────────
# Socket.IO v3/v4: "42[\"event\", {...}]" o "42[\"event\", [{...}]]"
SOCKETIO_RE = re.compile(r'^42\[?.*?\[?(.*)\]?\]?$', re.DOTALL)

# Claves comunes para cuota de equipo local/visitante
HOME_KEYS  = ("home", "1", "w1", "team1", "odd1", "k1", "coef1",
              "home_odd", "coefficient_1", "price_1", "odd_home")
AWAY_KEYS  = ("away", "2", "w2", "team2", "odd2", "k2", "coef2",
              "away_odd", "coefficient_2", "price_2", "odd_away")
DRAW_KEYS  = ("draw", "x", "wx", "tie", "odd_x", "coefx", "price_x")
EVENT_KEYS = ("event", "match", "game", "title", "name", "home_team",
              "homeTeam", "team_home", "event_name", "matchName")


# ── Helpers ───────────────────────────────────────────────────────────────────
def safe_float(val) -> Optional[float]:
    try:
        f = float(str(val).replace(",", "."))
        return f if 0.5 < f < 50 else None   # filtro rango cuotas válido
    except (TypeError, ValueError):
        return None


def calc_profit(o1: float, o2: float, o3: Optional[float] = None) -> float:
    """Retorna el % de profit de un arbitraje de 2 o 3 vías."""
    if o3:
        implied = 1/o1 + 1/o2 + 1/o3
    else:
        implied = 1/o1 + 1/o2
    return round((1 - implied) * 100, 3)


def deep_search(obj, keys: tuple) -> Optional[float]:
    """Busca recursivamente una clave en un dict/list anidado."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys:
                val = safe_float(v)
                if val:
                    return val
            result = deep_search(v, keys)
            if result:
                return result
    elif isinstance(obj, list):
        for item in obj:
            result = deep_search(item, keys)
            if result:
                return result
    return None


def deep_search_str(obj, keys: tuple) -> Optional[str]:
    """Busca recursivamente una clave de texto (nombre de evento)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys and isinstance(v, str) and len(v) > 3:
                return v
            result = deep_search_str(v, keys)
            if result:
                return result
    elif isinstance(obj, list):
        for item in obj:
            result = deep_search_str(item, keys)
            if result:
                return result
    return None


# ── Parseo de payload ─────────────────────────────────────────────────────────
def try_parse_json(raw: str) -> Optional[dict | list]:
    """Intenta extraer JSON de distintos formatos de trama."""
    raw = raw.strip()

    # Socket.IO prefix "42[...]"
    if raw.startswith("42"):
        try:
            bracket_start = raw.index("[")
            data = json.loads(raw[bracket_start:])
            if isinstance(data, list) and len(data) >= 2:
                return data[1] if not isinstance(data[1], str) else data
            return data
        except (ValueError, IndexError):
            pass

    # JSON directo
    for start in ("{", "["):
        idx = raw.find(start)
        if idx != -1:
            try:
                return json.loads(raw[idx:])
            except json.JSONDecodeError:
                pass

    return None


def normalize(raw_frame: dict) -> Optional[list[dict]]:
    """
    Intenta normalizar un frame crudo en uno o varios registros de evento.
    Retorna lista de dicts con campos estandarizados, o None si falla.
    """
    raw = raw_frame.get("raw", "")
    if not raw:
        return None

    obj = try_parse_json(str(raw))
    if obj is None:
        return None

    results = []

    def extract_from(data) -> Optional[dict]:
        """Extrae un solo registro de evento de un objeto."""
        o1 = deep_search(data, HOME_KEYS)
        o2 = deep_search(data, AWAY_KEYS)
        if not o1 or not o2:
            return None

        o3     = deep_search(data, DRAW_KEYS)
        profit = calc_profit(o1, o2, o3)
        evento = deep_search_str(data, EVENT_KEYS) or "—"
        nombre_draw = "X" if o3 else None

        record = {
            "ts":      raw_frame.get("ts", time.time()),
            "evento":  evento,
            "casa_1":  o1,
            "casa_x":  o3,
            "casa_2":  o2,
            "profit":  profit,
            "tipo":    raw_frame.get("type", "ws"),
            "url":     raw_frame.get("url", ""),
        }
        return record

    # Si es lista, iterar cada elemento
    if isinstance(obj, list):
        for item in obj:
            r = extract_from(item)
            if r:
                results.append(r)
    else:
        r = extract_from(obj)
        if r:
            results.append(r)

    return results if results else None


# ── Main: tail en tiempo real ─────────────────────────────────────────────────
def tail_and_normalize():
    if SHOW_DEBUG_LOGS:
        print(f"[SYSTEM] Normalizador activo. Leyendo {INPUT_FILE} ...")
    OUTPUT_FILE.write_text("")   # Limpiar salida anterior

    while not INPUT_FILE.exists():
        time.sleep(0.5)

    with INPUT_FILE.open("r", encoding="utf-8", errors="ignore") as f:
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.2)
                continue
                
            line = line.strip()
            if not line:
                continue
                
            try:
                frame = json.loads(line)
            except json.JSONDecodeError:
                continue

            normalized = normalize(frame)
            if normalized:
                with OUTPUT_FILE.open("a", encoding="utf-8") as out_f:
                    for record in normalized:
                        out_f.write(json.dumps(record, ensure_ascii=False) + "\n")
                        profit_str = f"{record['profit']:+.2f}%"
                        tag = "[+]" if record["profit"] > 0 else "[*]"
                        if SHOW_DEBUG_LOGS:
                            print(
                                f"{tag} [{record['tipo'].upper()}] "
                                f"{record['evento'][:40]:<40} | "
                                f"1:{record['casa_1']} "
                                f"{'X:'+str(record['casa_x'])+' ' if record['casa_x'] else ''}"
                                f"2:{record['casa_2']} | "
                                f"Profit: {profit_str}"
                            )


if __name__ == "__main__":
    tail_and_normalize()
