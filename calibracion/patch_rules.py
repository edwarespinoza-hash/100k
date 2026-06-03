import glob
import os
import re

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_js_find_section_snippet = """            const headerBtn = container.querySelector('.eventpage_fe_Markets_headerTitle');
            if (headerBtn) {
                const r = headerBtn.getBoundingClientRect();
                btn1 = {x: r.left, y: r.top, width: r.width, height: r.height};
            }"""

new_js_find_section_snippet = """            let btn1_needs_click = false;
            const arrow = container.querySelector('[class*="arrow"]'); 
            const expandedEl = container.closest('[aria-expanded]') || container.querySelector('[aria-expanded]');
            let h3Target = h3;
            
            if (expandedEl && expandedEl.getAttribute('aria-expanded') === 'false') {
                btn1_needs_click = true;
                const r = expandedEl.getBoundingClientRect();
                btn1 = {x: r.left, y: r.top, width: r.width, height: r.height};
            } else if (arrow && !arrow.className.includes('Expanded') && !arrow.className.includes('arrow-up')) {
                btn1_needs_click = true;
                const r = arrow.getBoundingClientRect();
                btn1 = {x: r.left, y: r.top, width: r.width, height: r.height};
            } else if (!expandedEl && !arrow) {
                const subItems = container.querySelectorAll('.eventpage_fe_Markets_sideMarkets, .eventpage_fe_MarketsItem_outcomes');
                if (subItems.length === 0) {
                    btn1_needs_click = true;
                }
            }
            
            if (btn1_needs_click && (!btn1 || btn1.width === 0)) {
                const r = h3Target.getBoundingClientRect();
                btn1 = {x: r.left, y: r.top, width: r.width, height: r.height};
            } else if (!btn1_needs_click) {
                btn1 = null; // No click needed
            }"""

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if old_js_find_section_snippet in content:
        content = content.replace(old_js_find_section_snippet, new_js_find_section_snippet)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Patched {rule}")
    else:
        print(f"Could not find snippet in {rule}")
