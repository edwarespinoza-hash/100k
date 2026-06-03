import re
from typing import Dict, Any, Optional

def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado (ej. "TO(1.5) for Team1 - Corners") y retorna 
    las instrucciones estructuradas para interactuar con el DOM de Pinnacle.
    
    Retorna un diccionario con:
    - section_name: El nombre del acordeón a desplegar
    - requires_more_info: Booleano indicando si requiere buscar "Más información"
    - column_name: (Opcional) Nombre de la columna a buscar
    - button_text: El texto exacto del botón de cuota a buscar
    """
    
    # 1. TO(x) / TU(x) para Corners del Equipo
    # Ej: "TO(4.5) for Team2 - Corners" o "TO(4.5) for Team 2 - Corners"
    m = re.match(r"T([OU])\(([^)]+)\)\s+for\s+Team\s*(\d+)\s*-\s*Corners", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        team_num = m.group(3)
        return {
            "section_name": "Total del equipo (Córneres) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": f"Más de {x}" if is_over else f"Menos de {x}",
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # 2. TO(x) / TU(x) para Corners Global
    # Ej: "TO(9.5) - Corners"
    m = re.match(r"T([OU])\(([^)]+)\)\s*-\s*Corners", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        return {
            "section_name": "Total (Córneres) – Partido",
            "requires_more_info": True,
            "column_name": None,
            "button_text": f"Más de {x} Córneres" if is_over else f"Menos de {x} Córneres"
        }

    # 3. TO(x) / TU(x) para el Equipo
    # Ej: "TO(1.5) for Team1" o "TO(1.5) - Team 2"
    # Soporta ambos formatos: "for TeamN" y "- Team N"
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

    # 4. TO(x) / TU(x) Global
    # Ej: "TO(2.5)" o "TU(3)"
    m = re.match(r"T([OU])\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        return {
            "section_name": "Total – Partido",
            "requires_more_info": True,
            "column_name": None,
            "button_text": f"Más de {x}" if is_over else f"Menos de {x}"
        }

    # 5. AHx(y) para Corners
    # Ej: "AH1(5.5) - Corners", "AH2(-1.5) - Corners"
    m = re.match(r"AH(\d+)\(([^)]+)\)\s*-\s*Corners", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap (Córneres) – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    # 6. AHx(y) para el Equipo (Handicap estándar)
    # Ej: "AH1(1.5)" → busca "+1.5", "AH2(-1)" → busca "-1"
    # Ambos equipos comparten la misma fila (buttonRow) con el mismo title,
    # así que usamos button_index: 0=Local(Team1), 1=Visitante(Team2)
    m = re.match(r"AH(\d+)\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        team_num = m.group(1)
        y = m.group(2)
        # Si NO empieza con "-", agregar "+"
        search_value = y if y.startswith("-") else "+" + y
        return {
            "section_name": "Hándicap – Partido",
            "requires_more_info": True,
            "column_name": f"Team {team_num}",
            "team_index": int(team_num),
            "button_text": search_value,
            "button_index": 0 if int(team_num) == 1 else 1,
        }

    return None

def apply_team_names(rule: Dict[str, Any], team1_name: str, team2_name: str):
    """
    Reemplaza la columna abstracta con el nombre real del equipo.
    """
    if not rule or "team_index" not in rule:
        return
    
    idx = rule["team_index"]
    if idx == 1:
        rule["column_name"] = team1_name
    elif idx == 2:
        rule["column_name"] = team2_name
