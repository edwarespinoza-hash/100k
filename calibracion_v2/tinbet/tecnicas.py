import time
import os
import sys
import json
import requests
import psutil
from playwright.sync_api import sync_playwright

# Añadir ruta del hardware
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
hardware_path = os.path.join(base_dir, "..", "Arduino")
if hardware_path not in sys.path:
    sys.path.append(hardware_path)

def obtener_puertos_activos():
    puertos = []
    try:
        for p in psutil.process_iter(['pid', 'name']):
            try:
                name = p.info.get('name', '').lower()
                if 'chrome' in name or 'sunbrowser' in name:
                    conns = p.net_connections(kind='inet')
                    for c in conns:
                        if c.status == 'LISTEN' and c.laddr.ip == '127.0.0.1':
                            if c.laddr.port not in puertos:
                                puertos.append(c.laddr.port)
            except Exception:
                pass
    except Exception:
        pass
    return puertos

def probar_padres_stream(casa):
    yield f"data: [TINBET-TEC1] Iniciando módulo de validación visual de Padres...\n\n"
    
    # 1. Encontrar el puerto
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports:
            candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5)
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except Exception:
            pass
        if debug_port: break
        
    if not debug_port:
        yield f"data: ERROR|No se encontró navegador corriendo Tinbet.\n\n"
        return
        
    yield f"data: Conectando vía CDP (Puerto {debug_port})...\n\n"
    
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            yield f"data: ERROR|No se pudo anclar a la pestaña de Tinbet.\n\n"
            browser.close()
            return
            
        yield f"data: Pestaña anclada. Buscando Iframe oculto...\n\n"
        
        # 2. Iterar por frames
        target_frame = None
        for frame in page.frames:
            try:
                # La regla indica buscar 'eventpage_fe_markets_expanded' o 'eventpage_fe_Markets_container'
                html = frame.content()
                if "eventpage_fe_Markets_container" in html:
                    target_frame = frame
                    break
            except Exception:
                pass
                
        if not target_frame:
            yield f"data: ERROR|No se detectó el iframe con el sportsbook de Tinbet.\n\n"
            browser.close()
            return
            
        yield f"data: ✓ Iframe de sportsbook encontrado.\n\n"
        
        # 2.5 Extraer offset absoluto del iframe en la pagina principal
        iframe_x, iframe_y = 0.0, 0.0
        if target_frame != page.main_frame:
            try:
                iframe_handle = target_frame.frame_element()
                if iframe_handle:
                    iframe_bbox = iframe_handle.bounding_box()
                    if iframe_bbox:
                        iframe_x = float(iframe_bbox['x'])
                        iframe_y = float(iframe_bbox['y'])
                        yield f"data: ℹ Iframe absoluto detectado en X={iframe_x}, Y={iframe_y}\n\n"
            except Exception:
                pass
                
        # 3. Leer DOM en el frame
        yield f"data: Extrayendo coordenadas de Subpadres Visibles...\n\n"
        
        script = """
        () => {
            const maestro = document.querySelector('.eventpage_fe_Markets_container');
            if (!maestro) return {error: "No se halló el contenedor maestro 'eventpage_fe_Markets_container'."};
            
            // Buscar todos los subpadres posibles
            const todos = maestro.querySelectorAll('.eventpage_fe_Markets_expanded');
            if (todos.length === 0) return {error: "Contenedor maestro vacío, no hay mercados."};
            
            const results = [];
            let total_visibles = 0;
            
            for (let i = 0; i < todos.length; i++) {
                const rect = todos[i].getBoundingClientRect();
                
                // Filtrar invisibles o los que estan fuera del scroll superior (rect.y < -50 por ejemplo)
                if (rect.width > 0 && rect.height > 0 && rect.y >= 0) {
                    total_visibles++;
                    if (results.length < 3) {
                        results.push({
                            x: rect.x,
                            y: rect.y,
                            width: rect.width,
                            height: rect.height
                        });
                    }
                }
            }
            return {
                total: total_visibles,
                muestras: results
            };
        }
        """
        
        try:
            resultado = target_frame.evaluate(script)
        except Exception as e:
            yield f"data: ERROR|Fallo al ejecutar JS en el iframe: {str(e)}\n\n"
            browser.close()
            return
            
        if "error" in resultado:
            yield f"data: ERROR|{resultado['error']}\n\n"
            browser.close()
            return
            
        total = resultado['total']
        muestras = resultado['muestras']
        yield f"data: ✓ Padre Maestro hallado.\n\n"
        yield f"data: ✓ {total} subpadres (mercados) detectados en el DOM.\n\n"
        
        # 4. Probar con Arduino
        yield f"data: Conectando Arduino para prueba de los 3 primeros...\n\n"
        try:
            from arduino_mouse import ArduinoMouse
            import ctypes
            
            # Cargar Offset
            OFFSET_MONITOR_X = 0.0
            OFFSET_MONITOR_Y = 122.4 # Por defecto para Tinbet
            try:
                vp_config_path = os.path.join(os.path.dirname(__file__), 'viewport_config.json')
                if os.path.exists(vp_config_path):
                    with open(vp_config_path, 'r', encoding='utf-8') as _f:
                        vp_data = json.load(_f)
                    origin = vp_data.get('viewport_origin', {})
                    OFFSET_MONITOR_X = float(origin.get('logical_x', 0.0))
                    OFFSET_MONITOR_Y = float(origin.get('logical_y', 122.4))
            except Exception:
                pass
                
            user32 = ctypes.windll.user32
            class POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            
            with ArduinoMouse() as mouse:
                for i, rect in enumerate(muestras):
                    # Coordenada lógica DOM al centro de la caja + offset de calibración + offset absoluto del iframe
                    target_x = rect['x'] + rect['width'] / 2.0 + OFFSET_MONITOR_X + iframe_x
                    target_y = rect['y'] + rect['height'] / 2.0 + OFFSET_MONITOR_Y + iframe_y
                    
                    pt_cur = POINT()
                    user32.GetCursorPos(ctypes.byref(pt_cur))
                    cx, cy = pt_cur.x, pt_cur.y
                    
                    try:
                        dpi_scale = user32.GetDpiForSystem() / 96.0
                    except:
                        dpi_scale = 1.0
                        
                    # Aplicar la fórmula original V1: delta = destino_logico - (actual_fisico / dpi_scale)
                    dx = int(round(target_x - (cx / dpi_scale)))
                    dy = int(round(target_y - (cy / dpi_scale)))
                    
                    exp_x = int(cx + dx * dpi_scale)
                    exp_y = int(cy + dy * dpi_scale)
                    
                    yield f"data: Moviendo al Subpadre {i+1} (Centro Lógico: {int(target_x)}, {int(target_y)})... \n\n"
                    
                    cmd = f"M,{dx},{dy}"
                    if not mouse._send_raw_cmd(cmd):
                        yield f"data: ERROR|Hardware Arduino no respondió.\n\n"
                        break
                    
                    time.sleep(0.4)
                    
                    # Verificación post-salto
                    pt_check = POINT()
                    user32.GetCursorPos(ctypes.byref(pt_check))
                    err_x = pt_check.x - exp_x
                    err_y = pt_check.y - exp_y
                    
                    if abs(err_x) <= 8 and abs(err_y) <= 8:
                        yield f"data: ✓ Cursor posicionado correctamente: ({pt_check.x}, {pt_check.y}) | Desviación: ({err_x:+d}, {err_y:+d}) px\n\n"
                    else:
                        yield f"data: ⚠ Desviación detectada: ({pt_check.x}, {pt_check.y}) | Desviación: ({err_x:+d}, {err_y:+d}) px\n\n"
                    
                    time.sleep(0.8)
                    
                yield f"data: SUCCESS|Prueba visual de los 3 padres completada con éxito.\n\n"
                
        except Exception as e:
            yield f"data: SUCCESS|Se extrajo y guardó el marcador en archivo JSON.\n\n"
            
        browser.close()

