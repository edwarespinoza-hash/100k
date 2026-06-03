import os
import glob

paso_intermedio = r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio"
reglas_finales = r"d:\100k\calibracion_v2\tinbet\futbol\reglas_finales"

archivos_padre = glob.glob(os.path.join(paso_intermedio, "*_padre.py"))
archivos_cuota = glob.glob(os.path.join(reglas_finales, "*_cuota.py"))

bloque_viejo = """        scroll_intentos = 0
        safe_pt = random.choice(ptos_desplazamiento)
        target_fx = safe_pt['x']
        target_fy = safe_pt['y']
        
        if not mover_y_verificar(target_fx / dpi_scale, target_fy / dpi_scale, "punto seguro de desplazamiento"):
            return
        
        while scroll_intentos < 60:
            res = target_frame.evaluate(js_find_market, titulo_dinamico)
            if not res['found']:
                print("ERROR|No se halló el mercado en el DOM.")
                return
                
            m_y = res['y'] + iframe_y
            
            if m_y >= y_min_seguro and m_y <= y_max_seguro:
                print(f"OK|Mercado '{titulo_dinamico}' está centrado en zona segura (Y={m_y:.1f}).")
                break
            
            distancia = (m_y - y_max_seguro) if m_y > y_max_seguro else (y_min_seguro - m_y)
            if distancia > 500: s_amt = 4
            elif distancia > 200: s_amt = 2
            else: s_amt = 1
            
            scroll_dir = -s_amt if m_y > y_max_seguro else s_amt
            mouse._send_raw_cmd(f"SW,{scroll_dir}")
            time.sleep(random.uniform(0.15, 0.35))
            scroll_intentos += 1
            
        if scroll_intentos >= 60:
            print("WARN|Se superó el límite de scrolls. Continuando con la posición actual.")"""

bloque_nuevo = """        res_check = target_frame.evaluate(js_find_market, titulo_dinamico)
        if not res_check.get('found'):
            print("ERROR|No se halló el mercado en el DOM.")
            return
            
        m_y_check = res_check['y'] + iframe_y
        necesita_scroll_padre = not (m_y_check >= y_min_seguro and m_y_check <= y_max_seguro)

        if necesita_scroll_padre:
            scroll_intentos = 0
            safe_pt = random.choice(ptos_desplazamiento)
            target_fx = safe_pt['x']
            target_fy = safe_pt['y']
            
            if not mover_y_verificar(target_fx / dpi_scale, target_fy / dpi_scale, "punto seguro de desplazamiento"):
                return
            
            while scroll_intentos < 60:
                res = target_frame.evaluate(js_find_market, titulo_dinamico)
                if not res.get('found'):
                    print("ERROR|No se halló el mercado en el DOM durante el scroll.")
                    return
                    
                m_y = res['y'] + iframe_y
                
                if m_y >= y_min_seguro and m_y <= y_max_seguro:
                    print(f"OK|Mercado '{titulo_dinamico}' está centrado en zona segura (Y={m_y:.1f}).")
                    break
                
                distancia = (m_y - y_max_seguro) if m_y > y_max_seguro else (y_min_seguro - m_y)
                if distancia > 500: s_amt = 4
                elif distancia > 200: s_amt = 2
                else: s_amt = 1
                
                scroll_dir = -s_amt if m_y > y_max_seguro else s_amt
                mouse._send_raw_cmd(f"SW,{scroll_dir}")
                time.sleep(random.uniform(0.15, 0.35))
                scroll_intentos += 1
                
            if scroll_intentos >= 60:
                print("WARN|Se superó el límite de scrolls. Continuando con la posición actual.")
        else:
            print(f"OK|Mercado '{titulo_dinamico}' ya estaba visible en zona segura (Y={m_y_check:.1f}). Omitiendo scroll inútil.")"""

# Hay algunos archivos que quizas tengan .get('found') en el original en vez de ['found']. Hacemos dos busquedas por si acaso.
bloque_viejo_alt = bloque_viejo.replace("if not res['found']:", "if not res.get('found'):")

def procesar(lista):
    count = 0
    for file_path in lista:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        mod = False
        if bloque_viejo in content:
            content = content.replace(bloque_viejo, bloque_nuevo)
            mod = True
        elif bloque_viejo_alt in content:
            content = content.replace(bloque_viejo_alt, bloque_nuevo)
            mod = True
            
        if mod:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            count += 1
    return count

c_padres = procesar(archivos_padre)
c_cuotas = procesar(archivos_cuota)
print(f"Corregidos: {c_padres} Padres y {c_cuotas} Cuotas.")
