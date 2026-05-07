import re
from typing import Dict, Any, Optional


def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado de TENIS en Pinnacle y retorna instrucciones
    estructuradas para interactuar con el DOM.

    Retorna un diccionario con:
    - section_name   : El nombre del acordeón a desplegar
    - requires_more_info: Booleano (siempre True en tenis)
    - column_name    : (Opcional) Nombre de columna/equipo a buscar
    - team_index     : (Opcional) 1 ó 2, para resolver el nombre real del equipo
    - button_text    : El texto exacto del botón de cuota / celda a buscar
    """

    # ------------------------------------------------------------------ #
    # 1. AH(x)(y) – Hándicap (Juegos) – Partido                         #
    #    Ej: "AH1(-3.5)" → busca "-3.5", "AH1(3.5)" → busca "+3.5"     #
    # Lógica: si empieza con "-" buscar tal cual, si no, agregar "+"     #
    # DEBE ir antes del patrón genérico TO/TU para evitar falsos matches #
    # ------------------------------------------------------------------ #
    m = re.match(r"AH(\d+)\(([^)]+)\)\s*-\s*Sets", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        # Si NO empieza con "-", agregar "+"
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap (Sets) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    m = re.match(r"AH(\d+)\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        # Si NO empieza con "-", agregar "+"
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap (Juegos) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # ------------------------------------------------------------------ #
    # 2. TO(x) / TU(x) – Sets                                           #
    #    Ej: "TO(2.5) - Sets"  →  sección Sets                          #
    # ------------------------------------------------------------------ #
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

    # ------------------------------------------------------------------ #
    # 3. TO(x) / TU(x) – Juegos (global, sin sufijo)                    #
    #    Ej: "TO(22.5)"  →  sección Juegos                              #
    # ------------------------------------------------------------------ #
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

    # ------------------------------------------------------------------ #
    # 4. TeamX Win – Ganador del partido                                 #
    #    Ej: "Team1 Win"  →  columna = nombre del equipo 1              #
    # ------------------------------------------------------------------ #
    m = re.match(r"Team(\d+)\s+Win", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        return {
            "section_name": "Ganador del partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": None,   # El botón ES el nombre del equipo (column_name)
        }

    return None


def apply_team_names(rule: Dict[str, Any], team1_name: str, team2_name: str):
    """
    Reemplaza la columna abstracta (ej. 'Team 1') con el nombre real del equipo.
    También actualiza button_text cuando coincide con column_name (caso TeamX Win).
    """
    if not rule or "team_index" not in rule:
        return

    idx = rule["team_index"]
    real_name = team1_name if idx == 1 else team2_name

    rule["column_name"] = real_name

    # Para "Ganador del partido", el botón a buscar ES el nombre del equipo
    if rule.get("button_text") is None:
        rule["button_text"] = real_name