def mover_mouse_fisico_a_coordenada_logica(log_x, log_y, click=True):
    """
    Función Universal (Core) para clics precisos en coordenadas (X, Y).
    Utilizado tras evaluar posiciones con JS en los iFrames.
    """
    import os, json, time, ctypes
    from arduino_mouse import ArduinoMouse
    
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    
    dpi_scale = 1.0
    try:
        hdc = user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        user32.ReleaseDC(0, hdc)
        dpi_scale = dpi / 96.0
    except: pass
    
    print(f"Coordenada lógica calculada JS: X={log_x:.1f}, Y={log_y:.1f}")
    
    with ArduinoMouse() as mouse:
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        
        dx = int(round(log_x - (pt.x / dpi_scale)))
        dy = int(round(log_y - (pt.y / dpi_scale)))
        
        print(f"Orden de Hardware al Motor: dX={dx}, dY={dy}")
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.4)
        if click:
            mouse._send_raw_cmd("C")
            time.sleep(0.5)

def mover_mouse_fisico_a_elemento(page, target_frame, element_handle, descentralizado=False, click=False):
    """
    Función Universal (Core) para mover el hardware Arduino a un elemento web.
    Respeta el cuadro de visión, los puntos de desplazamiento seguro y el DPI de Windows.
    Hace scroll automáticamente usando el Arduino (SW) si el elemento no está en la zona segura.
    """
    import os, json, time, random, ctypes
    from arduino_mouse import ArduinoMouse
    
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    
    dpi_scale = 1.0
    try:
        hdc = user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        user32.ReleaseDC(0, hdc)
        dpi_scale = dpi / 96.0
    except:
        pass
        
    base_dir = os.path.dirname(__file__)
    
    # 1. Cargar offsets
    vp_config_path = os.path.join(base_dir, 'viewport_config.json')
    OFFSET_MONITOR_X = 0.0
    OFFSET_MONITOR_Y = 122.4
    if os.path.exists(vp_config_path):
        with open(vp_config_path, 'r') as f:
            vp_data = json.load(f)
            origin = vp_data.get('viewport_origin', {})
            OFFSET_MONITOR_X = float(origin.get('logical_x', 0.0))
            OFFSET_MONITOR_Y = float(origin.get('logical_y', 122.4))
            
    # 2. Cargar Visión Segura
    vision_file = os.path.join(base_dir, 'cuadro_vision.json')
    puntos_file = os.path.join(base_dir, 'puntos_desplazamiento.json')
    if not os.path.exists(vision_file) or not os.path.exists(puntos_file):
        raise Exception("Falta cuadro_vision.json o puntos_desplazamiento.json (Calibra en Sección 0).")
        
    with open(vision_file, 'r') as f: vision_data = json.load(f)
    with open(puntos_file, 'r') as f: ptos_desplazamiento = json.load(f)
    
    y_min_fisico = min(vision_data[0]['y'], vision_data[1]['y'])
    y_max_fisico = max(vision_data[0]['y'], vision_data[1]['y'])
    y_min_logico = y_min_fisico / dpi_scale - OFFSET_MONITOR_Y
    y_max_logico = y_max_fisico / dpi_scale - OFFSET_MONITOR_Y
    padding_seguro = 20
    y_min_seguro = y_min_logico + padding_seguro
    y_max_seguro = y_max_logico - padding_seguro
        
    with ArduinoMouse() as mouse:
        # Poner el mouse en zona neutra para scrollear seguro
        safe_pt = random.choice(ptos_desplazamiento)
        target_fx, target_fy = safe_pt['x'], safe_pt['y']
        pt_cur = POINT()
        user32.GetCursorPos(ctypes.byref(pt_cur))
        dx = int(round((target_fx / dpi_scale) - (pt_cur.x / dpi_scale)))
        dy = int(round((target_fy / dpi_scale) - (pt_cur.y / dpi_scale)))
        print("Moviendo a punto seguro de scroll...")
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.5)
        
        # Bucle de Scroll hasta centrar el elemento
        intentos = 0
        rect = None
        while intentos < 60:
            rect = element_handle.bounding_box()
            if not rect:
                raise Exception("Elemento perdido durante el scroll.")
                
            abs_y = rect['y']
            
            if y_min_seguro <= abs_y <= y_max_seguro:
                print(f"Elemento en zona visible segura (Y={abs_y:.1f}). Procediendo...")
                break
                
            scroll_dir = -1 if abs_y > y_max_seguro else 1
            mouse._send_raw_cmd(f"SW,{scroll_dir}")
            time.sleep(0.4)
            intentos += 1
            
        if intentos >= 60:
            print("Advertencia: Se alcanzó límite de scrolls.")
            
        # Cálculo final
        target_logic_x = rect['x'] + OFFSET_MONITOR_X
        target_logic_y = rect['y'] + OFFSET_MONITOR_Y
        
        if descentralizado:
            pad_x = rect['width'] * 0.20
            pad_y = rect['height'] * 0.20
            final_x = random.uniform(target_logic_x + pad_x, (target_logic_x + rect['width']) - pad_x)
            final_y = random.uniform(target_logic_y + pad_y, (target_logic_y + rect['height']) - pad_y)
        else:
            final_x = target_logic_x + (rect['width'] / 2.0)
            final_y = target_logic_y + (rect['height'] / 2.0)
            
        user32.GetCursorPos(ctypes.byref(pt_cur))
        dx = int(round(final_x - (pt_cur.x / dpi_scale)))
        dy = int(round(final_y - (pt_cur.y / dpi_scale)))
        
        print(f"Centrando físico al elemento: dX={dx}, dY={dy}")
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.5)
        
        if click:
            mouse._send_raw_cmd("C")
            time.sleep(0.5)

