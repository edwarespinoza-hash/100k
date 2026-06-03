from flask import Flask, request, jsonify, Response, send_from_directory
import os
import json
import time
import requests
import psutil
import ctypes
import sys

# Windows API para cursor y DPI
user32 = ctypes.windll.user32
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

# Hacemos la app DPI Aware de forma GLOBAL para que la captura sea física y no lógica
try:
    user32.SetProcessDPIAware()
except Exception:
    pass

def get_dpi_scale() -> float:
    try:
        return user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0

# Conectar con la carpeta original Arduino
base_dir = os.path.dirname(os.path.abspath(__file__))
arduino_path = os.path.join(base_dir, "..", "Arduino")
if arduino_path not in sys.path:
    sys.path.append(arduino_path)


import re
def normalizar_nombre_mercado(mercado):
    m = mercado.lower()
    m = re.sub(r'\([-+]?\d+(\.\d+)?\)', '(n)', m)
    m_safe = m.replace(' ', '_').replace('(', '_').replace(')', '')
    if m_safe.endswith('_'):
        m_safe = m_safe[:-1]
    return m_safe

app = Flask(__name__)

def obtener_puertos_activos():
    puertos = []
    try:
        # Usa psutil para encontrar todos los puertos en LISTEN de los procesos de browser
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
        print("Error obteniendo puertos con psutil:", e)
    return puertos

def buscar_pestana_en_chrome(casa):
    candidate_ports = list(range(9222, 9231)) + list(range(9232, 9260)) + [50000, 50001, 50002, 50003, 50004, 50005]
    
    # Agregar los puertos exactos detectados de los procesos en ejecución (AdsPower suele usar puertos dinámicos altos)
    puertos_reales = obtener_puertos_activos()
    for p in puertos_reales:
        if p not in candidate_ports:
            candidate_ports.insert(0, p) # Ponerlos primero como prioridad
            
    for port in candidate_ports:
        try:
            r = requests.get(f'http://127.0.0.1:{port}/json', timeout=0.6)
            if r.status_code == 200:
                tabs = r.json()
                for tab in tabs:
                    url = tab.get('url', '').lower()
                    title = tab.get('title', '').lower()
                    # Buscar la casa en la URL o en el título para más seguridad
                    if casa.lower() in url or casa.lower() in title:
                        return True, port, tab.get('title', '')
        except Exception:
            pass
    return False, None, None

# Configuración de CORS
@app.after_request
def after_request(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
    response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE,OPTIONS')
    return response

# Variable para almacenar URL y estado
url_capturada = ''

@app.route('/')
def index():
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), 'index.html')

@app.route('/<path:path>')
def serve_static(path):
    return send_from_directory(os.path.dirname(os.path.abspath(__file__)), path)

