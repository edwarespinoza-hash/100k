"""
FILTRAR DEPORTES — AI Filter (Z.ai glm-4.6)
==============================================
Lee los archivos *_hoy.json, envía bloques a Z.ai para filtrado
de alta liquidez, y genera los archivos *_filtrado.json.

Solo procesa los 6 deportes con API real:
  ⚽ Fútbol, 🏀 Básquetbol, ⚾ Béisbol, 🏐 Vóleibol, 🏒 Hockey, 🎾 Tenis
"""

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import os
import json
import requests
import time

# ═══════════════════════════════════════════════════════════
# CONFIGURACIÓN
# ═══════════════════════════════════════════════════════════
ZAI_API_KEY = "60f29882c94c4bca9ada395ce2efb9ad.P5OUUmewBfYzwVnz"
ZAI_URL = "https://api.z.ai/api/coding/paas/v4/chat/completions"
ZAI_MODEL = "glm-4.6"

# Directorio base: siempre relativo a la ubicación del script
CARPETA = os.path.dirname(os.path.abspath(__file__))

# Mapa de deportes: archivo_entrada -> archivo_salida
DEPORTES = {
    "futbol": {
        "emoji": "⚽",
        "nombre": "Fútbol",
        "entrada": "futbol_hoy.json",
        "salida": "futbol_filtrado.json",
    },
    "basketball": {
        "emoji": "🏀",
        "nombre": "Básquetbol",
        "entrada": "basketball_hoy.json",
        "salida": "basketball_filtrado.json",
    },
    "baseball": {
        "emoji": "⚾",
        "nombre": "Béisbol",
        "entrada": "baseball_hoy.json",
        "salida": "baseball_filtrado.json",
    },
    "voleyball": {
        "emoji": "🏐",
        "nombre": "Vóleibol",
        "entrada": "voleyball_hoy.json",
        "salida": "voleyball_filtrado.json",
    },
    "nhl": {
        "emoji": "🏒",
        "nombre": "Hockey",
        "entrada": "nhl_hoy.json",
        "salida": "nhl_filtrado.json",
    },
    "tennis": {
        "emoji": "🎾",
        "nombre": "Tenis",
        "entrada": "tennis_hoy.json",
        "salida": "tennis_filtrado.json",
    },
}

BLOQUE_SIZE = 25  # Eventos por llamada API
TIMEOUT_SEGUNDOS = 60  # Timeout por bloque

