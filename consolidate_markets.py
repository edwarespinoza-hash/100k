"""
consolidate_markets.py - Consolida mercados por casa y deporte
===============================================================
Lee los archivos JSON de las carpetas pinnacle-bet365, pinnacle-betano, pinnacle-tinbet
y genera archivos consolidados por casa y deporte con todos los mercados encontrados.
"""

import json
import re
import sys
from pathlib import Path
from collections import defaultdict

# Configurar encoding UTF-8 para stdout en Windows
if sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Directorios de origen
SOURCE_DIRS = [
    "Estudio_perfilado/mercados/pinnacle-bet365",
    "Estudio_perfilado/mercados/pinnacle-betano",
    "Estudio_perfilado/mercados/pinnacle-tinbet",
]

# Directorio de destino
OUTPUT_DIR = Path("Estudio_perfilado/mercados/consolidated")

# Deportes a procesar
SPORTS = ["soccer", "tennis", "baseball"]

# Casas a procesar
BOOKIES = ["pinnacle-bet365", "pinnacle-betano", "pinnacle-tinbet"]


def parse_market_name(market_name: str) -> dict:
    """
    Parsea un nombre de mercado y extrae sus componentes.
    Ejemplos:
        "AH(1.5)" -> {"type": "AH", "line": "1.5", "suffix": ""}
        "TO(2.5) for Team1 - Corners" -> {"type": "TO", "line": "2.5", "suffix": "for Team1 - Corners"}
        "AH1(1.5) - Sets" -> {"type": "AH1", "line": "1.5", "suffix": "- Sets"}
        "Team1 Win" -> {"type": "Team1 Win", "line": "", "suffix": ""}
    """
    # Patrones comunes
    patterns = [
        # AH(x), TU(x), TO(x)
        r'^(AH|TU|TO)\(([^)]+)\)(.*)$',
        # AH1(x), AH2(x)
        r'^(AH[12])\(([^)]+)\)(.*)$',
        # Team1 Win, Team2 Win
        r'^(Team[12] Win)(.*)$',
        # Exact(x)
        r'^(Exact)\(([^)]+)\)(.*)$',
        # Otros patrones genéricos
        r'^([A-Za-z]+)\(([^)]+)\)(.*)$',
    ]
    
    for pattern in patterns:
        match = re.match(pattern, market_name)
        if match:
            return {
                "type": match.group(1),
                "line": match.group(2) if len(match.groups()) > 1 else "",
                "suffix": match.group(3).strip() if len(match.groups()) > 2 else ""
            }
    
    # Si no coincide con ningún patrón, devolver el nombre completo como tipo
    return {
        "type": market_name,
        "line": "",
        "suffix": ""
    }


def get_market_type(market_name: str) -> str:
    """
    Extrae solo el tipo de mercado base sin detalles.
    Ejemplos:
        "AH(1.5)" -> "AH"
        "AH1(1.5)" -> "AH1"
        "AH2(0.5)" -> "AH2"
        "TO(2.5) for Team1 - Corners" -> "TO"
        "TU(3.5)" -> "TU"
        "Team1 Win" -> "Team1 Win"
        "Team2 Win" -> "Team2 Win"
        "Exact (0)" -> "Exact"
        "AH1(1.5) - Sets" -> "AH1"
    """
    # Patrones para extraer el tipo base
    patterns = [
        r'^(AH[12]?)\(',          # AH, AH1, AH2
        r'^(TU)\(',               # TU
        r'^(TO)\(',               # TO
        r'^(Team[12] Win)$',      # Team1 Win, Team2 Win
        r'^(Exact)\(',            # Exact
        r'^([A-Za-z]+)\(',        # Otros patrones genéricos
    ]
    
    for pattern in patterns:
        match = re.match(pattern, market_name)
        if match:
            return match.group(1)
    
    # Si no coincide, intentar extraer la primera palabra
    parts = market_name.split()
    if parts:
        return parts[0]
    
    return market_name


def load_markets_from_file(file_path: Path) -> dict:
    """Carga los mercados desde un archivo JSON."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error al cargar {file_path}: {e}")
        return {}


def consolidate_sport_markets(sport: str) -> list:
    """
    Consolida todos los mercados de un deporte de todas las casas.
    Retorna una lista de tipos de mercado únicos.
    """
    market_types = set()
    
    for bookie in BOOKIES:
        source_dir = Path(f"Estudio_perfilado/mercados/{bookie}")
        file_path = source_dir / f"{sport}.json"
        
        if not file_path.exists():
            continue
        
        markets = load_markets_from_file(file_path)
        
        for market_name in markets.keys():
            market_type = get_market_type(market_name)
            market_types.add(market_type)
    
    # Convertir a lista y ordenar
    return sorted(list(market_types))


def main():
    print("Consolidando tipos de mercado por deporte (todas las casas)...")
    print("=" * 60)
    
    # Crear directorio de salida
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    for sport in SPORTS:
        print(f"\n[SPORT] Procesando deporte: {sport}")
        print("-" * 60)
        
        market_types = consolidate_sport_markets(sport)
        
        if not market_types:
            print(f"  [X] Sin datos para {sport}")
            continue
        
        # Guardar archivo consolidado
        output_file = OUTPUT_DIR / f"{sport}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(market_types, f, ensure_ascii=False, indent=2)
        
        print(f"  [OK] {len(market_types)} tipos de mercado encontrados")
        print(f"       Guardado en: {output_file}")
        print(f"       Tipos: {', '.join(market_types)}")
    
    print("\n" + "=" * 60)
    print("[DONE] Proceso completado!")
    print(f"[DIR] Archivos generados en: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