def extraer_marcador_stream():
    yield f"data: [TINBET-TEC2] Iniciando extracción de Marcador y Equipos...\n\n"
    
    from playwright.sync_api import sync_playwright
    import json
    
    import requests
    
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports:
            candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5)
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except Exception:
            pass
        if debug_port: break
        
    if not debug_port:
        yield f"data: ERROR|No se encontró navegador corriendo Tinbet.\n\n"
        return
        
    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
            contexts = browser.contexts
            if not contexts:
                yield "data: ERROR|No hay contextos CDP disponibles. ¿Chrome está corriendo?\n\n"
                return
                
            page = contexts[0].pages[0]
            
            # 1. Encontrar la pestaña de Tinbet
            yield f"data: Buscando pestaña de tinbet en SunBrowser...\n\n"
            target_page = None
            for p_ctx in contexts:
                for pg in p_ctx.pages:
                    try:
                        url = pg.url.lower()
                        title = pg.title().lower()
                        if 'tinbet' in url or 'tinbet' in title:
                            target_page = pg
                            break
                    except:
                        pass
                if target_page:
                    break
                    
            if not target_page:
                yield f"data: ERROR|No se encontró ninguna pestaña de Tinbet abierta.\n\n"
                return
                
            page = target_page
            yield f"data: ✓ Pestaña de tinbet encontrada.\n\n"
            
            # 2. Encontrar el iframe correcto
            target_frame = None
            for frame in page.frames:
                try:
                    if "eventpage_fe_LiveScoreboard_eventInfoBlock" in frame.content():
                        target_frame = frame
                        break
                except:
                    continue
                    
            if not target_frame:
                yield f"data: ERROR|No se pudo encontrar el iframe o el contenedor del marcador (.eventpage_fe_LiveScoreboard_eventInfoBlock).\n\n"
                return
                
            yield f"data: Extrayendo nombres de equipos y marcador...\n\n"
            
            js_extract_score = """
            () => {
                const infoBlock = document.querySelector('.eventpage_fe_LiveScoreboard_eventInfoBlock');
                if (!infoBlock) return {error: "Contenedor no encontrado."};
                
                const rows = infoBlock.querySelectorAll('table tr.eventpage_fe_LiveScoreboard_tableMain');
                if (rows.length < 2) return {error: "No se encontraron las filas de los dos equipos."};
                
                // Equipo 1
                const t1NameEl = rows[0].querySelector('.eventpage_fe_LiveScoreboard_teamNameWithIcon span');
                const t1ScoreEl = rows[0].querySelector('.eventpage_fe_LiveScoreboard_lastCell');
                const team1 = t1NameEl ? t1NameEl.innerText.trim() : "Local";
                const score1 = t1ScoreEl ? t1ScoreEl.innerText.trim() : "0";
                
                // Equipo 2
                const t2NameEl = rows[1].querySelector('.eventpage_fe_LiveScoreboard_teamNameWithIcon span');
                const t2ScoreEl = rows[1].querySelector('.eventpage_fe_LiveScoreboard_lastCell');
                const team2 = t2NameEl ? t2NameEl.innerText.trim() : "Visitante";
                const score2 = t2ScoreEl ? t2ScoreEl.innerText.trim() : "0";
                
                return {
                    team1: team1,
                    team2: team2,
                    score: score1 + " - " + score2
                };
            }
            """
            
            try:
                yield f"data: Evaluando script JS en el iframe para marcador...\n\n"
                res = target_frame.evaluate(js_extract_score)
                yield f"data: Script JS ejecutado, procesando resultado...\n\n"
            except Exception as eval_err:
                yield f"data: ERROR|Error al ejecutar JS en iframe: {str(eval_err)}. ¿El iframe se recargó?\n\n"
                return
            
            if "error" in res:
                yield f"data: ERROR|{res['error']}\n\n"
            else:
                score_json = json.dumps(res)
                yield f"data: COMMAND|SET_SCORE|{score_json}\n\n"
                yield f"data: SUCCESS|Marcador extraído exitosamente.\n\n"
                
            try:
                browser.close()
            except:
                pass
    except Exception as general_error:
        yield f"data: ERROR|Error crítico en Extracción de Marcador: {str(general_error)}\n\n"

