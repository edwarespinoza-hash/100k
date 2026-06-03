import time
import random
import ctypes
from ctypes import wintypes
import re



user32 = ctypes.windll.user32
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

js_find_section = """
(targetName) => {
    const allH3 = Array.from(document.querySelectorAll('h3'));
    for (const h3 of allH3) {
        const text = (h3.innerText || h3.textContent || '').trim();
        if (text.toLowerCase().includes(targetName.toLowerCase())) {
            const h3Rect = h3.getBoundingClientRect();
            
            let container = null;
            let el = h3;
            while (el && el !== document.body) {
                if (el.tagName.toLowerCase() === 'div') {
                    const classList = Array.from(el.classList);
                    if (classList.some(c => c.includes('Markets') && c.includes('expanded'))) {
                        container = el;
                        break;
                    }
                    if (classList.some(c => c.includes('expanded'))) {
                        container = el;
                        break;
                    }
                }
                el = el.parentElement;
            }
            if (!container) {
                container = h3.parentElement ? (h3.parentElement.parentElement || h3.parentElement) : h3;
            }
            
            const containerRect = container.getBoundingClientRect();
            
            let btn1 = null;
            let btn2 = null;
            
            let btn1_needs_click = false;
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
            }
            
            const slidersIcon = container.querySelector('[style*="sliders.svg"], [data-monochrome="true"][url*="sliders.svg"], svg [href*="sliders"]');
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
            }
            
            return {
                x: containerRect.left,
                y: containerRect.top,
                width: containerRect.width,
                height: containerRect.height,
                h3_text: text,
                btn1: btn1,
                btn2: btn2
            };
        }
    }
    return null;
}
"""

js_find_more_buttons = """
(targetName) => {
    const allH3 = Array.from(document.querySelectorAll('h3'));
    let container = null;
    for (const h3 of allH3) {
        const text = (h3.innerText || h3.textContent || '').trim();
        if (text.toLowerCase().includes(targetName.toLowerCase())) {
            let el = h3;
            while (el && el !== document.body) {
                if (el.tagName.toLowerCase() === 'div' && el.classList.contains('eventpage_fe_Markets_market')) {
                    container = el;
                    break;
                }
                el = el.parentElement;
            }
            if (!container) container = h3.closest('.eventpage_fe_Markets_market') || h3.parentElement;
            break;
        }
    }
    if (!container) return { error: "Contenedor de mercado no encontrado" };
    
    let selectionsBlock = container.nextElementSibling;
    if (!selectionsBlock || !selectionsBlock.classList.contains('eventpage_fe_Markets_selectionsBlock')) {
        selectionsBlock = container.parentElement.querySelector('.eventpage_fe_Markets_selectionsBlock');
    }
    
    if (!selectionsBlock) return { error: "No se encontrÃ³ el selectionsBlock para este mercado" };
    
    const showMoreBtn = selectionsBlock.querySelector('.eventpage_fe_ShowMoreButton_wrapper, button[class*="ShowMore"]');
    let btn3 = null;
    if (showMoreBtn) {
        const r = showMoreBtn.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
            btn3 = {x: r.left, y: r.top, width: r.width, height: r.height};
        }
    }
    
    const allButtons = Array.from(selectionsBlock.querySelectorAll('.eventpage_fe_OverUnderSelection_line, button'));
    const rects = allButtons.filter(b => b !== showMoreBtn).map(b => {
        const r = b.getBoundingClientRect();
        if (r.width === 0 || r.height === 0) return null;
        
        let n_val = '';
        const pointsSpan = b.querySelector('.eventpage_fe_OverUnderSelection_points');
        if (pointsSpan) n_val = (pointsSpan.innerText || pointsSpan.textContent || '').trim();
        
        let name_val = '';
        const nameSpan = b.querySelector('.eventpage_fe_OverUnderSelection_name');
        if (nameSpan) name_val = (nameSpan.innerText || nameSpan.textContent || '').trim();
        
        const titleEl = b.querySelector('[title]');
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
        };
    }).filter(r => r !== null);
    
    return { btn3: btn3, subButtons: rects };
}
"""

