import sys
import re
import os
import time
import json
import requests
import ctypes
import random
import traceback
from playwright.sync_api import sync_playwright

# Añadir ruta raíz para imports y hardware
base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, base_dir)
sys.path.insert(0, os.path.join(base_dir, 'Arduino'))

from tinbet.tecnicas import obtener_puertos_activos, activar_ventana_al_frente
from arduino_mouse import ArduinoMouse

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

def ejecutar_padre():
    titulo_objetivo_base = "Total de Goles Más/Menos"
    print(f"=== MERCADO TU(N) (Click en Cuota) ===")
    
    mouse = None
    browser = None
    playwright_context = None
    
    try:
        activar_ventana_al_frente("tinbet")
        mouse = ArduinoMouse()
    except Exception as e:
        print(f"ERROR|No se pudo conectar al puerto COM del Arduino. El puerto puede estar bloqueado por un crasheo previo. Reinicia la consola. Detalle: {e}")
        return
        
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()

        dpi_scale = 1.0
        try:
            hdc = user32.GetDC(0)
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
            user32.ReleaseDC(0, hdc)
            dpi_scale = dpi / 96.0
        except:
            dpi_scale = 1.0
            
        vision_file = os.path.join(base_dir, 'tinbet', 'cuadro_vision.json')
        puntos_file = os.path.join(base_dir, 'tinbet', 'puntos_desplazamiento.json')
        
        if not os.path.exists(vision_file):
            print("ERROR|Falta Cuadro de Visión.")
            return
        if not os.path.exists(puntos_file):
            print("ERROR|Faltan Puntos de Desplazamiento.")
            return
            
        with open(vision_file, 'r') as f: vision_data = json.load(f)
        with open(puntos_file, 'r') as f: ptos_desplazamiento = json.load(f)
        
        y_min_fisico = min(vision_data[0]['y'], vision_data[1]['y'])
        y_max_fisico = max(vision_data[0]['y'], vision_data[1]['y'])
        
        OFFSET_MONITOR_X = 0.0
        OFFSET_MONITOR_Y = 122.4
        try:
            vp_config_path = os.path.join(base_dir, 'tinbet', 'viewport_config.json')
            if os.path.exists(vp_config_path):
                with open(vp_config_path, 'r') as _f:
                    vp_data = json.load(_f)
                    origin = vp_data.get('viewport_origin', {})
                    OFFSET_MONITOR_X = float(origin.get('logical_x', 0.0))
                    OFFSET_MONITOR_Y = float(origin.get('logical_y', 122.4))
        except: pass

        y_min_logico = y_min_fisico / dpi_scale - OFFSET_MONITOR_Y
        y_max_logico = y_max_fisico / dpi_scale - OFFSET_MONITOR_Y
        
        padding = 20
        y_min_seguro = y_min_logico + padding
        y_max_seguro = y_max_logico - padding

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
            print("ERROR|No se encontró navegador corriendo Tinbet.")
            return
            
        playwright_context = sync_playwright().start()
        browser = playwright_context.chromium.connect_over_cdp(f"http://127.0.0.1:{debug_port}")
        context = browser.contexts[0]
        page = None
        for pg in context.pages:
            if target_url in pg.url.lower():
                page = pg
                break
                
        if not page:
            print("ERROR|No se pudo anclar a la pestaña de Tinbet.")
            return
            
        target_frame = None
        for frame in page.frames:
            try:
                if "eventpage_fe_Markets_container" in frame.content():
                    target_frame = frame
                    break
            except: pass
                
        if not target_frame:
            print("ERROR|No iframe con sportsbook.")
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
            
        # Extraer equipos para resolución dinámica
        js_extract_teams = """
        () => {
            let team1 = "Local";
            let team2 = "Visitante";
            const infoBlock = document.querySelector('.eventpage_fe_LiveScoreboard_eventInfoBlock');
            if (infoBlock) {
                const rows = infoBlock.querySelectorAll('table tr.eventpage_fe_LiveScoreboard_tableMain');
                if (rows.length >= 2) {
                    const t1NameEl = rows[0].querySelector('.eventpage_fe_LiveScoreboard_teamNameWithIcon span');
                    const t2NameEl = rows[1].querySelector('.eventpage_fe_LiveScoreboard_teamNameWithIcon span');
                    if (t1NameEl) team1 = t1NameEl.innerText.trim();
                    if (t2NameEl) team2 = t2NameEl.innerText.trim();
                }
            }
            return {team1: team1, team2: team2};
        }
        """
        teams_res = target_frame.evaluate(js_extract_teams)
        t1 = teams_res.get('team1', 'Local')
        t2 = teams_res.get('team2', 'Visitante')
        

        titulo_dinamico = titulo_objetivo_base
        
        n_val = ""
        if len(sys.argv) > 1:
            m_raw = sys.argv[1]
            match = re.search(r'\([-+]?\d+(\.\d+)?\)', m_raw)
            if match:
                n_val = match.group(0).replace('(', '').replace(')', '').replace('+', '').replace('-', '')


        js_find_market = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            const targetNorm = titulo_objetivo.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                const textNorm = texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
                
                if (textNorm === targetNorm || 
                   (targetNorm.includes('handicap asiatico') && textNorm.includes(targetNorm)) ||
                   (targetNorm.includes('resultado del partido') && textNorm.includes('resultado del partido'))) {
                    const rect = titulosEls[i].getBoundingClientRect();
                    return { found: true, index: i, y: rect.y, bottom: rect.bottom, height: rect.height };
                }
            }
            return { found: false };
        }
        """
        
        def mover_y_verificar(target_log_x, target_log_y, name, click=False):
            intentos = 0
            while intentos < 5:
                pt = POINT()
                user32.GetCursorPos(ctypes.byref(pt))
                target_fis_x = target_log_x * dpi_scale
                target_fis_y = target_log_y * dpi_scale
                dist_x = abs(pt.x - target_fis_x)
                dist_y = abs(pt.y - target_fis_y)
                
                if dist_x <= 5 and dist_y <= 5:
                    if click:
                        time.sleep(0.4)
                        mouse._send_raw_cmd("C")
                        time.sleep(0.8)
                    return True
                    
                curr_log_x = pt.x / dpi_scale
                curr_log_y = pt.y / dpi_scale
                dx = int(round(target_log_x - curr_log_x))
                dy = int(round(target_log_y - curr_log_y))
                
                if intentos == 0:
                    print(f"Moviendo ratón hacia '{name}'...")
                else:
                    print(f"Corrigiendo posición hacia '{name}' (Desvío X:{dist_x:.1f} Y:{dist_y:.1f})...")
                    
                mouse._send_raw_cmd(f"M,{dx},{dy}")
                time.sleep(random.uniform(0.03, 0.1))
                intentos += 1
                
            print(f"ERROR|El ratón no pudo alcanzar '{name}' tras 5 intentos.")
            return False
            
        print(f"Buscando mercado '{titulo_dinamico}' en DOM...")
        
        res_check = target_frame.evaluate(js_find_market, titulo_dinamico)
        if not res_check.get('found'):
            print("ERROR|No se halló el mercado en el DOM.")
            return
            
        m_y_check = res_check['y'] + iframe_y
        necesita_scroll_padre = not (m_y_check >= y_min_seguro and m_y_check <= y_max_seguro)

        if necesita_scroll_padre:
            scroll_intentos = 0
            safe_pt = random.choice(ptos_desplazamiento)
            target_fx = safe_pt['x']
            target_fy = safe_pt['y']
            
            if not mover_y_verificar(target_fx / dpi_scale, target_fy / dpi_scale, "punto seguro de desplazamiento"):
                return
            
            while scroll_intentos < 60:
                res = target_frame.evaluate(js_find_market, titulo_dinamico)
                if not res.get('found'):
                    print("ERROR|No se halló el mercado en el DOM durante el scroll.")
                    return
                    
                m_y = res['y'] + iframe_y
                
                if m_y >= y_min_seguro and m_y <= y_max_seguro:
                    print(f"OK|Mercado '{titulo_dinamico}' está centrado en zona segura (Y={m_y:.1f}).")
                    break
                
                distancia = (m_y - y_max_seguro) if m_y > y_max_seguro else (y_min_seguro - m_y)
                if distancia > 500: s_amt = 4
                elif distancia > 200: s_amt = 2
                else: s_amt = 1
                
                scroll_dir = -s_amt if m_y > y_max_seguro else s_amt
                mouse._send_raw_cmd(f"SW,{scroll_dir}")
                time.sleep(random.uniform(0.15, 0.35))
                scroll_intentos += 1
                
            if scroll_intentos >= 60:
                print("WARN|Se superó el límite de scrolls. Continuando con la posición actual.")
        else:
            print(f"OK|Mercado '{titulo_dinamico}' ya estaba visible en zona segura (Y={m_y_check:.1f}). Omitiendo scroll inútil.")

        js_inspect_buttons = """
        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            let targetH3 = null;
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo || 
                   (titulo_objetivo.includes('Handicap asiático') && texto.includes(titulo_objetivo)) ||
                   (titulo_objetivo.includes('Resultado del Partido') && texto.includes('Resultado del Partido'))) {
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
            
            const expandedEl = targetH3.closest('[aria-expanded]') || (mercado ? mercado.querySelector('[aria-expanded]') : null);
            if (expandedEl) {
                const is_expanded = expandedEl.getAttribute('aria-expanded') === 'true';
                if (!is_expanded) {
                    const r = targetH3.getBoundingClientRect();
                    const w_safe = r.width * 0.8;
                    const h_safe = r.height * 0.8;
                    const x_safe = r.x + (r.width * 0.1);
                    const y_safe = r.y + (r.height * 0.1);
                    const rx = x_safe + Math.random() * w_safe;
                    const ry = y_safe + Math.random() * h_safe;
                    data.action1_needed = true;
                    data.btn1 = { x: rx, y: ry };
                }
            }
            
            const btns = mercado.querySelectorAll('button.eventpage_fe_Markets_saButton');
            for (let b = 0; b < btns.length; b++) {
                const icono = btns[b].querySelector('.eventpage_fe_Markets_saButtonIcon');
                if (icono) {
                    const url = icono.getAttribute('url') || "";
                    if (url.includes('sliders.svg')) {
                        const is_selected = btns[b].classList.contains('eventpage_fe_Markets_selected');
                        if (!is_selected) {
                            const r = btns[b].getBoundingClientRect();
                            const w_safe = r.width * 0.8;
                            const h_safe = r.height * 0.8;
                            const x_safe = r.x + (r.width * 0.1);
                            const y_safe = r.y + (r.height * 0.1);
                            const rx = x_safe + Math.random() * w_safe;
                            const ry = y_safe + Math.random() * h_safe;
                            data.action2_needed = true;
                            data.btn2 = { x: rx, y: ry };
                        }
                        break;
                    }
                }
            }
            return data;
        }
        """
        
        res = target_frame.evaluate(js_inspect_buttons, titulo_dinamico)
        if "error" in res:
            print(f"ERROR|{res['error']}")
            return
            
        if res.get('action1_needed'):
            print("INFO|Mercado comprimido. Desplegando...")
            b1 = res['btn1']
            b1_y_abs = b1['y'] + iframe_y
            if b1_y_abs >= y_min_logico and b1_y_abs <= y_max_logico:
                if not mover_y_verificar(b1['x'] + iframe_x + OFFSET_MONITOR_X, b1['y'] + iframe_y + OFFSET_MONITOR_Y, "Título para expandir", click=True):
                    return
            else:
                print("ERROR|El título quedó fuera del cuadro de visión.")
        else:
            print("OK|El mercado ya estaba expandido (aria-expanded='true').")

        res2 = target_frame.evaluate(js_inspect_buttons, titulo_dinamico)
        if res2.get('action2_needed'):
            b2 = res2['btn2']
            b2_y_abs = b2['y'] + iframe_y
            if b2_y_abs >= y_min_logico and b2_y_abs <= y_max_logico:
                if not mover_y_verificar(b2['x'] + iframe_x + OFFSET_MONITOR_X, b2['y'] + iframe_y + OFFSET_MONITOR_Y, "Botón Vista de Lista (Sliders)", click=True):
                    return
            else:
                print("ERROR|El botón Sliders quedó fuera del cuadro de visión.")
        else:
            print("OK|La vista de lista (Sliders) ya está activa o no es aplicable.")

        print("OK|Tarea de APERTURA Y DESPLIEGUE de PADRE completada con éxito.")


        # === INICIO LÓGICA DE CUOTA ===
        print(f"Buscando botón de cuota para Mercado TU(N)...")
        js_find_quota_button = """
        (args) => {
            const titulo_objetivo = args[0];
            const targetNorm = titulo_objetivo.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
            
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                const textNorm = texto.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
                if (textNorm === targetNorm) {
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
            if (!mercado) return { error: "No se encontró el contenedor del mercado para cuota" };
            
            const btns = mercado.querySelectorAll('button');
            for(let b=0; b<btns.length; b++) {
                const btnText = btns[b].innerText.trim();
                const btnTextNorm = btnText.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
                const targetN = args[1] || "";
                if (btnTextNorm.includes('menos') && (targetN === "" || btnTextNorm.includes(targetN))) {
                    const r = btns[b].getBoundingClientRect();
                    const w_safe = r.width * 0.8;
                    const h_safe = r.height * 0.8;
                    const x_safe = r.x + (r.width * 0.1);
                    const y_safe = r.y + (r.height * 0.1);
                    const rx = x_safe + Math.random() * w_safe;
                    const ry = y_safe + Math.random() * h_safe;
                    return { found: true, btn: { x: rx, y: ry, text: btnText.split('\\n').join(' ') } };
                }
            }
            return { found: false };
        }
        """
        
        args_cuota = [titulo_dinamico, n_val]
        try:
            res_cuota = target_frame.evaluate(js_find_quota_button, args_cuota)
        except Exception as e:
            print(f"ERROR|Fallo al ejecutar JS para cuota: {str(e)}")
            return
            
        if not res_cuota.get('found'):
            print(f"ERROR|No se halló el botón de cuota para TU(N) en el DOM.")
            return
            
        btn_c = res_cuota['btn']
        btn_c_y_abs = btn_c['y'] + iframe_y
        
        necesita_scroll_cuota = not (btn_c_y_abs >= y_min_seguro and btn_c_y_abs <= y_max_seguro)
        
        if necesita_scroll_cuota:
            print(f"INFO|El botón de cuota '{btn_c['text']}' está fuera de la zona segura. Scrolleando para hacerlo visible...")
            safe_pt = random.choice(ptos_desplazamiento)
            target_fx = safe_pt['x']
            target_fy = safe_pt['y']
            
            if not mover_y_verificar(target_fx / dpi_scale, target_fy / dpi_scale, "punto seguro de desplazamiento"):
                return
                
            scroll_intentos_cuota = 0
            while scroll_intentos_cuota < 60:
                res_cuota_re = target_frame.evaluate(js_find_quota_button, args_cuota)
                if not res_cuota_re.get('found'):
                    print("ERROR|Botón de cuota perdido durante el scroll.")
                    return
                btn_c = res_cuota_re['btn']
                btn_c_y_abs = btn_c['y'] + iframe_y
                
                if btn_c_y_abs >= y_min_seguro and btn_c_y_abs <= y_max_seguro:
                    print(f"OK|Botón de cuota '{btn_c['text']}' centrado en zona segura (Y={btn_c_y_abs:.1f}).")
                    break
                    
                distancia = (btn_c_y_abs - y_max_seguro) if btn_c_y_abs > y_max_seguro else (y_min_seguro - btn_c_y_abs)
                if distancia > 500: s_amt = 4
                elif distancia > 200: s_amt = 2
                else: s_amt = 1
                
                scroll_dir = -s_amt if btn_c_y_abs > y_max_seguro else s_amt
                mouse._send_raw_cmd(f"SW,{scroll_dir}")
                time.sleep(random.uniform(0.15, 0.35))
                scroll_intentos_cuota += 1
                
            if scroll_intentos_cuota >= 60:
                print("WARN|Se superó el límite de scrolls para la cuota. Intentando clic de todas formas.")
        
        print(f"OK|Haciendo click en botón de cuota '{btn_c['text']}'...")
        if not mover_y_verificar(btn_c['x'] + iframe_x + OFFSET_MONITOR_X, btn_c_y_abs + OFFSET_MONITOR_Y, f"Cuota TU(N)", click=True):
            return
        print("OK|Tarea de CLICK EN CUOTA completada con éxito.")
            
    except Exception as e:
        err_str = traceback.format_exc().replace('\\n', ' ')
        print(f"ERROR|Fallo imprevisto en la regla de Padre: {str(e)} -> {err_str}")
    finally:
        if browser:
            try: browser.close()
            except: pass
        if playwright_context:
            try: playwright_context.stop()
            except: pass
        if mouse:
            try: mouse.close()
            except: pass

if __name__ == '__main__':
    ejecutar_padre()
