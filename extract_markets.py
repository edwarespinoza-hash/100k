import os
import json
from collections import Counter

SOURCE_DIR = r"d:\100k\Estudio_perfilado\pinnacle"
TARGET_DIR = r"d:\100k\Estudio_perfilado\mercados"

def main():
    if not os.path.exists(TARGET_DIR):
        os.makedirs(TARGET_DIR)

    # We will process all *_merged.json files in pinnacle folder
    for file_name in os.listdir(SOURCE_DIR):
        if not file_name.endswith("_merged.json"):
            continue
            
        sport = file_name.replace("_merged.json", "")
        file_path = os.path.join(SOURCE_DIR, file_name)
        
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        # Group by 'otra_casa' to separate pairs
        # pair_data[otra_casa] = list of mercados
        pair_data = {}
        for item in data:
            otra = item.get("otra_casa")
            mercado = item.get("mercado")
            
            if not otra or not mercado:
                continue
                
            if otra not in pair_data:
                pair_data[otra] = []
                
            pair_data[otra].append(mercado)
            
        # Now count and save for each pair
        for otra, mercados in pair_data.items():
            folder_name = f"pinnacle-{otra}"
            folder_path = os.path.join(TARGET_DIR, folder_name)
            os.makedirs(folder_path, exist_ok=True)
            
            # Count frequencies
            counts = Counter(mercados)
            # Sort by frequency descending
            sorted_counts = dict(sorted(counts.items(), key=lambda x: x[1], reverse=True))
            
            out_file = os.path.join(folder_path, f"{sport}.json")
            with open(out_file, "w", encoding="utf-8") as f:
                json.dump(sorted_counts, f, indent=4, ensure_ascii=False)
                
            print(f"[{folder_name}/{sport}] Extracted {len(sorted_counts)} distinct markets.")

if __name__ == "__main__":
    main()
