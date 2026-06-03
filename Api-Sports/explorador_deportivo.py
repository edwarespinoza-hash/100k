"""
EXPLORADOR DEPORTIVO MULTI-DEPORTE
======================================
Obtiene eventos del dia desde multiples APIs:
  - API-Sports: Futbol, Basket, Beisbol, Voleibol, Hockey
  - RapidAPI:   Tenis (Tennis API - ATP WTA ITF)

Genera archivos *_hoy.json con estructura uniforme.
"""

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import os
import requests
import json
import time
from datetime import datetime, timedelta, date

# ═══════════════════════════════════════════════════════════
# CONFIGURACIÓN API-SPORTS
# ═══════════════════════════════════════════════════════════
API_KEY = "bd35e2b21b55f159723e18256e816c5b"

# Detectar carpeta base: funciona desde d:/100k o desde d:/100k/Api-Sports
if os.path.basename(os.getcwd()) == "Api-Sports":
    CARPETA = "."
else:
    CARPETA = "Api-Sports"

# Deportes gestionados via API-Sports (sin tenis, sin esports, sin tenis de mesa)
DEPORTES = {
    "futbol": {
        "base_url": "https://v3.football.api-sports.io",
        "endpoint": "/fixtures",
        "output": "futbol_hoy.json",
        "emoji": "⚽",
        "nombre": "Fútbol",
        "parser": "football",
    },
    "basketball": {
        "base_url": "https://v1.basketball.api-sports.io",
        "endpoint": "/games",
        "output": "basketball_hoy.json",
        "emoji": "🏀",
        "nombre": "Básquetbol",
        "parser": "generic_v1",
    },
    "baseball": {
        "base_url": "https://v1.baseball.api-sports.io",
        "endpoint": "/games",
        "output": "baseball_hoy.json",
        "emoji": "⚾",
        "nombre": "Béisbol",
        "parser": "generic_v1",
    },
    "voleyball": {
        "base_url": "https://v1.volleyball.api-sports.io",
        "endpoint": "/games",
        "output": "voleyball_hoy.json",
        "emoji": "🏐",
        "nombre": "Vóleibol",
        "parser": "generic_v1",
    },
    "nhl": {
        "base_url": "https://v1.hockey.api-sports.io",
        "endpoint": "/games",
        "output": "nhl_hoy.json",
        "emoji": "🏒",
        "nombre": "Hockey (NHL)",
        "parser": "generic_v1",
    },
}

# ═══════════════════════════════════════════════════════════
# CONFIGURACIÓN RAPIDAPI — TENIS
# ═══════════════════════════════════════════════════════════
RAPIDAPI_TENNIS_BASE = "https://tennis-api-atp-wta-itf.p.rapidapi.com/tennis/v2"
RAPIDAPI_HEADERS = {
    "X-RapidAPI-Key": "06304c2aebmsheb3230894fe25e1p1b265ejsnb80caeac433f",
    "X-RapidAPI-Host": "tennis-api-atp-wta-itf.p.rapidapi.com",
}


# ═══════════════════════════════════════════════════════════
# PARSERS POR DEPORTE (API-SPORTS)
# ═══════════════════════════════════════════════════════════

def parse_football(item):
    """Parser para Fútbol (v3 API)"""
    dt_utc = datetime.fromisoformat(item['fixture']['date'].replace('Z', '+00:00'))
    dt_peru = dt_utc - timedelta(hours=5)
    return {
        "id": item['fixture']['id'],
        "hora_peru": dt_peru.strftime('%H:%M'),
        "pais": item['league']['country'],
        "liga": item['league']['name'],
        "local": item['teams']['home']['name'],
        "visitante": item['teams']['away']['name'],
        "estado": item['fixture']['status']['short'],
        "slug_busqueda": f"{item['teams']['home']['name']} {item['teams']['away']['name']}".lower()
    }


def parse_generic_v1(item):
    """Parser para Basketball, Baseball, Hockey, Vóleibol (v1 API)"""
    date_str = item.get('date', '') or item.get('timestamp', '')
    try:
        dt_utc = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        dt_peru = dt_utc - timedelta(hours=5)
        hora_peru = dt_peru.strftime('%H:%M')
    except:
        hora_peru = item.get('time', '??')

    pais = ''
    if 'country' in item:
        c = item['country']
        pais = c.get('name', '') if isinstance(c, dict) else str(c)
    elif 'league' in item and isinstance(item['league'], dict):
        pais = item['league'].get('country', '')

    status = item.get('status', {})
    estado = status.get('short', '') if isinstance(status, dict) else str(status)

    teams = item.get('teams', {})
    local = teams.get('home', {}).get('name', 'TBD') if isinstance(teams.get('home'), dict) else str(teams.get('home', 'TBD'))
    visitante = teams.get('away', {}).get('name', 'TBD') if isinstance(teams.get('away'), dict) else str(teams.get('away', 'TBD'))

    return {
        "id": item.get('id', 0),
        "hora_peru": hora_peru,
        "pais": pais,
        "liga": item.get('league', {}).get('name', 'Desconocido') if isinstance(item.get('league'), dict) else str(item.get('league', '')),
        "local": local,
        "visitante": visitante,
        "estado": estado,
        "slug_busqueda": f"{local} {visitante}".lower()
    }


