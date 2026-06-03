import os
import re

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
all_rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_log_debug = """def log_debug(msg):
    try:
        with open(r"d:\\100k\\calibracion\\debug_reglas.txt", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\\n")
    except:
        pass"""

for rule in all_rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if "from reglas_logger import log_debug" not in content:
        content = content.replace("import datetime", "import datetime\nfrom reglas_logger import log_debug")
        content = content.replace(old_log_debug, "")
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Updated {rule} to use imported log_debug")
