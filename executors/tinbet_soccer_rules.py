import re
from typing import Dict, Any, Optional


def _is_asian(x: str) -> bool:
    """Devuelve True si el valor termina en .25 o .75 (mercado asiático)."""
    try:
        val = float(x)
        decimal = round(val % 1, 2)
        return decimal in (0.25, 0.75)
    except ValueError:
        return False


def parse_market_rule(market_str: str) -> Optional[Dict[str, Any]]:
    """
    Parsea el string del mercado de Tinbet (ej. "TO(1.5) for Team1") y retorna
    las instrucciones estructuradas para interactuar con el DOM de Tinbet.

    Retorna un diccionario con:
    - section_name   : El texto del acordeón a buscar/desplegar
    - button_text    : El texto exacto del botón de cuota a buscar
    - button_index   : 0 = izquierda (Team1), 1 = derecha (Team2). None si no aplica.
    - team_index     : (Opcional) 1 ó 2, para sustituir por nombre real
    - is_asian       : True si la sección es el mercado asiático

    ORDEN CRÍTICO: Las reglas más específicas deben ir PRIMERO que las genéricas
    para evitar capturas incorrectas por solapamiento de regex.
    """

    # ─────────────────────────────────────────────────────────────────────────
    # 1. TO(x) for Team(y) - Corners     →  "{equipo}: Total de Córners Más/Menos" → "Más (x)"
    # 2. TU(x) for Team(y) - Corners     →  "{equipo}: Total de Córners Más/Menos" → "Menos (x)"
    # Deben ir primero para no ser capturadas por reglas más genéricas.
    # ─────────────────────────────────────────────────────────────────────────
    m = re.match(r"T([OU])\(([^)]+)\)\s+for\s+Team\s*(\d+)\s*-\s*Corners", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        team_num = int(m.group(3))
        label = f"Más {x}" if is_over else f"Menos {x}"
        return {
            "section_name": f"Team{team_num}: Total de Córners Más/Menos",
            "button_text": label,
            "button_index": None,
            "team_index": team_num,
            "is_asian": False,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 3. TO(x) - Corners  →  "Total de Córners Más/Menos"  →  buscar "Más x"
    # 4. TU(x) - Corners  →  "Total de Córners Más/Menos"  →  buscar "Menos x"
    # ─────────────────────────────────────────────────────────────────────────
    m = re.match(r"T([OU])\(([^)]+)\)\s*-\s*Corners", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        label = f"Más {x}" if is_over else f"Menos {x}"
        return {
            "section_name": "Total de Córners Más/Menos",
            "button_text": label,
            "button_index": None,
            "team_index": None,
            "is_asian": False,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 5. TO(x) for Team(y)  →  "{nombre}: Total de Goles Más/Menos" → "Más (x)"
    # 6. TU(x) for Team(y)  →  "{nombre}: Total de Goles Más/Menos" → "Menos (x)"
    # ─────────────────────────────────────────────────────────────────────────
    m = re.match(r"T([OU])\(([^)]+)\)\s+for\s+Team\s*(\d+)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        team_num = int(m.group(3))
        label = f"Más {x}" if is_over else f"Menos {x}"
        # section_name se completará con el nombre real del equipo en apply_team_names()
        return {
            "section_name": f"Team{team_num}: Total de Goles Más/Menos",
            "button_text": label,
            "button_index": None,
            "team_index": team_num,
            "is_asian": False,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 7. TO(x)  →  "Total de goles asiático" (si .25/.75) ó "Total de Goles Más/Menos"
    # 8. TU(x)  →  ídem
    # ─────────────────────────────────────────────────────────────────────────
    m = re.match(r"T([OU])\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        is_over = m.group(1).upper() == "O"
        x = m.group(2)
        asian = _is_asian(x)
        section = "Total de goles asiático" if asian else "Total de Goles Más/Menos"
        label = f"Más {x}" if is_over else f"Menos {x}"
        return {
            "section_name": section,
            "button_text": label,
            "button_index": None,
            "team_index": None,
            "is_asian": asian,
        }

    # ─────────────────────────────────────────────────────────────────────────
    # 9. AHx(y)  →  "Hándicap Europeo Alternativo"
    #   · button_index: 0 = Team1 (izquierda), 1 = Team2 (derecha)
    #   · Regla general: búsqueda por valor 'y' (sin '+') y selección por posición
    # ─────────────────────────────────────────────────────────────────────────
    m = re.match(r"AH(\d+)\(([^)]+)\)", market_str, re.IGNORECASE)
    if m:
        team_num = int(m.group(1))
        y = m.group(2)
        # Tinbet muestra los valores sin '+', buscar el número tal cual
        search_value = y.lstrip("+")  # quitar '+' si existe, dejar '-' si es negativo
        return {
            "section_name": "Hándicap Europeo Alternativo",
            "button_text": search_value,
            "button_index": 0 if team_num == 1 else 1,
            "team_index": team_num,
            "is_asian": False,
        }

    return None


def apply_team_names(rule: Dict[str, Any], team1_name: str, team2_name: str):
    """
    Sustituye el placeholder genérico de la sección por el nombre real del equipo.
    Se llama una vez que el executor ya sabe los nombres reales de los participantes.
    """
    if not rule or rule.get("team_index") is None:
        return

    idx = rule["team_index"]
    team_name = team1_name if idx == 1 else team2_name

    # Reemplazar placeholder en section_name (ej: "Team1: Total..." → "Boca: Total...")
    if "section_name" in rule and f"Team{idx}" in rule["section_name"]:
        rule["section_name"] = rule["section_name"].replace(f"Team{idx}", team_name)
