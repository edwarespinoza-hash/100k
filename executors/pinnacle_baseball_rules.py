import re
from typing import Dict, Any, Optional


def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado de BÉISBOL en Pinnacle y retorna instrucciones
    estructuradas para interactuar con el DOM.

    Orden de evaluación (más específico primero):
      1. TO(x)/TU(x) for Team(y)  → Total del equipo – Partido
      2. AHx(y)                   → Hándicap – Partido
      3. TO(x)/TU(x)              → Total – Partido
      4. Team(x) Win              → Línea de dinero – Partido
    """

    # ── 1. TO(x)/TU(x) for Team(y) – Total del equipo ───────────────────
    # Ej: "TO(1.5) for Team2" o "TO(1.5) - Team 2"
    m = re.match(r"T([OU])\(([^)]+)\)\s+(?:for\s+|-\s*)Team\s*(\d+)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        team_num = m.group(3)
        return {
            "section_name": "Total del equipo – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": f"Más de {x}" if is_over else f"Menos de {x}",
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # ── 2. AHx(y) – Hándicap ────────────────────────────────────────────
    # Ej: "AH1(-1.5)" → busca "-1.5", "AH2(1.5)" → busca "+1.5"
    m = re.match(r"AH(\d+)\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # ── 3. TO(x)/TU(x) – Total ──────────────────────────────────────────
    # Ej: "TO(7.5)" → "Más de 7.5", "TU(6.5)" → "Menos de 6.5"
    m = re.match(r"T([OU])\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        return {
            "section_name": "Total – Partido",
            "requires_more_info": True,
            "column_name": None,
            "button_text": f"Más de {x}" if is_over else f"Menos de {x}",
        }

    # ── 4. Team(x) Win – Línea de dinero ─────────────────────────────────
    # Ej: "Team1 Win" o "Team(1) Win" → izquierda o derecha según el número
    # button_text=None → pinnacle.py busca TODOS los botones de la sección
    m = re.match(r"Team\(?\s*(\d+)\)?\s+Win", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        return {
            "section_name": "Línea de dinero – Partido",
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