PARSERS = {
    "football": parse_football,
    "generic_v1": parse_generic_v1,
}


# ═══════════════════════════════════════════════════════════
# TENIS — RAPIDAPI (FUNCIÓN DEDICADA)
# ═══════════════════════════════════════════════════════════

def recolectar_tennis():
    """
    Obtiene TODOS los fixtures de tenis del dia desde RapidAPI (Tennis API - ATP WTA ITF).
    Bucle dinamico con deduplicacion: avanza pagina por pagina y se detiene
    cuando detecta IDs repetidos (la API hace paginacion circular).
    """
    hoy = date.today().strftime("%Y-%m-%d")

    print(f"\n🎾 Consultando Tenis (RapidAPI)...")

    todos_eventos = []
    ids_vistos = set()

    for circuito in ["atp", "wta"]:
        etiqueta = circuito.upper()
        base_url = f"{RAPIDAPI_TENNIS_BASE}/{circuito}/fixtures/{hoy}"
        total_circuito = 0
        pagina = 0

        while True:
            pagina += 1
            try:
                response = requests.get(
                    base_url,
                    headers=RAPIDAPI_HEADERS,
                    params={"page": pagina},
                    timeout=30,
                )

                if response.status_code == 403:
                    msg = response.json().get("message", "Sin suscripción")
                    print(f"   ❌ RapidAPI 403 ({etiqueta}): {msg}")
                    break

                if response.status_code != 200:
                    print(f"   ❌ {etiqueta} pág {pagina}: HTTP {response.status_code}")
                    break

                data = response.json()
                fixtures = data.get("data", [])

                # Si no hay fixtures, terminamos
                if not fixtures:
                    break

                # Detectar duplicados: si TODOS los IDs ya fueron vistos,
                # la API esta paginando en circulo → cortar
                nuevos = 0
                for item in fixtures:
                    fid = item.get("id", 0)
                    if fid in ids_vistos:
                        continue
                    ids_vistos.add(fid)
                    nuevos += 1
                    try:
                        evento = parse_tennis_rapidapi(item, circuito)
                        if evento:
                            todos_eventos.append(evento)
                    except Exception:
                        continue

                total_circuito += nuevos

                # Si ningun fixture es nuevo en esta pagina, cortamos
                if nuevos == 0:
                    break

            except requests.exceptions.Timeout:
                print(f"   ❌ Timeout en {etiqueta} pág {pagina}")
                break
            except Exception as e:
                print(f"   ❌ Error en {etiqueta} pág {pagina}: {e}")
                break

        if total_circuito > 0:
            print(f"   ✅ {etiqueta}: {total_circuito} fixtures únicos ({pagina} pág{'s' if pagina > 1 else ''})")
        else:
            print(f"   ⚠️ {etiqueta}: Sin fixtures hoy")

    # Guardar archivo unificado
    guardar_tennis_json(hoy, todos_eventos)

    if todos_eventos:
        print(f"   🎾 Total tenis: {len(todos_eventos)} partidos únicos (ATP + WTA)")
    else:
        print(f"   ⚠️ Sin partidos de tenis para hoy")

    return len(todos_eventos)


def parse_tennis_rapidapi(item, circuito="atp"):
    """
    Parser para fixtures de tenis desde RapidAPI.
    Estructura real: {"id", "date", "roundId", "tournamentId",
                       "player1": {"name", "countryAcr"},
                       "player2": {"name", "countryAcr"}}
    """
    # ID
    match_id = item.get("id", 0)

    # Fecha/Hora UTC → Perú (UTC-5)
    date_str = item.get("date", "")
    hora_peru = "??"
    if date_str:
        try:
            dt_utc = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            dt_peru = dt_utc - timedelta(hours=5)
            hora_peru = dt_peru.strftime("%H:%M")
        except:
            if "T" in str(date_str):
                hora_peru = str(date_str).split("T")[1][:5]

    # Jugadores
    p1 = item.get("player1", {})
    p2 = item.get("player2", {})
    local = p1.get("name", "TBD") if isinstance(p1, dict) else "TBD"
    visitante = p2.get("name", "TBD") if isinstance(p2, dict) else "TBD"

    # País (basado en nacionalidad del player1 como referencia)
    pais = p1.get("countryAcr", "") if isinstance(p1, dict) else ""

    # Liga = Circuito + Tournament ID + Round
    tournament_id = item.get("tournamentId", 0)
    round_id = item.get("roundId", 0)
    liga_nombre = f"{circuito.upper()} Tournament #{tournament_id} (R{round_id})"

    # Estado (la API no devuelve estado en fixtures, asumimos NS)
    estado = "NS"

    return {
        "id": match_id,
        "hora_peru": hora_peru,
        "pais": pais,
        "liga": liga_nombre,
        "local": local,
        "visitante": visitante,
        "estado": estado,
        "slug_busqueda": f"{local} {visitante}".lower(),
    }


