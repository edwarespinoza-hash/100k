import os

base_dirs = [
    r"d:\100k\calibracion_v2\tinbet\futbol\paso_intermedio",
    r"d:\100k\calibracion_v2\tinbet\futbol\reglas_finales"
]

for d in base_dirs:
    if os.path.exists(d):
        for f in os.listdir(d):
            if f.endswith("_cuota.py"):
                path = os.path.join(d, f)
                with open(path, "r", encoding="utf-8") as file:
                    lines = file.readlines()
                
                new_lines = []
                for line in lines:
                    # Si es exactamente la línea problemática que insertamos, ignorarla
                    if line.strip() == "import time" and "    " in line:
                        pass
                    else:
                        new_lines.append(line)
                        
                with open(path, "w", encoding="utf-8") as file:
                    file.writelines(new_lines)
                print(f"Reparado: {f}")