# ═══════════════════════════════════════════════════════════
# PROMPT DE SISTEMA (INYECTADO EN CADA LLAMADA)
# ═══════════════════════════════════════════════════════════
PROMPT_SISTEMA = """Eres un analista experto en gestión de riesgos de mercado y liquidez de apuestas, especializado en Arbitraje Deportivo (Surebets). Tu única tarea es recibir un archivo JSON con la cartelera del día y filtrar los eventos para conservar ÚNICAMENTE aquellos que operen en mercados de ALTA LIQUIDEZ. Esto es crítico para camuflar las operaciones automatizadas del usuario entre miles de apostadores comunes y evitar limitaciones o baneos de cuenta.

CONTEXTO DE LOCALIZACIÓN (PERÚ):
El usuario opera desde PERÚ. Por lo tanto, los mercados de fútbol y deportes principales de Sudamérica (especialmente torneos locales y ligas top de la región) mueven un volumen masivo de dinero en las casas de apuestas locales y son COMPLETAMENTE SEGUROS para pasar desapercibido.

REGLAS DE FILTRADO ESPECÍFICAS POR DEPORTE:

1. FÚTBOL (⚽):
   - CONSERVAR: Ligas de Perú (Primera División / Liga 1), Brasil (Serie A y Copa), Argentina (Liga Profesional), Colombia (Primera A), México (Liga MX). Competiciones UEFA (Champions, Europa League) y CONMEBOL (Libertadores, Sudamericana). Ligas Élite de Europa (Premier League, LaLiga, Serie A, Bundesliga, Ligue 1) y la Pro League de Arabia Saudita.
   - RECHAZAR ABSOLUTAMENTE: Todas las ligas juveniles, sub-19, sub-20, sub-21, sub-23, torneos de reserva, filiales o equipos 'B' / 'II'. Ligas femeninas locales o menores. Torneos regionales o amateurs de bajísima liquidez (ej. Australia NPL, Germany Oberliga, divisiones inferiores profundas de cualquier país).

2. TENIS TRADICIONAL (🎾):
   - CONSERVAR: Todos los torneos oficiales de nivel absoluto ATP y WTA (Grand Slams, Masters 1000, ATP 500, ATP 250) y torneos Challenger de categoría alta.
   - RECHAZAR ABSOLUTAMENTE: Torneos de categoría ITF (masculinos y femeninos), torneos juveniles de Grand Slams y partidos de exhibición locales no oficiales. Sus límites de apuesta son demasiado bajos.

3. BÁSQUETBOL (🏀):
   - CONSERVAR: NBA (USA), Euroliga, EuroCup, primeras divisiones de ligas europeas top (España ACB, Italia, Alemania, Francia) y ligas principales de Latinoamérica (LNB Argentina, LNBP México, NBB Brasil).
   - RECHAZAR ABSOLUTAMENTE: Ligas universitarias menores, torneos juveniles, ligas de desarrollo secundarias o ligas de países con nulo interés comercial.

4. BÉISBOL (⚾):
   - CONSERVAR: Major League Baseball / MLB (USA), Liga Japonesa (NPB), Liga Coreana (KBO) y las ligas invernales profesionales del Caribe (LIDOM República Dominicana, LVBP Venezuela, LMP México).
   - RECHAZAR ABSOLUTAMENTE: Ligas independientes americanas de bajo nivel o torneos universitarios.

5. HOCKEY SOBRE HIELO (🏒):
   - CONSERVAR: NHL (USA/Canadá), KHL (Rusia) y las primeras divisiones de Suecia (SHL), Finlandia (Liiga) y Suiza (NL).
   - RECHAZAR ABSOLUTAMENTE: Ligas menores americanas (AHL hacia abajo), hockey juvenil o divisiones de descenso.

6. VÓLEIBOL (🏐):
   - CONSERVAR: Torneos oficiales de selecciones absolutas de la FIVB (Volleyball Nations League / VNL, Mundiales, Preolímpicos) y las ligas de clubes profesionales de primera división (SuperLega de Italia, Superliga de Brasil, Champions League de Vóley).
   - RECHAZAR ABSOLUTAMENTE: Ligas escolares, universitarias o divisiones secundarias.

CRITERIOS GENERALES DE ELIMINACIÓN DIRECTA (FILTRO DE TEXTO):
- Descarta cualquier evento cuyo nombre de liga, equipo o torneo contenga las palabras clave: 'U19', 'U20', 'U21', 'Youth', 'Reserve', 'Reserva', 'Amateur', 'Sub-', 'II', 'Academy', 'NPL', 'Oberliga' o 'Championship' de categorías menores.

FORMATO DE RESPUESTA (ESTRICTO):
Debes responder ÚNICAMENTE con el objeto JSON procesado, manteniendo EXACTAMENTE LA MISMA ESTRUCTURA ORIGINAL del archivo recibido (respetando las llaves principales como 'fecha', 'total_partidos' o 'total_eventos', y la lista interna con sus campos id, hora_peru, pais, liga, local, visitante, estado, slug_busqueda). No inventes propiedades nuevas ni alteres el formato. No escribas introducciones, explicaciones, saludos ni bloques de código markdown. Tu salida debe ser exclusivamente el JSON plano y limpio."""


# ═══════════════════════════════════════════════════════════
# FUNCIONES
# ═══════════════════════════════════════════════════════════

def deduplicar_eventos(eventos):
    """Elimina eventos duplicados por ID."""
    ids_vistos = set()
    unicos = []
    for ev in eventos:
        eid = ev.get("id", 0)
        if eid not in ids_vistos:
            ids_vistos.add(eid)
            unicos.append(ev)
    return unicos


def limpiar_respuesta_json(texto):
    """Limpia bloques markdown ```json ... ``` de la respuesta."""
    texto = texto.strip()
    if texto.startswith("```json"):
        texto = texto[7:]
    elif texto.startswith("```"):
        texto = texto[3:]
    if texto.endswith("```"):
        texto = texto[:-3]
    return texto.strip()