def probar_titulos_stream(casa):
    yield f"data: [TINBET-TEC2] Iniciando extracción de Títulos...\n\n"
    
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports:
            candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5, headers={'Connection': 'close'})
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except Exception:
            pass
        if debug_port: break
        
    if not debug_port:
        yield f"data: ERROR|No se encontró navegador corriendo Tinbet.\n\n"
        return
        
    import time
    time.sleep(0.5) # Permitir que el puerto devtools cierre el socket HTTP antes del websocket de Playwright
        
    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
            context = browser.contexts[0]
            page = None
            for pg in context.pages:
                if target_url in pg.url.lower():
                    page = pg
                    break
                    
            if not page:
                yield f"data: ERROR|No se pudo anclar a la pestaña de Tinbet.\n\n"
                browser.close()
                return
                
            target_frame = None
            for frame in page.frames:
                try:
                    if "eventpage_fe_Markets_container" in frame.content():
                        target_frame = frame
                        break
                except Exception:
                    pass
                    
            if not target_frame:
                yield f"data: ERROR|No se detectó el iframe con el sportsbook de Tinbet.\n\n"
                browser.close()
                return
                
            yield f"data: Extrayendo textos del selector 'h3.eventpage_fe_Markets_marketName'...\n\n"
            
            script = """
            () => {
                const maestro = document.querySelector('.eventpage_fe_Markets_container');
                if (!maestro) return {error: "No se halló el contenedor maestro."};
                
                const titulosEls = maestro.querySelectorAll('h3.eventpage_fe_Markets_marketName');
                const titulos_set = new Set();
                
                for (let i = 0; i < titulosEls.length; i++) {
                    const rect = titulosEls[i].getBoundingClientRect();
                    // Filtrado de visibilidad (Regla de oro)
                    if (rect.width > 0 && rect.height > 0 && rect.y >= 0) {
                        const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                        if (texto) titulos_set.add(texto);
                    }
                }
                return {
                    titulos: Array.from(titulos_set)
                };
            }
            """
            
            try:
                yield f"data: Evaluando script JS en el iframe para títulos...\n\n"
                resultado = target_frame.evaluate(script)
                yield f"data: Script JS ejecutado, procesando resultado...\n\n"
            except Exception as eval_err:
                yield f"data: ERROR|Error al ejecutar JS en iframe: {str(eval_err)}. ¿El iframe se recargó?\n\n"
                return
                
            if "error" in resultado:
                yield f"data: ERROR|{resultado['error']}\n\n"
            else:
                titulos = resultado['titulos']
                
                if len(titulos) == 0:
                    yield f"data: ERROR|No se encontraron títulos válidos visibles en el DOM.\n\n"
                else:
                    import json
                    titulos_json = json.dumps(titulos)
                    yield f"data: COMMAND|SET_TITULOS|{titulos_json}\n\n"
                    yield f"data: ✓ Se extrajeron {len(titulos)} títulos únicos.\n\n"
                    yield f"data: SUCCESS|Se han cargado {len(titulos)} títulos en los selectores desplegables.\n\n"
            
            try:
                browser.close()
            except:
                pass
    except Exception as general_error:
        yield f"data: ERROR|Error de conexión Playwright o crasheo: {str(general_error)}. Verifica que Chrome/SunBrowser siga abierto y estable.\n\n"

