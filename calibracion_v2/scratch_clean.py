import os

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"

def generar_cuota_limpia(padre_name, cuota_name, mercado, arg1_name, arg2_name, match_logic):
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
    
    part2 = f"""
        # === INICIO LÓGICA DE CUOTA ===
        print(f"Buscando botón de cuota para Mercado {mercado}...")
        js_find_quota_button = \"\"\"
        (args) => {{
            const titulo_objetivo = args[0];
            const {arg1_name} = args[1];
            const {arg2_name} = args[2];
            
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            let mercado = null;
            for (let i = 0; i < titulosEls.length; i++) {{
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                if (texto === titulo_objetivo || 
                   (titulo_objetivo.includes('Handicap asiático') && texto.includes(titulo_objetivo)) ||
                   (titulo_objetivo.includes('Doble Oportunidad') && texto.includes('Doble Oportunidad'))) {{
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
{match_logic}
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
        
        args_cuota = [titulo_dinamico, t1, t2]
        try:
            res_cuota = target_frame.evaluate(js_find_quota_button, args_cuota)
        except Exception as e:
            print(f"ERROR|Fallo al ejecutar JS para cuota: {{str(e)}}")
            return
            
        if not res_cuota.get('found'):
            print(f"ERROR|No se halló el botón de cuota para {mercado} en el DOM.")
            return
            
        btn_c = res_cuota['btn']
        btn_c_y_abs = btn_c['y'] + iframe_y
        
        if btn_c_y_abs >= y_min_logico and btn_c_y_abs <= y_max_logico:
            print(f"OK|Botón de cuota '{{btn_c['text']}}' está en zona segura. Haciendo click...")
            if not mover_y_verificar(btn_c['x'] + iframe_x + OFFSET_MONITOR_X, btn_c_y_abs + OFFSET_MONITOR_Y, f"Cuota {mercado}", click=True):
                return
            print("OK|Tarea de CLICK EN CUOTA completada con éxito.")
        else:
            print("ERROR|El botón de cuota quedó fuera del cuadro de visión físico.")
            return
            
"""
    with open(cuota_path, 'w', encoding='utf-8') as f:
        part1 = part1.replace(f"=== {mercado} (Centrar Padre) ===", f"=== MERCADO {mercado} (Click en Cuota) ===")
        f.write(part1 + part2 + part3)

m_1x = "                if (btnText.includes(t1_name) && btnText.includes('Empate')) {"
generar_cuota_limpia("1x_padre.py", "1x_cuota.py", "1X", "t1_name", "t2_name_dummy", m_1x)

m_x2 = "                if (btnText.includes('Empate') && btnText.includes(t2_name)) {"
generar_cuota_limpia("x2_padre.py", "x2_cuota.py", "X2", "t1_name_dummy", "t2_name", m_x2)

m_12 = "                if (btnText.includes(t1_name) && btnText.includes(t2_name)) {"
generar_cuota_limpia("12_padre.py", "12_cuota.py", "12", "t1_name", "t2_name", m_12)

print("Generados limpios exitosamente.")
