import os

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"

def get_file(name):
    with open(os.path.join(base_dir, name), 'r', encoding='utf-8') as f:
        return f.read()

def save_file(name, content):
    with open(os.path.join(base_dir, name), 'w', encoding='utf-8') as f:
        f.write(content)

# Leer 12_padre y 12_cuota como plantillas LIMPIAS
padre_12 = get_file("12_padre.py")
cuota_12 = get_file("12_cuota.py")

# NUEVOS BLOQUES JS
js_find_market_nuevo = """        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            const targetNorm = titulo_objetivo.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                const textNorm = texto.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
                
                if (textNorm === targetNorm || 
                   (targetNorm.includes('handicap asiatico') && textNorm.includes(targetNorm)) ||
                   (targetNorm.includes('resultado del partido') && textNorm.includes('resultado del partido'))) {
                    const rect = titulosEls[i].getBoundingClientRect();
                    return { found: true, index: i, y: rect.y, bottom: rect.bottom, height: rect.height };
                }
            }
            return { found: false };
        }"""

js_inspect_nuevo = """        (titulo_objetivo) => {
            const titulosEls = document.querySelectorAll('h3.eventpage_fe_Markets_marketName');
            const targetNorm = titulo_objetivo.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
            let mercado = null;
            let targetH3 = null;
            for (let i = 0; i < titulosEls.length; i++) {
                const texto = (titulosEls[i].innerText || titulosEls[i].textContent || "").trim();
                const textNorm = texto.normalize("NFD").replace(/[\\u0300-\\u036f]/g, "").toLowerCase();
                
                if (textNorm === targetNorm || 
                   (targetNorm.includes('handicap asiatico') && textNorm.includes(targetNorm)) ||
                   (targetNorm.includes('resultado del partido') && textNorm.includes('resultado del partido'))) {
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
        }"""

def generar_padre(mercado_nombre, es_to=True):
    txt = padre_12
    # Cambios basicos
    txt = txt.replace('titulo_objetivo_base = "Doble Oportunidad"', 'titulo_objetivo_base = "Total de Goles Más/Menos"')
    txt = txt.replace('=== 12 (Centrar Padre) ===', f'=== {mercado_nombre} (Centrar Padre) ===')
    txt = txt.replace(
        'titulo_dinamico = titulo_objetivo_base.replace("{team1}", t1).replace("{team2}", t2)',
        'titulo_dinamico = titulo_objetivo_base'
    )
    
    # Extraer el bloque original js_find_market de 12_padre para reemplazarlo sin regex
    inicio_find = txt.find('js_find_market = """\n        (titulo_objetivo) => {')
    fin_find = txt.find('return { found: false };\n        }\n        """', inicio_find) + len('return { found: false };\n        }\n        """')
    bloque_viejo_find = txt[inicio_find:fin_find]
    
    txt = txt.replace(bloque_viejo_find, f'js_find_market = """\n{js_find_market_nuevo}\n        """')
    
    # Extraer js_inspect_buttons original
    inicio_ins = txt.find('js_inspect_buttons = """\n        (titulo_objetivo) => {')
    fin_ins = txt.find('return data;\n        }\n        """', inicio_ins) + len('return data;\n        }\n        """')
    bloque_viejo_ins = txt[inicio_ins:fin_ins]
    
    txt = txt.replace(bloque_viejo_ins, f'js_inspect_buttons = """\n{js_inspect_nuevo}\n        """')
    
    # Como tu_n_padre es identico a to_n_padre solo cambia el print
    name = "to_n_padre.py" if es_to else "tu_n_padre.py"
    save_file(name, txt)

def generar_cuota(mercado_nombre, keyword, es_to=True):
    txt = cuota_12
    # Cambios basicos
    txt = txt.replace('titulo_objetivo_base = "Doble Oportunidad"', 'titulo_objetivo_base = "Total de Goles Más/Menos"')
    txt = txt.replace('=== MERCADO 12 (Click en Cuota) ===', f'=== MERCADO {mercado_nombre} (Click en Cuota) ===')
    txt = txt.replace(
        'titulo_dinamico = titulo_objetivo_base.replace("{team1}", t1).replace("{team2}", t2)',
        'titulo_dinamico = titulo_objetivo_base'
    )
    txt = txt.replace('f"Buscando botón de cuota para Mercado 12..."', f'f"Buscando botón de cuota para Mercado {mercado_nombre}..."')
    txt = txt.replace('args_cuota = [titulo_dinamico, t1, t2]', 'args_cuota = [titulo_dinamico]')
    txt = txt.replace('f"ERROR|No se halló el botón de cuota para 12 en el DOM."', f'f"ERROR|No se halló el botón de cuota para {mercado_nombre} en el DOM."')
    txt = txt.replace('f"Cuota 12"', f'f"Cuota {mercado_nombre}"')
    
    # Reemplazar js_find_market igual que en el padre
    inicio_find = txt.find('js_find_market = """\n        (titulo_objetivo) => {')
    fin_find = txt.find('return { found: false };\n        }\n        """', inicio_find) + len('return { found: false };\n        }\n        """')
    bloque_viejo_find = txt[inicio_find:fin_find]
    txt = txt.replace(bloque_viejo_find, f'js_find_market = """\n{js_find_market_nuevo}\n        """')

    js_find_quota = f"""        (args) => {{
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
        }}"""

    inicio_q = txt.find('js_find_quota_button = """\n        (args) => {')
    fin_q = txt.find('return { found: false };\n        }\n        """', inicio_q) + len('return { found: false };\n        }\n        """')
    bloque_viejo_q = txt[inicio_q:fin_q]
    
    txt = txt.replace(bloque_viejo_q, f'js_find_quota_button = """\n{js_find_quota}\n        """')

    name = "to_n_cuota.py" if es_to else "tu_n_cuota.py"
    save_file(name, txt)

generar_padre("TO(N)", es_to=True)
generar_padre("TU(N)", es_to=False)
generar_cuota("TO(N)", "mas", es_to=True)
generar_cuota("TU(N)", "menos", es_to=False)

print("ARCHIVOS REGENERADOS CORRECTAMENTE SIN REGEX.")
