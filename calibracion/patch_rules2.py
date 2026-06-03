import glob
import os

rules_dir = r"d:\100k\calibracion\tinbet\futbol\reglas"
rules = ["1x.py", "12.py", "x2.py", "to_n.py", "tu_n.py"]

old_snippet = """    if (showMoreBtn) {
        const r = showMoreBtn.getBoundingClientRect();
        btn3 = {x: r.left, y: r.top, width: r.width, height: r.height};
    }"""

new_snippet = """    if (showMoreBtn) {
        const r = showMoreBtn.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
            btn3 = {x: r.left, y: r.top, width: r.width, height: r.height};
        }
    }"""

for rule in rules:
    path = os.path.join(rules_dir, rule)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if old_snippet in content:
        content = content.replace(old_snippet, new_snippet)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Patched btn3 in {rule}")
    else:
        print(f"Could not find snippet in {rule}")
