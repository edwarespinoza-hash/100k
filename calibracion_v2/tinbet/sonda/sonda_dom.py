import os
import psutil
import requests
from playwright.sync_api import sync_playwright

def obtener_puertos_activos():
    puertos = []
    try:
        for p in psutil.process_iter(['pid', 'name']):
            try:
                name = p.info.get('name', '').lower()
                if 'chrome' in name or 'sunbrowser' in name:
                    conns = p.connections(kind='inet')
                    for c in conns:
                        if c.status == 'LISTEN' and c.laddr.ip == '127.0.0.1':
                            if c.laddr.port not in puertos:
                                puertos.append(c.laddr.port)
            except Exception:
                pass
    except Exception as e:
        pass
    return puertos

def main():
    print("Iniciando sonda DOM para Tinbet...")
    puertos_activos = obtener_puertos_activos()
    puertos = list(range(9222, 9231)) + list(range(9232, 9260)) + [50000, 50001, 50002]
    
    for p in puertos_activos:
        if p not in puertos:
            puertos.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    
    for port in puertos:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5)
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower():
                        debug_port = port
                        break
        except Exception:
            pass
        if debug_port: break
        
    if not debug_port:
        print("No se encontro el navegador con Tinbet")
        return
        
    print(f"Conectando al puerto {debug_port}...")
    
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            print("Página no encontrada en contexto")
            return
            
        print("Analizando frames en la página...")
        
        frames = page.frames
        print(f"Total de frames (incluyendo principal): {len(frames)}")
        
        iframe_objetivo = None
        
        for i, frame in enumerate(frames):
            try:
                url = frame.url
                print(f"\n[Frame {i}] URL: {url}")
                
                # Vamos a buscar selectores clave para apuestas
                # En V1 sabíamos que Tinbet metía el sportsbook en un iframe
                
                html = frame.content()
                
                if "mercado" in html.lower() or "market" in html.lower() or "eventpage_fe_markets_expanded" in html.lower() or "bet" in html.lower():
                    print(f"  -> CONTENIDO DETECTADO: Este frame parece contener el sportsbook.")
                    if "eventpage_fe" in html:
                        print("  -> ESTRUCTURA CONFIRMADA: Contiene clases de 'eventpage_fe'.")
                        iframe_objetivo = frame
                
            except Exception as e:
                print(f"  -> Error leyendo frame {i}: {e}")
                
        if iframe_objetivo:
            print("\n>> REGLA RECOMENDADA: El contenido principal de apuestas en Tinbet reside dentro de un iframe, no en la página principal (page). Las búsquedas DOM de subpadres deben ejecutarse sobre ese frame específico.")
            # Guardamos el nombre del frame para análisis
            print(f"Frame Name: {iframe_objetivo.name}")
        else:
            print("\n>> No se encontró un iframe con contenido evidente de sportsbook. Probablemente el contenido se cargue en la página principal dinámicamente o bajo otra estructura.")

        browser.close()

if __name__ == "__main__":
    main()
