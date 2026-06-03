import os

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_js_snippet = """            const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
            if (slidersIcon) {
                const btn2El = slidersIcon.closest('button') || slidersIcon;
                const getClassStr = (el) => {
                    if (!el) return '';
                    if (typeof el.className === 'string') return el.className;
                    if (el.getAttribute) return el.getAttribute('class') || '';
                    return '';
                };
                const c1 = getClassStr(btn2El);
                const c2 = getClassStr(slidersIcon);
                
                // Verificar con case-insensitive para estar 100% seguros
                if (!c1.toLowerCase().includes('selected') && !c2.toLowerCase().includes('selected')) {
                    const r = btn2El.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                        btn2 = {x: r.left, y: r.top, width: r.width, height: r.height};
                    }
                }
            }"""

new_js_snippet = """            const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
            if (slidersIcon) {
                const btn2El = slidersIcon.closest('button') || slidersIcon;
                const getClassStr = (el) => {
                    if (!el) return '';
                    if (typeof el.className === 'string') return el.className;
                    if (el.getAttribute) return el.getAttribute('class') || '';
                    return '';
                };
                const c1 = getClassStr(btn2El);
                const c2 = getClassStr(slidersIcon);
                
                const isSelected = c1.toLowerCase().includes('selected') || c2.toLowerCase().includes('selected');
                
                const r = btn2El.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    btn2 = {
                        x: r.left, y: r.top, width: r.width, height: r.height,
                        needs_click: !isSelected,
                        debug_c1: c1,
                        debug_c2: c2
                    };
                }
            }"""

old_py_snippet = """    if found_bbox.get("btn2"):
        yield f"data: Botón 'Todas las cuotas' detectado.\\n\\n"
        yield from move_and_click(found_bbox.get("btn2"), "Botón Todas las cuotas", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)"""
        
# also matching this variant (without .get inside move_and_click):
old_py_snippet2 = """    if found_bbox.get("btn2"):
        yield f"data: Botón 'Todas las cuotas' detectado.\\n\\n"
        yield from move_and_click(found_bbox["btn2"], "Botón Todas las cuotas", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)"""

new_py_snippet = """    if found_bbox.get("btn2"):
        btn2_info = found_bbox["btn2"]
        yield f"data: Botón 'Todas las cuotas' detectado. (needs_click={btn2_info.get('needs_click')}, clases='{btn2_info.get('debug_c1')}')\\n\\n"
        if btn2_info.get("needs_click"):
            yield from move_and_click(btn2_info, "Botón Todas las cuotas", iframe_x=iframe_x, iframe_y=iframe_y)
            time.sleep(1.0)
        else:
            yield f"data: ℹ Botón 'Todas las cuotas' ya está activo. No se hace click.\\n\\n" """

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    modified = False
    if old_js_snippet in content:
        content = content.replace(old_js_snippet, new_js_snippet)
        modified = True
    
    if old_py_snippet in content:
        content = content.replace(old_py_snippet, new_py_snippet)
        modified = True
    elif old_py_snippet2 in content:
        content = content.replace(old_py_snippet2, new_py_snippet)
        modified = True
        
    if modified:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Patched btn2 debug logic in {rule}")
    else:
        print(f"Warning: snippets not found in {rule}")
