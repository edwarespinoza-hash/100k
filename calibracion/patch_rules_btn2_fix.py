import os

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_js_snippet = """            const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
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
                
                // Verificar con case-insensitive para estar 100% seguros
                if (!c1.toLowerCase().includes('selected') && !c2.toLowerCase().includes('selected')) {
                    const r = btn2El.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                        btn2 = {x: r.left, y: r.top, width: r.width, height: r.height};
                    }
                }
            }"""

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if old_js_snippet in content:
        content = content.replace(old_js_snippet, new_js_snippet)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Patched btn2 safely in {rule}")
    else:
        print(f"Warning: JS snippet not found in {rule}")