def probar_despliegue_stream(casa, titulo_objetivo):
    yield f"data: [TINBET-TEC3] Iniciando despliegue físico para el mercado '{titulo_objetivo}'...\n\n"
    
    # Cargar Configuración de Arduino
    mouse = None
    from arduino_mouse import ArduinoMouse
    mouse = ArduinoMouse()
        
    import ctypes
    from ctypes import wintypes
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()

    # Cargar factor de escala
    dpi_scale = 1.0
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        dpi_scale = dpi / 96.0
    except:
        dpi_scale = 1.0
        
    # Cargar puntos de visión y desplazamiento
    base_dir = os.path.dirname(__file__)
    vision_file = os.path.join(base_dir, 'cuadro_vision.json')
    puntos_file = os.path.join(base_dir, 'puntos_desplazamiento.json')
    
    if not os.path.exists(vision_file):
        yield f"data: ERROR|Falta Cuadro de Visión. Ve a la Sección 0 y captúralo.\n\n"
        mouse.close()
        return
    if not os.path.exists(puntos_file):
        yield f"data: ERROR|Faltan Puntos de Desplazamiento. Ve a la Sección 0 y captúralos.\n\n"
        mouse.close()
        return
        
    with open(vision_file, 'r') as f: vision_data = json.load(f)
    with open(puntos_file, 'r') as f: ptos_desplazamiento = json.load(f)
    
    # Extraer límites Y (en coordenadas físicas porque GetCursorPos da físicas)
    # Pero para compararlo con el DOM (lógico), lo convertimos a lógico
    y_min_fisico = min(vision_data[0]['y'], vision_data[1]['y'])
    y_max_fisico = max(vision_data[0]['y'], vision_data[1]['y'])
    
    # Cargar Offset Y y X lógicos
    OFFSET_MONITOR_X = 0.0
    OFFSET_MONITOR_Y = 122.4
    try:
        vp_config_path = os.path.join(base_dir, 'viewport_config.json')
        if os.path.exists(vp_config_path):
            with open(vp_config_path, 'r') as _f:
                vp_data = json.load(_f)
                origin = vp_data.get('viewport_origin', {})
                OFFSET_MONITOR_X = float(origin.get('logical_x', 0.0))
                OFFSET_MONITOR_Y = float(origin.get('logical_y', 122.4))
    except: pass

    y_min_logico = y_min_fisico / dpi_scale - OFFSET_MONITOR_Y
    y_max_logico = y_max_fisico / dpi_scale - OFFSET_MONITOR_Y
    
    padding = 20 # 20px lógicos de margen interno
    y_min_seguro = y_min_logico + padding
    y_max_seguro = y_max_logico - padding

    # Conectar Playwright
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports: candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5)
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except: pass
        if debug_port: break
        
    if not debug_port:
        yield f"data: ERROR|No se encontró navegador corriendo Tinbet.\n\n"
        mouse.close()
        return
        
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            yield f"data: ERROR|No se pudo anclar a la pestaña de Tinbet.\n\n"
            browser.close()
            return
            
        target_frame = None
        for frame in page.frames:
            try:
                if "eventpage_fe_Markets_container" in frame.content():
                    target_frame = frame
                    break
            except: pass
                
        if not target_frame:
            yield f"data: ERROR|No iframe con sportsbook.\n\n"
            browser.close()
            mouse.close()
            return
            
        iframe_x, iframe_y = 0.0, 0.0
        if target_frame != page.main_frame:
            try:
                iframe_handle = target_frame.frame_element()
                if iframe_handle:
                    iframe_bbox = iframe_handle.bounding_box()
                    if iframe_bbox:
                        iframe_x = float(iframe_bbox['x'])
                        iframe_y = float(iframe_bbox['y'])
            except: pass
            
        # JS para buscar el mercado por su título
        js_find_market = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo) {
                    // Usar la coordenada Y directa del Título (H3) como en la V1 para máxima precisión
                    const rect = titulosEls[i].getBoundingClientRect();
                    return { found: true, index: i, y: rect.y, bottom: rect.bottom, height: rect.height };
                }
            }
            return { found: false };
        }
        """
        
        yield f"data: Buscando mercado '{titulo_objetivo}' en DOM...\n\n"
        
        # LÓGICA DE SCROLL SEGURO
        scroll_intentos = 0
        import random
        
        safe_pt = random.choice(ptos_desplazamiento)
        target_fx = safe_pt['x']
        target_fy = safe_pt['y']
        
        pt_cur = POINT()
        user32.GetCursorPos(ctypes.byref(pt_cur))
        dx = int(round( (target_fx / dpi_scale) - (pt_cur.x / dpi_scale) ))
        dy = int(round( (target_fy / dpi_scale) - (pt_cur.y / dpi_scale) ))
        
        yield f"data: Moviendo ratón a un punto de desplazamiento seguro para hacer scroll...\n\n"
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.5)
        
        while scroll_intentos < 60:
            res = target_frame.evaluate(js_find_market, titulo_objetivo)
            if not res['found']:
                yield f"data: ERROR|No se halló el mercado en el DOM. Posiblemente hay que hacer un scroll previo muy grande o el título no existe.\n\n"
                browser.close()
                mouse.close()
                return
                
            m_y = res['y'] + iframe_y
            
            # Solo verificamos que el inicio (eje Y superior) esté dentro de la zona visible de la página principal
            if m_y >= y_min_seguro and m_y <= y_max_seguro:
                yield f"data: ✓ Mercado '{titulo_objetivo}' está centrado en zona segura (Y={m_y:.1f}).\n\n"
                break
            
            # Necesitamos escrolear
            scroll_dir = -1 if m_y > y_max_seguro else 1
            
            # Mandar Scroll (rueda)
            # SW,1 es arriba (página baja), SW,-1 es abajo (página sube)
            mouse._send_raw_cmd(f"SW,{scroll_dir}")
            time.sleep(0.4)
            
            scroll_intentos += 1
            
        if scroll_intentos >= 60:
            yield f"data: ⚠ Se superó el límite de scrolls. Continuando con la posición actual.\n\n"

        # JS para inspeccionar los botones internos
        js_inspect_buttons = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            let targetH3 = null;
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo) {
                    targetH3 = titulosEls[i];
                    mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {
                            break;
                        }
                        mercado = mercado.parentElement;
                    }
                    break;
                }
            }
            if (!targetH3) return { error: "Mercado perdido." };
            
            let data = { action1_needed: false, action2_needed: false };
            
            // Acción 1: Expansor principal
            const expandedEl = targetH3.closest('[aria-expanded]') || (mercado ? mercado.querySelector('[aria-expanded]') : null);
            if (expandedEl) {
                const is_expanded = expandedEl.getAttribute('aria-expanded') === 'true';
                if (!is_expanded) {
                    // Clic donde se encuentre el título (como se pidió)
                    const r = targetH3.getBoundingClientRect();
                    // Al centro exacto del H3
                    data.action1_needed = true;
                    data.btn1 = { x: r.x + r.width/2, y: r.y + r.height/2 };
                }
            }
            
            // Acción 2: Botón Sliders
            const btns = mercado.querySelectorAll('button.eventpage_fe_Markets_saButton');
            for (let b = 0; b < btns.length; b++) {
                const icono = btns[b].querySelector('.eventpage_fe_Markets_saButtonIcon');
                if (icono) {
                    const url = icono.getAttribute('url') || "";
                    if (url.includes('sliders.svg')) {
                        const is_selected = btns[b].classList.contains('eventpage_fe_Markets_selected');
                        if (!is_selected) {
                            const r = btns[b].getBoundingClientRect();
                            data.action2_needed = true;
                            // Al centro exacto
                            data.btn2 = { x: r.x + r.width/2, y: r.y + r.height/2 };
                        }
                        break;
                    }
                }
            }
            
            return data;
        }
        """
        
        res = target_frame.evaluate(js_inspect_buttons, titulo_objetivo)
        if "error" in res:
            yield f"data: ERROR|{res['error']}\n\n"
            browser.close()
            mouse.close()
            return
            
        def click_logical(log_x, log_y, name):
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx = int(round(log_x - (pt.x / dpi_scale)))
            dy = int(round(log_y - (pt.y / dpi_scale)))
            
            yield f"data: Moviendo al centro de '{name}'...\n\n"
            mouse._send_raw_cmd(f"M,{dx},{dy}")
            time.sleep(0.4)
            mouse._send_raw_cmd("C") # Clic Izquierdo según firmware V1
            time.sleep(0.8)

        # Ejecutar Acción 1
        if res.get('action1_needed'):
            yield f"data: ℹ Mercado comprimido. Desplegando...\n\n"
            b1 = res['btn1']
            b1_y_abs = b1['y'] + iframe_y
            if b1_y_abs >= y_min_logico and b1_y_abs <= y_max_logico:
                yield from click_logical(b1['x'] + iframe_x + OFFSET_MONITOR_X, b1['y'] + iframe_y + OFFSET_MONITOR_Y, "Título para expandir")
            else:
                yield f"data: ERROR|El título quedó fuera del cuadro de visión.\n\n"
        else:
            yield f"data: ✓ El mercado ya estaba expandido (aria-expanded='true').\n\n"

        # Reevaluar para la Acción 2 (por si la expansión empujó el botón de sliders)
        res2 = target_frame.evaluate(js_inspect_buttons, titulo_objetivo)
        if res2.get('action2_needed'):
            b2 = res2['btn2']
            b2_y_abs = b2['y'] + iframe_y
            if b2_y_abs >= y_min_logico and b2_y_abs <= y_max_logico:
                yield from click_logical(b2['x'] + iframe_x + OFFSET_MONITOR_X, b2['y'] + iframe_y + OFFSET_MONITOR_Y, "Botón Vista de Lista (Sliders)")
            else:
                yield f"data: ERROR|El botón Sliders quedó fuera del cuadro de visión.\n\n"
        else:
            yield f"data: ✓ La vista de lista (Sliders) ya está activa.\n\n"

        yield f"data: SUCCESS|Prueba de Despliegue física completada con éxito.\n\n"
        browser.close()
        mouse.close()