def enviar_bloque_zai(bloque_eventos, deporte_nombre):
    """
    Envía un bloque de eventos a Z.ai y devuelve la lista filtrada.
    Retorna lista vacía si hay error o timeout.
    """
    payload = {
        "model": ZAI_MODEL,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {
                "role": "user",
                "content": f"Filtra los siguientes eventos de {deporte_nombre}. Conserva SOLO los de alta liquidez según las reglas:\n\n{json.dumps(bloque_eventos, ensure_ascii=False)}"
            }
        ]
    }

    headers = {
        "Authorization": f"Bearer {ZAI_API_KEY}",
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(
            ZAI_URL,
            headers=headers,
            json=payload,
            timeout=TIMEOUT_SEGUNDOS
        )

        if response.status_code != 200:
            print(f"      ❌ Z.ai HTTP {response.status_code}")
            return []

        data = response.json()
        contenido = data.get("choices", [{}])[0].get("message", {}).get("content", "")

        if not contenido:
            print(f"      ⚠️ Respuesta vacía de Z.ai")
            return []

        contenido_limpio = limpiar_respuesta_json(contenido)
        resultado = json.loads(contenido_limpio)

        # Extraer la lista de eventos del resultado
        if "eventos" in resultado:
            return resultado["eventos"]
        elif "response" in resultado:
            return resultado["response"]
        else:
            # Si no tiene clave conocida, buscar cualquier lista
            for key, val in resultado.items():
                if isinstance(val, list):
                    return val
            return []

    except requests.exceptions.Timeout:
        print(f"      ⏳ Timeout — saltando bloque")
        return []
    except json.JSONDecodeError:
        print(f"      ⚠️ JSON inválido en respuesta")
        return []
    except Exception as e:
        print(f"      ❌ Error: {e}")
        return []


def procesar_deporte(key, config):
    """Procesa un deporte completo: lee, deduplica, filtra por bloques, guarda."""
    emoji = config["emoji"]
    nombre = config["nombre"]
    ruta_entrada = os.path.join(CARPETA, config["entrada"])
    ruta_salida = os.path.join(CARPETA, config["salida"])

    print(f"\n{emoji} Procesando {nombre}...")

    # 1. Verificar que existe el archivo de entrada
    if not os.path.exists(ruta_entrada):
        print(f"   ⚠️ No existe {config['entrada']} — saltando")
        return 0

    # 2. Leer eventos
    try:
        with open(ruta_entrada, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"   ❌ Error leyendo {config['entrada']}: {e}")
        return 0

    eventos = data.get("eventos", [])
    if not eventos:
        print(f"   ⚠️ Sin eventos en {config['entrada']}")
        return 0

    # 3. Deduplicar
    eventos = deduplicar_eventos(eventos)
    total_original = len(eventos)
    print(f"   📋 {total_original} eventos únicos (bloques de {BLOQUE_SIZE})")

    # 4. Procesar por bloques
    todos_filtrados = []
    total_bloques = (total_original + BLOQUE_SIZE - 1) // BLOQUE_SIZE

    for i in range(0, total_original, BLOQUE_SIZE):
        bloque = eventos[i:i + BLOQUE_SIZE]
        num_bloque = i // BLOQUE_SIZE + 1
        print(f"   🔄 Bloque {num_bloque}/{total_bloques} ({len(bloque)} eventos)...", end="", flush=True)

        filtrados = enviar_bloque_zai(bloque, nombre)
        aprobados = len(filtrados)
        print(f"   ✅ {aprobados} aprobados")
        todos_filtrados.extend(filtrados)

        # Pausa entre bloques para no saturar la API
        if i + BLOQUE_SIZE < total_original:
            time.sleep(1)

    # 5. Guardar resultado
    resultado = {
        "fecha": data.get("fecha", ""),
        "deporte": nombre,
        "total_eventos": len(todos_filtrados),
        "eventos": todos_filtrados
    }

    try:
        with open(ruta_salida, "w", encoding="utf-8") as f:
            json.dump(resultado, f, ensure_ascii=False, indent=4)
        print(f"   💾 Guardado: {config['salida']} ({len(todos_filtrados)} eventos)")
    except Exception as e:
        print(f"   ❌ Error guardando {config['salida']}: {e}")

    return len(todos_filtrados)


# ═══════════════════════════════════════════════════════════
# FUNCIÓN PRINCIPAL
# ═══════════════════════════════════════════════════════════

def main():
    print("🧠 FILTRADO DE DEPORTES — Z.ai (glm-4.6)")
    print("=" * 50)

    resumen = {}

    for key, config in DEPORTES.items():
        try:
            n = procesar_deporte(key, config)
            resumen[key] = n
        except Exception as e:
            print(f"   ❌ Error crítico en {config['nombre']}: {e}")
            resumen[key] = 0

    # Resumen final
    print("\n" + "=" * 50)
    print("📊 RESUMEN DE FILTRADO:")
    total = 0
    for key, config in DEPORTES.items():
        n = resumen.get(key, 0)
        total += n
        estado = "✅" if n > 0 else "—"
        print(f"   {estado} {config['emoji']} {config['nombre']}: {n} eventos → {config['salida']}")
    print(f"\n   🏆 Total filtrado: {total} eventos")


if __name__ == "__main__":
    main()
