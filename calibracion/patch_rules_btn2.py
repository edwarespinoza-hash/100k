import os

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_js_snippet = """            const allOddsBtn = container.querySelector('.eventpage_fe_Markets_allOdds');
            if (allOddsBtn) {
                const r = allOddsBtn.getBoundingClientRect();
                btn2 = {x: r.left, y: r.top, width: r.width, height: r.height};
            }"""

new_js_snippet = """            const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
            if (slidersIcon) {
                const btn2El = slidersIcon.closest('button') || slidersIcon;
                // Si NO tiene la clase selected, entonces necesita click
                if (!btn2El.className.includes('selected') && !slidersIcon.className.includes('selected')) {
                    const r = btn2El.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                        btn2 = {x: r.left, y: r.top, width: r.width, height: r.height};
                    }
                }
            }"""

old_py_snippet = """    # Paso 3: Expandir si es necesario
    if found_bbox.get("btn1"):
        yield f"data: Botón de expansión de sección detectado.\\n\\n"
        yield from move_and_click(found_bbox["btn1"], "Expansión de Sección", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)"""

new_py_snippet = """    # Paso 3: Expandir y mostrar todas las cuotas si es necesario
    if found_bbox.get("btn1"):
        yield f"data: Botón de expansión de sección detectado.\\n\\n"
        yield from move_and_click(found_bbox["btn1"], "Expansión de Sección", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)
        
    if found_bbox.get("btn2"):
        yield f"data: Botón 'Todas las cuotas' detectado.\\n\\n"
        yield from move_and_click(found_bbox["btn2"], "Botón Todas las cuotas", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)"""

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    modified = False
    if old_js_snippet in content:
        content = content.replace(old_js_snippet, new_js_snippet)
        modified = True
    else:
        print(f"Warning: JS snippet not found in {rule}")
        
    if old_py_snippet in content:
        content = content.replace(old_py_snippet, new_py_snippet)
        modified = True
    else:
        print(f"Warning: PY snippet not found in {rule}")
        
    if modified:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Patched btn2 logic in {rule}")
