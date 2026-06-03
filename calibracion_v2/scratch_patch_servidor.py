import os
import re

file_path = r"d:\100k\calibracion_v2\servidor_v2.py"

with open(file_path, 'r', encoding='utf-8') as f:
    content = f.read()

# Inyectar la función al principio del archivo, justo después de los imports
if "def normalizar_nombre_mercado(" not in content:
    func = """
import re
def normalizar_nombre_mercado(mercado):
    m = mercado.lower()
    m = re.sub(r'\([-+]?\d+(\.\d+)?\)', '(n)', m)
    m_safe = m.replace(' ', '_').replace('(', '_').replace(')', '')
    if m_safe.endswith('_'):
        m_safe = m_safe[:-1]
    return m_safe
"""
    # Encontrar la línea "app = Flask"
    idx = content.find("app = Flask")
    content = content[:idx] + func + "\n" + content[idx:]

# Reemplazar las antiguas asignaciones de m_safe
old_str = "m_safe = mercado.lower().replace(' ', '_').replace('(', '_').replace(')', '')"
new_str = "m_safe = normalizar_nombre_mercado(mercado)"

# También cubrir posibles m.lower() en vez de mercado.lower() en bucles
old_str_2 = "m_safe = m.lower().replace(' ', '_').replace('(', '_').replace(')', '')"
new_str_2 = "m_safe = normalizar_nombre_mercado(m)"

content = content.replace(old_str, new_str)
content = content.replace(old_str_2, new_str_2)

# Un pequeño ajuste por si quedaron variables de guiones bajos dobles al final
content = content.replace("m_safe = normalizar_nombre_mercado(mercado)\n    if m_safe.endswith('_'): m_safe = m_safe[:-1]", "m_safe = normalizar_nombre_mercado(mercado)")

with open(file_path, 'w', encoding='utf-8') as f:
    f.write(content)

print("servidor_v2.py parcheado con normalizar_nombre_mercado")
