import re
from typing import Dict, Any, Optional

def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado de Tinbet para Tenis y retorna
    las instrucciones estructuradas para interactuar con el DOM.
    """

    # 4. TO(x) - Sets
    m = re.match(r"TO\(([^)]+)\)\s*-\s*Sets$", market_str, re.IGNORECASE)
    if m:
        return {
            "section_name": "Más/Menos Set TC",
            "button_text": f"Más {m.group(1)}",
            "button_index": None,
            "team_index": None,
        }

    # 5. TU(x) - Sets
    m = re.match(r"TU\(([^)]+)\)\s*-\s*Sets$", market_str, re.IGNORECASE)
    if m:
        return {
            "section_name": "Total (Sets) – Partido",
            "button_text": f"Menos {m.group(1)}",
            "button_index": None,
            "team_index": None,
        }

    # 2. TO(x)
    m = re.match(r"TO\(([^)]+)\)$", market_str, re.IGNORECASE)
    if m:
        return {
            "section_name": "Total (Juegos) – Partido",
            "button_text": f"Más {m.group(1)}",
            "button_index": None,
            "team_index": None,
        }

    # 1. TU(x)
    m = re.match(r"TU\(([^)]+)\)$", market_str, re.IGNORECASE)
    if m:
        return {
            "section_name": "Más/Menos juegos",
            "button_text": f"Menos {m.group(1)}",
            "button_index": None,
            "team_index": None,
        }

    # 3. AHx(y)
    m = re.match(r"AH(\d+)\(([^)]+)\)$", market_str, re.IGNORECASE)
    if m:
        team_num = int(m.group(1))
        y = m.group(2).lstrip("+")
        return {
            "section_name": "Juegos Handicap",
            "button_text": y,
            "button_index": 0 if team_num == 1 else 1,
            "team_index": team_num,
        }

    # 6. Team(x) Win
    m = re.match(r"Team(\d+)\s+Win", market_str, re.IGNORECASE)
    if m:
        team_num = int(m.group(1))
        return {
            "section_name": "Ganador de apuestas en vivo",
            "button_text": "", # Match contra cualquier texto, selecciona por índice
            "button_index": 0 if team_num == 1 else 1,
            "team_index": team_num,
        }

    return None

def apply_team_names(rule: Dict[str, Any], team1_name: str, team2_name: str):
    """
    Para Tenis, actualmente no hay sections que dependan del nombre del equipo,
    pero mantenemos la misma firma de función por consistencia con soccer.
    """
    pass
