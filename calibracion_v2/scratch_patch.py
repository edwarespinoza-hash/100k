import os
import re

base_dirs = [
    r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio",
    r"d:\100k\calibracion_v2\tinbet\futbol\reglas_finales"
]

patch_code = """        necesita_scroll_cuota = not (btn_c_y_abs >= y_min_seguro and btn_c_y_abs <= y_max_seguro)
        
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
                import time
                time.sleep(random.uniform(0.15, 0.35))
                scroll_intentos_cuota += 1
                
            if scroll_intentos_cuota >= 60:
                print("WARN|Se superó el límite de scrolls para la cuota. Intentando clic de todas formas.")
        
        print(f"OK|Haciendo click en botón de cuota '{btn_c['text']}'...")
        if not mover_y_verificar(btn_c['x'] + iframe_x + OFFSET_MONITOR_X, btn_c_y_abs + OFFSET_MONITOR_Y, \\g<1>, click=True):
            return
        print("OK|Tarea de CLICK EN CUOTA completada con éxito.")"""

regex_pattern = r"        if btn_c_y_abs >= y_min_logico and btn_c_y_abs <= y_max_logico:\s*print\(f\"OK\|Botón de cuota '\{btn_c\['text'\]\}' está en zona segura\. Haciendo click\.\.\.\"\)\s*if not mover_y_verificar\(btn_c\['x'\] \+ iframe_x \+ OFFSET_MONITOR_X, btn_c_y_abs \+ OFFSET_MONITOR_Y, (f\"[^\"]+\"), click=True\):\s*return\s*print\(\"OK\|Tarea de CLICK EN CUOTA completada con éxito\.\"\)\s*else:\s*print\(\"ERROR\|El botón de cuota quedó fuera del cuadro de visión físico\.\"\)\s*return"

for d in base_dirs:
    if os.path.exists(d):
        for f in os.listdir(d):
            if f.endswith("_cuota.py"):
                path = os.path.join(d, f)
                with open(path, "r", encoding="utf-8") as file:
                    content = file.read()
                
                if re.search(regex_pattern, content):
                    new_content = re.sub(regex_pattern, patch_code, content)
                    with open(path, "w", encoding="utf-8") as file:
                        file.write(new_content)
                    print(f"Patcheado: {f}")
                else:
                    print(f"Saltado (no match o ya patcheado): {f}")
