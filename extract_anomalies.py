import os
import json

SOURCE_DIR = r"d:\100k\Estudio_perfilado\pinnacle"
TARGET_DIR = r"d:\100k\Estudio_perfilado\mercados\anomalias"

def main():
    if not os.path.exists(TARGET_DIR):
        os.makedirs(TARGET_DIR)

    anomalies = []

    for file_name in os.listdir(SOURCE_DIR):
        if not file_name.endswith("_merged.json"):
            continue
            
        sport = file_name.replace("_merged.json", "")
        file_path = os.path.join(SOURCE_DIR, file_name)
        
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        for item in data:
            if item.get("mercado") == "AH2(1)":
                # Añadir un campo extra para saber de qué deporte provino
                item_copy = dict(item)
                item_copy["_deporte_origen"] = sport
                anomalies.append(item_copy)
                
    out_file = os.path.join(TARGET_DIR, "AH2_1.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(anomalies, f, indent=4, ensure_ascii=False)
        
    print(f"Extraídas {len(anomalies)} anomalías con mercado AH2(1).")

if __name__ == "__main__":
    main()
