import os
import re

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

# We will replace the yield data with a function that logs to txt AND yields
header_to_add = """import time
import random
import ctypes
from ctypes import wintypes
import re
import datetime

def log_debug(msg):
    try:
        with open(r"d:\\100k\\calibracion\\debug_reglas.txt", "a", encoding="utf-8") as f:
            f.write(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] {msg}\\n")
    except:
        pass
"""

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if "def log_debug(" not in content:
        # Replace the imports
        import_str = """import time
import random
import ctypes
from ctypes import wintypes
import re"""
        if "from difflib import SequenceMatcher" in content:
            import_str += "\nfrom difflib import SequenceMatcher"
            header_to_add_rule = header_to_add + "from difflib import SequenceMatcher\n"
        else:
            header_to_add_rule = header_to_add
            
        content = content.replace(import_str, header_to_add_rule)
        
        # Replace yields with log_debug
        # We need to find yield f"data: ..." and add log_debug
        # But wait, it's easier to just use re.sub
        content = re.sub(r'yield f"data: (.*?)\\n\\n"', r'msg = f"\1"\n        log_debug(msg)\n        yield f"data: {msg}\\n\\n"', content)
        content = re.sub(r'yield f"data: (.*?)"', r'msg = f"\1"\n        log_debug(msg)\n        yield f"data: {msg}\\n\\n"', content)
        
        # for btn2 info:
        content = content.replace("msg = f\"Botón 'Todas las cuotas' detectado. (needs_click={btn2_info.get('needs_click')}, clases='{btn2_info.get('debug_c1')}')\\n\\n\"", 
                                  "msg = f\"Botón 'Todas las cuotas' detectado. (needs_click={btn2_info.get('needs_click')}, c1='{btn2_info.get('debug_c1')}', c2='{btn2_info.get('debug_c2')}')\"")
        
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Added logging to {rule}")
