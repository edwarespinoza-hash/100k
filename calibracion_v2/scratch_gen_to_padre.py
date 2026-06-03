import os

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"
template_path = os.path.join(base_dir, "12_padre.py")

with open(template_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Modificaciones base
content = content.replace('titulo_objetivo_base = "Doble Oportunidad"', 'titulo_objetivo_base = "Total de Goles Más/Menos"')
content = content.replace('=== 12 (Centrar Padre) ===', '=== TO(N) (Centrar Padre) ===')
content = content.replace(
    'titulo_dinamico = titulo_objetivo_base.replace("{team1}", t1).replace("{team2}", t2)',
    'titulo_dinamico = titulo_objetivo_base'
)

# Nuevo js_find_market con normalización
js_find_market_new = """        (titulo_objetivo) => {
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

import re
content = re.sub(r'\(titulo_objetivo\) => \{.*?return \{ found: false \};\s*\}', lambda m: js_find_market_new, content, flags=re.DOTALL)

# Reemplazar JS inspect buttons también con normalización para que logre hacer click al titulo si esta colapsado
js_inspect_new = """        (titulo_objetivo) => {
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
        
content = re.sub(r'\(titulo_objetivo\) => \{.*?return data;\s*\}', lambda m: js_inspect_new, content, flags=re.DOTALL)

# Generar to_n_padre.py
with open(os.path.join(base_dir, "to_n_padre.py"), 'w', encoding='utf-8') as f:
    f.write(content)

# Generar tu_n_padre.py (Es identico, solo cambia el log del print)
content_tu = content.replace('=== TO(N) (Centrar Padre) ===', '=== TU(N) (Centrar Padre) ===')
with open(os.path.join(base_dir, "tu_n_padre.py"), 'w', encoding='utf-8') as f:
    f.write(content_tu)

print("Padres TO y TU creados.")
