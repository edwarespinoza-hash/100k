import os
import re

base_dir = r"d:\100k\calibracion_v2\tinbet\futbol\reglas_finales"

def parchear_cuota(name, keyword):
    path = os.path.join(base_dir, name)
    if not os.path.exists(path): return
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Añadir logica de args
    if "import re" not in content:
        content = content.replace("import sys", "import sys\nimport re")
        
    logica_args = """
        titulo_dinamico = titulo_objetivo_base
        
        n_val = ""
        if len(sys.argv) > 1:
            m_raw = sys.argv[1]
            match = re.search(r'\([-+]?\d+(\.\d+)?\)', m_raw)
            if match:
                n_val = match.group(0).replace('(', '').replace(')', '')
"""
    content = content.replace("        titulo_dinamico = titulo_objetivo_base", logica_args)
    
    # args_cuota = [titulo_dinamico] -> args_cuota = [titulo_dinamico, n_val]
    content = content.replace("args_cuota = [titulo_dinamico]", "args_cuota = [titulo_dinamico, n_val]")
    
    # JS
    js_viejo = f"if (btnTextNorm.includes('{keyword}')) {{"
    js_nuevo = f"const targetN = args[1] || \"\";\n                if (btnTextNorm.includes('{keyword}') && (targetN === \"\" || btnTextNorm.includes(targetN))) {{"
    
    # Inyectarlo
    content = content.replace(js_viejo, js_nuevo)
    
    # Por si se ejecuta dos veces el reemplazo, limpiar
    content = content.replace(f"const targetN = args[1] || \"\";\n                const targetN = args[1]", "const targetN = args[1]")

    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)

parchear_cuota("to_n_cuota.py", "mas")
parchear_cuota("tu_n_cuota.py", "menos")
print("Cuotas parcheadas con soporte para Variable N")
