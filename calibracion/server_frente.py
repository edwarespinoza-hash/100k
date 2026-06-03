import requests
from flask import Flask, request, jsonify, Response
import ctypes
import time
import sys
import os
import json
import pyautogui

# Asegurar que Python pueda importar de la carpeta Arduino
base_dir = os.path.dirname(os.path.abspath(__file__))
arduino_path = os.path.join(base_dir, "..", "Arduino")
if arduino_path not in sys.path:
    sys.path.append(arduino_path)

# ── Windows API para activar ventana a nivel OS ───────────────────────
user32   = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def get_dpi_scale() -> float:
    """Detecta el factor de escala DPI del monitor principal.
    En un monitor al 125% devuelve 1.25.
    Permite corregir el delta del Arduino para que aterrice exactamente.
    """
    try:
        # SetProcessDPIAware para que GetDpiForSystem sea fiel
        user32.SetProcessDPIAware()
        dpi = user32.GetDpiForSystem()
        return dpi / 96.0  # 96 DPI = 100%
    except Exception:
        return 1.0  # fallback seguro: sin corrección

_CHROME_CLASS = "Chrome_WidgetWin_1"

def _find_tab_in_all_chrome_ports(url: str, extra_port: str = None):
    """Busca una pestaña que coincida con 'url' en TODOS los procesos Chrome/SunBrowser
    que tengan un debug port activo (no solo el de AdsPower).
    Devuelve (puerto, tab_dict) o (None, None) si no encuentra.
    """
    from urllib.parse import urlparse

    # Normalizar URL de búsqueda
    clean_url = url.lower()
    if "://" in clean_url:
        clean_url = clean_url.split("://", 1)[1]
    if clean_url.startswith("www."):
        clean_url = clean_url[4:]
    domain_part = clean_url.split('/')[0]  # solo el dominio sin path

    # Puertos comunes de debug de Chrome / AdsPower / Brave
    candidate_ports = list(range(9222, 9231))  # 9222-9230
    candidate_ports += list(range(9232, 9260))  # rangos extra
    candidate_ports += [50000, 50001, 50002, 50003, 50004, 50005]
    if extra_port:
        try:
            candidate_ports.insert(0, int(extra_port))
        except Exception:
            pass

    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.4)
            if r.status_code != 200:
                continue
            tabs = r.json()
            for tab in tabs:
                tab_url = tab.get('url', '').lower()
                if not tab_url:
                    continue
                t = tab_url
                if "://" in t:
                    t = t.split("://", 1)[1]
                if t.startswith("www."):
                    t = t[4:]
                # Coincidencia: el dominio buscado está en el inicio del dominio de la pestaña
                if domain_part in t or t.startswith(domain_part):
                    print(f"[DEBUG] ✓ Tab encontrada en port {port}: '{tab.get('title')}' ({tab_url})")
                    return str(port), tab
        except Exception:
            continue
    return None, None


def _activate_os_window_by_class(title_substring: str, class_name: str = _CHROME_CLASS) -> bool:
    """Busca una ventana del SO y la trae al frente forzosamente"""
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

def _activate_any_window(title_substring: str) -> bool:
    """Fallback: busca CUALQUIER ventana visible"""
    found_hwnd = ctypes.c_void_p(0)
    search_lower = title_substring.lower()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd): return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if search_lower in buf.value.lower():
                cls_buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls_buf, 256)
                cls = cls_buf.value.lower()
                if "notepad" in cls or "edit" in cls: return True
                found_hwnd.value = hwnd
                return False
        return True

    user32.EnumWindows(enum_callback, 0)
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

    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    return True


def registrar_ultimo_error(contexto: str, err: Exception):
    import traceback
    from datetime import datetime
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        log_path = os.path.join(base_dir, "ultimo_error_mapeo.txt")
        tb = traceback.format_exc()
        
        with open(log_path, "w", encoding="utf-8") as f:
            f.write(f"=== ERROR DETECTADO EN PANEL DE CALIBRACIÓN ===\n")
            f.write(f"Fecha/Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Contexto: {contexto}\n")
            f.write(f"Tipo de Excepción: {err.__class__.__name__}\n")
            f.write(f"Mensaje del Error: {str(err)}\n")
            f.write(f"-----------------------------------------------\n")
            f.write(f"Traceback Completo (Pila de llamadas):\n")
            f.write(tb)
            f.write(f"===============================================\n")
        print(f"[ERROR-REGISTRADO] Guardado en '{log_path}' con éxito.")
    except Exception as log_err:
        print(f"Error crítico al intentar guardar log de errores en disco: {log_err}")


app = Flask(__name__)

# ── Variable global: URL capturada por el botón Capturar ────────────────────
# Se actualiza vía POST /set_url desde el frontend.
# Todos los endpoints la usan cuando el payload no trae 'url'.
url_capturada = ''

@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response

@app.route('/set_url', methods=['POST', 'OPTIONS'])
def set_url():
    """Guarda la URL capturada globalmente para que todos los endpoints la usen."""
    global url_capturada
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json or {}
    url_capturada = data.get('url', '').strip()
    print(f"[SET_URL] url_capturada = '{url_capturada}'")
    return jsonify({"status": "ok", "url_capturada": url_capturada})

@app.route('/get_url', methods=['GET'])
def get_url():
    """Devuelve la URL capturada actualmente."""
    return jsonify({"url_capturada": url_capturada})

@app.route('/bring_to_front', methods=['POST', 'OPTIONS'])
def bring_to_front():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    global url_capturada
    data = request.json or {}
    debug_port = data.get('debug_port')
    # Usar url del payload; si no viene, usar la global url_capturada
    url = (data.get('url') or url_capturada).strip()
    casa = data.get('casa', '').strip()
    print(f"[BTF] url efectiva='{url}' | casa='{casa}'")

    # ── CASO 1: hay URL → buscar SOLO por URL, sin fallback a la casa ──
    if url:
        print(f"[BTF] Modo URL: buscando '{url}'")

        # Normalizar: quitar protocolo y www.
        clean_search = url.lower()
        if "://" in clean_search:
            clean_search = clean_search.split("://", 1)[1]
        if clean_search.startswith("www."):
            clean_search = clean_search[4:]
        domain_search = clean_search.split('/')[0]  # solo el dominio

        # Buscar la pestaña en cualquier browser con debug port
        found_port_extra, found_tab_extra = _find_tab_in_all_chrome_ports(url, debug_port)

        found_title = None
        if found_tab_extra:
            found_title = found_tab_extra.get('title', '')
            found_port = found_port_extra
            found_tab_id = found_tab_extra.get('id')
            print(f"[BTF] Tab encontrada: '{found_title}' en port {found_port}")
            # Activar la pestaña por CDP
            try:
                requests.get(f'http://127.0.0.1:{found_port}/json/activate/{found_tab_id}', timeout=2)
            except Exception as e:
                print(f"[BTF] Error activando tab CDP: {e}")

        # Traer ventana OS al frente: primero por título real, luego por dominio
        brought = False
        if found_title:
            brought = _activate_os_window_by_class(found_title)
            if not brought:
                brought = _activate_any_window(found_title)
        if not brought:
            brought = _activate_os_window_by_class(domain_search)
        if not brought:
            brought = _activate_any_window(domain_search)

        if brought:
            return jsonify({"status": "success", "message": f"Ventana de '{url}' traída al frente."})
        else:
            return jsonify({"status": "not_found", "message": f"No se encontró ventana con '{url}'."}), 404

    # ── CASO 2: no hay URL → buscar por nombre de la casa ───────────────
    print(f"[BTF] Modo Casa: buscando '{casa}'")
    brought = False

    if debug_port:
        try:
            resp = requests.get(f'http://127.0.0.1:{debug_port}/json', timeout=2)
            if resp.status_code == 200:
                for tab in resp.json():
                    if casa.lower() in tab.get('url', '').lower():
                        requests.get(f'http://127.0.0.1:{debug_port}/json/activate/{tab["id"]}', timeout=2)
                        break
        except Exception as e:
            print(f"[BTF] Error CDP casa: {e}")

    if casa and _activate_os_window_by_class(casa):
        brought = True
    elif _activate_os_window_by_class("SunBrowser"):
        brought = True
    elif casa and _activate_any_window(casa):
        brought = True

    if brought:
        return jsonify({"status": "success", "message": "Navegador traído al frente."})
    else:
        return jsonify({"status": "not_found", "message": "No se encontró la ventana del navegador."}), 404


