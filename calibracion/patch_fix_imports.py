import os
import re

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
all_rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

local_log_debug = """    import datetime
    def log_debug(msg):
        try:
            with open(r"d:\\100k\\calibracion\\debug_reglas.txt", "a", encoding="utf-8") as f:
                f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\\n")
        except: pass
"""

for rule in all_rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Remove global imports
    content = content.replace("import datetime\nfrom reglas_logger import log_debug\n", "")
    content = content.replace("from reglas_logger import log_debug\n", "")
    
    # Inject into ejecutar_regla
    # We will search for def ejecutar_regla(...) and insert it right after
    match = re.search(r'def ejecutar_regla\(.*?\):\n', content)
    if match and "def log_debug(msg):" not in content[match.end():match.end()+200]:
        insertion_point = match.end()
        content = content[:insertion_point] + local_log_debug + content[insertion_point:]
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Fixed log_debug in {rule}")
