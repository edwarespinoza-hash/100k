import asyncio
import json
import re
from pathlib import Path
from playwright.async_api import Page

# Diccionario para mapear el deporte de la oportunidad a los nombres de archivo
SPORT_FILE_MAP = {
    "soccer": "pinnacle_soccer.json",
    "basketball": "pinnacle_basketball.json",
    "baseball": "pinnacle_baseball.json",
    "tennis": "pinnacle_tennis.json",
    "hockey": "pinnacle_hockey.json"
}

def parse_market(market_str: str) -> tuple[str, str]:
    """
    Parse 'AH2(1)' -> ('AH2', '1')
    Parse 'TO(6.5)' -> ('TO', '6.5')
    Parse '1' -> ('1', None)
    Parse 'TO_corners' -> ('TO_corners', None) - wait, corners are usually 'TO(7.5) - Corners', let's handle that.
    """
    # Si el mercado tiene formato base(linea)
    match = re.search(r"^(.*?)\((.*?)\)(.*)$", market_str)
    if match:
        base = match.group(1).strip()
        line = match.group(2).strip()
        sufijo = match.group(3).strip()
        
        # Ajuste para corners: si dice " - Corners", lo agregamos a la base
        if "corner" in sufijo.lower():
            base = f"{base}_corners"
            
        return base, line
    
    return market_str.strip(), None

def load_pinnacle_translation(sport: str) -> dict:
    sport_key = sport.lower()
    file_name = SPORT_FILE_MAP.get(sport_key)
    if not file_name:
        raise ValueError(f"Deporte no soportado o sin traducción: {sport}")
        
    file_path = Path("traductor-pinnacle") / file_name
    if not file_path.exists():
        raise FileNotFoundError(f"Archivo de traducción no encontrado: {file_path}")
        
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

