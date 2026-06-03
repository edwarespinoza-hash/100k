import os
import re

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"

def generar_cuota(padre_name, cuota_name, mercado_nombre, keyword):
    padre_path = os.path.join(base_dir, padre_name)
    cuota_path = os.path.join(base_dir, cuota_name)
    
    with open(padre_path, 'r', encoding='utf-8') as f:
        padre_lines = f.readlines()
        
    idx_insert = -1
    for i, line in enumerate(padre_lines):
        if "except Exception as e:" in line and "traceback.format_exc()" in padre_lines[i+1]:
            idx_insert = i
            break
            
    if idx_insert == -1:
        print(f"Error parseando {padre_name}")
        return
        
    part1 = "".join(padre_lines[:idx_insert])
    part3 = "".join(padre_lines[idx_insert:])
    
    # Reemplazar Centrar Padre por Click en Cuota
    part1 = part1.replace(f"=== {mercado_nombre} (Centrar Padre) ===", f"=== MERCADO {mercado_nombre} (Click en Cuota) ===")
    
    part2 = f"""
        # === INICIO LÓGICA DE CUOTA ===
        print(f"Buscando botón de cuota para Mercado {mercado_nombre} (keyword: '{keyword}')...")
        js_find_quota_button = \"\"\"
        (args) => {{
            const titulo_objetivo = args[0];
            const targetNorm = titulo_objetivo.normalize("NFD").replace(/[\\\\u0300-\\\\u036f]/g, "").toLowerCase();
            
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            for (let i = 0; i < titulosEls.length; i++) {{
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                const textNorm = texto.normalize("NFD").replace(/[\\\\u0300-\\\\u036f]/g, "").toLowerCase();
                
                if (textNorm === targetNorm) {{
                    mercado = titulosEls[i];
                    while(mercado && mercado.parentElement) {{
                        const pClass = mercado.parentElement.className || "";
                        if (typeof pClass === 'string' && (pClass.includes('eventpage_fe_Markets_sideMarkets') || pClass.includes('eventpage_fe_Markets_container'))) {{
                            break;
                        }}
                        mercado = mercado.parentElement;
                    }}
                    break;
                }}
            }}
            if (!mercado) return {{ error: "No se encontró el contenedor del mercado para cuota" }};
            
            const btns = mercado.querySelectorAll('button');
            for(let b=0; b<btns.length; b++) {{
                const btnText = btns[b].innerText.trim();
                const btnTextNorm = btnText.normalize("NFD").replace(/[\\\\u0300-\\\\u036f]/g, "").toLowerCase();
                if (btnTextNorm.includes('{keyword}')) {{
                    const r = btns[b].getBoundingClientRect();
                    const w_safe = r.width * 0.8;
                    const h_safe = r.height * 0.8;
                    const x_safe = r.x + (r.width * 0.1);
                    const y_safe = r.y + (r.height * 0.1);
                    const rx = x_safe + Math.random() * w_safe;
                    const ry = y_safe + Math.random() * h_safe;
                    return {{ found: true, btn: {{ x: rx, y: ry, text: btnText.split('\\\\n').join(' ') }} }};
                }}
            }}
            return {{ found: false }};
        }}
        \"\"\"
        
        args_cuota = [titulo_dinamico]
        try:
            res_cuota = target_frame.evaluate(js_find_quota_button, args_cuota)
        except Exception as e:
            print(f"ERROR|Fallo al ejecutar JS para cuota: {{str(e)}}")
            return
            
        if not res_cuota.get('found'):
            print(f"ERROR|No se halló el botón de cuota para {mercado_nombre} en el DOM.")
            return
            
        btn_c = res_cuota['btn']
        btn_c_y_abs = btn_c['y'] + iframe_y
        
        necesita_scroll_cuota = not (btn_c_y_abs >= y_min_seguro and btn_c_y_abs <= y_max_seguro)
        
        if necesita_scroll_cuota:
            print(f"INFO|El botón de cuota '{{btn_c['text']}}' está fuera de la zona segura. Scrolleando para hacerlo visible...")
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
                    print(f"OK|Botón de cuota '{{btn_c['text']}}' centrado en zona segura (Y={{btn_c_y_abs:.1f}}).")
                    break
                    
                distancia = (btn_c_y_abs - y_max_seguro) if btn_c_y_abs > y_max_seguro else (y_min_seguro - btn_c_y_abs)
                if distancia > 500: s_amt = 4
                elif distancia > 200: s_amt = 2
                else: s_amt = 1
                
                scroll_dir = -s_amt if btn_c_y_abs > y_max_seguro else s_amt
                mouse._send_raw_cmd(f"SW,{{scroll_dir}}")
                time.sleep(random.uniform(0.15, 0.35))
                scroll_intentos_cuota += 1
                
            if scroll_intentos_cuota >= 60:
                print("WARN|Se superó el límite de scrolls para la cuota. Intentando clic de todas formas.")
        
        print(f"OK|Haciendo click en botón de cuota '{{btn_c['text']}}'...")
        if not mover_y_verificar(btn_c['x'] + iframe_x + OFFSET_MONITOR_X, btn_c_y_abs + OFFSET_MONITOR_Y, f"Cuota {mercado_nombre}", click=True):
            return
        print("OK|Tarea de CLICK EN CUOTA completada con éxito.")
"""
    with open(cuota_path, 'w', encoding='utf-8') as f:
        f.write(part1 + part2 + part3)

generar_cuota("to_n_padre.py", "to_n_cuota.py", "TO(N)", "mas")
generar_cuota("tu_n_padre.py", "tu_n_cuota.py", "TU(N)", "menos")
print("Cuotas TO y TU generadas exitosamente con la regla del manual.")