@app.route('/get_sections', methods=['POST', 'OPTIONS'])
def get_sections():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    global url_capturada
    data = request.json or {}
    debug_port = data.get('debug_port')
    # Usar url del payload; si no viene, usar la global url_capturada
    url = (data.get('url') or url_capturada).strip()
    casa = data.get('casa', '')
    print(f"[GET_SECTIONS] url efectiva='{url}' | debug_port='{debug_port}'")

    if not debug_port and not url:
        return jsonify({"status": "error", "message": "Se necesita debug_port o url para conectar al navegador"}), 400

    sections = []
    try:
        # Si no hay debug_port pero hay url: auto-detectar el browser escaneando ports
        if not debug_port and url:
            found_port, _ = _find_tab_in_all_chrome_ports(url)
            if found_port:
                debug_port = found_port
                print(f"[GET_SECTIONS] debug_port auto-detectado: {debug_port}")
            else:
                return jsonify({"status": "error", "message": f"No se encontró ninguna ventana de browser con la URL '{url}'"}), 404

        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
            context = browser.contexts[0]
            target_page = None

            # Buscar SOLO por URL, nunca por nombre de casa
            for page in context.pages:
                if url and url.lower() in page.url.lower():
                    target_page = page
                    break

            # Segunda pasada: coincidencia por dominio
            if not target_page and url:
                clean = url.lower()
                if '://' in clean:
                    clean = clean.split('://')[1]
                clean = clean.lstrip('www.').split('/')[0]
                for page in context.pages:
                    if clean in page.url.lower():
                        target_page = page
                        break
            
            if target_page:
                # Extraemos el texto o title del h3 para cada sección expandida
                # Evaluamos en TODOS los frames de la pestaña (resuelve el iframe de Tinbet)
                js = "Array.from(document.querySelectorAll('h3.eventpage_fe_Markets_marketName')).map(e => (e.innerText || e.title).trim()).filter(t => t)"
                
                raw_sections = []
                for frame in target_page.frames:
                    try:
                        res = frame.evaluate(js)
                        if res:
                            raw_sections.extend(res)
                    except Exception:
                        pass
                
                # Remover duplicados manteniendo el orden original
                seen = set()
                for s in raw_sections:
                    if s and s not in seen:
                        seen.add(s)
                        sections.append(s)
            else:
                return jsonify({"status": "error", "message": "Pestaña objetivo no encontrada en el navegador"}), 404
            
            browser.close()
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error conectando vía CDP: {str(e)}"}), 500

    return jsonify({"status": "success", "sections": sections})

@app.route('/capture_viewport_origin', methods=['POST', 'OPTIONS'])
def capture_viewport_origin():
    """
    Captura la esquina superior izquierda del viewport del navegador.
    Monitorea el cursor en tiempo real y realiza la captura automáticamente
    cuando detecta que permanece inmóvil por 3 segundos seguidos.
    Guarda el resultado en tinbet/viewport_config.json para que test_mapping lo use.
    """
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()

    def generate():
        yield "data: ⚠ Mueve el cursor a la ESQUINA SUPERIOR IZQUIERDA del viewport del navegador y déjalo inmóvil por 3 segundos...\n\n"
        
        last_x, last_y = None, None
        still_duration = 0.0
        tolerance = 2  # Tolerancia en píxeles para absorber micro-vibraciones de la mano/pad
        check_interval = 0.1  # Comprobación cada 100ms
        max_duration = 40.0  # Límite de 40 segundos para evitar bucles infinitos
        elapsed = 0.0
        
        last_reported_sec = -1
        
        while still_duration < 3.0 and elapsed < max_duration:
            time.sleep(check_interval)
            elapsed += check_interval
            
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            cx, cy = pt.x, pt.y
            
            if last_x is None or last_y is None:
                last_x, last_y = cx, cy
                still_duration = 0.0
                yield f"data: Coordenada inicial detectada: ({cx}, {cy}). Mantén el mouse inmóvil...\n\n"
            else:
                if abs(cx - last_x) <= tolerance and abs(cy - last_y) <= tolerance:
                    still_duration += check_interval
                else:
                    if still_duration > 0.4:
                        yield f"data: ⚠ Movimiento detectado. Reiniciando conteo...\n\n"
                    last_x, last_y = cx, cy
                    still_duration = 0.0
            
            # Notificar progreso al segundo entero
            current_sec = int(still_duration)
            if current_sec > last_reported_sec and current_sec > 0:
                yield f"data: Detectando reposo... {current_sec}s / 3s\n\n"
                last_reported_sec = current_sec
                
        if elapsed >= max_duration:
            yield "data: ERROR|Tiempo límite de 40s excedido sin lograr mantener el mouse inmóvil.\n\n"
            return
            
        phys_x, phys_y = last_x, last_y
        
        # Derivar dpi_scale para calcular el offset lógico
        dpi_scale = get_dpi_scale()
        logical_x = round(phys_x / dpi_scale, 2)
        logical_y = round(phys_y / dpi_scale, 2)
        
        yield f"data: ✓ Esquina capturada — Física: ({phys_x}, {phys_y}) | Lógica (÷{dpi_scale}): ({logical_x}, {logical_y})\n\n"
        
        # Guardar en un archivo de configuración por casa/deporte
        try:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            if casa and deporte:
                config_dir = os.path.join(base_dir, casa, deporte)
            else:
                config_dir = base_dir
            os.makedirs(config_dir, exist_ok=True)
            config_path = os.path.join(config_dir, 'viewport_config.json')
            
            config = {
                "viewport_origin": {
                    "physical_x": phys_x,
                    "physical_y": phys_y,
                    "logical_x": logical_x,
                    "logical_y": logical_y,
                    "dpi_scale": dpi_scale
                }
            }
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            
            yield f"data: SUCCESS|Offset guardado en '{config_path}'. Usa estos valores como OFFSET_MONITOR: X={logical_x}, Y={logical_y}\n\n"
        except Exception as e:
            yield f"data: ERROR|No se pudo guardar la configuración: {e}\n\n"

    return Response(generate(), mimetype='text/plain')


@app.route('/capture_mouse', methods=['POST', 'OPTIONS'])
def capture_mouse():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()
    num_points = data.get('puntos', 5)

    if not casa or not deporte:
        return jsonify({"status": "error", "message": "Casa o Deporte ausente"}), 400

    def generate():
        try:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            save_dir = os.path.join(base_dir, casa, deporte)
            os.makedirs(save_dir, exist_ok=True)
            
            yield f"data: Iniciando captura de {num_points} puntos para {casa.upper()} - {deporte.upper()}...\n\n"
            yield f"data: Mueve el ratón al punto 1 y déjalo inmóvil durante 3 segundos.\n\n"
            
            def _get_pos():
                """Lee posicion FISICA del cursor — igual que tinbet.py"""
                _pt = POINT()
                user32.GetCursorPos(ctypes.byref(_pt))
                return _pt.x, _pt.y

            points = []
            last_x, last_y = _get_pos()
            stationary_time = 0.0
            
            while len(points) < num_points:
                time.sleep(0.1)
                cx, cy = _get_pos()
                if cx == last_x and cy == last_y:
                    stationary_time += 0.1
                    if stationary_time >= 3.0:
                        points.append({"x": cx, "y": cy})
                        yield f"data: \u00a1Punto {len(points)} capturado exitosamente! ({cx}, {cy})\n\n"
                        
                        if len(points) >= num_points:
                            break
                            
                        yield f"data: Faltan {num_points - len(points)} puntos. Mueve el rat\u00f3n al siguiente punto...\n\n"
                        
                        # Esperar a que el usuario mueva el mouse antes de reiniciar
                        while True:
                            time.sleep(0.1)
                            nx, ny = _get_pos()
                            if nx != cx or ny != cy:
                                break
                        
                        last_x, last_y = _get_pos()
                        stationary_time = 0.0
                else:
                    last_x, last_y = cx, cy
                    stationary_time = 0.0

            # Guardar archivo JSON
            file_path = os.path.join(save_dir, "puntos_desplazamiento.json")
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(points, f, indent=4)
                
            yield f"data: SUCCESS|{file_path}\n\n"
        except Exception as e:
            yield f"data: ERROR|{str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')


@app.route('/test_mouse', methods=['POST', 'OPTIONS'])
def test_mouse():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()

    if not casa or not deporte:
        return jsonify({"status": "error", "message": "Casa o Deporte ausente"}), 400

    def generate():
        try:
            # Importado aquí para no fallar si no existe
            from arduino_mouse import ArduinoMouse
            
            base_dir = os.path.dirname(os.path.abspath(__file__))
            file_path = os.path.join(base_dir, casa, deporte, "puntos_desplazamiento.json")
            
            if not os.path.exists(file_path):
                yield f"data: ERROR|No existe el archivo de calibración para {casa.upper()} - {deporte.upper()}. Usa 'Capturar punto de desplazamiento' primero.\n\n"
                return
                
            with open(file_path, 'r', encoding='utf-8') as f:
                puntos = json.load(f)
                
            if not puntos or len(puntos) != 5:
                yield f"data: ERROR|El archivo de puntos debe contener exactamente 5 puntos.\n\n"
                return

            yield f"data: Conectando al hardware Arduino Mouse...\n\n"
            
            # Detectar DPI para corregir delta antes de enviarlo al Arduino
            dpi_scale = get_dpi_scale()
            yield f"data: Escala DPI detectada: {dpi_scale:.2f}x ({int(dpi_scale*100)}%)\n\n"
            
            try:
                with ArduinoMouse() as mouse:
                    yield f"data: Arduino conectado exitosamente.\n\n"
                    
                    # Ejecutar recorrido — delta FISICO calculado justo antes de cada movimiento
                    for i, p in enumerate(puntos):
                        tx, ty = int(p["x"]), int(p["y"])
                        
                        # 1. Leer posicion FISICA del cursor
                        pt_cur = POINT()
                        user32.GetCursorPos(ctypes.byref(pt_cur))
                        cx, cy = pt_cur.x, pt_cur.y
                        
                        # 2. Calcular delta y dividir por dpi_scale para corregir el escalado por 1.25
                        dx = int(round((tx - cx) / dpi_scale))
                        dy = int(round((ty - cy) / dpi_scale))
                        
                        yield f"data: Movimiento {i+1}/5 \u2192 desde ({cx}, {cy}) hacia ({tx}, {ty}) | delta_log ({tx-cx:+d}, {ty-cy:+d}) \u2192 delta_HID ({dx:+d}, {dy:+d})\n\n"
                        
                        # 3. Enviar delta al Arduino
                        cmd = f"M,{dx},{dy}"
                        if not mouse._send_raw_cmd(cmd):
                            yield f"data: ERROR|El hardware Arduino no confirm\u00f3 el movimiento {i+1}.\n\n"
                            return
                        
                        # 4. Pausa
                        time.sleep(1.0)
                        
                        # 5. VERIFICACION post-movimiento
                        pt_after = POINT()
                        user32.GetCursorPos(ctypes.byref(pt_after))
                        ax, ay = pt_after.x, pt_after.y
                        err_x = ax - tx
                        err_y = ay - ty
                        if abs(err_x) <= 5 and abs(err_y) <= 5:
                            yield f"data: \u2713 Verificaci\u00f3n {i+1}: cursor en ({ax}, {ay}) \u2014 OK (error \u22645px)\n\n"
                        else:
                            yield f"data: \u26a0 Verificaci\u00f3n {i+1}: cursor en ({ax}, {ay}) | error ({err_x:+d}, {err_y:+d})\n\n"
                        
                    yield f"data: SUCCESS|La prueba de movimientos del rat\u00f3n fue completada con \u00e9xito.\n\n"
            except Exception as hardware_error:
                error_msg = str(hardware_error)
                if "PermissionError" in error_msg or "Access is denied" in error_msg or "denegado" in error_msg:
                    error_msg = "Puerto serial ocupado o denegado (¿otra instancia del bot o del panel está abierta?)"
                yield f"data: ERROR|Fallo al conectar con hardware Arduino: {error_msg}\n\n"
        except ImportError:
            yield f"data: ERROR|No se pudo importar ArduinoMouse desde la carpeta Arduino.\n\n"
        except Exception as e:
            yield f"data: ERROR|{str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')


