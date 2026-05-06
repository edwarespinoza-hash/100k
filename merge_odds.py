import os
import json

TARGET_DIR = r"d:\100k\Estudio_perfilado"

def load_json(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def main():
    pinnacle_dir = os.path.join(TARGET_DIR, "pinnacle")
    
    other_data = {}
    for house in ["betano", "bet365", "tinbet"]:
        other_data[house] = {}
        for sport in ["soccer", "tennis", "baseball"]:
            path = os.path.join(TARGET_DIR, house, f"{sport}.json")
            data = load_json(path)
            
            grouped = {}
            for item in data:
                duration = round(float(item["tiempo_activo_seg"]), 1)
                key = duration
                if key not in grouped:
                    grouped[key] = []
                grouped[key].append(item)
            other_data[house][sport] = grouped

    for sport_file in os.listdir(pinnacle_dir):
        if not sport_file.endswith(".json") or sport_file.endswith("_merged.json"):
            continue
            
        sport = sport_file.replace(".json", "")
        p_path = os.path.join(pinnacle_dir, sport_file)
        
        p_data = load_json(p_path)
        new_p_data = []
        
        matches_found = 0
        
        for p_item in p_data:
            otra = p_item["otra_casa"]
            
            # Transform
            cuota_val = p_item.pop("cuota")
            new_item = {}
            for k, v in p_item.items():
                if k == "tiempo_activo_seg":
                    new_item["cuota_pinnacle"] = cuota_val
                    new_item[f"cuota_{otra}"] = None # placeholder to keep order
                new_item[k] = v
                
            # If the placeholder is at the end, let's just build a new dict cleanly:
            final_item = {
                "canal": p_item["canal"],
                "otra_casa": p_item["otra_casa"],
                "evento": p_item["evento"],
                "mercado": p_item["mercado"],
                "cuota_pinnacle": cuota_val,
                f"cuota_{otra}": None,
                "tiempo_activo_seg": p_item["tiempo_activo_seg"]
            }
            
            if otra in other_data and sport in other_data[otra]:
                duration = round(float(p_item["tiempo_activo_seg"]), 1)
                key = duration
                candidates = other_data[otra][sport].get(key, [])
                
                if candidates:
                    match = candidates.pop(0)
                    final_item[f"cuota_{otra}"] = match["cuota"]
                    matches_found += 1
            
            new_p_data.append(final_item)
            
        print(f"[{sport}] Matched {matches_found}/{len(new_p_data)} items.")
        
        out_path = os.path.join(pinnacle_dir, f"{sport}_merged.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(new_p_data, f, indent=4, ensure_ascii=False)

if __name__ == "__main__":
    main()
