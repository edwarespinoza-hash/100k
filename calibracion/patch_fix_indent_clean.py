import os

file_path = r"d:\100k\calibracion\server_frente.py"
with open(file_path, "r", encoding="utf-8") as f:
    lines = f.readlines()

new_lines = []
skip = False
for line in lines:
    if line.startswith("if is_step4:"):
        skip = True
        
        # Inject the entire clean block
        clean_block = """                            if is_step4:
                                import re
                                import importlib.util
                                slug = re.sub(r'[^a-z0-9]+', '_', mercado.lower()).strip('_')
                                rule_path = os.path.join(base_dir, casa, deporte, 'reglas', f"{slug}.py")
                                
                                if not os.path.exists(rule_path):
                                    yield f"data: ERROR|No existe una regla configurada para el mercado '{mercado}' ({slug}.py).\\n\\n"
                                else:
                                    yield f"data: ℹ Regla específica '{slug}.py' cargada.\\n\\n"
                                    spec = importlib.util.spec_from_file_location(slug, rule_path)
                                    rule_module = importlib.util.module_from_spec(spec)
                                    spec.loader.exec_module(rule_module)
                                    
                                    if hasattr(rule_module, 'ejecutar_regla'):
                                        yield from rule_module.ejecutar_regla(
                                            target_page=target_page,
                                            mouse=mouse,
                                            puntos=puntos,
                                            seccion_name=seccion_name,
                                            mercado_solicitado=mercado_solicitado,
                                            dpi_scale=dpi_scale,
                                            OFFSET_MONITOR_X=OFFSET_MONITOR_X,
                                            OFFSET_MONITOR_Y=OFFSET_MONITOR_Y
                                        )
                                    else:
                                        yield f"data: ERROR|El archivo de regla no contiene la función 'ejecutar_regla'.\\n\\n"
                                return
"""
        new_lines.append(clean_block)
        
    elif skip and line.strip() == "return":
        skip = False
        continue
    elif skip and "js_find_buttons =" in line:
        skip = False
        new_lines.append(line)
    elif skip:
        continue
    else:
        new_lines.append(line)

with open(file_path, "w", encoding="utf-8") as f:
    f.writelines(new_lines)