async def snipe_pinnacle_market(page: Page, opp: dict) -> bool:
    """
    Localiza la cuota correcta en Pinnacle y hace clic en ella.
    """
    try:
        deporte = opp.get("deporte", "")
        leg_2 = opp.get("leg_2", {})
        
        if leg_2.get("bookie", "").lower() != "pinnacle":
            # Validar si leg_1 es pinnacle
            leg_1 = opp.get("leg_1", {})
            if leg_1.get("bookie", "").lower() == "pinnacle":
                leg_pinnacle = leg_1
            else:
                print("[SNIPER] No se encontró leg de Pinnacle.")
                return False
        else:
            leg_pinnacle = leg_2
            
        mercado_crudo = leg_pinnacle.get("mercado", "")
        cuota_objetivo = leg_pinnacle.get("cuota")
        
        print(f"[SNIPER] Buscando cuota para {deporte} | Mercado: {mercado_crudo} | Cuota: {cuota_objetivo}")
        
        # 1. Comprobar si Pinnacle nos mandó a la página pre-match de un evento en vivo
        # Cuando pasa esto, no hay cuotas, solo un banner que dice "Siga este emparejamiento en el Live Centre"
        #
        # NOTA: El cambio de URL ha sido DESACTIVADO por solicitud del usuario para evitar
        # que se cambien las URLs de las pestañas y rompa la lógica de identificación de pestañas.
        #
        # Si en el futuro se necesita reactivar, descomentar el siguiente bloque:
        #
        # live_btn = page.locator("text='LIVE CENTRE'").first
        # if await live_btn.count() > 0 and await live_btn.is_visible():
        #     print("[SNIPER] ⚡ Detectado redireccionamiento a Live Centre. Navegando a la URL en vivo del evento...")
        #     live_url = page.url.replace('/es/', '/es/live/').split('#')[0]
        #     await page.goto(live_url)
        #     await page.wait_for_load_state("domcontentloaded", timeout=10_000)
        #     await asyncio.sleep(2.0) # Esperar a que la SPA cargue
        #     print(f"[SNIPER] URL actual: {page.url}")
        #
        # En su lugar, ahora solo registramos que detectamos el Live Centre pero no cambiamos la URL:
        live_btn = page.locator("text='LIVE CENTRE'").first
        if await live_btn.count() > 0 and await live_btn.is_visible():
            print("[SNIPER] ⚡ Detectado redireccionamiento a Live Centre. NO se cambia la URL (configuración actual).")
            print(f"[SNIPER] URL actual: {page.url}")
            
        base, linea = parse_market(mercado_crudo)

        
        traduccion = load_pinnacle_translation(deporte)
        mercado_info = traduccion["mercados"].get(base)
        
        if not mercado_info:
            print(f"[SNIPER] ⚠ Mercado base '{base}' no encontrado en traducción.")
            return False
            
        header_base = mercado_info["header_base"]
        tipo_busqueda = mercado_info["tipo_busqueda"]
        texto_auxiliar = mercado_info.get("texto_auxiliar")
        
        print(f"[SNIPER] Traducción -> Header: '{header_base}', Columna: '{tipo_busqueda}', Línea: '{linea}'")
        
        # Estrategia de búsqueda de contenedor del mercado
        # Pinnacle usa divs para los mercados. Los títulos suelen estar en un span o div.
        # Vamos a buscar un elemento que contenga el header_base
        
        # Podríamos intentar buscar directamente la línea y la cuota, pero es mejor
        # acotar por el título del mercado.
        
        # En Pinnacle, los mercados se listan verticalmente.
        # Buscamos todos los botones interactuables.
        
        # Para ser robustos frente al DOM de React de Pinnacle, evaluaremos en JS:
        # 1. Encontrar todos los botones de cuotas.
        # 2. Obtener su texto, buscar coincidencia con la línea/cuota.
        
        # Usamos page.evaluate para buscar el bloque del mercado y la cuota
        # Esto nos devuelve un índice o un selector único si es posible, o podemos
        # hacer el clic directamente desde JS o devolver coordenadas.
        
        js_script = """
        ({header_base, tipo_busqueda, linea, texto_auxiliar}) => {
            let validButtons = new Set();
            const allElements = document.querySelectorAll('*');
            const headerLower = header_base.toLowerCase();
            
            // Recorremos TODO el DOM para agrupar botones de TODOS los contenedores que coincidan
            for (let el of allElements) {
                if (el.innerText) {
                    const textLower = el.innerText.trim().toLowerCase();
                    
                    // ¿Hace match con la palabra base?
                    let isMatch = false;
                    if (textLower.startsWith(headerLower) || textLower.includes(headerLower)) {
                        isMatch = true;
                    }
                    
                    // Exclusión específica: si buscamos "Total" puro, no queremos "Total del equipo"
                    if (headerLower === "total" && textLower.includes("equipo")) {
                        isMatch = false;
                    }
                    
                    if (isMatch) {
                        // Subimos en el árbol para atrapar el bloque entero
                        let parent = el.parentElement;
                        let levels = 0;
                        while (parent && parent.tagName !== 'BODY' && levels < 6) {
                            const btns = parent.querySelectorAll('button');
                            if (btns.length >= 2) {
                                btns.forEach(b => validButtons.add(b));
                                break; // Ya tenemos los botones de este bloque, no seguimos subiendo
                            }
                            parent = parent.parentElement;
                            levels++;
                        }
                    }
                }
            }
            
            // Si validButtons está vacío, recurrimos a todo el documento como red de seguridad final
            const buttonsArray = validButtons.size > 0 ? Array.from(validButtons) : Array.from(document.querySelectorAll('button'));
            
            let candidatos = buttonsArray.map((btn, i) => {
                const rect = btn.getBoundingClientRect();
                return {
                    index: i,
                    text: btn.innerText.trim(),
                    element: btn,
                    x: rect.x + rect.width / 2,
                    y: rect.y + rect.height / 2,
                    width: rect.width,
                    height: rect.height,
                    rect: rect
                };
            }).filter(b => {
                if(!b.text || b.width === 0 || b.height === 0) return false;
                
                let textLower = b.text.toLowerCase();
                
                if (linea) {
                    if (!textLower.includes(linea.toString().toLowerCase())) return false;
                }
                
                if (texto_auxiliar) {
                    if (!textLower.includes(texto_auxiliar.toLowerCase())) return false;
                }
                
                return true;
            });
            
            return candidatos.map(c => ({
                text: c.text,
                x: c.x,
                y: c.y,
                width: c.width
            }));
        }
        """
        
        candidatos = await page.evaluate(js_script, {
            "header_base": header_base,
            "tipo_busqueda": tipo_busqueda,
            "linea": linea,
            "texto_auxiliar": texto_auxiliar
        })
        
        print(f"[SNIPER] {len(candidatos)} botones candidatos encontrados iniciales.")
        
        if not candidatos:
            print("[SNIPER] ⚠ No se encontró la cuota. Intentando expandir posibles acordeones cerrados...")
            # Pinnacle a menudo tiene los mercados colapsados (cerrados).
            # Haremos clic en los elementos que contengan el nombre del mercado para intentar abrirlos.
            await page.evaluate("""
                (header_base) => {
                    const headerLower = header_base.toLowerCase();
                    const elements = document.querySelectorAll('div, span');
                    for (let el of elements) {
                        if (el.innerText) {
                            const textLower = el.innerText.toLowerCase();
                            
                            let isMatch = false;
                            if (textLower.startsWith(headerLower) || textLower.includes(headerLower)) {
                                isMatch = true;
                            }
                            if (headerLower === "total" && textLower.includes("equipo")) {
                                isMatch = false; // evitar abrir "Total del equipo" si solo buscamos "Total"
                            }
                            
                            if (isMatch) {
                                // Si tiene un SVG adentro o parece una barra clickable, le damos clic
                                if (el.querySelector('svg') || el.className.includes('collapse') || el.className.includes('title')) {
                                    el.click();
                                }
                            }
                        }
                    }
                }
            """, header_base)
            
            # Polling rápido en lugar de sleep estático (esperamos a que aparezcan botones visibles)
            for _ in range(15):
                await asyncio.sleep(0.1) # 100ms
                candidatos = await page.evaluate(js_script, {
                    "header_base": header_base,
                    "tipo_busqueda": tipo_busqueda,
                    "linea": linea,
                    "texto_auxiliar": texto_auxiliar
                })
                if candidatos:
                    break
                    
            print(f"[SNIPER] Tras expandir: {len(candidatos)} candidatos encontrados.")
            
            if not candidatos:
                print("[SNIPER] ⚠ Definitivamente no se encontró el botón. (Puede haber sido retirado o la línea cambió).")
                return False
            
        # Refinamiento según tipo_busqueda (columna_izq, columna_der, columna_centro)
        # Si tenemos varios, podemos ordenarlos por X (posición horizontal)
        # Esto es útil si el mercado es Hándicap (izq es equipo 1, der es equipo 2)
        if len(candidatos) > 1 and "columna" in tipo_busqueda:
            # Ordenamos primero por eje Y (para agrupar si hay varias filas) y luego por eje X
            # Pinnacle a veces tiene grid 2x2. Queremos la fila correcta (generalmente la primera que pasa el filtro)
            # Agruparemos por 'y' similar (tolerancia de 10px)
            candidatos.sort(key=lambda c: c["y"])
            primera_fila_y = candidatos[0]["y"]
            primera_fila = [c for c in candidatos if abs(c["y"] - primera_fila_y) < 15]
            
            primera_fila.sort(key=lambda c: c["x"])
            
            if tipo_busqueda == "columna_izq":
                candidato_final = primera_fila[0]
            elif tipo_busqueda == "columna_der":
                candidato_final = primera_fila[-1]
            elif tipo_busqueda == "columna_centro":
                candidato_final = primera_fila[len(primera_fila)//2]
            else:
                candidato_final = primera_fila[0]
        else:
            candidato_final = candidatos[0]
            
        print(f"[SNIPER] Clickeando candidato final: '{candidato_final['text'].replace(chr(10), ' ')}'")
        
        # Hacer clic en las coordenadas del botón
        await page.mouse.click(candidato_final["x"], candidato_final["y"])
        await asyncio.sleep(0.5)
        
        return True
        
    except Exception as e:
        print(f"[SNIPER] ⚠ Error durante el snipe: {e}")
        return False