def guardar_tennis_json(fecha, eventos):
    """Guarda el archivo tennis_hoy.json con estructura uniforme."""
    output_path = f"{CARPETA}/tennis_hoy.json"
    db = {
        "fecha": fecha,
        "deporte": "Tenis",
        "total_eventos": len(eventos),
        "eventos": eventos,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=4)


# ═══════════════════════════════════════════════════════════
# FUNCIÓN API-SPORTS (GENÉRICA)
# ═══════════════════════════════════════════════════════════

def obtener_eventos_deporte(deporte_key, config):
    """Obtiene eventos de un deporte específico desde API-Sports."""
    hoy = datetime.now().strftime('%Y-%m-%d')
    headers = {'x-apisports-key': API_KEY}
    url = f"{config['base_url']}{config['endpoint']}"
    params = {'date': hoy}

    emoji = config['emoji']
    nombre = config['nombre']

    print(f"\n{emoji} Consultando {nombre}...")
    print(f"   URL: {url}?date={hoy}")

    try:
        response = requests.get(url, headers=headers, params=params, timeout=30)
        data = response.json()

        resultados = data.get('response', [])
        if not resultados:
            print(f"   ⚠️ Sin eventos para {nombre} hoy.")
            return []

        parser = PARSERS[config['parser']]
        lista = []

        for item in resultados:
            try:
                evento = parser(item)
                lista.append(evento)
            except Exception as e:
                print(f"   ⚠️ Error parseando evento: {e}")
                continue

        print(f"   ✅ {len(lista)} eventos obtenidos")
        return lista

    except requests.exceptions.Timeout:
        print(f"   ❌ Timeout consultando {nombre}")
        return []
    except Exception as e:
        print(f"   ❌ Error en {nombre}: {e}")
        return []


# ═══════════════════════════════════════════════════════════
# FUNCIÓN PRINCIPAL
# ═══════════════════════════════════════════════════════════

def main():
    hoy = datetime.now().strftime('%Y-%m-%d')
    print(f"🏟️ EXPLORADOR DEPORTIVO — {hoy}")
    print("=" * 50)

    resumen = {}

    # ── BLOQUE 1: Deportes API-SPORTS ──────────────────────
    for key, config in DEPORTES.items():
        eventos = obtener_eventos_deporte(key, config)

        if eventos:
            output_path = f"{CARPETA}/{config['output']}"
            db = {
                "fecha": hoy,
                "deporte": config['nombre'],
                "total_eventos": len(eventos),
                "eventos": eventos
            }
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(db, f, ensure_ascii=False, indent=4)

        resumen[key] = len(eventos)
        time.sleep(1)

    # ── BLOQUE 2: TENIS (RapidAPI) — independiente ─────────
    try:
        n_tennis = recolectar_tennis()
        resumen["tennis"] = n_tennis
    except Exception as e:
        print(f"   ❌ Error crítico en Tenis: {e}")
        resumen["tennis"] = 0

    # ── RESUMEN FINAL ─────────────────────────────────────
    todos = {
        "futbol":     ("⚽", "Fútbol", "futbol_hoy.json"),
        "basketball": ("🏀", "Básquetbol", "basketball_hoy.json"),
        "baseball":   ("⚾", "Béisbol", "baseball_hoy.json"),
        "voleyball":  ("🏐", "Vóleibol", "voleyball_hoy.json"),
        "nhl":        ("🏒", "Hockey (NHL)", "nhl_hoy.json"),
        "tennis":     ("🎾", "Tenis", "tennis_hoy.json"),
    }

    print("\n" + "=" * 50)
    print("📊 RESUMEN FINAL:")
    total = 0
    for key, (emoji, nombre, archivo) in todos.items():
        n = resumen.get(key, 0)
        total += n
        estado = "✅" if n > 0 else "—"
        print(f"   {estado} {emoji} {nombre}: {n} eventos → {archivo}")
    print(f"\n   🏆 Total general: {total} eventos")


if __name__ == "__main__":
    main()
