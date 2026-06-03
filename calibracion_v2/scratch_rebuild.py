import os

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"

def rebuild_script(filename, mercado_name, btn_logic, args_decl):
    path = os.path.join(base_dir, filename)
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # Vamos a limpiar la seccion INICIO LÓGICA DE CUOTA hasta ERROR|No se halló el botón
    part1 = content.split("# === INICIO LÓGICA DE CUOTA ===")[0]
    part2_split = content.split("if not res_cuota.get('found'):")
    if len(part2_split) < 2:
        return
    part2 = "        if not res_cuota.get('found'):" + part2_split[1]

    new_logic = f"""        # === INICIO LÓGICA DE CUOTA ===
        print(f"Buscando botón de cuota para Mercado {mercado_name}...")
        js_find_quota_button = \"\"\"
        (args) => {{
            const titulo_objetivo = args[0];
{args_decl}
            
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
{btn_logic}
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
        
        args_cuota = [titulo_objetivo_base, t1, t2]
        try:
            res_cuota = target_frame.evaluate(js_find_quota_button, args_cuota)
        except Exception as e:
            print(f"ERROR|Fallo al ejecutar JS para cuota: {{str(e)}}")
            return
            
"""
    
    with open(path, "w", encoding="utf-8") as f:
        f.write(part1 + new_logic + part2)

# Para 1X
rebuild_script("1x_cuota.py", "1X", 
"                if (btnText.includes(t1_name) && btnText.includes('Empate')) {",
"            const t1_name = args[1];")

# Para X2
rebuild_script("x2_cuota.py", "X2", 
"                if (btnText.includes('Empate') && btnText.includes(t2_name)) {",
"            const t2_name = args[2];")

# Para 12
rebuild_script("12_cuota.py", "12", 
"                if (btnText.includes(t1_name) && btnText.includes(t2_name)) {",
"            const t1_name = args[1];\\n            const t2_name = args[2];")

print("Scripts de cuota reparados.")
