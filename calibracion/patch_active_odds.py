import os
import re

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
all_rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]
n_rules = ["to_n.py", "tu_n.py"]

old_js_snippet = """        const titleEl = b.querySelector('[title]');
        const text = titleEl ? titleEl.getAttribute('title') : (b.innerText || b.textContent || '').trim();
        
        return {
            x: r.left, y: r.top, width: r.width, height: r.height, text: text,
            center_x: r.left + r.width/2, center_y: r.top + r.height/2,
            n: n_val, name: name_val
        };"""

new_js_snippet = """        const titleEl = b.querySelector('[title]');
        const text = titleEl ? titleEl.getAttribute('title') : (b.innerText || b.textContent || '').trim();
        const getClassStr = (el) => {
            if (!el) return '';
            if (typeof el.className === 'string') return el.className;
            if (el.getAttribute) return el.getAttribute('class') || '';
            return '';
        };
        const c_str = getClassStr(b);
        const is_active = c_str.toLowerCase().includes('selected') || c_str.toLowerCase().includes('active');
        
        return {
            x: r.left, y: r.top, width: r.width, height: r.height, text: text,
            center_x: r.left + r.width/2, center_y: r.top + r.height/2,
            n: n_val, name: name_val, is_active: is_active
        };"""

old_js_snippet_1x = """        const titleEl = b.querySelector('[title]');
        const text = titleEl ? titleEl.getAttribute('title') : (b.innerText || b.textContent || '').trim();
        
        return {
            x: r.left, y: r.top, width: r.width, height: r.height, text: text,
            center_x: r.left + r.width/2, center_y: r.top + r.height/2
        };"""

new_js_snippet_1x = """        const titleEl = b.querySelector('[title]');
        const text = titleEl ? titleEl.getAttribute('title') : (b.innerText || b.textContent || '').trim();
        const getClassStr = (el) => {
            if (!el) return '';
            if (typeof el.className === 'string') return el.className;
            if (el.getAttribute) return el.getAttribute('class') || '';
            return '';
        };
        const c_str = getClassStr(b);
        const is_active = c_str.toLowerCase().includes('selected') || c_str.toLowerCase().includes('active');
        
        return {
            x: r.left, y: r.top, width: r.width, height: r.height, text: text,
            center_x: r.left + r.width/2, center_y: r.top + r.height/2,
            is_active: is_active
        };"""

old_py_click_snippet = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            yield from move_and_click(best_btn, "Cuota Final", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""
old_py_click_snippet2 = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            yield from move_and_click(best_btn, "Cuota Final (Biomimético)", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""
old_py_click_snippet3 = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            yield from move_and_click(best_btn, "Cuota Final 1X", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""
old_py_click_snippet4 = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            yield from move_and_click(best_btn, "Cuota Final 12", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""
old_py_click_snippet5 = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            yield from move_and_click(best_btn, "Cuota Final X2", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""

# It's easier to use regex
new_py_click_template = """        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            
            if best_btn.get("is_active"):
                msg = f"ℹ La cuota final ya está seleccionada/activa. No se hace click."
                log_debug(msg)
                yield f"data: {msg}\\n\\n"
                msg2 = f"SUCCESS|Prueba Final completada (Cuota ya estaba activa)."
                log_debug(msg2)
                yield f"data: {msg2}\\n\\n"
                return
                
            yield from move_and_click(best_btn, "{BTN_NAME}", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return"""

for rule in all_rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
        
    if rule in n_rules:
        content = content.replace(old_js_snippet, new_js_snippet)
    else:
        content = content.replace(old_js_snippet_1x, new_js_snippet_1x)
        
    # Replace the click logic using regex
    # Find the move_and_click call to extract the BTN_NAME
    match = re.search(r'yield from move_and_click\(best_btn, "(.*?)", do_click=True', content)
    if match:
        btn_name = match.group(1)
        # Find the entire block
        block_match = re.search(r'        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:.*?return', content, re.DOTALL)
        if block_match:
            new_block = new_py_click_template.replace("{BTN_NAME}", btn_name)
            content = content.replace(block_match.group(0), new_block)
            
    # For N rules, fix the empty match fallback
    if rule in n_rules:
        # to_n has [0], tu_n has [-1]
        if "to_n" in rule:
            old_n_fallback = """        best_btn = None
        if matching_buttons:
            matching_buttons_sorted = sorted(matching_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = matching_buttons_sorted[0] # IZQUIERDA para TO(N)
        else:
            sub_buttons_sorted = sorted(sub_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = sub_buttons_sorted[0]"""
            
            new_n_fallback = """        best_btn = None
        if matching_buttons:
            matching_buttons_sorted = sorted(matching_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = matching_buttons_sorted[0] # IZQUIERDA para TO(N)
        elif requested_n:
            msg = f"ERROR|No se encontró la cuota exacta para N={requested_n}."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return
        else:
            sub_buttons_sorted = sorted(sub_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = sub_buttons_sorted[0]"""
            
            content = content.replace(old_n_fallback, new_n_fallback)
        else:
            old_n_fallback = """        best_btn = None
        if matching_buttons:
            matching_buttons_sorted = sorted(matching_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = matching_buttons_sorted[-1] # DERECHA para TU(N)
        else:
            sub_buttons_sorted = sorted(sub_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = sub_buttons_sorted[-1]"""
            
            new_n_fallback = """        best_btn = None
        if matching_buttons:
            matching_buttons_sorted = sorted(matching_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = matching_buttons_sorted[-1] # DERECHA para TU(N)
        elif requested_n:
            msg = f"ERROR|No se encontró la cuota exacta para N={requested_n}."
            log_debug(msg)
            yield f"data: {msg}\\n\\n"
            return
        else:
            sub_buttons_sorted = sorted(sub_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = sub_buttons_sorted[-1]"""
            
            content = content.replace(old_n_fallback, new_n_fallback)

    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Patched active odds logic in {rule}")
