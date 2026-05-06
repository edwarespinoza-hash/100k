import os
import json

SOURCE_DIR = r"d:\100k\study_data"
TARGET_DIR = r"d:\100k\Estudio_perfilado"

# Definitions
VALID_HOUSES = {
    "pinnacle": ["soccer", "tennis", "baseball"],
    "betano": ["soccer", "tennis"],
    "bet365": ["baseball", "tennis"],
    "tinbet": ["soccer", "tennis"]
}

# The rules dictate which `otra_casa` are allowed per sport for each house
# Since all pairs must involve pinnacle as base:
# If house == pinnacle:
#   soccer: betano, tinbet
#   tennis: betano, bet365, tinbet
#   baseball: bet365
# If house == betano:
#   soccer: pinnacle
#   tennis: pinnacle
# If house == bet365:
#   baseball: pinnacle
#   tennis: pinnacle
# If house == tinbet:
#   soccer: pinnacle
#   tennis: pinnacle

RULES = {
    "pinnacle": {
        "soccer": ["betano", "tinbet"],
        "tennis": ["betano", "bet365", "tinbet"],
        "baseball": ["bet365"]
    },
    "betano": {
        "soccer": ["pinnacle"],
        "tennis": ["pinnacle"]
    },
    "bet365": {
        "baseball": ["pinnacle"],
        "tennis": ["pinnacle"]
    },
    "tinbet": {
        "soccer": ["pinnacle"],
        "tennis": ["pinnacle"]
    }
}

def process_data():
    if not os.path.exists(TARGET_DIR):
        os.makedirs(TARGET_DIR)
        
    for house, sports in VALID_HOUSES.items():
        house_target_dir = os.path.join(TARGET_DIR, house)
        os.makedirs(house_target_dir, exist_ok=True)
        
        for sport in sports:
            source_file = os.path.join(SOURCE_DIR, house, f"{sport}.json")
            target_file = os.path.join(house_target_dir, f"{sport}.json")
            
            if not os.path.exists(source_file):
                print(f"Skipping {source_file} as it does not exist.")
                continue
                
            try:
                with open(source_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception as e:
                print(f"Error reading {source_file}: {e}")
                continue
                
            allowed_otras_casas = RULES.get(house, {}).get(sport, [])
            
            filtered_data = [
                item for item in data 
                if item.get("otra_casa") in allowed_otras_casas and item.get("canal") == "live"
            ]
            
            # Save the clean data
            if filtered_data:
                with open(target_file, "w", encoding="utf-8") as f:
                    json.dump(filtered_data, f, indent=4, ensure_ascii=False)
                print(f"[{house}/{sport}] Kept {len(filtered_data)} / {len(data)} events.")
            else:
                print(f"[{house}/{sport}] No valid events found. File not created.")

if __name__ == "__main__":
    process_data()
    print("Filtrado completado con éxito.")