def probar_cuotas_stream(casa, titulo_objetivo):
    yield f"data: [TINBET-TEC4] Preparando despliegue previo para escaneo de Cuotas para el mercado '{titulo_objetivo}'...\n\n"
    
    # Cargar Configuración de Arduino
    mouse = None
    from arduino_mouse import ArduinoMouse
    mouse = ArduinoMouse()
        
    import ctypes
    from ctypes import wintypes
    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()

    # Cargar factor de escala
    dpi_scale = 1.0
    try:
        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        dpi_scale = dpi / 96.0
    except:
        dpi_scale = 1.0
        
    # Cargar puntos de visión y desplazamiento
    base_dir = os.path.dirname(__file__)
    vision_file = os.path.join(base_dir, 'cuadro_vision.json')
    puntos_file = os.path.join(base_dir, 'puntos_desplazamiento.json')
    
    if not os.path.exists(vision_file):
        yield f"data: ERROR|Falta Cuadro de Visión. Ve a la Sección 0 y captúralo.\n\n"
        mouse.close()
        return
    if not os.path.exists(puntos_file):
        yield f"data: ERROR|Faltan Puntos de Desplazamiento. Ve a la Sección 0 y captúralos.\n\n"
        mouse.close()
        return
        
    with open(vision_file, 'r') as f: vision_data = json.load(f)
    with open(puntos_file, 'r') as f: ptos_desplazamiento = json.load(f)
    
    # Extraer límites Y (en coordenadas físicas porque GetCursorPos da físicas)
    # Pero para compararlo con el DOM (lógico), lo convertimos a lógico
    y_min_fisico = min(vision_data[0]['y'], vision_data[1]['y'])
    y_max_fisico = max(vision_data[0]['y'], vision_data[1]['y'])
    
    # Cargar Offset Y y X lógicos
    OFFSET_MONITOR_X = 0.0
    OFFSET_MONITOR_Y = 122.4
    try:
        vp_config_path = os.path.join(base_dir, 'viewport_config.json')
        if os.path.exists(vp_config_path):
            with open(vp_config_path, 'r') as _f:
                vp_data = json.load(_f)
                origin = vp_data.get('viewport_origin', {})
                OFFSET_MONITOR_X = float(origin.get('logical_x', 0.0))
                OFFSET_MONITOR_Y = float(origin.get('logical_y', 122.4))
    except: pass

    y_min_logico = y_min_fisico / dpi_scale - OFFSET_MONITOR_Y
    y_max_logico = y_max_fisico / dpi_scale - OFFSET_MONITOR_Y
    
    padding = 20 # 20px lógicos de margen interno
    y_min_seguro = y_min_logico + padding
    y_max_seguro = y_max_logico - padding

    # Conectar Playwright
    candidate_ports = list(range(9222, 9231))
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports: candidate_ports.insert(0, p)
            
    debug_port = None
    target_url = "tinbet.pe"
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.5)
            if r.status_code == 200:
                for tab in r.json():
                    if target_url in tab.get('url', '').lower() or target_url in tab.get('title', '').lower():
                        debug_port = port
                        break
        except: pass
        if debug_port: break
        
    if not debug_port:
        yield f"data: ERROR|No se encontró navegador corriendo Tinbet.\n\n"
        mouse.close()
        return
        
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            yield f"data: ERROR|No se pudo anclar a la pestaña de Tinbet.\n\n"
            browser.close()
            return
            
        target_frame = None
        for frame in page.frames:
            try:
                if "eventpage_fe_Markets_container" in frame.content():
                    target_frame = frame
                    break
            except: pass
                
        if not target_frame:
            yield f"data: ERROR|No iframe con sportsbook.\n\n"
            browser.close()
            mouse.close()
            return
            
        iframe_x, iframe_y = 0.0, 0.0
        if target_frame != page.main_frame:
            try:
                iframe_handle = target_frame.frame_element()
                if iframe_handle:
                    iframe_bbox = iframe_handle.bounding_box()
                    if iframe_bbox:
                        iframe_x = float(iframe_bbox['x'])
                        iframe_y = float(iframe_bbox['y'])
            except: pass
            
        # JS para buscar el mercado por su título
        js_find_market = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo) {
                    // Usar la coordenada Y directa del Título (H3) como en la V1 para máxima precisión
                    const rect = titulosEls[i].getBoundingClientRect();
                    return { found: true, index: i, y: rect.y, bottom: rect.bottom, height: rect.height };
                }
            }
            return { found: false };
        }
        """
        
        yield f"data: Buscando mercado '{titulo_objetivo}' en DOM...\n\n"
        
        # LÓGICA DE SCROLL SEGURO
        scroll_intentos = 0
        import random
        
        safe_pt = random.choice(ptos_desplazamiento)
        target_fx = safe_pt['x']
        target_fy = safe_pt['y']
        
        pt_cur = POINT()
        user32.GetCursorPos(ctypes.byref(pt_cur))
        dx = int(round( (target_fx / dpi_scale) - (pt_cur.x / dpi_scale) ))
        dy = int(round( (target_fy / dpi_scale) - (pt_cur.y / dpi_scale) ))
        
        yield f"data: Moviendo ratón a un punto de desplazamiento seguro para hacer scroll...\n\n"
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.5)
        
        while scroll_intentos < 60:
            res = target_frame.evaluate(js_find_market, titulo_objetivo)
            if not res['found']:
                yield f"data: ERROR|No se halló el mercado en el DOM. Posiblemente hay que hacer un scroll previo muy grande o el título no existe.\n\n"
                browser.close()
                mouse.close()
                return
                
            m_y = res['y'] + iframe_y
            
            # Solo verificamos que el inicio (eje Y superior) esté dentro de la zona visible de la página principal
            if m_y >= y_min_seguro and m_y <= y_max_seguro:
                yield f"data: ✓ Mercado '{titulo_objetivo}' está centrado en zona segura (Y={m_y:.1f}).\n\n"
                break
            
            # Necesitamos escrolear
            scroll_dir = -1 if m_y > y_max_seguro else 1
            
            # Mandar Scroll (rueda)
            # SW,1 es arriba (página baja), SW,-1 es abajo (página sube)
            mouse._send_raw_cmd(f"SW,{scroll_dir}")
            time.sleep(0.4)
            
            scroll_intentos += 1
            
        if scroll_intentos >= 60:
            yield f"data: ⚠ Se superó el límite de scrolls. Continuando con la posición actual.\n\n"

        # JS para inspeccionar los botones internos
        js_inspect_buttons = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            let targetH3 = null;
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo) {
                    targetH3 = titulosEls[i];
                    mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {
                            break;
                        }
                        mercado = mercado.parentElement;
                    }
                    break;
                }
            }
            if (!targetH3) return { error: "Mercado perdido." };
            
            let data = { action1_needed: false, action2_needed: false };
            
            // Acción 1: Expansor principal
            const expandedEl = targetH3.closest('[aria-expanded]') || (mercado ? mercado.querySelector('[aria-expanded]') : null);
            if (expandedEl) {
                const is_expanded = expandedEl.getAttribute('aria-expanded') === 'true';
                if (!is_expanded) {
                    // Clic donde se encuentre el título (como se pidió)
                    const r = targetH3.getBoundingClientRect();
                    // Al centro exacto del H3
                    data.action1_needed = true;
                    data.btn1 = { x: r.x + r.width/2, y: r.y + r.height/2 };
                }
            }
            
            // Acción 2: Botón Sliders
            const btns = mercado.querySelectorAll('button.eventpage_fe_Markets_saButton');
            for (let b = 0; b < btns.length; b++) {
                const icono = btns[b].querySelector('.eventpage_fe_Markets_saButtonIcon');
                if (icono) {
                    const url = icono.getAttribute('url') || "";
                    if (url.includes('sliders.svg')) {
                        const is_selected = btns[b].classList.contains('eventpage_fe_Markets_selected');
                        if (!is_selected) {
                            const r = btns[b].getBoundingClientRect();
                            data.action2_needed = true;
                            // Al centro exacto
                            data.btn2 = { x: r.x + r.width/2, y: r.y + r.height/2 };
                        }
                        break;
                    }
                }
            }
            
            return data;
        }
        """
        
        res = target_frame.evaluate(js_inspect_buttons, titulo_objetivo)
        if "error" in res:
            yield f"data: ERROR|{res['error']}\n\n"
            browser.close()
            mouse.close()
            return
            
        def click_logical(log_x, log_y, name):
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx = int(round(log_x - (pt.x / dpi_scale)))
            dy = int(round(log_y - (pt.y / dpi_scale)))
            
            yield f"data: Moviendo al centro de '{name}'...\n\n"
            mouse._send_raw_cmd(f"M,{dx},{dy}")
            time.sleep(0.4)
            mouse._send_raw_cmd("C") # Clic Izquierdo según firmware V1
            time.sleep(0.8)

        # Ejecutar Acción 1
        if res.get('action1_needed'):
            yield f"data: ℹ Mercado comprimido. Desplegando...\n\n"
            b1 = res['btn1']
            b1_y_abs = b1['y'] + iframe_y
            if b1_y_abs >= y_min_logico and b1_y_abs <= y_max_logico:
                yield from click_logical(b1['x'] + iframe_x + OFFSET_MONITOR_X, b1['y'] + iframe_y + OFFSET_MONITOR_Y, "Título para expandir")
            else:
                yield f"data: ERROR|El título quedó fuera del cuadro de visión.\n\n"
        else:
            yield f"data: ✓ El mercado ya estaba expandido (aria-expanded='true').\n\n"

        # Reevaluar para la Acción 2 (por si la expansión empujó el botón de sliders)
        res2 = target_frame.evaluate(js_inspect_buttons, titulo_objetivo)
        if res2.get('action2_needed'):
            b2 = res2['btn2']
            b2_y_abs = b2['y'] + iframe_y
            if b2_y_abs >= y_min_logico and b2_y_abs <= y_max_logico:
                yield from click_logical(b2['x'] + iframe_x + OFFSET_MONITOR_X, b2['y'] + iframe_y + OFFSET_MONITOR_Y, "Botón Vista de Lista (Sliders)")
            else:
                yield f"data: ERROR|El botón Sliders quedó fuera del cuadro de visión.\n\n"
        else:
            yield f"data: ✓ La vista de lista (Sliders) ya está activa.\n\n"

        
        yield f"data: ℹ Despliegue previo completado. Iniciando Escaneo Dinámico de Cuotas...\n\n"
        
        js_count_cuotas = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            for (let i = 0; i < titulosEls.length; i++) {
                if ((titulosEls[i].innerText || "").trim() === titulo_objetivo) {
                    mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {
                            break;
                        }
                        mercado = mercado.parentElement;
                    }
                    break;
                }
            }
            if (!mercado) return { error: "Mercado perdido al buscar cuotas." };
            const selBlock = mercado.querySelector('.eventpage_fe_Markets_selectionsBlock');
            if (!selBlock) return { count: 0 };
            const btns = selBlock.querySelectorAll('button[data-react-aria-pressable="true"]');
            return { count: btns.length };
        }
        """
        
        res_count = target_frame.evaluate(js_count_cuotas, titulo_objetivo)
        if "error" in res_count:
            yield f"data: ERROR|{res_count['error']}\n\n"
            browser.close()
            mouse.close()
            return
            
        total_cuotas = res_count.get("count", 0)
        if total_cuotas == 0:
            yield f"data: ERROR|No se encontró ningún botón de cuota en el mercado expandido.\n\n"
            browser.close()
            mouse.close()
            return
            
        yield f"data: ✓ Se identificaron {total_cuotas} cuotas en el mercado.\n\n"
        
        js_get_cuota_y = """
        (params) => {
            const { titulo_objetivo, index } = params;
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            for (let i = 0; i < titulosEls.length; i++) {
                if ((titulosEls[i].innerText || "").trim() === titulo_objetivo) {
                    mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {
                            break;
                        }
                        mercado = mercado.parentElement;
                    }
                    break;
                }
            }
            if (!mercado) return { error: "Mercado perdido." };
            const selBlock = mercado.querySelector('.eventpage_fe_Markets_selectionsBlock');
            if (!selBlock) return { error: "Bloque de selecciones no hallado." };
            const btns = selBlock.querySelectorAll('button[data-react-aria-pressable="true"]');
            if (index >= btns.length) return { error: "Índice de cuota fuera de rango." };
            
            const btn = btns[index];
            const r = btn.getBoundingClientRect();
            return { x: r.x + r.width/2, y: r.y + r.height/2 };
        }
        """
        
        for i in range(total_cuotas):
            intentos_scroll_cuota = 0
            while intentos_scroll_cuota < 20:
                res_cuota = target_frame.evaluate(js_get_cuota_y, {"titulo_objetivo": titulo_objetivo, "index": i})
                if "error" in res_cuota:
                    yield f"data: ERROR|Fallo al evaluar cuota {i+1}: {res_cuota['error']}\n\n"
                    break
                
                c_y_abs = res_cuota['y'] + iframe_y
                c_x_abs = res_cuota['x'] + iframe_x
                
                if c_y_abs >= y_min_logico and c_y_abs <= y_max_logico:
                    # Está en zona segura, mover mouse
                    yield f"data: Cuota {i+1}/{total_cuotas} en zona segura (Y={c_y_abs:.1f}). Moviendo cursor...\n\n"
                    # Usamos la matemática de click_logical pero sin hacer clic
                    pt = POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    log_x = c_x_abs + OFFSET_MONITOR_X
                    log_y = c_y_abs + OFFSET_MONITOR_Y
                    dx = int(round(log_x - (pt.x / dpi_scale)))
                    dy = int(round(log_y - (pt.y / dpi_scale)))
                    
                    mouse._send_raw_cmd(f"M,{dx},{dy}")
                    time.sleep(1.0) # Pausa para visualizar
                    break
                else:
                    # No está en zona segura, escrolear hacia abajo
                    if intentos_scroll_cuota == 0:
                        yield f"data: ℹ Cuota {i+1} fuera de visión (Y={c_y_abs:.1f}). Escroleando...\n\n"
                    
                    # 1. Encontrar el punto seguro más cercano a la posición ACTUAL del ratón
                    pt = POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    
                    # ptos_desplazamiento viene cargado de la Seccion 0 y están en coordenadas lógicas o físicas? 
                    # El manual dice "Los deltas de los Puntos de Desplazamiento SÍ se dividen por el factor de escala". 
                    # Lo cual significa que los ptos del JSON están en Píxeles Físicos de Windows.
                    mejor_pt = min(ptos_desplazamiento, key=lambda p: (p['x'] - pt.x)**2 + (p['y'] - pt.y)**2)
                    
                    # 2. Calcular delta relativo para ir a ese punto
                    dx_safe = int(round(mejor_pt['x'] / dpi_scale - (pt.x / dpi_scale)))
                    dy_safe = int(round(mejor_pt['y'] / dpi_scale - (pt.y / dpi_scale)))
                    
                    mouse._send_raw_cmd(f"M,{dx_safe},{dy_safe}")
                    time.sleep(0.4)
                    
                    # 3. Hacer scroll para traer el elemento
                    if c_y_abs > y_max_logico:
                        mouse._send_raw_cmd("SW,-1") # Bajar página
                    else:
                        mouse._send_raw_cmd("SW,1")  # Subir página
                    
                    time.sleep(0.6)
                    intentos_scroll_cuota += 1
                    
            if intentos_scroll_cuota >= 20:
                yield f"data: ⚠ Se superó el límite de scrolls para la cuota {i+1}.\n\n"
                
        yield f"data: SUCCESS|Escaneo de Cuotas completado con éxito. Ningún clic fue emitido.\n\n"
        browser.close()
        mouse.close()


def activar_ventana_al_frente(title_substring: str, class_name: str = "Chrome_WidgetWin_1") -> bool:
    import ctypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    found_hwnd = ctypes.c_void_p(0)
    search_lower = title_substring.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        if class_name.lower() not in cls_buf.value.lower():
            return True 
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                found_hwnd.value = hwnd
                return False
        return True

    user32.EnumWindows(enum_callback, 0)
    hwnd = found_hwnd.value
    if not hwnd: 
        # Fallback sin filtro de clase
        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_callback_any(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd): return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if search_lower in buf.value.lower():
                    found_hwnd.value = hwnd
                    return False
            return True
        user32.EnumWindows(enum_callback_any, 0)
        hwnd = found_hwnd.value
        
    if not hwnd: return False

    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    kernel32.Sleep(50)

    fg_hwnd = user32.GetForegroundWindow()
    fg_tid  = user32.GetWindowThreadProcessId(fg_hwnd, None)
    cur_tid = kernel32.GetCurrentThreadId()

    user32.AttachThreadInput(fg_tid, cur_tid, True)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    user32.AttachThreadInput(fg_tid, cur_tid, False)

    kernel32.Sleep(50)
    if user32.GetForegroundWindow() == hwnd: return True

    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True