def ejecutar_regla(target_page, mouse, puntos, seccion_name, mercado_solicitado, dpi_scale, OFFSET_MONITOR_X, OFFSET_MONITOR_Y):
    import datetime
    def log_debug(msg):
        try:
            with open(r"d:\100k\calibracion\debug_reglas.txt", "a", encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        except: pass
    yield f"data: [REGLA AUTÃ“NOMA] Iniciando 'TO(N)' para '{mercado_solicitado}' en secciÃ³n '{seccion_name}'...\n\n"
    
    SAFE_Y_MIN, SAFE_Y_MAX = 320, 1000
    
    def move_and_click(btn_rect, btn_name, do_click=True, biomimetic=False, iframe_x=0.0, iframe_y=0.0):
        if not btn_rect: return True
        if biomimetic:
            w = btn_rect["width"]
            h = btn_rect["height"]
            margin_x = w * 0.20
            margin_y = h * 0.20
            cx = random.uniform(btn_rect["x"] + margin_x, btn_rect["x"] + w - margin_x)
            cy = random.uniform(btn_rect["y"] + margin_y, btn_rect["y"] + h - margin_y)
        else:
            cx = btn_rect["x"] + btn_rect["width"] / 2.0
            cy = btn_rect["y"] + btn_rect["height"] / 2.0
            
        abs_x = int(cx + iframe_x) + OFFSET_MONITOR_X
        abs_y = int(cy + iframe_y) + OFFSET_MONITOR_Y
        
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        dx = int(round(abs_x - pt.x / dpi_scale))
        dy = int(round(abs_y - pt.y / dpi_scale))
        
        exp_x = int(pt.x + dx * dpi_scale)
        exp_y = int(pt.y + dy * dpi_scale)
        
        yield f"data: Moviendo a {btn_name} (FÃ­sico Esperado: {exp_x}, {exp_y})...\n\n"
        if mouse._send_raw_cmd(f"M,{dx},{dy}"):
            time.sleep(0.4)
            if do_click:
                mouse._send_raw_cmd("C")
                time.sleep(0.4)
                yield f"data: âœ“ Click fÃ­sico en {btn_name} enviado.\n\n"
            else:
                yield f"data: âœ“ Hover fÃ­sico sobre {btn_name} mantenido.\n\n"
            return True
        else:
            yield f"data: ERROR|Fallo al mover Arduino hacia {btn_name}.\n\n"
            return False

    # Paso 1: Encontrar SecciÃ³n
    target_frame = None
    found_bbox = None
    for frame in target_page.frames:
        try:
            bbox = frame.evaluate(js_find_section, seccion_name)
            if bbox:
                found_bbox = bbox
                target_frame = frame
                break
        except Exception:
            pass
            
    if not found_bbox:
        yield f"data: ERROR|No se encontrÃ³ la secciÃ³n '{seccion_name}' en el navegador.\n\n"
        return
        
    iframe_x, iframe_y = 0.0, 0.0
    if target_frame != target_page.main_frame:
        try:
            iframe_handle = target_frame.frame_element()
            if iframe_handle:
                iframe_bbox = iframe_handle.bounding_box()
                if iframe_bbox:
                    iframe_x = float(iframe_bbox['x'])
                    iframe_y = float(iframe_bbox['y'])
        except Exception:
            pass

    # Paso 2: Scroll Inicial a SecciÃ³n
    abs_center_y_initial = found_bbox["y"] + found_bbox["height"] / 2.0 + iframe_y
    if SAFE_Y_MIN <= abs_center_y_initial <= SAFE_Y_MAX:
        yield f"data: âœ“ SecciÃ³n '{seccion_name}' en Ã rea Segura.\n\n"
    else:
        yield f"data: ðŸ–± SecciÃ³n '{seccion_name}' fuera de Ã¡rea, scrolleando...\n\n"
        for _ in range(15):
            safe_pt = random.choice(puntos)
            pad_x = random.randint(-15, 15)
            pad_y = random.randint(-15, 15)
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            dx = int(round(((safe_pt['x'] + pad_x) - pt.x) / dpi_scale))
            dy = int(round(((safe_pt['y'] + pad_y) - pt.y) / dpi_scale))
            mouse._send_raw_cmd(f"M,{dx},{dy}")
            time.sleep(0.3)
            
            if abs_center_y_initial < SAFE_Y_MIN:
                mouse._send_raw_cmd("SW,1")
            else:
                mouse._send_raw_cmd("SW,-1")
            time.sleep(1.0)
            
            bbox = target_frame.evaluate(js_find_section, seccion_name)
            if bbox:
                abs_center_y_initial = bbox["y"] + bbox["height"] / 2.0 + iframe_y
                if SAFE_Y_MIN <= abs_center_y_initial <= SAFE_Y_MAX:
                    yield f"data: ✓ Sección traída a Área Segura exitosamente.\n\n"
                    # Refresh bbox info in case buttons moved
                    found_bbox = bbox
                    break
                    
    # Paso 3: Expandir y mostrar todas las cuotas si es necesario
    if found_bbox.get("btn1"):
        yield f"data: Botón de expansión de sección detectado.\n\n"
        yield from move_and_click(found_bbox["btn1"], "Expansión de Sección", iframe_x=iframe_x, iframe_y=iframe_y)
        time.sleep(1.0)
        
    if found_bbox.get("btn2"):
        btn2_info = found_bbox["btn2"]
        yield f"data: Botón 'Todas las cuotas' detectado. (needs_click={btn2_info.get('needs_click')}, clases='{btn2_info.get('debug_c1')}')\n\n"
        if btn2_info.get("needs_click"):
            yield from move_and_click(btn2_info, "Botón Todas las cuotas", iframe_x=iframe_x, iframe_y=iframe_y)
            time.sleep(1.0)
        else:
            yield f"data: ℹ Botón 'Todas las cuotas' ya está activo. No se hace click.\n\n" 
        
    # Paso 4: Extraer Botones y Scroll Iterativo (Motor Principal)
    requested_n = ""
    match = re.search(r'\([-+]?(\d+(\.\d+)?)\)', mercado_solicitado)
    if match:
        requested_n = match.group(1).strip()
    req_n_float = None
    try:
        if requested_n: req_n_float = float(requested_n)
    except: pass

    scroll_done = False
    for step in range(30):
        fresh_data = target_frame.evaluate(js_find_more_buttons, seccion_name)
        if not fresh_data or "error" in fresh_data:
            yield f"data: ERROR|Fallo extrayendo botones: {fresh_data.get('error', 'Desconocido')}\n\n"
            return
            
        btn3 = fresh_data.get("btn3")
        if btn3 and step == 0:
            yield f"data: BotÃ³n 'Ver mÃ¡s' detectado.\n\n"
            yield from move_and_click(btn3, "BotÃ³n Ver mÃ¡s", iframe_x=iframe_x, iframe_y=iframe_y)
            time.sleep(1.0)
            continue # Re-evaluate after clicking
            
        sub_buttons = fresh_data.get("subButtons", [])
        if not sub_buttons:
            yield f"data: ERROR|No hay botones de cuota en la secciÃ³n.\n\n"
            return
            
        # LÃ“GICA DE REGLA TO(N)
        matching_buttons = []
        for btn in sub_buttons:
            has_n = False
            n_val_str = btn.get('n', '').replace(',', '.')
            if n_val_str:
                n_val_float = None
                try: n_val_float = float(n_val_str)
                except: pass
                
                if req_n_float is not None and n_val_float is not None:
                    has_n = abs(req_n_float - n_val_float) < 0.01
                else:
                    has_n = (n_val_str == requested_n)
            else:
                if requested_n and requested_n in btn.get('text', ''):
                    has_n = True
                    
            if has_n:
                matching_buttons.append(btn)
                
        best_btn = None
        if matching_buttons:
            matching_buttons_sorted = sorted(matching_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = matching_buttons_sorted[0] # IZQUIERDA para TO(N)
        elif requested_n:
            msg = f"ERROR|No se encontró la cuota exacta para N={requested_n}."
            log_debug(msg)
            yield f"data: {msg}\n\n"
            return
        else:
            sub_buttons_sorted = sorted(sub_buttons, key=lambda b: b.get('center_x', 0))
            best_btn = sub_buttons_sorted[0]
            
        if not best_btn:
            yield f"data: ERROR|No se pudo elegir ningÃºn botÃ³n.\n\n"
            return
            
        abs_center_y = best_btn["center_y"] + iframe_y
        
        if SAFE_Y_MIN <= abs_center_y <= SAFE_Y_MAX:
            msg = f"✓ Botón destino en Área Segura (Y={int(abs_center_y)}px)."
            log_debug(msg)
            yield f"data: {msg}\n\n"
            
            if best_btn.get("is_active"):
                msg = f"ℹ La cuota final ya está seleccionada/activa. No se hace click."
                log_debug(msg)
                yield f"data: {msg}\n\n"
                msg2 = f"SUCCESS|Prueba Final completada (Cuota ya estaba activa)."
                log_debug(msg2)
                yield f"data: {msg2}\n\n"
                return
                
            yield from move_and_click(best_btn, "Cuota Final (BiomimÃ©tico)", do_click=True, biomimetic=True, iframe_x=iframe_x, iframe_y=iframe_y)
            msg = f"SUCCESS|Prueba Final completada (Clic biomimético en cuota)."
            log_debug(msg)
            yield f"data: {msg}\n\n"
            return
            
        safe_pt = random.choice(puntos)
        pad_x = random.randint(-15, 15)
        pad_y = random.randint(-15, 15)
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        dx = int(round(((safe_pt['x'] + pad_x) - pt.x) / dpi_scale))
        dy = int(round(((safe_pt['y'] + pad_y) - pt.y) / dpi_scale))
        mouse._send_raw_cmd(f"M,{dx},{dy}")
        time.sleep(0.3)
        
        if abs_center_y < SAFE_Y_MIN:
            mouse._send_raw_cmd("SW,1")
        else:
            mouse._send_raw_cmd("SW,-1")
        time.sleep(1.0)
        
    yield f"data: ERROR|LÃ­mite de scroll alcanzado.\n\n"
