import re
from typing import Dict, Any, Optional


def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado de TENIS en Pinnacle y retorna instrucciones
    estructuradas para interactuar con el DOM.

    Orden de evaluación (más específico primero):
      1. AHx(y) - Sets         → Hándicap (Sets) – Partido
      2. TO(x)/TU(x) - Sets    → Total (Sets) – Partido
      3. AHx(y)                → Hándicap (Juegos) – Partido
      4. TO(x)/TU(x)           → Total (Juegos) – Partido
      5. Team(x) Win           → Ganador del partido
    """

    # ── 1. AHx(y) - Sets ────────────────────────────────────────────────
    # Ej: "AH1(1.5) - Sets" → busca "+1.5", "AH1(-1.5) - Sets" → busca "-1.5"
    m = re.match(r"AH(\d+)\(([^)]+)\)\s*-\s*Sets", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap (Sets) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # ── 2. TO(x)/TU(x) - Sets ───────────────────────────────────────────
    # Ej: "TO(2.5) - Sets" → "Más de 2.5 Sets"
    #     "TU(2.5) - Sets" → "Menos de 2.5 Sets"
    m = re.match(r"T([OU])\(([^)]+)\)\s*-\s*Sets", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        return {
            "section_name": "Total (Sets) – Partido",
            "requires_more_info": True,
            "column_name": None,
            "button_text": f"Más de {x} Sets" if is_over else f"Menos de {x} Sets",
        }

    # ── 3. AHx(y) – Hándicap Juegos ─────────────────────────────────────
    # Ej: "AH1(-3.5)" → busca "-3.5", "AH2(3.5)" → busca "+3.5"
    m = re.match(r"AH(\d+)\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap (Juegos) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # ── 4. TO(x)/TU(x) – Total Juegos ───────────────────────────────────
    # Ej: "TO(22.5)" → "Más de 22.5 Juegos"
    #     "TU(8.5)"   → "Menos de 8.5 Juegos"
    m = re.match(r"T([OU])\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        return {
            "section_name": "Total (Juegos) – Partido",
            "requires_more_info": True,
            "column_name": None,
            "button_text": f"Más de {x} Juegos" if is_over else f"Menos de {x} Juegos",
        }

    # ── 5. Team(x) Win – Ganador del partido ─────────────────────────────
    # Ej: "Team1 Win" o "Team(1) Win" → izquierda o derecha según el número
    # button_text=None → pinnacle.py busca TODOS los botones de la sección
    # y selecciona por posición (button_index)
    m = re.match(r"Team\(?\s*(\d+)\)?\s+Win", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        return {
            "section_name": "Ganador del partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": None,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    return None


def apply_team_names(rule: Dict[str, Any], team1_name: str, team2_name: str):
    """
    Reemplaza la columna abstracta (ej. 'Team 1') con el nombre real del equipo.
    """
    if not rule or "team_index" not in rule:
        return

    idx = rule["team_index"]
    real_name = team1_name if idx == 1 else team2_name

    rule["column_name"] = real_name

    # Para "Ganador del partido", button_text es None (se busca por posición)
    # No necesitamos actualizar button_text