@app.route('/get_markets', methods=['GET', 'OPTIONS'])
def get_markets():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    try:
        file_path = os.path.join(base_dir, "mercados_importantes.json")
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return jsonify({"status": "success", "markets": data.get("mercados", [])})
        else:
            return jsonify({"status": "error", "message": "Archivo mercados_importantes.json no encontrado"}), 404
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/save_mapping', methods=['POST', 'OPTIONS'])
def save_mapping():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()
    mercado = data.get('mercado')
    seccion = data.get('seccion')

    if not casa or not deporte or not mercado or not seccion:
        return jsonify({"status": "error", "message": "Faltan parámetros obligatorios"}), 400

    try:
        save_dir = os.path.join(base_dir, casa, deporte)
        os.makedirs(save_dir, exist_ok=True)
        file_path = os.path.join(save_dir, "calibracion_mercados.json")

        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                mapping_data = json.load(f)
        else:
            mapping_data = {"mappings": {}}

        mapping_data["mappings"][mercado] = seccion

        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(mapping_data, f, indent=4, ensure_ascii=False)

        return jsonify({
            "status": "success", 
            "message": f"Mapeo guardado: '{mercado}' -> '{seccion}'",
            "filepath": file_path
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route('/get_mappings', methods=['GET', 'OPTIONS'])
def get_mappings():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    casa = request.args.get('casa', '').lower()
    deporte = request.args.get('deporte', '').lower()
    if not casa or not deporte:
        return jsonify({"status": "error", "message": "Faltan parámetros obligatorios (casa, deporte)"}), 400
    try:
        file_path = os.path.join(base_dir, casa, deporte, "calibracion_mercados.json")
        mapping_data = {}
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                mapping_data = json.load(f).get("mappings", {})
                
        # Buscar reglas existentes
        reglas_dir = os.path.join(base_dir, casa, deporte, "reglas")
        reglas_existentes = []
        if os.path.exists(reglas_dir):
            for file in os.listdir(reglas_dir):
                if file.endswith('.py'):
                    reglas_existentes.append(file[:-3])
                    
        return jsonify({
            "status": "success", 
            "mappings": mapping_data,
            "rules": reglas_existentes
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
import importlib.util



@app.route('/set_mercado', methods=['POST', 'OPTIONS'])
def set_mercado():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    mercado = data.get('mercado', '')
    
    try:
        with open(os.path.join(base_dir, 'mercado_activo.txt'), 'w', encoding='utf-8') as f:
            f.write(mercado)
        return jsonify({"status": "success", "message": "Mercado guardado"}), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500





@app.route('/test_mapping', methods=['POST', 'OPTIONS'])
def test_mapping():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()
    mercado = data.get('mercado', '')
    debug_port = data.get('debug_port')
    url = (data.get('url') or url_capturada).strip()

    if not casa or not deporte or not mercado:
        return jsonify({"status": "error", "message": "Faltan parámetros obligatorios"}), 400

    def generate():
        nonlocal debug_port
        try:
            yield f"data: [PRUEBA 2] Iniciando prueba de mapeo para Mercado: '{mercado}' en {casa.upper()} - {deporte.upper()}...\n\n"
            
            # 1. Leer mapping
            base_dir = os.path.dirname(os.path.abspath(__file__))
            mapping_file = os.path.join(base_dir, casa, deporte, "calibracion_mercados.json")
            if not os.path.exists(mapping_file):
                yield f"data: ERROR|No se ha creado ningún enlace (calibracion_mercados.json) para {casa.upper()} - {deporte.upper()}.\n\n"
                return
                
            with open(mapping_file, 'r', encoding='utf-8') as f:
                mapping_data = json.load(f)
            
            mappings = mapping_data.get("mappings", {})
            seccion_name = mappings.get(mercado)
            if not seccion_name:
                yield f"data: ERROR|El mercado '{mercado}' no tiene una sección enlazada. Configura el enlace primero.\n\n"
                return
                
            yield f"data: Mercado enlazado con la Sección: '{seccion_name}'. Buscando calibración del Paso 1...\n\n"
            
            # 2. Leer puntos desplazamiento
            puntos_file = os.path.join(base_dir, casa, deporte, "puntos_desplazamiento.json")
            if not os.path.exists(puntos_file):
                yield f"data: ERROR|No existe el archivo de puntos de desplazamiento (puntos_desplazamiento.json). Realice el Paso 1 primero.\n\n"
                return
                
            with open(puntos_file, 'r', encoding='utf-8') as f:
                puntos = json.load(f)
                
            if not puntos or len(puntos) < 5:
                yield f"data: ERROR|El archivo de puntos debe contener al menos 5 puntos calibrados.\n\n"
                return
                
            yield f"data: Calibración del Paso 1 cargada. Trayendo navegador al frente...\n\n"
            
            # 3. Traer al frente
            try:
                btf_payload = {"casa": casa, "url": url, "debug_port": debug_port}
                requests.post("http://127.0.0.1:5174/bring_to_front", json=btf_payload, timeout=5)
                yield f"data: Navegador traído al frente.\n\n"
            except Exception as e:
                yield f"data: Aviso: No se pudo verificar la activación de ventana: {str(e)}\n\n"

            time.sleep(0.5)

            # 4. Conectar sobre CDP y buscar el contenedor de la sección
            yield f"data: Conectando a AdsPower vía CDP para localizar la sección...\n\n"
            
            from playwright.sync_api import sync_playwright
            found_bbox = None
            target_frame = None

            # Si no hay debug_port pero hay url, buscarlo
            if not debug_port and url:
                found_port, _ = _find_tab_in_all_chrome_ports(url)
                if found_port:
                    debug_port = found_port
                    yield f"data: Puerto debug auto-detectado: {debug_port}\n\n"
                else:
                    yield f"data: ERROR|No se encontró ventana con la URL '{url}'.\n\n"
                    return
            
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
                context = browser.contexts[0]
                target_page = None
                
                # Intentamos primero coincidencia precisa con la URL si está disponible
                if url:
                    clean_url = url.lower()
                    if "://" in clean_url:
                        clean_url = clean_url.split("://", 1)[1]
                    if clean_url.startswith("www."):
                        clean_url = clean_url[4:]
                    
                    for page in context.pages:
                        page_url = page.url.lower()
                        if not page_url:
                            continue
                        if "://" in page_url:
                            page_url = page_url.split("://", 1)[1]
                        if page_url.startswith("www."):
                            page_url = page_url[4:]
                        
                        if clean_url in page_url or page_url in clean_url:
                            target_page = page
                            break
                
                # Fallback a casa si no se encontró con la URL
                if not target_page:
                    for page in context.pages:
                        if casa.lower() in page.url.lower():
                            target_page = page
                            break
                        
                if not target_page:
                    yield f"data: ERROR|No se encontró la pestaña activa de {casa.upper()} en el navegador.\n\n"
                    browser.close()
                    return
                    
                js_find_section = """
                (targetName) => {
                    // Paso 1: Buscar cualquier h3 cuyo texto contenga el nombre de la sección
                    const allH3 = Array.from(document.querySelectorAll('h3'));
                    for (const h3 of allH3) {
                        const text = (h3.innerText || h3.textContent || '').trim();
                        if (text.toLowerCase().includes(targetName.toLowerCase())) {
                            const h3Rect = h3.getBoundingClientRect();
                            
                            // Obtener jerarquía DOM hasta 8 niveles para diagnóstico en consola
                            const hierarchy = [];
                            let current = h3;
                            for (let i = 0; i < 8 && current; i++) {
                                hierarchy.push({
                                    tag: current.tagName.toLowerCase(),
                                    classes: Array.from(current.classList),
                                    id: current.id || ""
                                });
                                current = current.parentElement;
                            }
                            
                            // Paso 2: Subir para encontrar el contenedor del mercado
                            let container = null;
                            let el = h3;
                            while (el && el !== document.body) {
                                if (el.tagName.toLowerCase() === 'div') {
                                    const classList = Array.from(el.classList);
                                    // Buscar clases que contengan 'Markets' y 'expanded' (como eventpage_fe_Markets_expanded)
                                    if (classList.some(c => c.includes('Markets') && c.includes('expanded'))) {
                                        container = el;
                                        break;
                                    }
                                    if (classList.some(c => c.includes('expanded'))) {
                                        container = el;
                                        break;
                                    }
                                }
                                el = el.parentElement;
                            }
                            
                            // Fallback seguro si no encontramos el div contenedor por clase
                            if (!container) {
                                container = h3.parentElement ? (h3.parentElement.parentElement || h3.parentElement) : h3;
                            }
                            
                            const containerRect = container.getBoundingClientRect();
                            return {
                                // Bounding box del CONTENEDOR
                                x: containerRect.left,
                                y: containerRect.top,
                                width: containerRect.width,
                                height: containerRect.height,
                                // Bounding box del H3
                                h3_x: h3Rect.left,
                                h3_y: h3Rect.top,
                                h3_width: h3Rect.width,
                                h3_height: h3Rect.height,
                                h3_text: text,
                                hierarchy: hierarchy
                            };
                        }
                    }
                    return null;
                }
                """
                
                for frame in target_page.frames:
                    try:
                        bbox = frame.evaluate(js_find_section, seccion_name)
                        if bbox:
                            found_bbox = bbox
                            target_frame = frame
                            break
                    except Exception:
                        pass
                
                if not found_bbox:
                    yield f"data: ERROR|No se encontró la sección '{seccion_name}' en la pantalla del navegador. ¿Está expandida o visible?\n\n"
                    browser.close()
                    return
                
                # Obtener offset absoluto si el elemento está dentro de un iframe
                iframe_x, iframe_y = 0.0, 0.0
                if target_frame != target_page.main_frame:
                    try:
                        iframe_handle = target_frame.frame_element()
                        if iframe_handle:
                            iframe_bbox = iframe_handle.bounding_box()
                            if iframe_bbox:
                                iframe_x = float(iframe_bbox['x'])
                                iframe_y = float(iframe_bbox['y'])
                                yield f"data: ℹ [CDP] Detectado Iframe hosting: Offset absoluto en página = X:{iframe_x}px, Y:{iframe_y}px\n\n"
                            else:
                                yield f"data: ⚠ Iframe detectado pero no tiene bounding box activo.\n\n"
                        else:
                            yield f"data: ⚠ Iframe detectado pero no se pudo obtener el elemento.\n\n"
                    except Exception as e:
                        yield f"data: ⚠ No se pudo leer el offset del iframe: {e}\n\n"
                else:
                    yield f"data: ℹ [CDP] Elemento localizado en el frame principal (sin iframe).\n\n"
                    
                h3_matched = found_bbox.get('h3_text', seccion_name)
                yield f"data: ✓ Sección encontrada — h3: '{h3_matched}' | Contenedor: X={int(found_bbox['x'])}, Y={int(found_bbox['y'])}, W={int(found_bbox['width'])}, H={int(found_bbox['height'])}\n\n"
                
                # Imprimir jerarquía para diagnóstico visual en la consola de calibración
                yield f"data: 🔍 Diagnóstico DOM — Jerarquía de contenedores encontrados:\n\n"
                for idx, node in enumerate(found_bbox.get('hierarchy', [])):
                    cls_str = "." + ".".join(node['classes']) if node['classes'] else ""
                    id_str = f"#{node['id']}" if node['id'] else ""
                    yield f"data:   [{idx}] {node['tag']}{id_str}{cls_str}\n\n"
                
                # 5. Conectar a Arduino
                yield f"data: Conectando al hardware Arduino Mouse...\n\n"
                try:
                    from arduino_mouse import ArduinoMouse
                except ImportError:
                    yield f"data: ERROR|No se pudo importar ArduinoMouse desde la carpeta Arduino.\n\n"
                    browser.close()
                    return
                
                try:
                    with ArduinoMouse() as mouse:
                        yield f"data: Arduino conectado exitosamente.\n\n"
                        dpi_scale = get_dpi_scale()
                        
                        # Cargar offsets del viewport calibrados (desde 'Capturar esquina')
                        # Fallback: OFFSET_MONITOR_X=0, OFFSET_MONITOR_Y=121 (altura barra AdsPower)
                        OFFSET_MONITOR_X = 0
                        OFFSET_MONITOR_Y = 121
                        try:
                            vp_config_path = os.path.join(base_dir, casa, deporte, 'viewport_config.json')
                            if os.path.exists(vp_config_path):
                                with open(vp_config_path, 'r', encoding='utf-8') as _f:
                                    vp_data = json.load(_f)
                                origin = vp_data.get('viewport_origin', {})
                                OFFSET_MONITOR_X = int(origin.get('logical_x', 0))
                                OFFSET_MONITOR_Y = int(origin.get('logical_y', 121))
                                yield f"data: ✓ Offset del viewport cargado desde calibración: X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                            else:
                                yield f"data: ℹ Usando offset por defecto (no hay viewport_config.json): X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                        except Exception as _e:
                            yield f"data: ℹ Offset por defecto (error al leer config: {_e}): X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                        
                        # 6. Mover a un punto aleatorio entre los 5 puntos de desplazamiento calibrados
                        # Ambos (puntos y GetCursorPos) están en coordenadas FÍSICAS del SO
                        # → mismo espacio → dividir por dpi_scale para obtener delta HID
                        import random
                        safe_pt = random.choice(puntos)
                        yield f"data: Moviendo cursor al punto de scroll ({random.randint(1,5)} de 5 aleatorio): ({safe_pt['x']}, {safe_pt['y']})...\n\n"
                        
                        pt_cur = POINT()
                        user32.GetCursorPos(ctypes.byref(pt_cur))
                        cx, cy = pt_cur.x, pt_cur.y
                        
                        dx = int(round((safe_pt['x'] - cx) / dpi_scale))
                        dy = int(round((safe_pt['y'] - cy) / dpi_scale))
                        
                        yield f"data: Punto físico ({safe_pt['x']}, {safe_pt['y']}) | Cursor físico ({cx}, {cy}) | delta_HID ({dx:+d}, {dy:+d})\n\n"
                        mouse._send_raw_cmd(f"M,{dx},{dy}")
                        time.sleep(1.0)
                        
                        # 7. Feedback Scroll Loop
                        yield f"data: Iniciando ciclo de scroll para centrar la sección...\n\n"
                        
                        scroll_done = False
                        for step in range(30):
                            try:
                                # Volvemos a evaluar el bounding box del elemento
                                bbox = target_frame.evaluate(js_find_section, seccion_name)
                                if not bbox:
                                    yield f"data: ERROR|Se perdió la sección durante el scroll.\n\n"
                                    break
                                    
                                # Recalcular offset de iframe en tiempo real en cada ciclo, ya que el scroll mueve el iframe relative al viewport
                                current_iframe_x, current_iframe_y = 0.0, 0.0
                                if target_frame != target_page.main_frame:
                                    try:
                                        iframe_handle = target_frame.frame_element()
                                        if iframe_handle:
                                            iframe_bbox = iframe_handle.bounding_box()
                                            if iframe_bbox:
                                                current_iframe_x = float(iframe_bbox['x'])
                                                current_iframe_y = float(iframe_bbox['y'])
                                    except Exception as iframe_err:
                                        print(f"[SCROLL-WARNING] No se pudo recalcular offset del iframe: {iframe_err}")
                                
                                # Coordenada Y absoluta del centro del elemento respecto a la pantalla lógica principal
                                center_y = bbox["y"] + bbox["height"] / 2.0
                                abs_center_y = center_y + current_iframe_y
                                
                                # Medir la altura real del viewport principal
                                vp_h = float(target_page.evaluate("() => window.innerHeight || document.documentElement.clientHeight") or 900)
                                target_y = vp_h * 0.50 # Mitad superior de la pantalla principal (50%)
                                
                                yield f"data: Scroll Paso {step+1}: Y absoluta={int(abs_center_y)}px (iframe_y={int(current_iframe_y)}px), objetivo={int(target_y)}px\n\n"
                                
                                if abs_center_y <= target_y:
                                    scroll_done = True
                                    yield f"data: ✓ Sección posicionada correctamente en la mitad superior de la pantalla principal.\n\n"
                                    break
                                    
                                # Scroll Down notch-by-notch (SW,-1) for precise, line-by-line positioning
                                mouse._send_raw_cmd("SW,-1")
                                time.sleep(0.15)
                            except Exception as loop_err:
                                import traceback
                                tb = traceback.format_exc()
                                print("\n" + "="*80)
                                print(f"!!! EXCEPCIÓN EN EL CICLO DE SCROLL !!!")
                                print(tb)
                                print("="*80 + "\n")
                                registrar_ultimo_error("Ciclo de Scroll", loop_err)
                                yield f"data: ERROR|Excepción en ciclo de Scroll: {loop_err.__class__.__name__}: {str(loop_err)}\n\n"
                                for tb_line in tb.splitlines():
                                    yield f"data: TRACE|{tb_line}\n\n"
                                yield "\n\n"
                                break
                            
                        if not scroll_done:
                            yield f"data: Aviso: Se alcanzó el límite de scroll, continuando...\n\n"
                            
                        # Recalcular offset final de iframe para posicionamiento exacto
                        if target_frame != target_page.main_frame:
                            try:
                                iframe_handle = target_frame.frame_element()
                                if iframe_handle:
                                    iframe_bbox = iframe_handle.bounding_box()
                                    if iframe_bbox:
                                        iframe_x = float(iframe_bbox['x'])
                                        iframe_y = float(iframe_bbox['y'])
                            except Exception as iframe_final_err:
                                print(f"[WARNING] No se pudo calcular offset final del iframe: {iframe_final_err}")
                                
                        try:
                            # 8. Mover ratón — Paso A: al centro del H3, luego Paso B: al centro del contenedor padre
                            # Fórmula: dx_HID = abs_x_lógico - cur_x_físico / dpi_scale
                            bbox = target_frame.evaluate(js_find_section, seccion_name)
                            if bbox:
                                # ── PASO A: Mover al centro del h3 ──────────────────────────────
                                h3_cx = bbox["h3_x"] + bbox["h3_width"]  / 2.0
                                h3_cy = bbox["h3_y"] + bbox["h3_height"] / 2.0
                                yield f"data: ── PASO A: Moviendo al h3 '{bbox.get('h3_text', seccion_name)}' (tamaño: {int(bbox['h3_width'])}×{int(bbox['h3_height'])}px)\n\n"
                                
                                pt_a = POINT()
                                user32.GetCursorPos(ctypes.byref(pt_a))
                                abs_h3_x = int(h3_cx + iframe_x) + OFFSET_MONITOR_X
                                abs_h3_y = int(h3_cy + iframe_y) + OFFSET_MONITOR_Y
                                dx_a = int(round(abs_h3_x - pt_a.x / dpi_scale))
                                dy_a = int(round(abs_h3_y - pt_a.y / dpi_scale))
                                exp_h3_x = int(pt_a.x + dx_a * dpi_scale)
                                exp_h3_y = int(pt_a.y + dy_a * dpi_scale)
                                yield f"data: h3 DOM lógico: ({int(h3_cx)}, {int(h3_cy)}) | Absoluto logical: ({abs_h3_x}, {abs_h3_y})\n\n"
                                yield f"data: Cursor físico: ({pt_a.x}, {pt_a.y}) | delta HID: ({dx_a:+d}, {dy_a:+d}) | Físico esperado: ({exp_h3_x}, {exp_h3_y})\n\n"
                                ok_a = mouse._send_raw_cmd(f"M,{dx_a},{dy_a}")
                                
                                if ok_a:
                                    time.sleep(0.4)
                                    pt_check_a = POINT()
                                    user32.GetCursorPos(ctypes.byref(pt_check_a))
                                    err_ax = pt_check_a.x - exp_h3_x
                                    err_ay = pt_check_a.y - exp_h3_y
                                    if abs(err_ax) <= 8 and abs(err_ay) <= 8:
                                        yield f"data: ✓ PASO A OK — Cursor en h3: ({pt_check_a.x}, {pt_check_a.y}) | Error: ({err_ax:+d}, {err_ay:+d}) px\n\n"
                                    else:
                                        yield f"data: ⚠ PASO A DESVIACIÓN — Cursor: ({pt_check_a.x}, {pt_check_a.y}) | Error: ({err_ax:+d}, {err_ay:+d}) px | Esperado: ({exp_h3_x}, {exp_h3_y})\n\n"
                                
                                # Pausa de 2 segundos para que el usuario pueda ver dónde quedó el cursor
                                yield f"data: ⏳ Esperando 2 segundos antes de mover al contenedor padre...\n\n"
                                time.sleep(2.0)
                                
                                # ── PASO B: Mover al centro del contenedor padre ─────────────────
                                cont_cx = bbox["x"] + bbox["width"]  / 2.0
                                cont_cy = bbox["y"] + bbox["height"] / 2.0
                                yield f"data: ── PASO B: Moviendo al contenedor (tamaño: {int(bbox['width'])}×{int(bbox['height'])}px)\n\n"
                                
                                pt_b = POINT()
                                user32.GetCursorPos(ctypes.byref(pt_b))
                                abs_cont_x = int(cont_cx + iframe_x) + OFFSET_MONITOR_X
                                abs_cont_y = int(cont_cy + iframe_y) + OFFSET_MONITOR_Y
                                dx_b = int(round(abs_cont_x - pt_b.x / dpi_scale))
                                dy_b = int(round(abs_cont_y - pt_b.y / dpi_scale))
                                exp_cont_x = int(pt_b.x + dx_b * dpi_scale)
                                exp_cont_y = int(pt_b.y + dy_b * dpi_scale)
                                yield f"data: Contenedor DOM lógico: ({int(cont_cx)}, {int(cont_cy)}) | Absoluto logical: ({abs_cont_x}, {abs_cont_y})\n\n"
                                yield f"data: Cursor físico: ({pt_b.x}, {pt_b.y}) | delta HID: ({dx_b:+d}, {dy_b:+d}) | Físico esperado: ({exp_cont_x}, {exp_cont_y})\n\n"
                                ok_b = mouse._send_raw_cmd(f"M,{dx_b},{dy_b}")
                                
                                if ok_b:
                                    time.sleep(0.4)
                                    pt_check_b = POINT()
                                    user32.GetCursorPos(ctypes.byref(pt_check_b))
                                    err_bx = pt_check_b.x - exp_cont_x
                                    err_by = pt_check_b.y - exp_cont_y
                                    if abs(err_bx) <= 8 and abs(err_by) <= 8:
                                        yield f"data: ✓ PASO B OK — Cursor en contenedor: ({pt_check_b.x}, {pt_check_b.y}) | Error: ({err_bx:+d}, {err_by:+d}) px\n\n"
                                        yield f"data: SUCCESS|Diagnóstico completado. Verifica en pantalla si h3 y contenedor están correctos.\n\n"
                                    else:
                                        yield f"data: ⚠ PASO B DESVIACIÓN — Cursor: ({pt_check_b.x}, {pt_check_b.y}) | Error: ({err_bx:+d}, {err_by:+d}) px | Esperado: ({exp_cont_x}, {exp_cont_y})\n\n"
                                        yield f"data: SUCCESS|Diagnóstico completado (con desviación en paso B).\n\n"
                                else:
                                    yield f"data: ERROR|Arduino no confirmó el movimiento al contenedor padre.\n\n"
                            else:
                                yield f"data: ERROR|No se pudo calcular la posición final de la sección.\n\n"
                        except Exception as move_err:
                            import traceback
                            tb = traceback.format_exc()
                            print("\n" + "="*80)
                            print(f"!!! EXCEPCIÓN EN LA FASE DE MOVIMIENTO DE CURSOR !!!")
                            print(tb)
                            print("="*80 + "\n")
                            registrar_ultimo_error("Fase de movimiento de cursor", move_err)
                            yield f"data: ERROR|Excepción en fase de movimiento: {move_err.__class__.__name__}: {str(move_err)}\n\n"
                            for tb_line in tb.splitlines():
                                yield f"data: TRACE|{tb_line}\n\n"
                            yield "\n\n"
                            
                except Exception as hardware_error:
                    import traceback
                    tb = traceback.format_exc()
                    print("\n" + "="*80)
                    print(f"!!! EXCEPCIÓN DE HARDWARE ARDUINO !!!")
                    print(tb)
                    print("="*80 + "\n")
                    registrar_ultimo_error("Excepción de Hardware Arduino", hardware_error)
                    error_msg = str(hardware_error)
                    if "PermissionError" in error_msg or "Access is denied" in error_msg or "denegado" in error_msg:
                        error_msg = "Puerto serial ocupado o denegado (¿otra instancia del bot o del panel está abierta?)"
                    yield f"data: ERROR|Fallo de hardware Arduino: {error_msg}\n\n"
                    for tb_line in tb.splitlines():
                        yield f"data: TRACE|{tb_line}\n\n"
                    yield "\n\n"
                
                try:
                    browser.close()
                except Exception as close_err:
                    print(f"[WARNING] Error al cerrar el navegador: {close_err}")
                
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            print("\n" + "="*80)
            print(f"!!! EXCEPCIÓN NO CONTROLADA EN EL GENERADOR !!!")
            print(tb)
            print("="*80 + "\n")
            registrar_ultimo_error("Excepción no controlada en el generador", e)
            yield f"data: ERROR|Excepción general: {e.__class__.__name__}: {str(e)}\n\n"
            for tb_line in tb.splitlines():
                yield f"data: TRACE|{tb_line}\n\n"
            yield "\n\n"

    return Response(generate(), mimetype='text/plain')


@app.route('/test_step3', methods=['POST', 'OPTIONS'])
@app.route('/test_step4', methods=['POST', 'OPTIONS'])
def test_step3():
    is_step4 = request.path == '/test_step4'
    
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    deporte = data.get('deporte', '').lower()
    mercado = data.get('mercado', '')
    debug_port = data.get('debug_port')
    url = (data.get('url') or url_capturada).strip()

    if not casa or not deporte or not mercado:
        return jsonify({"status": "error", "message": "Faltan parámetros obligatorios"}), 400

    def generate():
        nonlocal debug_port, mercado
        try:
            import re
            mercado_solicitado = mercado
            mercado_normalizado = re.sub(r'\([-+]?\d+(\.\d+)?\)', '(N)', mercado)
            mercado = mercado_normalizado  # Sobrescribimos para que el resto del script use la plantilla (N)
            
            paso_str = "4" if is_step4 else "3"
            yield f"data: [PRUEBA {paso_str}] Iniciando prueba para Mercado: '{mercado_solicitado}' (Plantilla: {mercado_normalizado}) en {casa.upper()} - {deporte.upper()}...\n\n"
            
            # 1. Leer mapping
            base_dir = os.path.dirname(os.path.abspath(__file__))
            mapping_file = os.path.join(base_dir, casa, deporte, "calibracion_mercados.json")
            if not os.path.exists(mapping_file):
                yield f"data: ERROR|No se ha creado ningún enlace (calibracion_mercados.json) para {casa.upper()} - {deporte.upper()}.\n\n"
                return
                
            with open(mapping_file, 'r', encoding='utf-8') as f:
                mapping_data = json.load(f)
            
            mappings = mapping_data.get("mappings", {})
            seccion_name = mappings.get(mercado)
            if not seccion_name:
                yield f"data: ERROR|El mercado '{mercado}' no tiene una sección enlazada. Configura el enlace primero.\n\n"
                return
                
            yield f"data: Mercado enlazado con la Sección: '{seccion_name}'. Buscando calibración del Paso 1...\n\n"
            
            # 2. Leer puntos desplazamiento
            puntos_file = os.path.join(base_dir, casa, deporte, "puntos_desplazamiento.json")
            if not os.path.exists(puntos_file):
                yield f"data: ERROR|No existe el archivo de puntos de desplazamiento (puntos_desplazamiento.json). Realice el Paso 1 primero.\n\n"
                return
                
            with open(puntos_file, 'r', encoding='utf-8') as f:
                puntos = json.load(f)
                
            if not puntos or len(puntos) < 5:
                yield f"data: ERROR|El archivo de puntos debe contener al menos 5 puntos calibrados.\n\n"
                return
                
            yield f"data: Calibración del Paso 1 cargada. Trayendo navegador al frente...\n\n"
            
            # 3. Traer al frente
            try:
                btf_payload = {"casa": casa, "url": url, "debug_port": debug_port}
                requests.post("http://127.0.0.1:5174/bring_to_front", json=btf_payload, timeout=5)
                yield f"data: Navegador traído al frente.\n\n"
            except Exception as e:
                yield f"data: Aviso: No se pudo verificar la activación de ventana: {str(e)}\n\n"

            time.sleep(0.5)

            # 4. Conectar sobre CDP y buscar el contenedor de la sección
            yield f"data: Conectando a AdsPower vía CDP para localizar la sección...\n\n"
            
            from playwright.sync_api import sync_playwright
            found_bbox = None
            target_frame = None
            
            # Si no hay debug_port pero hay url, buscarlo
            if not debug_port and url:
                found_port, _ = _find_tab_in_all_chrome_ports(url)
                if found_port:
                    debug_port = found_port
                    yield f"data: Puerto debug auto-detectado: {debug_port}\n\n"
                else:
                    yield f"data: ERROR|No se encontró ventana con la URL '{url}'.\n\n"
                    return
            
            with sync_playwright() as p:
                browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
                context = browser.contexts[0]
                target_page = None
                
                # Buscar SOLO por URL bruta
                for page in context.pages:
                    if url and url.lower() in page.url.lower():
                        target_page = page
                        break
                
                # Segunda pasada por dominio
                if not target_page and url:
                    clean = url.lower()
                    if '://' in clean:
                        clean = clean.split('://')[1]
                    clean = clean.lstrip('www.').split('/')[0]
                    for page in context.pages:
                        if clean in page.url.lower():
                            target_page = page
                            break
                        
                if not target_page:
                    yield f"data: ERROR|No se encontró la pestaña activa de {casa.upper()} en el navegador.\n\n"
                    browser.close()
                    return
                    
                js_find_section = """
                (targetName) => {
                    // Paso 1: Buscar cualquier h3 cuyo texto contenga el nombre de la sección
                    const allH3 = Array.from(document.querySelectorAll('h3'));
                    for (const h3 of allH3) {
                        const text = (h3.innerText || h3.textContent || '').trim();
                        if (text.toLowerCase().includes(targetName.toLowerCase())) {
                            const h3Rect = h3.getBoundingClientRect();
                            
                            // Obtener jerarquía DOM hasta 8 niveles para diagnóstico en consola
                            const hierarchy = [];
                            let current = h3;
                            for (let i = 0; i < 8 && current; i++) {
                                hierarchy.push({
                                    tag: current.tagName.toLowerCase(),
                                    classes: Array.from(current.classList),
                                    id: current.id || ""
                                });
                                current = current.parentElement;
                            }
                            
                            // Paso 2: Subir para encontrar el contenedor del mercado
                            let container = null;
                            let el = h3;
                            while (el && el !== document.body) {
                                if (el.tagName.toLowerCase() === 'div') {
                                    const classList = Array.from(el.classList);
                                    // Buscar clases que contengan 'Markets' y 'expanded' (como eventpage_fe_Markets_expanded)
                                    if (classList.some(c => c.includes('Markets') && c.includes('expanded'))) {
                                        container = el;
                                        break;
                                    }
                                    if (classList.some(c => c.includes('expanded'))) {
                                        container = el;
                                        break;
                                    }
                                }
                                el = el.parentElement;
                            }
                            
                            // Fallback seguro si no encontramos el div contenedor por clase
                            if (!container) {
                                container = h3.parentElement ? (h3.parentElement.parentElement || h3.parentElement) : h3;
                            }
                            
                            const containerRect = container.getBoundingClientRect();
                            return {
                                // Bounding box del CONTENEDOR
                                x: containerRect.left,
                                y: containerRect.top,
                                width: containerRect.width,
                                height: containerRect.height,
                                // Bounding box del H3
                                h3_x: h3Rect.left,
                                h3_y: h3Rect.top,
                                h3_width: h3Rect.width,
                                h3_height: h3Rect.height,
                                h3_text: text,
                                hierarchy: hierarchy
                            };
                        }
                    }
                    return null;
                }
                """
                
                for frame in target_page.frames:
                    try:
                        bbox = frame.evaluate(js_find_section, seccion_name)
                        if bbox:
                            found_bbox = bbox
                            target_frame = frame
                            break
                    except Exception:
                        pass
                
                if not found_bbox:
                    yield f"data: ERROR|No se encontró la sección '{seccion_name}' en la pantalla del navegador. ¿Está expandida o visible?\n\n"
                    browser.close()
                    return
                
                # Obtener offset absoluto si el elemento está dentro de un iframe
                iframe_x, iframe_y = 0.0, 0.0
                if target_frame != target_page.main_frame:
                    try:
                        iframe_handle = target_frame.frame_element()
                        if iframe_handle:
                            iframe_bbox = iframe_handle.bounding_box()
                            if iframe_bbox:
                                iframe_x = float(iframe_bbox['x'])
                                iframe_y = float(iframe_bbox['y'])
                                yield f"data: ℹ [CDP] Detectado Iframe hosting: Offset absoluto en página = X:{iframe_x}px, Y:{iframe_y}px\n\n"
                            else:
                                yield f"data: ⚠ Iframe detectado pero no tiene bounding box activo.\n\n"
                        else:
                            yield f"data: ⚠ Iframe detectado pero no se pudo obtener el elemento.\n\n"
                    except Exception as e:
                        yield f"data: ⚠ No se pudo leer el offset del iframe: {e}\n\n"
                else:
                    yield f"data: ℹ [CDP] Elemento localizado en el frame principal (sin iframe).\n\n"
                    
                h3_matched = found_bbox.get('h3_text', seccion_name)
                yield f"data: ✓ Sección encontrada — h3: '{h3_matched}' | Contenedor: X={int(found_bbox['x'])}, Y={int(found_bbox['y'])}, W={int(found_bbox['width'])}, H={int(found_bbox['height'])}\n\n"
                
                # Imprimir jerarquía para diagnóstico visual en la consola de calibración
                yield f"data: 🔍 Diagnóstico DOM — Jerarquía de contenedores encontrados:\n\n"
                for idx, node in enumerate(found_bbox.get('hierarchy', [])):
                    cls_str = "." + ".".join(node['classes']) if node['classes'] else ""
                    id_str = f"#{node['id']}" if node['id'] else ""
                    yield f"data:   [{idx}] {node['tag']}{id_str}{cls_str}\n\n"
                
                # 5. Conectar a Arduino
                yield f"data: Conectando al hardware Arduino Mouse...\n\n"
                try:
                    from arduino_mouse import ArduinoMouse
                except ImportError:
                    yield f"data: ERROR|No se pudo importar ArduinoMouse desde la carpeta Arduino.\n\n"
                    browser.close()
                    return
                
                try:
                    with ArduinoMouse() as mouse:
                        yield f"data: Arduino conectado exitosamente.\n\n"
                        dpi_scale = get_dpi_scale()
                        
                        # Cargar offsets del viewport calibrados (desde 'Capturar esquina')
                        # Fallback: OFFSET_MONITOR_X=0, OFFSET_MONITOR_Y=121 (altura barra AdsPower)
                        OFFSET_MONITOR_X = 0
                        OFFSET_MONITOR_Y = 121
                        try:
                            vp_config_path = os.path.join(base_dir, casa, deporte, 'viewport_config.json')
                            if os.path.exists(vp_config_path):
                                with open(vp_config_path, 'r', encoding='utf-8') as _f:
                                    vp_data = json.load(_f)
                                origin = vp_data.get('viewport_origin', {})
                                OFFSET_MONITOR_X = int(origin.get('logical_x', 0))
                                OFFSET_MONITOR_Y = int(origin.get('logical_y', 121))
                                yield f"data: ✓ Offset del viewport cargado desde calibración: X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                            else:
                                yield f"data: ℹ Usando offset por defecto (no hay viewport_config.json): X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                        except Exception as _e:
                            yield f"data: ℹ Offset por defecto (error al leer config: {_e}): X={OFFSET_MONITOR_X}, Y={OFFSET_MONITOR_Y}\n\n"
                        
                        # 5.5. Verificar si el objetivo ya está visible usando ÁREA SEGURA
                        SAFE_X_MIN, SAFE_X_MAX = 70, 880
                        SAFE_Y_MIN, SAFE_Y_MAX = 320, 1000
                        
                        abs_center_y_initial = found_bbox["y"] + found_bbox["height"] / 2.0 + iframe_y
                        
                        if SAFE_Y_MIN <= abs_center_y_initial <= SAFE_Y_MAX:
                            scroll_done = True
                            yield f"data: ✓ Sección ya está posicionada en el Área Segura (Y={int(abs_center_y_initial)}). Omitiendo scroll.\n\n"
                        else:
                            # 6. Mover a un punto aleatorio con padding
                            import random
                            safe_pt = random.choice(puntos)
                            pad_x = random.randint(-15, 15)
                            pad_y = random.randint(-15, 15)
                            target_x = safe_pt['x'] + pad_x
                            target_y = safe_pt['y'] + pad_y
                            
                            yield f"data: Moviendo cursor al punto de scroll aleatorio con padding: ({target_x}, {target_y})...\n\n"
                            
                            pt_cur = POINT()
                            user32.GetCursorPos(ctypes.byref(pt_cur))
                            cx, cy = pt_cur.x, pt_cur.y
                            
                            dx = int(round((target_x - cx) / dpi_scale))
                            dy = int(round((target_y - cy) / dpi_scale))
                            
                            mouse._send_raw_cmd(f"M,{dx},{dy}")
                            time.sleep(0.3)
                            
                            # 7. Feedback Scroll Loop
                            yield f"data: Iniciando ciclo de scroll para centrar la sección en Área Segura...\n\n"
                            scroll_done = False
                            for step in range(30):
                                try:
                                    bbox = target_frame.evaluate(js_find_section, seccion_name)
                                    if not bbox:
                                        yield f"data: ERROR|Se perdió la sección durante el scroll.\n\n"
                                        break
                                        
                                    current_iframe_y = 0.0
                                    if target_frame != target_page.main_frame:
                                        try:
                                            iframe_handle = target_frame.frame_element()
                                            if iframe_handle:
                                                iframe_bbox = iframe_handle.bounding_box()
                                                if iframe_bbox:
                                                    current_iframe_y = float(iframe_bbox['y'])
                                        except Exception:
                                            pass
                                    
                                    abs_center_y = bbox["y"] + bbox["height"] / 2.0 + current_iframe_y
                                    
                                    if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
                                        scroll_done = True
                                        yield f"data: ✓ Sección posicionada en el Área Segura (Y={int(abs_center_y)}px).\n\n"
                                        break
                                        
                                    if abs_center_y < SAFE_Y_MIN:
                                        mouse._send_raw_cmd("SW,1")
                                        yield f"data: Scroll Paso {step+1}: Y={int(abs_center_y)}px < {SAFE_Y_MIN} (Subiendo página)\n\n"
                                    else:
                                        mouse._send_raw_cmd("SW,-1")
                                        yield f"data: Scroll Paso {step+1}: Y={int(abs_center_y)}px > {SAFE_Y_MAX} (Bajando página)\n\n"
                                        
                                    time.sleep(0.15)
                                except Exception as loop_err:
                                    yield f"data: ERROR|Excepción en ciclo de Scroll: {str(loop_err)}\n\n"
                                    break
                                    
                            if not scroll_done:
                                yield f"data: Aviso: Se alcanzó el límite de scroll, continuando...\n\n"
                            
                        # Recalcular offset final de iframe para posicionamiento exacto
                        if target_frame != target_page.main_frame:
                            try:
                                iframe_handle = target_frame.frame_element()
                                if iframe_handle:
                                    iframe_bbox = iframe_handle.bounding_box()
                                    if iframe_bbox:
                                        iframe_x = float(iframe_bbox['x'])
                                        iframe_y = float(iframe_bbox['y'])
                            except Exception as iframe_final_err:
                                print(f"[WARNING] No se pudo calcular offset final del iframe: {iframe_final_err}")
                                
                        try:
                            if is_step4:
                                import re
                                import importlib.util
                                slug = re.sub(r'[^a-z0-9]+', '_', mercado.lower()).strip('_')
                                rule_path = os.path.join(base_dir, casa, deporte, 'reglas', f"{slug}.py")
                                
                                if not os.path.exists(rule_path):
                                    yield f"data: ERROR|No existe una regla configurada para el mercado '{mercado}' ({slug}.py).\n\n"
                                else:
                                    yield f"data: ℹ Regla específica '{slug}.py' cargada.\n\n"
                                    spec = importlib.util.spec_from_file_location(slug, rule_path)
                                    rule_module = importlib.util.module_from_spec(spec)
                                    spec.loader.exec_module(rule_module)
                                    
                                    if hasattr(rule_module, 'ejecutar_regla'):
                                        yield from rule_module.ejecutar_regla(
                                            target_page=target_page,
                                            mouse=mouse,
                                            puntos=puntos,
                                            seccion_name=seccion_name,
                                            mercado_solicitado=mercado_solicitado,
                                            dpi_scale=dpi_scale,
                                            OFFSET_MONITOR_X=OFFSET_MONITOR_X,
                                            OFFSET_MONITOR_Y=OFFSET_MONITOR_Y
                                        )
                                    else:
                                        yield f"data: ERROR|El archivo de regla no contiene la función 'ejecutar_regla'.\n\n"
                                return

                                                        # 8. Buscar botones de expansión y todas las cuotas
                            js_find_buttons = """
                            (targetName) => {
                                const allH3 = Array.from(document.querySelectorAll('h3'));
                                let container = null;
                                let h3Target = null;
                                for (const h3 of allH3) {
                                    const text = (h3.innerText || h3.textContent || '').trim();
                                    if (text.toLowerCase().includes(targetName.toLowerCase())) {
                                        h3Target = h3;
                                        let el = h3;
                                        while (el && el !== document.body) {
                                            if (el.tagName.toLowerCase() === 'div') {
                                                const classList = Array.from(el.classList);
                                                if (classList.some(c => c.includes('Markets') && c.includes('expanded'))) {
                                                    container = el;
                                                    break;
                                                }
                                                if (classList.some(c => c.includes('expanded'))) {
                                                    container = el;
                                                    break;
                                                }
                                                if (classList.some(c => c.includes('Markets_market'))) {
                                                    container = el;
                                                    break;
                                                }
                                            }
                                            el = el.parentElement;
                                        }
                                        if (!container) {
                                            container = h3.parentElement ? (h3.parentElement.parentElement || h3.parentElement) : h3;
                                        }
                                        break;
                                    }
                                }
                                
                                if (!container) return { error: "No se encontró el contenedor del mercado." };
                                
                                let btn1 = null;
                                let btn1_needs_click = false;
                                const arrow = container.querySelector('[class*="arrow"]'); 
                                const expandedEl = container.closest('[aria-expanded]') || container.querySelector('[aria-expanded]');
                                
                                if (expandedEl && expandedEl.getAttribute('aria-expanded') === 'false') {
                                    btn1_needs_click = true;
                                    btn1 = expandedEl.getBoundingClientRect();
                                } else if (arrow && !arrow.className.includes('Expanded') && !arrow.className.includes('arrow-up')) {
                                    btn1_needs_click = true;
                                    btn1 = arrow.getBoundingClientRect();
                                } else if (!expandedEl && !arrow) {
                                    const subItems = container.querySelectorAll('.eventpage_fe_Markets_sideMarkets, .eventpage_fe_MarketsItem_outcomes');
                                    if (subItems.length === 0) {
                                        btn1_needs_click = true;
                                    }
                                }
                                
                                if (btn1_needs_click && (!btn1 || btn1.width === 0)) {
                                    btn1 = h3Target.getBoundingClientRect();
                                }
                                
                                let btn2 = null;
                                let btn2_needs_click = false;
                                const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
                                
                                if (slidersIcon) {
                                    btn2_needs_click = true;
                                    btn2 = (slidersIcon.closest('button') || slidersIcon).getBoundingClientRect();
                                }
                                
                                const rectToObj = (r) => r ? {x: r.left, y: r.top, width: r.width, height: r.height} : null;
                                return {
                                    btn1: btn1_needs_click ? rectToObj(btn1) : null,
                                    btn2: btn2_needs_click ? rectToObj(btn2) : null
                                };
                            }
                            """
                            buttons_data = target_frame.evaluate(js_find_buttons, seccion_name)
                            if buttons_data and "error" not in buttons_data:
                                btn1 = buttons_data.get("btn1")
                                btn2 = buttons_data.get("btn2")
                                
                                def move_and_click(btn_rect, btn_name, do_click=True, biomimetic=False):
                                    if not btn_rect: return True
                                    
                                    if biomimetic:
                                        import random
                                        w = btn_rect["width"]
                                        h = btn_rect["height"]
                                        margin_x = w * 0.20
                                        margin_y = h * 0.20
                                        cx = random.uniform(btn_rect["x"] + margin_x, btn_rect["x"] + w - margin_x)
                                        cy = random.uniform(btn_rect["y"] + margin_y, btn_rect["y"] + h - margin_y)
                                    else:
                                        cx = btn_rect["x"] + btn_rect["width"] / 2.0
                                        cy = btn_rect["y"] + btn_rect["height"] / 2.0
                                    
                                    abs_x = int(cx + iframe_x) + OFFSET_MONITOR_X
                                    abs_y = int(cy + iframe_y) + OFFSET_MONITOR_Y
                                    
                                    pt = POINT()
                                    user32.GetCursorPos(ctypes.byref(pt))
                                    dx = int(round(abs_x - pt.x / dpi_scale))
                                    dy = int(round(abs_y - pt.y / dpi_scale))
                                    
                                    exp_x = int(pt.x + dx * dpi_scale)
                                    exp_y = int(pt.y + dy * dpi_scale)
                                    
                                    yield f"data: Moviendo a {btn_name} (Lógico: {int(cx)}, {int(cy)} | Físico Esperado: {exp_x}, {exp_y})...\n\n"
                                    if mouse._send_raw_cmd(f"M,{dx},{dy}"):
                                        time.sleep(0.4)
                                        pt_check = POINT()
                                        user32.GetCursorPos(ctypes.byref(pt_check))
                                        err_x = pt_check.x - exp_x
                                        err_y = pt_check.y - exp_y
                                        
                                        if abs(err_x) <= 8 and abs(err_y) <= 8:
                                            yield f"data: ✓ Cursor posicionado correctamente en {btn_name}: ({pt_check.x}, {pt_check.y}) | Desviación: ({err_x:+d}, {err_y:+d}) px\n\n"
                                        else:
                                            yield f"data: ⚠ Desviación detectada al ir a {btn_name}: ({pt_check.x}, {pt_check.y}) | Desviación: ({err_x:+d}, {err_y:+d}) px\n\n"
                                        
                                        if do_click:
                                            # Ahora hacemos click
                                            mouse._send_raw_cmd("C")
                                            time.sleep(0.4)
                                            yield f"data: ✓ Click físico en {btn_name} enviado.\n\n"
                                        else:
                                            yield f"data: ✓ Hover físico sobre {btn_name} mantenido.\n\n"
                                        return True
                                    else:
                                        yield f"data: ERROR|Fallo al mover Arduino hacia {btn_name}.\n\n"
                                        return False

                                if btn1:
                                    yield f"data: Botón 1 (Expansión) requiere click (mercado colapsado).\n\n"
                                    yield from move_and_click(btn1, "Botón 1 (Expansión)")
                                    time.sleep(1.0)
                                else:
                                    yield f"data: ℹ Botón 1 (Expansión) ya está desplegado. No se hace click.\n\n"
                                
                                if btn2:
                                    yield f"data: Botón 2 (Todas las cuotas) detectado.\n\n"
                                    yield from move_and_click(btn2, "Botón 2 (Todas las cuotas)")
                                else:
                                    yield f"data: ℹ Botón 2 (Todas las cuotas) no detectado en esta sección.\n\n"
                                
                                js_find_more_buttons = """
                                (targetName) => {
                                    const allH3 = Array.from(document.querySelectorAll('h3'));
                                    let container = null;
                                    for (const h3 of allH3) {
                                        const text = (h3.innerText || h3.textContent || '').trim();
                                        if (text.toLowerCase().includes(targetName.toLowerCase())) {
                                            let el = h3;
                                            while (el && el !== document.body) {
                                                if (el.tagName.toLowerCase() === 'div' && el.classList.contains('eventpage_fe_Markets_market')) {
                                                    container = el;
                                                    break;
                                                }
                                                el = el.parentElement;
                                            }
                                            if (!container) container = h3.closest('.eventpage_fe_Markets_market') || h3.parentElement;
                                            break;
                                        }
                                    }
                                    if (!container) return { error: "Contenedor de mercado no encontrado" };
                                    
                                    let selectionsBlock = container.nextElementSibling;
                                    if (!selectionsBlock || !selectionsBlock.classList.contains('eventpage_fe_Markets_selectionsBlock')) {
                                        selectionsBlock = container.parentElement.querySelector('.eventpage_fe_Markets_selectionsBlock');
                                    }
                                    
                                    if (!selectionsBlock) return { error: "No se encontró el selectionsBlock para este mercado" };
                                    
                                    const showMoreBtn = selectionsBlock.querySelector('.eventpage_fe_ShowMoreButton_wrapper, button[class*="ShowMore"]');
                                    let btn3 = null;
                                    if (showMoreBtn) {
                                        const r = showMoreBtn.getBoundingClientRect();
                                        btn3 = {x: r.left, y: r.top, width: r.width, height: r.height};
                                    }
                                    
                                    const allButtons = Array.from(selectionsBlock.querySelectorAll('button'));
                                    const rects = allButtons.filter(b => b !== showMoreBtn).map(b => {
                                        const r = b.getBoundingClientRect();
                                        const titleEl = b.querySelector('[title]');
                                        const text = titleEl ? titleEl.getAttribute('title') : (b.innerText || b.textContent || '').trim();
                                        return {x: r.left, y: r.top, width: r.width, height: r.height, text: text};
                                    }).filter(r => r.width > 0 && r.height > 0);
                                    
                                    return {
                                        btn3: btn3,
                                        subButtons: rects
                                    };
                                }
                                """
                                
                                yield f"data: ⏳ [Polling] Inspeccionando DOM para encontrar las cuotas (máx 5s)...\n\n"
                                start_time = time.time()
                                more_data = None
                                while time.time() - start_time < 5.0:
                                    res = target_frame.evaluate(js_find_more_buttons, seccion_name)
                                    if res and "error" not in res and (res.get("btn3") or res.get("subButtons")):
                                        more_data = res
                                        break
                                    time.sleep(0.15)
                                    
                                if not more_data:
                                    more_data = target_frame.evaluate(js_find_more_buttons, seccion_name)
                                    if not more_data or "error" in more_data:
                                        err_msg = more_data.get("error", "Error desconocido") if more_data else "Sin respuesta"
                                        yield f"data: ERROR|Tras 5s de polling no se encontraron cuotas. ({err_msg})\n\n"
                                        return
                                
                                if more_data and "error" not in more_data:
                                    btn3 = more_data.get("btn3")
                                    if btn3:
                                        yield f"data: Botón 3 (Ver más) detectado.\n\n"
                                        yield from move_and_click(btn3, "Botón 3 (Ver más)")
                                        yield f"data: ⏳ [Polling] Esperando a que carguen más botones (máx 5s)...\n\n"
                                        
                                        old_count = len(more_data.get("subButtons", []))
                                        start_time = time.time()
                                        final_data = None
                                        
                                        while time.time() - start_time < 5.0:
                                            res = target_frame.evaluate(js_find_more_buttons, seccion_name)
                                            if res and "error" not in res:
                                                new_count = len(res.get("subButtons", []))
                                                if new_count > old_count:
                                                    final_data = res
                                                    break
                                            time.sleep(0.15)
                                            
                                        if not final_data:
                                            final_data = target_frame.evaluate(js_find_more_buttons, seccion_name)
                                            
                                        sub_buttons = final_data.get("subButtons", []) if final_data and "error" not in final_data else []
                                    else:
                                        yield f"data: ℹ Botón 3 (Ver más) no detectado en esta sección.\n\n"
                                        sub_buttons = more_data.get("subButtons", [])
                                        

                                else:
                                    err_msg = more_data.get("error") if more_data else "Error al evaluar selectionsBlock"
                                    yield f"data: ⚠ Aviso: {err_msg}\n\n"
                                
                                yield f"data: SUCCESS|Prueba del Paso 3 completada.\n\n"
                            else:
                                err_msg = buttons_data.get("error", "Error desconocido al evaluar botones") if buttons_data else "No se obtuvo respuesta"
                                yield f"data: ERROR|{err_msg}\n\n"
                        except Exception as move_err:
                            import traceback
                            tb = traceback.format_exc()
                            print("\n" + "="*80)
                            print(f"!!! EXCEPCIÓN EN LA FASE DE MOVIMIENTO DE CURSOR !!!")
                            print(tb)
                            print("="*80 + "\n")
                            registrar_ultimo_error("Fase de movimiento de cursor", move_err)
                            yield f"data: ERROR|Excepción en fase de movimiento: {move_err.__class__.__name__}: {str(move_err)}\n\n"
                            for tb_line in tb.splitlines():
                                yield f"data: TRACE|{tb_line}\n\n"
                            yield "\n\n"
                            
                except Exception as hardware_error:
                    import traceback
                    tb = traceback.format_exc()
                    print("\n" + "="*80)
                    print(f"!!! EXCEPCIÓN DE HARDWARE ARDUINO !!!")
                    print(tb)
                    print("="*80 + "\n")
                    registrar_ultimo_error("Excepción de Hardware Arduino", hardware_error)
                    error_msg = str(hardware_error)
                    if "PermissionError" in error_msg or "Access is denied" in error_msg or "denegado" in error_msg:
                        error_msg = "Puerto serial ocupado o denegado (¿otra instancia del bot o del panel está abierta?)"
                    yield f"data: ERROR|Fallo de hardware Arduino: {error_msg}\n\n"
                    for tb_line in tb.splitlines():
                        yield f"data: TRACE|{tb_line}\n\n"
                    yield "\n\n"
                
                try:
                    browser.close()
                except Exception as close_err:
                    print(f"[WARNING] Error al cerrar el navegador: {close_err}")
                
        except Exception as e:
            import traceback
            tb = traceback.format_exc()
            print("\n" + "="*80)
            print(f"!!! EXCEPCIÓN NO CONTROLADA EN EL GENERADOR !!!")
            print(tb)
            print("="*80 + "\n")
            registrar_ultimo_error("Excepción no controlada en el generador", e)
            yield f"data: ERROR|Excepción general: {e.__class__.__name__}: {str(e)}\n\n"
            for tb_line in tb.splitlines():
                yield f"data: TRACE|{tb_line}\n\n"
            yield "\n\n"

    return Response(generate(), mimetype='text/plain')

if __name__ == '__main__':
    app.run(port=5174, host='0.0.0.0', debug=True, use_reloader=False)