@app.route('/api/v2/lista_mercados', methods=['GET'])
def get_lista_mercados():
    try:
        casa = request.args.get('casa', 'tinbet').lower()
        deporte_raw = request.args.get('deporte', 'Fútbol').lower()
        
        deporte_folder = deporte_raw
        if 'fútbol' in deporte_folder or 'futbol' in deporte_folder: deporte_folder = 'futbol'
        elif 'tenis' in deporte_folder or 'tennis' in deporte_folder: deporte_folder = 'tenis'
        elif 'baloncesto' in deporte_folder or 'basket' in deporte_folder: deporte_folder = 'baloncesto'
        elif 'beisbol' in deporte_folder or 'béisbol' in deporte_folder or 'baseball' in deporte_folder: deporte_folder = 'beisbol'
        else: deporte_folder = deporte_folder.replace(' ', '_')
        
        base_dir_app = os.path.dirname(os.path.abspath(__file__))
        ruta_json = os.path.join(base_dir_app, 'mercados_importantes.json')
        if os.path.exists(ruta_json):
            with open(ruta_json, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            base_dir = os.path.dirname(os.path.abspath(__file__))
            intermedio_dir = os.path.join(base_dir, casa, deporte_folder, 'paso_intermedio')
            final_dir = os.path.join(base_dir, casa, deporte_folder, 'reglas_finales')
            
            if "mercados" in data:
                new_mercados = []
                aprobados_file = os.path.join(final_dir, 'aprobados.json')
                aprobados_list = []
                if os.path.exists(aprobados_file):
                    try:
                        with open(aprobados_file, 'r', encoding='utf-8') as fa:
                            aprobados_list = json.load(fa)
                    except: pass
                    
                for m in data["mercados"]:
                    m_safe = normalizar_nombre_mercado(m)
                    padre_file = f"{m_safe}_padre.py"
                    cuota_file = f"{m_safe}_cuota.py"
                    estado = "plomo"
                    
                    if deporte_raw:
                        if m in aprobados_list:
                            estado = "verde"
                        elif os.path.exists(os.path.join(final_dir, cuota_file)) or os.path.exists(os.path.join(intermedio_dir, cuota_file)) or os.path.exists(os.path.join(intermedio_dir, padre_file)):
                            estado = "amarillo"
                        
                    new_mercados.append({"nombre": m, "estado": estado})
                data["mercados"] = new_mercados
                    
            return jsonify(data), 200
        else:
            return jsonify({"mercados": []}), 404
    except Exception as e:
        return jsonify({"error": str(e), "mercados": []}), 500

@app.route('/api/v2/probar_regla_cuota', methods=['POST', 'OPTIONS'])
def probar_regla_cuota():
    if request.method == 'OPTIONS': return jsonify({}), 200
    data = request.json or {}
    casa = data.get('casa', 'tinbet').lower()
    deporte = data.get('deporte', 'Fútbol').lower()
    mercado = data.get('mercado', '')
    
    deporte_folder = deporte
    if 'fútbol' in deporte_folder or 'futbol' in deporte_folder: deporte_folder = 'futbol'
    elif 'tenis' in deporte_folder or 'tennis' in deporte_folder: deporte_folder = 'tenis'
    elif 'baloncesto' in deporte_folder or 'basket' in deporte_folder: deporte_folder = 'baloncesto'
    elif 'beisbol' in deporte_folder or 'béisbol' in deporte_folder or 'baseball' in deporte_folder: deporte_folder = 'beisbol'
    else: deporte_folder = deporte_folder.replace(' ', '_')
    
    m_safe = normalizar_nombre_mercado(mercado)
    cuota_file = f"{m_safe}_cuota.py"
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(base_dir, casa, deporte_folder, 'paso_intermedio', cuota_file)
    if not os.path.exists(script_path):
        script_path = os.path.join(base_dir, casa, deporte_folder, 'reglas_finales', cuota_file)
        
    if not os.path.exists(script_path):
        return Response(f"data: ERROR|Script {cuota_file} no existe.\n\n", mimetype='text/plain')
        
    def generate():
        try:
            yield f"data: [LAB] Probando Cuota (Anti-Bot): {cuota_file}...\n\n"
            import subprocess
            process = subprocess.Popen([sys.executable, "-X", "utf8", script_path, mercado], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', cwd=base_dir)
            for line in iter(process.stdout.readline, ''):
                yield f"data: {line.strip()}\n\n"
            process.stdout.close()
            process.wait()
            yield f"data: DONE|Prueba de Cuota finalizada.\n\n"
        except Exception as e:
            import traceback
            err_str = traceback.format_exc().replace('\n', ' ')
            yield f"data: ERROR|Fallo interno en servidor: {str(e)} - {err_str}\n\n"
    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/promover_regla', methods=['POST', 'OPTIONS'])
def promover_regla():
    if request.method == 'OPTIONS': return jsonify({}), 200
    data = request.json or {}
    casa = data.get('casa', 'tinbet').lower()
    deporte = data.get('deporte', 'Fútbol').lower()
    mercado = data.get('mercado', '')
    
    deporte_folder = deporte
    if 'fútbol' in deporte_folder or 'futbol' in deporte_folder: deporte_folder = 'futbol'
    elif 'tenis' in deporte_folder or 'tennis' in deporte_folder: deporte_folder = 'tenis'
    elif 'baloncesto' in deporte_folder or 'basket' in deporte_folder: deporte_folder = 'baloncesto'
    elif 'beisbol' in deporte_folder or 'béisbol' in deporte_folder or 'baseball' in deporte_folder: deporte_folder = 'beisbol'
    else: deporte_folder = deporte_folder.replace(' ', '_')
    
    m_safe = normalizar_nombre_mercado(mercado)
    archivos = [f"{m_safe}_cuota.py"]
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    intermedio_dir = os.path.join(base_dir, casa, deporte_folder, 'paso_intermedio')
    final_dir = os.path.join(base_dir, casa, deporte_folder, 'reglas_finales')
    
    os.makedirs(final_dir, exist_ok=True)
    movidos = 0
    import shutil
    
    for arc in archivos:
        src = os.path.join(intermedio_dir, arc)
        dst = os.path.join(final_dir, arc)
        if os.path.exists(src):
            shutil.move(src, dst)
            movidos += 1
            
    if movidos > 0:
        return jsonify({"status": "success", "message": f"Regla '{mercado}' promovida a Verde (Regla Autónoma)."})
    else:
        return jsonify({"status": "error", "message": "Los scripts no existen en paso intermedio o ya fueron movidos."})

@app.route('/api/v2/toggle_aprobacion', methods=['POST', 'OPTIONS'])
def toggle_aprobacion():
    if request.method == 'OPTIONS': return jsonify({}), 200
    data = request.json or {}
    casa = data.get('casa', 'tinbet').lower()
    deporte = data.get('deporte', 'Fútbol').lower()
    mercado = data.get('mercado', '')
    import re
    mercado_gen = re.sub(r'\([-+]?\d+(\.\d+)?\)', '(N)', mercado)
    accion = data.get('accion', 'aprobar')
    
    deporte_folder = deporte
    if 'fútbol' in deporte_folder or 'futbol' in deporte_folder: deporte_folder = 'futbol'
    elif 'tenis' in deporte_folder or 'tennis' in deporte_folder: deporte_folder = 'tenis'
    elif 'baloncesto' in deporte_folder or 'basket' in deporte_folder: deporte_folder = 'baloncesto'
    elif 'beisbol' in deporte_folder or 'béisbol' in deporte_folder or 'baseball' in deporte_folder: deporte_folder = 'beisbol'
    else: deporte_folder = deporte_folder.replace(' ', '_')
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    final_dir = os.path.join(base_dir, casa, deporte_folder, 'reglas_finales')
    os.makedirs(final_dir, exist_ok=True)
    aprobados_file = os.path.join(final_dir, 'aprobados.json')
    
    aprobados_list = []
    if os.path.exists(aprobados_file):
        try:
            with open(aprobados_file, 'r', encoding='utf-8') as fa:
                aprobados_list = json.load(fa)
        except: pass
        
    if accion == 'aprobar':
        if mercado_gen not in aprobados_list:
            aprobados_list.append(mercado_gen)
    elif accion == 'desaprobar':
        if mercado_gen in aprobados_list:
            aprobados_list.remove(mercado_gen)
            
    with open(aprobados_file, 'w', encoding='utf-8') as fw:
        json.dump(aprobados_list, fw, ensure_ascii=False, indent=4)
        
    estado_str = "Aprobado" if accion == 'aprobar' else "Desaprobado"
    return jsonify({"status": "success", "message": f"Mercado '{mercado}' marcado como {estado_str}."})

@app.route('/api/v2/probar_regla_padre', methods=['POST', 'OPTIONS'])
def probar_regla_padre():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', 'tinbet').lower()
    deporte = data.get('deporte', 'soccer').lower()
    mercado = data.get('mercado', '')
    
    if deporte == "soccer": deporte = "futbol"
    
    m_safe = normalizar_nombre_mercado(mercado)
    padre_file = f"{m_safe}_padre.py"
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    script_path = os.path.join(base_dir, casa, deporte, 'paso_intermedio', padre_file)
    
    if not os.path.exists(script_path):
        script_path = os.path.join(base_dir, casa, deporte, 'reglas_finales', padre_file)
        
    if not os.path.exists(script_path):
        def nf_gen():
            yield f"data: ERROR|Script {padre_file} no existe. Aún no se ha creado esta regla.\n\n"
        return Response(nf_gen(), mimetype='text/plain')
        
    def generate():
        try:
            yield f"data: [LAB] Ejecutando regla intermedia física: {padre_file}...\n\n"
            import subprocess
            process = subprocess.Popen([sys.executable, "-X", "utf8", script_path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', cwd=base_dir)
            for line in iter(process.stdout.readline, ''):
                yield f"data: {line.strip()}\n\n"
            process.stdout.close()
            process.wait()
            yield f"data: DONE|Ejecución finalizada.\n\n"
        except Exception as e:
            import traceback
            err_str = traceback.format_exc().replace('\n', ' ')
            yield f"data: ERROR|Fallo interno en servidor: {str(e)} - {err_str}\n\n"

    return Response(generate(), mimetype='text/plain')


@app.route('/api/v2/tecnica/padres', methods=['POST', 'OPTIONS'])
def tecnica_padres():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"}), 400

    def generate():
        import importlib
        try:
            modulo_tecnicas = importlib.import_module(f"{casa}.tecnicas")
            if hasattr(modulo_tecnicas, 'probar_padres_stream'):
                yield from modulo_tecnicas.probar_padres_stream(casa)
            else:
                yield f"data: ERROR|El módulo de {casa} no tiene la función probar_padres_stream.\n\n"
        except ImportError as e:
            yield f"data: ERROR|No se pudo importar las técnicas para {casa} ({e}). ¿Creaste el archivo {casa}/tecnicas.py?\n\n"
        except Exception as e:
            yield f"data: ERROR|Error de ejecución en técnicas: {str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/tecnica/marcador', methods=['POST', 'OPTIONS'])
def tecnica_marcador():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"}), 400

    def generate():
        import importlib
        try:
            modulo_tecnicas = importlib.import_module(f"{casa}.tecnicas")
            if hasattr(modulo_tecnicas, 'extraer_marcador_stream'):
                yield from modulo_tecnicas.extraer_marcador_stream()
            else:
                yield f"data: ERROR|El módulo de {casa} no tiene la función extraer_marcador_stream.\n\n"
        except ImportError as e:
            yield f"data: ERROR|No se pudo importar las técnicas para {casa} ({e}). ¿Creaste el archivo {casa}/tecnicas.py?\n\n"
        except Exception as e:
            yield f"data: ERROR|Error de ejecución en técnicas: {str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/tecnica/titulos', methods=['POST', 'OPTIONS'])
def tecnica_titulos():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"}), 400

    def generate():
        import importlib
        try:
            modulo_tecnicas = importlib.import_module(f"{casa}.tecnicas")
            if hasattr(modulo_tecnicas, 'probar_titulos_stream'):
                yield from modulo_tecnicas.probar_titulos_stream(casa)
            else:
                yield f"data: ERROR|El módulo de {casa} no tiene la función probar_titulos_stream.\n\n"
        except Exception as e:
            yield f"data: ERROR|Error de ejecución en técnicas: {str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/buscar_casa', methods=['POST', 'OPTIONS'])
def buscar_casa():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    
    data = request.json or {}
    casa = data.get('casa', '')
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"})
        
    encontrado, port, title = buscar_pestana_en_chrome(casa)
    if encontrado:
        return jsonify({"status": "success", "message": f"Pestaña de {casa} encontrada (Puerto {port})."})
    else:
        return jsonify({"status": "not_found", "message": f"No se encontró pestaña de {casa} en el navegador."})

@app.route('/api/v2/tecnica/despliegue', methods=['POST', 'OPTIONS'])
def tecnica_despliegue():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    titulo = data.get('titulo', '')
    
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"}), 400
    if not titulo:
        return jsonify({"status": "error", "message": "Título no especificado"}), 400

    def generate():
        import importlib
        try:
            modulo_tecnicas = importlib.import_module(f"{casa}.tecnicas")
            if hasattr(modulo_tecnicas, 'probar_despliegue_stream'):
                yield from modulo_tecnicas.probar_despliegue_stream(casa, titulo)
            else:
                yield f"data: ERROR|El módulo de {casa} no tiene la función probar_despliegue_stream.\n\n"
        except Exception as e:
            yield f"data: ERROR|Error de ejecución en técnicas: {str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/tecnica/cuotas', methods=['POST', 'OPTIONS'])
def tecnica_cuotas():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    titulo = data.get('titulo', '')
    
    if not casa:
        return jsonify({"status": "error", "message": "Casa no especificada"}), 400
    if not titulo:
        return jsonify({"status": "error", "message": "Título no especificado"}), 400

    def generate():
        import importlib
        try:
            modulo_tecnicas = importlib.import_module(f"{casa}.tecnicas")
            if hasattr(modulo_tecnicas, 'probar_cuotas_stream'):
                yield from modulo_tecnicas.probar_cuotas_stream(casa, titulo)
            else:
                yield f"data: ERROR|El módulo de {casa} no tiene la función probar_cuotas_stream.\n\n"
        except Exception as e:
            yield f"data: ERROR|Error de ejecución en técnicas: {str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/test_market', methods=['POST', 'OPTIONS'])
def test_market():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    mercado = data.get('mercado', 'Desconocido')
    palabra = data.get('palabra_clave', '')
    
    return jsonify({
        "status": "success",
        "message": f"Simulando prueba rápida para mercado '{mercado}' buscando la palabra '{palabra}' en el título..."
    })

@app.route('/api/v2/capture_mouse', methods=['POST', 'OPTIONS'])
def capture_mouse():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    if not casa: casa = "global"

    def generate():
        try:
            save_dir = os.path.join(base_dir, casa)
            os.makedirs(save_dir, exist_ok=True)
            num_points = 5
            
            yield f"data: [SISTEMA] Iniciando captura de {num_points} puntos para la casa {casa.upper()}...\n\n"
            yield f"data: Mueve el ratón al punto 1 y déjalo inmóvil durante 3 segundos.\n\n"
            
            def _get_pos():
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
                        
                        if len(points) >= num_points: break
                        
                        while True:
                            time.sleep(0.1)
                            nx, ny = _get_pos()
                            if nx != cx or ny != cy: break
                        last_x, last_y = _get_pos()
                        stationary_time = 0.0
                else:
                    last_x, last_y = cx, cy
                    stationary_time = 0.0

            file_path = os.path.join(save_dir, "puntos_desplazamiento.json")
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(points, f, indent=4)
                
            yield f"data: SUCCESS|Archivo guardado en {file_path}\n\n"
        except Exception as e:
            yield f"data: ERROR|{str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/capture_vision_box', methods=['POST', 'OPTIONS'])
def capture_vision_box():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    if not casa: casa = "global"

    def generate():
        try:
            save_dir = os.path.join(base_dir, casa)
            os.makedirs(save_dir, exist_ok=True)
            num_points = 2
            
            yield f"data: [SISTEMA] Iniciando captura de Cuadro de Visión ({num_points} puntos) para la casa {casa.upper()}...\n\n"
            yield f"data: Mueve el ratón a la esquina SUPERIOR-IZQUIERDA y déjalo inmóvil durante 3 segundos.\n\n"
            
            def _get_pos():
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
                        
                        if len(points) == 1:
                            yield f"data: ✓ Punto 1 capturado. Mueve el ratón a la esquina INFERIOR-DERECHA y espera 3 segundos.\n\n"
                        elif len(points) >= num_points: 
                            break
                        
                        while True:
                            time.sleep(0.1)
                            nx, ny = _get_pos()
                            if nx != cx or ny != cy: break
                        last_x, last_y = _get_pos()
                        stationary_time = 0.0
                else:
                    last_x, last_y = cx, cy
                    stationary_time = 0.0

            file_path = os.path.join(save_dir, "cuadro_vision.json")
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(points, f, indent=4)
                
            yield f"data: SUCCESS|Cuadro de visión guardado en {file_path}\n\n"
        except Exception as e:
            yield f"data: ERROR|{str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

@app.route('/api/v2/test_mouse', methods=['POST', 'OPTIONS'])
def test_mouse():
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    data = request.json or {}
    casa = data.get('casa', '').lower()
    if not casa: casa = "global"

    def generate():
        try:
            from arduino_mouse import ArduinoMouse
            
            file_path = os.path.join(base_dir, casa, "puntos_desplazamiento.json")
            if not os.path.exists(file_path):
                yield f"data: ERROR|No existe calibración para {casa.upper()}. Captura los puntos primero.\n\n"
                return
                
            with open(file_path, 'r', encoding='utf-8') as f:
                puntos = json.load(f)
                
            if not puntos or len(puntos) != 5:
                yield f"data: ERROR|El archivo de puntos debe contener 5 puntos.\n\n"
                return

            yield f"data: [ARDUINO] Conectando al hardware Arduino Mouse...\n\n"
            dpi_scale = get_dpi_scale()
            
            try:
                with ArduinoMouse() as mouse:
                    yield f"data: ✓ Arduino conectado exitosamente.\n\n"
                    for i, p in enumerate(puntos):
                        tx, ty = int(p["x"]), int(p["y"])
                        
                        pt_cur = POINT()
                        user32.GetCursorPos(ctypes.byref(pt_cur))
                        cx, cy = pt_cur.x, pt_cur.y
                        
                        dx = int(round((tx - cx) / dpi_scale))
                        dy = int(round((ty - cy) / dpi_scale))
                        
                        cmd = f"M,{dx},{dy}"
                        if not mouse._send_raw_cmd(cmd):
                            yield f"data: ERROR|El hardware no confirmó el movimiento.\n\n"
                            return
                        time.sleep(1.0)
                        
                        pt_after = POINT()
                        user32.GetCursorPos(ctypes.byref(pt_after))
                    
                    yield f"data: SUCCESS|La prueba física fue completada con éxito.\n\n"
            except Exception as e:
                yield f"data: ERROR|Fallo Arduino: {str(e)}\n\n"
        except ImportError:
            yield f"data: ERROR|No se pudo importar ArduinoMouse desde la carpeta de hardware.\n\n"
        except Exception as e:
            yield f"data: ERROR|{str(e)}\n\n"

    return Response(generate(), mimetype='text/plain')

if __name__ == "__main__":
    print("=======================================")
    print("  Iniciando Servidor Calibración V2")
    print("  Puerto: 5002")
    print("=======================================")
    # Ejecuta el servidor en el puerto 5002
    app.run(host='0.0.0.0', port=5002, debug=True)
